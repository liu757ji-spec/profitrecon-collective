#!/usr/bin/env python3
"""Real Meko Cloud backend for ProfitRecon Collective.

Talks MCP (streamable HTTP, JSON-RPC) to https://mcp.mekodata.ai/mcp with
stdlib only. Verified against docs.mekodata.ai on 2026-12-26:

- One endpoint for every account/datapack; each tool call carries
  ``datapack_id`` to select the datapack.
- Auth: ``Authorization: Bearer mko_tkn_...`` AND a ``User-Agent`` header;
  Meko rejects requests missing either. Keys are created in the portal
  under Settings > API Keys and shown once.
- ``context_search(query, datapack_id, agent_id, limit, force_source)``
  returns separate ``memory`` / ``knowledge_base`` / ``conversation``
  buckets plus ``match_quality`` / ``agent_hint``.
- ``memory_add(text, datapack_id, agent_id, metadata)`` stores text
  verbatim, no dedupe, always private. There is no kind/visibility field,
  so ProfitRecon encodes kind/author in a header line and parses it back.
- ``memory_promote(memory_ids, datapack_id, agent_id)`` is one-way,
  owner/maintainer only, and removes the memory from the private store;
  promoted memories surface via the knowledge_base bucket, not memory_search.
- ``artifact_put(filename, content_base64, content_type, datapack_id,
  agent_id)`` is content-addressed: ``artifact_get`` takes the returned
  ``content_hash``, not a name. This backend keeps a name->hash index.
- Decision traces ride on conversations: one ``conversation_create``
  (session_id dedupes) per pipeline run, traces flushed as a single
  ``conversation_add_message`` turn (plan = decisions, reasoning =
  evidence) to conserve the Free tier's 1,000 conversation turns.

The API key is read from the MEKO_API_KEY environment variable only.
It is never hardcoded, logged, or written to disk by this module.
"""
import base64
import hashlib
import json
import os
import re
import urllib.error
import urllib.request
import uuid

DEFAULT_URL = "https://mcp.mekodata.ai/mcp"
PROTOCOL_VERSION = "2025-03-26"
HEADER_RE = re.compile(r"^\[profitrecon kind=(\S+) author=(\S+)\]\s*")


class MekoError(RuntimeError):
    pass


class McpHttpClient:
    """Minimal MCP streamable-HTTP client (initialize + tools/call)."""

    def __init__(self, url, api_key, timeout=30, opener=None):
        if not api_key:
            raise MekoError(
                "MEKO_API_KEY is not set. Generate a key in the Meko portal "
                "(Settings > API Keys) and export it; never commit it.")
        self.url = url
        self.api_key = api_key
        self.timeout = timeout
        self.opener = opener or urllib.request.urlopen
        self.session_id = None
        self._seq = 0
        self._initialized = False

    def _post(self, payload, expect_response=True):
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "User-Agent": "profitrecon-collective/0.2 (meko-mcp-client)",
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
            "MCP-Protocol-Version": PROTOCOL_VERSION,
        }
        if self.session_id:
            headers["Mcp-Session-Id"] = self.session_id
        req = urllib.request.Request(
            self.url, data=json.dumps(payload).encode(), headers=headers,
            method="POST")
        try:
            with self.opener(req, timeout=self.timeout) as resp:
                sid = resp.headers.get("Mcp-Session-Id")
                if sid:
                    self.session_id = sid
                body = resp.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", "replace")[:500]
            raise MekoError(f"Meko HTTP {exc.code}: {detail}") from exc
        if not expect_response or not body.strip():
            return None
        return self._parse(body, payload.get("id"))

    @staticmethod
    def _parse(body, want_id):
        # Streamable HTTP replies are either plain JSON or SSE frames.
        candidates = []
        for line in body.splitlines():
            line = line.strip()
            if line.startswith("data:"):
                candidates.append(line[5:].strip())
        if not candidates:
            candidates = [body.strip()]
        last = None
        for cand in candidates:
            if not cand:
                continue
            msg = json.loads(cand)
            last = msg
            if msg.get("id") == want_id:
                return msg
        return last

    def _rpc(self, method, params=None):
        self._seq += 1
        rid = self._seq
        msg = self._post({"jsonrpc": "2.0", "id": rid, "method": method,
                          "params": params or {}})
        if msg is None:
            raise MekoError(f"empty response for {method}")
        if "error" in msg:
            raise MekoError(f"{method} failed: {msg['error']}")
        return msg.get("result", {})

    def initialize(self):
        if self._initialized:
            return
        self._rpc("initialize", {
            "protocolVersion": PROTOCOL_VERSION,
            "capabilities": {},
            "clientInfo": {"name": "profitrecon-collective", "version": "0.2"},
        })
        self._post({"jsonrpc": "2.0", "method": "notifications/initialized"},
                   expect_response=False)
        self._initialized = True

    def call_tool(self, name, arguments):
        self.initialize()
        result = self._rpc("tools/call", {"name": name, "arguments": arguments})
        if result.get("isError"):
            raise MekoError(f"tool {name} error: {_tool_text(result)}")
        return _tool_payload(result)


