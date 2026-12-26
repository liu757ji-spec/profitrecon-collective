#!/usr/bin/env python3
"""ProfitRecon shared-memory prototype.

A dependency-free MCP-style JSON-RPC server (stdio) plus four specialist
agents (ingest / map / reconcile / explain) that share one datapack:
schema mappings, fee rules, exception cases and decision traces.

This is a local stand-in for the Meko context layer so the agent logic can
be tested without credentials. In production the same tool names map to
Meko's MCP endpoint (https://mcp.mekodata.ai/mcp): context_search,
memory_add, memory_search, memory_promote, artifact_put/get.
Money is only ever computed by deterministic code, never by a model.
"""
import csv
import io
import json
import re
import sys
from decimal import Decimal, ROUND_HALF_UP

CENT = Decimal("0.01")


def money(value) -> Decimal:
    return Decimal(str(value)).quantize(CENT, rounding=ROUND_HALF_UP)


class Datapack:
    """One governed, shared context store (local Meko stand-in)."""

    def __init__(self):
        self.memories = []      # {id, text, kind, visibility, author}
        self.artifacts = {}     # name -> {version, content}
        self.traces = []        # decision traces, append-only
        self._seq = 0

    def _next_id(self, prefix):
        self._seq += 1
        return f"{prefix}-{self._seq:04d}"

    def memory_add(self, text, kind="fact", visibility="private", author="agent"):
        entry = {"id": self._next_id("mem"), "text": text, "kind": kind,
                 "visibility": visibility, "author": author}
        self.memories.append(entry)
        return entry

    def memory_promote(self, memory_id):
        for m in self.memories:
            if m["id"] == memory_id:
                m["visibility"] = "shared"
                return m
        raise KeyError(memory_id)

    def context_search(self, query, limit=5):
        terms = [t for t in re.findall(r"[a-z0-9]+", query.lower()) if len(t) > 2]
        scored = []
        for m in self.memories:
            hits = sum(1 for t in terms if t in m["text"].lower())
            if hits:
                scored.append((hits / max(len(terms), 1), m))
        scored.sort(key=lambda x: -x[0])
        return [{"relevance": round(s, 3), **m} for s, m in scored[:limit]]

    def artifact_put(self, name, content):
        prev = self.artifacts.get(name, {"version": 0})
        self.artifacts[name] = {"version": prev["version"] + 1, "content": content}
        return {"name": name, "version": self.artifacts[name]["version"]}

    def artifact_get(self, name):
        return self.artifacts.get(name)

    def trace(self, agent, decision, evidence, tokens=0):
        entry = {"id": self._next_id("trace"), "agent": agent,
                 "decision": decision, "evidence": evidence, "tokens": tokens}
        self.traces.append(entry)
        return entry


# ---------------------------------------------------------------- agents
CANONICAL = {
    "order_id": ["order id", "order_id", "order number", "transaction id"],
    "sku": ["sku", "item sku", "product code"],
    "gross": ["gross", "item price", "sale amount", "revenue"],
    "commission": ["commission", "marketplace fee", "referral fee"],
    "shipping": ["shipping", "delivery charge", "postage"],
    "refund": ["refund", "returns", "refund amount"],
    "net": ["net", "net received", "payout", "settlement amount"],
}


class IngestAgent:
    def __init__(self, pack): self.pack = pack

    def run(self, csv_text, source_name):
        rows = list(csv.DictReader(io.StringIO(csv_text)))
        headers = list(rows[0].keys()) if rows else []
        self.pack.trace("ingest", f"Accepted {source_name}: {len(rows)} rows",
                        f"headers={headers}")
        return headers, rows


class MapAgent:
    """Maps unknown columns; reuses shared mappings learned by any agent."""

    def __init__(self, pack): self.pack = pack

    def run(self, headers, platform):
        learned = self.pack.context_search(f"schema mapping {platform}")
        mapping, source = {}, "inferred"
        for hit in learned:
            if hit["kind"] == "schema_mapping" and hit["visibility"] == "shared":
                mapping = json.loads(hit["text"].split("::", 1)[1])
                source = f"shared memory {hit['id']} (relevance {hit['relevance']})"
                break
        if not mapping:
            lower = {h.lower().strip(): h for h in headers}
            for field, aliases in CANONICAL.items():
                for alias in aliases:
                    if alias in lower:
                        mapping[field] = lower[alias]
                        break
            mem = self.pack.memory_add(
                f"schema mapping {platform} ::{json.dumps(mapping)}",
                kind="schema_mapping", author="map")
            self.pack.memory_promote(mem["id"])  # evidence-backed -> shared
        self.pack.trace("map", f"Column mapping for {platform} via {source}",
                        json.dumps(mapping))
        return mapping, source


class ReconcileAgent:
    def __init__(self, pack): self.pack = pack

    def run(self, rows, mapping):
        seen, exceptions = set(), []
        totals = {k: Decimal("0") for k in
                  ("gross", "commission", "shipping", "refund", "net")}
        kept = 0
        for row in rows:
            oid = row[mapping["order_id"]]
            if oid in seen:
                exceptions.append({"order_id": oid, "issue": "duplicate row dropped"})
                continue
            seen.add(oid)
            vals = {k: money(row[mapping[k]] or 0)
                    for k in ("gross", "commission", "shipping", "refund", "net")}
            expected = vals["gross"] - vals["commission"] - vals["shipping"] - vals["refund"]
            if expected != vals["net"]:
                case = {"order_id": oid, "issue": "net mismatch",
                        "expected": str(expected), "actual": str(vals["net"]),
                        "difference": str(vals["net"] - expected)}
                exceptions.append(case)
                # Remember the case so every agent recognises it next time.
                self.pack.memory_add(f"exception case {json.dumps(case)}",
                                     kind="exception_case", visibility="shared",
                                     author="reconcile")
            for k in totals:
                totals[k] += vals[k]
            kept += 1
        proof = (totals["gross"] - totals["commission"] - totals["shipping"]
                 - totals["refund"] - totals["net"])
        result = {"orders_kept": kept,
                  "totals": {k: str(v) for k, v in totals.items()},
                  "reconciliation_difference": str(proof),
                  "exceptions": exceptions}
        stored = self.pack.artifact_put(
            "reconciliation-ledger", json.dumps(result, indent=2))
        self.pack.trace("reconcile",
                        f"Reconciled {kept} orders, difference {proof}",
                        f"{len(exceptions)} exceptions; ledger artifact v"
                        f"{stored['version']}")
        return result


