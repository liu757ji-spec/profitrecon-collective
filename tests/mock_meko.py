"""Local mock of the Meko Cloud MCP endpoint for offline tests.

Mimics the verified wire contract (docs.mekodata.ai, 2026-12-26):
streamable-HTTP JSON-RPC, Bearer + User-Agent required, datapack_id per
call, bucketed context_search, one-way memory_promote into the
knowledge_base bucket, content-addressed artifacts, conversation traces.
No network, no real key: the test key is a dummy string.
"""
import base64
import hashlib
import json
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

TEST_KEY = "mko_tkn_test_dummy_not_real"


class MockMeko:
    def __init__(self):
        self.memories = []       # private store
        self.knowledge = []      # promoted memories
        self.artifacts = {}      # content_hash -> (filename, bytes)
        self.conversations = {}
        self.calls = []          # (tool, arguments) for assertions
        self._seq = 0

    def _id(self, prefix):
        self._seq += 1
        return f"{prefix}-{self._seq:04d}"

    def call(self, tool, args):
        self.calls.append((tool, dict(args)))
        handler = getattr(self, f"tool_{tool}", None)
        if handler is None:
            raise KeyError(f"unknown tool {tool}")
        return handler(args)

    # ------------------------------------------------------------- tools
    def tool_datapack_list(self, args):
        return {"datapacks": [{"id": "dp-test-1",
                               "name": "profitrecon-collective"}]}

    def tool_datapack_search(self, args):
        packs = [p for p in self.tool_datapack_list(args)["datapacks"]
                 if p["name"] == args.get("name")]
        return {"datapacks": packs, "has_more": False, "total": len(packs)}

    def tool_memory_add(self, args):
        entry = {"memory_id": self._id("mem"), "text": args["text"],
                 "metadata": args.get("metadata") or {}}
        self.memories.append(entry)
        return {"memory_id": entry["memory_id"]}

    def tool_memory_promote(self, args):
        promoted = []
        for mid in args["memory_ids"]:
            for entry in list(self.memories):
                if entry["memory_id"] == mid:
                    self.memories.remove(entry)
                    self.knowledge.append(entry)
                    promoted.append(mid)
        return {"promoted": promoted}

    def _search(self, rows, query, limit):
        terms = [t for t in re.findall(r"[a-z0-9]+", query.lower())
                 if len(t) > 2]
        scored = []
        for row in rows:
            hits = sum(1 for t in terms if t in row["text"].lower())
            if hits:
                scored.append({**row, "score": round(hits / len(terms), 3)})
        scored.sort(key=lambda r: -r["score"])
        return scored[:limit]

    def tool_context_search(self, args):
        limit = args.get("limit", 5)
        return {"results": {
            "memory": self._search(self.memories, args["query"], limit),
            "knowledge_base": self._search(self.knowledge,
                                           args["query"], limit),
            "conversation": {"hits": []},
        }, "match_quality": "strong", "agent_hint": "mock"}

    def tool_artifact_put(self, args):
        raw = base64.b64decode(args["content_base64"])
        content_hash = hashlib.sha256(raw).hexdigest()
        self.artifacts[content_hash] = (args["filename"], raw)
        return {"content_hash": content_hash, "filename": args["filename"]}

    def tool_artifact_get(self, args):
        filename, raw = self.artifacts[args["content_hash"]]
        return {"filename": filename,
                "content_base64": base64.b64encode(raw).decode()}

    def tool_conversation_create(self, args):
        cid = self._id("conv")
        self.conversations[cid] = {"title": args.get("title"), "turns": []}
        return {"conversation_id": cid}

    def tool_conversation_add_message(self, args):
        conv = self.conversations[args["conversation_id"]]
        conv["turns"].append(args)
        return {"message_id": self._id("msg")}


def serve_mock(mock=None):
    """Start the mock on an ephemeral localhost port; return (server, url)."""
    mock = mock or MockMeko()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):  # keep test output clean
            pass

        def do_POST(self):
            auth = self.headers.get("Authorization", "")
            if not auth.startswith("Bearer ") or not self.headers.get(
                    "User-Agent"):
                return self._send(401, {"error": "missing auth headers"})
            if auth != f"Bearer {TEST_KEY}":
                return self._send(403, {"error": "bad key"})
            length = int(self.headers.get("Content-Length", 0))
            req = json.loads(self.rfile.read(length) or b"{}")
            method, rid = req.get("method"), req.get("id")
            if method == "notifications/initialized":
                return self._send(202, None)
            if method == "initialize":
                return self._send(200, {"jsonrpc": "2.0", "id": rid,
                                        "result": {"protocolVersion":
                                                   "2025-03-26"}},
                                  session="mock-session-1")
            if method == "tools/call":
                params = req["params"]
                try:
                    payload = mock.call(params["name"],
                                        params.get("arguments", {}))
                except Exception as exc:  # noqa: BLE001
                    return self._send(200, {"jsonrpc": "2.0", "id": rid,
                                            "result": {"isError": True,
                                                       "content": [{
                                                           "type": "text",
                                                           "text": str(exc)}]}})
                # Exercise the SSE framing path like the real endpoint.
                body = ("event: message\ndata: " + json.dumps(
                    {"jsonrpc": "2.0", "id": rid,
                     "result": {"content": [{"type": "text",
                                             "text": json.dumps(payload)}]}}
                ) + "\n\n").encode()
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            return self._send(400, {"error": f"unknown method {method}"})

        def _send(self, code, obj, session=None):
            body = b"" if obj is None else json.dumps(obj).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            if session:
                self.send_header("Mcp-Session-Id", session)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_address[1]}/mcp", mock