def _tool_text(result):
    parts = [c.get("text", "") for c in result.get("content", [])
             if isinstance(c, dict) and c.get("type") == "text"]
    return "\n".join(parts)


def _tool_payload(result):
    """MCP tool results carry JSON in structuredContent or a text block."""
    if isinstance(result.get("structuredContent"), (dict, list)):
        return result["structuredContent"]
    text = _tool_text(result)
    if not text:
        return {}
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return {"text": text}


class MekoBackend:
    """Same interface the agents use on the local Datapack, over real Meko."""

    def __init__(self, datapack_id=None, datapack_name=None, client=None,
                 agent_prefix="profitrecon"):
        self.client = client or McpHttpClient(
            os.environ.get("MEKO_MCP_URL", DEFAULT_URL),
            os.environ.get("MEKO_API_KEY", ""))
        self.agent_prefix = agent_prefix
        self.datapack_id = datapack_id or os.environ.get("MEKO_DATAPACK_ID")
        name = datapack_name or os.environ.get("MEKO_DATAPACK_NAME")
        if not self.datapack_id and name:
            self.datapack_id = self._resolve_datapack(name)
        if not self.datapack_id:
            raise MekoError(
                "Set MEKO_DATAPACK_ID (or MEKO_DATAPACK_NAME to resolve it "
                "via datapack_search). Create the datapack in the portal "
                "first; see MEKO-INTEGRATION.md.")
        self.traces = []            # local mirror for the pipeline result
        self._trace_buffer = []
        self._conversation_id = None
        self._artifact_index = {}   # name -> content_hash
        self._artifact_versions = {}

    # ------------------------------------------------------------ helpers
    def _resolve_datapack(self, name):
        out = self.client.call_tool("datapack_search", {"name": name})
        packs = out.get("datapacks", []) if isinstance(out, dict) else out
        for pack in packs or []:
            if pack.get("name") == name:
                return pack.get("id") or pack.get("datapack_id")
        raise MekoError(f"datapack named {name!r} not found; create it in "
                        "the Meko portal or via datapack_create")

    def _agent(self, author):
        return f"{self.agent_prefix}-{author}"

    def _call(self, tool, author="agent", **args):
        args.setdefault("datapack_id", self.datapack_id)
        args.setdefault("agent_id", self._agent(author))
        return self.client.call_tool(tool, args)

    # ------------------------------------------------------------ memory
    def memory_add(self, text, kind="fact", visibility="private",
                   author="agent"):
        stored = f"[profitrecon kind={kind} author={author}] {text}"
        out = self._call("memory_add", author, text=stored,
                         metadata={"kind": kind, "author": author,
                                   "app": "profitrecon-collective"})
        mem_id = _first_id(out)
        entry = {"id": mem_id, "text": text, "kind": kind,
                 "visibility": visibility, "author": author}
        if visibility == "shared" and mem_id:
            self.memory_promote(mem_id, author=author)
        return entry

    def memory_promote(self, memory_id, author="agent"):
        # One-way, owner/maintainer only; removes private copy.
        self._call("memory_promote", author, memory_ids=[memory_id])
        return {"id": memory_id, "visibility": "shared"}

    def context_search(self, query, limit=5):
        out = self._call("context_search", "map", query=query, limit=limit)
        return _normalize_hits(out, limit)

    # ------------------------------------------------------------ artifacts
    def artifact_put(self, name, content):
        raw = content.encode() if isinstance(content, str) else content
        out = self._call(
            "artifact_put", "reconcile", filename=name,
            content_base64=base64.b64encode(raw).decode(),
            content_type="application/json")
        content_hash = (out.get("content_hash") or out.get("hash")
                        or hashlib.sha256(raw).hexdigest())
        self._artifact_index[name] = content_hash
        version = self._artifact_versions.get(name, 0) + 1
        self._artifact_versions[name] = version
        return {"name": name, "version": version,
                "content_hash": content_hash}

    def artifact_get(self, name):
        content_hash = self._artifact_index.get(name)
        if not content_hash:
            return None
        out = self._call("artifact_get", "reconcile",
                         content_hash=content_hash)
        content = out.get("content") or out.get("text") or ""
        if out.get("content_base64"):
            content = base64.b64decode(out["content_base64"]).decode(
                "utf-8", "replace")
        return {"name": name,
                "version": self._artifact_versions.get(name, 1),
                "content": content, "content_hash": content_hash}

    # ------------------------------------------------------------ traces
    def begin_run(self, title="ProfitRecon reconciliation run"):
        out = self._call("conversation_create", "ingest",
                         session_id=f"profitrecon-{uuid.uuid4().hex[:12]}",
                         title=title)
        self._conversation_id = _first_id(out, keys=("conversation_id", "id"))
        return self._conversation_id

    def trace(self, agent, decision, evidence, tokens=0):
        entry = {"id": f"trace-{len(self.traces) + 1:04d}", "agent": agent,
                 "decision": decision, "evidence": evidence, "tokens": tokens}
        self.traces.append(entry)
        self._trace_buffer.append(entry)
        return entry

    def flush_traces(self):
        """Persist buffered traces as one conversation turn (quota-aware)."""
        if not self._trace_buffer:
            return None
        if not self._conversation_id:
            self.begin_run()
        plan = [f"{t['agent']}: {t['decision']}" for t in self._trace_buffer]
        reasoning = "\n".join(
            f"[{t['agent']}] {t['decision']} | evidence: {t['evidence']}"
            for t in self._trace_buffer)
        out = self._call(
            "conversation_add_message", "explain",
            conversation_id=self._conversation_id,
            input="ProfitRecon pipeline run: ingest -> map -> reconcile -> explain",
            output=self._trace_buffer[-1]["evidence"],
            reasoning=reasoning, plan=plan,
            seed=f"profitrecon-{self._conversation_id}-{len(self.traces)}")
        self._trace_buffer = []
        return out

    # ------------------------------------------------------------ checks
    def check(self):
        """datapack_list smoke test used by --check-meko."""
        return self.client.call_tool("datapack_list", {})