class ExplainAgent:
    def __init__(self, pack): self.pack = pack

    def run(self, result):
        t = result["totals"]
        lines = [
            f"True profit received: {t['net']} on gross {t['gross']}.",
            f"Fees ate {t['commission']} commission + {t['shipping']} shipping; "
            f"refunds {t['refund']}.",
            f"Books balance check (should be 0.00): "
            f"{result['reconciliation_difference']}.",
            f"{len(result['exceptions'])} exception(s) need attention; "
            "each is stored as a shared case memory with its decision trace.",
        ]
        text = "\n".join(lines)
        self.pack.trace("explain", "Seller summary generated", text)
        return text


def make_backend(kind=None):
    """local (default) or meko, via arg or PROFITRECON_BACKEND env."""
    import os
    kind = (kind or os.environ.get("PROFITRECON_BACKEND", "local")).lower()
    if kind == "local":
        return Datapack()
    if kind == "meko":
        from meko_backend import MekoBackend
        return MekoBackend()
    raise ValueError(f"unknown backend {kind!r} (use local or meko)")


def run_pipeline(pack, csv_text, platform="etsy-export"):
    if hasattr(pack, "begin_run"):
        pack.begin_run(f"ProfitRecon run: {platform}")
    headers, rows = IngestAgent(pack).run(csv_text, platform)
    mapping, source = MapAgent(pack).run(headers, platform)
    result = ReconcileAgent(pack).run(rows, mapping)
    summary = ExplainAgent(pack).run(result)
    if hasattr(pack, "flush_traces"):
        pack.flush_traces()
    return {"mapping_source": source, "result": result, "summary": summary,
            "traces": pack.traces}


# ---------------------------------------------------------------- MCP-ish server
TOOLS = [
    {"name": "context_search", "description": "Search shared datapack memory"},
    {"name": "memory_add", "description": "Store a fact (private by default)"},
    {"name": "memory_promote", "description": "Promote private memory to shared"},
    {"name": "artifact_put", "description": "Store a versioned artifact"},
    {"name": "artifact_get", "description": "Fetch an artifact"},
    {"name": "reconcile_csv", "description": "Run ingest->map->reconcile->explain"},
]


def serve(pack=None):
    pack = pack or Datapack()
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        req = json.loads(line)
        method, params, rid = req.get("method"), req.get("params", {}), req.get("id")
        try:
            if method == "tools/list":
                out = {"tools": TOOLS}
            elif method == "tools/call":
                name, args = params["name"], params.get("arguments", {})
                if name == "context_search":
                    out = pack.context_search(args["query"])
                elif name == "memory_add":
                    out = pack.memory_add(args["text"], args.get("kind", "fact"),
                                          args.get("visibility", "private"),
                                          args.get("author", "agent"))
                elif name == "memory_promote":
                    out = pack.memory_promote(args["id"])
                elif name == "artifact_put":
                    out = pack.artifact_put(args["name"], args["content"])
                elif name == "artifact_get":
                    out = pack.artifact_get(args["name"])
                elif name == "reconcile_csv":
                    out = run_pipeline(pack, args["csv"],
                                       args.get("platform", "etsy-export"))
                else:
                    raise ValueError(f"unknown tool {name}")
            else:
                raise ValueError(f"unknown method {method}")
            print(json.dumps({"jsonrpc": "2.0", "id": rid, "result": out}), flush=True)
        except Exception as exc:  # noqa: BLE001 - report over the wire
            print(json.dumps({"jsonrpc": "2.0", "id": rid,
                              "error": {"code": -32000, "message": str(exc)}}),
                  flush=True)


SAMPLE_CSV = """Order ID,Item SKU,Item Price,Marketplace Fee,Delivery Charge,Refund Amount,Net Received
A-1001,MUG-CAT,20.00,2.00,3.50,0.00,14.50
A-1002,MUG-DOG,24.00,2.40,3.50,0.00,18.10
A-1002,MUG-DOG,24.00,2.40,3.50,0.00,18.10
A-1003,TEE-OWL,30.00,3.00,4.00,30.00,-7.00
A-1004,TEE-FOX,30.00,3.00,4.00,0.00,21.00
"""

if __name__ == "__main__":
    if "--check-meko" in sys.argv:
        from meko_backend import MekoBackend
        print(json.dumps(MekoBackend().check(), indent=2, default=str))
    elif "--demo" in sys.argv:
        backend = None
        if "--backend" in sys.argv:
            backend = sys.argv[sys.argv.index("--backend") + 1]
        pack = make_backend(backend)
        first = run_pipeline(pack, SAMPLE_CSV)
        second = run_pipeline(pack, SAMPLE_CSV)  # mapping now from shared memory
        print(first["summary"])
        print("\nRun 1 mapping:", first["mapping_source"])
        print("Run 2 mapping:", second["mapping_source"])
        print("Traces:", len(pack.traces),
              "| shared memories:",
              sum(1 for m in getattr(pack, "memories", [])
                  if m["visibility"] == "shared"))
    else:
        serve()