def _first_id(out, keys=("memory_id", "id")):
    if isinstance(out, dict):
        for key in keys:
            if out.get(key):
                return out[key]
        for value in out.values():
            found = _first_id(value, keys)
            if found:
                return found
    if isinstance(out, list):
        for item in out:
            found = _first_id(item, keys)
            if found:
                return found
    return None


def _normalize_hits(out, limit):
    """Flatten Meko's bucketed context_search into prototype hit dicts."""
    buckets = {}
    if isinstance(out, dict):
        results = out.get("results", out)
        if isinstance(results, dict):
            buckets = results
    hits = []
    for bucket, visibility in (("knowledge_base", "shared"),
                               ("memory", "private"),
                               ("conversation", "shared")):
        rows = buckets.get(bucket) or []
        if isinstance(rows, dict):
            rows = rows.get("hits") or rows.get("results") or []
        for row in rows:
            if not isinstance(row, dict):
                continue
            text = row.get("text") or row.get("content") or ""
            kind, author = "fact", "agent"
            match = HEADER_RE.match(text)
            if match:
                kind, author = match.group(1), match.group(2)
                text = text[match.end():]
            meta = row.get("metadata") or {}
            hits.append({
                "id": row.get("memory_id") or row.get("id") or "",
                "text": text,
                "kind": meta.get("kind", kind),
                "author": meta.get("author", author),
                "visibility": visibility,
                "relevance": row.get("score", row.get("relevance", 0)),
                "source_bucket": bucket,
            })
    hits.sort(key=lambda h: -(h["relevance"] or 0))
    return hits[:limit]
