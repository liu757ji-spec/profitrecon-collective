# ProfitRecon Collective

**Four agents, one shared memory, every cent explained.**

Ingest, map, reconcile and explain agents share one [Meko](https://mekodata.ai)
datapack of schema mappings, fee rules and exception cases, so a small
seller's true-profit ledger is exact to the cent — and any *"why did the
agent do that?"* is answered from a decision trace, not a re-run.

Built for **ContextCon** (Yugabyte × Meko) — Theme 07, *Best auditability:
Show Your Work*. Also eligible for Best use of shared memory.

> Money is computed only by deterministic code (Decimal), never by a model.
> Agents learn *context* — mappings, rules, cases — never arithmetic.

## The problem

Small online sellers cannot tell what they actually earned. Commission,
gateway fees, shipping, refunds and withheld tax are scattered across messy
exports whose columns change without notice. Today each cleanup is a human
or a one-shot script that forgets everything: the next export format, fee
rule or weird refund is re-derived from scratch, and when a number looks
wrong nobody can reconstruct why.

## How it works

```mermaid
flowchart LR
    CSV["Messy export CSV"] --> I["Ingest agent<br/>provenance + raw artifact"]
    I --> M["Map agent<br/>context_search first<br/>infer only on a miss"]
    M --> R["Reconcile agent<br/>Decimal arithmetic<br/>exception cases"]
    R --> E["Explain agent<br/>true profit + fee leaks<br/>citing traces"]
    M -. "promote verified mapping" .-> D[("Meko datapack<br/>memory - knowledge<br/>artifacts - traces")]
    R -. "exception case" .-> D
    D -. "shared mapping relevance 1.0" .-> M
    I -. "decision trace" .-> D
    E -. "decision trace" .-> D
```

1. **Ingest** accepts order/settlement exports, records provenance, stores
   raw files as versioned artifacts.
2. **Map** resolves unknown columns to a canonical schema. It first calls
   `context_search` for a shared mapping; only on a miss does it infer, and
   the verified mapping is promoted private → shared
   (`memory_promote`) so every future agent starts already knowing it.
3. **Reconcile** dedupes, applies fee rules retrieved from shared
   knowledge, and proves gross − commission − shipping − refunds = net.
   Every mismatch becomes a searchable shared exception case with evidence.
4. **Explain** writes the seller summary — true profit, biggest fee
   leaks, what to fix — citing the traces behind each number.

Every step appends a decision trace (agent, decision, evidence). Ask
*"why was order A-1004 flagged?"* and the answer is a trace lookup:
expected net, actual net, the rule applied, the mapping memory used.

## Quickstart (60 seconds, no dependencies)

Python 3.10+ standard library only.

```sh
python3 profitrecon_mcp.py --demo        # two runs; run 2 reuses shared mapping
python3 metrics.py                       # cold-vs-shared metrics -> METRICS.md
python3 -m unittest discover -s tests -v # offline tests
python3 profitrecon_mcp.py               # MCP-style JSON-RPC server over stdio
```

Demo output (real run):

```
True profit received: 46.60 on gross 104.00.
Fees ate 10.40 commission + 15.00 shipping; refunds 30.00.
Books balance check (should be 0.00): 2.00.
2 exception(s) need attention; each is stored as a shared case memory ...

Run 1 mapping: inferred
Run 2 mapping: shared memory mem-0002 (relevance 1.0)
Traces: 8 | shared memories: 3
```

The 2.00 is deliberate: order A-1004 was underpaid by exactly 2.00, and
the books *show* it instead of silently balancing. A duplicate row is
dropped and traced; a full refund correctly nets negative (kept fees).

## Measured, not claimed

`python3 metrics.py` runs three synthetic seller exports (Etsy / Shopify /
eBay column names) x 3 monthly runs, cold vs shared datapack.
Full table in [METRICS.md](METRICS.md); headline:

| Metric | No memory | Shared datapack |
|---|---|---|
| Mapping-inference calls (9 runs) | 9 | **3** |
| Est. context tokens/run (retrieval) | 50 | 50 |
| Est. tokens/run stuffing fee library in prompt | 1,093 | 1,093 |
| Exceptions flagged | 9 | 9 |
| Reconciliation differences | 0.00, 2.00 | 0.00, 2.00 |

Shared memory removes re-inference after the first run per platform and
retrieves a ~200-char mapping instead of stuffing the 4,371-char fee-rule
library into every prompt. Arithmetic is identical in both modes — memory
changes cost, never the books. (Token figures are chars/4 estimates;
everything else is counted by running the pipeline.)

## How we use Meko (all of it, deliberately)

| Meko capability | Use here |
|---|---|
| Memory, private → shared | Inferred mappings/exception hypotheses start private; evidence-backed ones are promoted and become collective knowledge. Run 1 infers, run 2 retrieves. |
| Knowledge base | Fee-rule library (`knowledge/fee-rules.md`, one chunk per platform/rule) retrieved per settlement instead of prompt-stuffed. |
| Conversations | Seller Q&A + per-run decision traces (one conversation turn per run, conserving Free quota). |
| Artifacts | Each reconciliation ledger is a versioned, content-addressed artifact; run-to-run diffs are auditable. |
| Decision traces | Append-only, spanning all four agents — the auditability theme's core ask. |
| Governance | One datapack per seller (`profitrecon-collective` for the demo); platform knowledge is promoted deliberately, seller financials never leave their datapack. |

### Real Meko backend

```sh
export PROFITRECON_BACKEND=meko
export MEKO_API_KEY=...            # Settings -> API Keys; env only, never commit
export MEKO_DATAPACK_NAME=profitrecon-collective
python3 profitrecon_mcp.py --check-meko          # datapack_list smoke test
python3 profitrecon_mcp.py --demo --backend meko # same demo, real datapack
```

`meko_backend.py` is a stdlib MCP streamable-HTTP client for
`https://mcp.mekodata.ai/mcp` (Bearer key + User-Agent, `datapack_id` per
call, bucketed `context_search`, one-way promote, content-addressed
artifacts). Signup/config/quota/troubleshooting: [MEKO-INTEGRATION.md](MEKO-INTEGRATION.md).
Offline tests run against `tests/mock_meko.py`, a local stand-in of the
documented wire contract — no account or key needed to verify the code.

## Repo layout

```
profitrecon_mcp.py      four agents + local datapack + MCP-style stdio server
meko_backend.py         real Meko MCP client (same interface as local)
metrics.py              cold-vs-shared harness -> METRICS.md / metrics.json
knowledge/fee-rules.md  fee-rule knowledge seed (upload to Meko KB)
examples/               sample exports (synthetic)
tests/                  offline tests incl. mock-Meko wire contract
MEKO-INTEGRATION.md     signup, config, wire contract, quota budget
VIDEO-SCRIPT.md         under-5-minute demo script, timed
SUBMISSION.md           ContextCon deliverables checklist
```

## Impact

Micro-sellers (10-1,000 orders/month) already pay for this outcome
manually — our fixed-price pilot is $49, bookkeepers charge far more
monthly — yet get no audit trail. ProfitRecon Collective turns a one-off
cleanup into a compounding asset: every seller, platform and exception
makes every agent smarter, while the proof obligation (books balance to
the cent, every decision traceable) is exactly what financial context
demands. The pattern generalises to any multi-agent back office —
invoicing, expense audit, procurement — where "the agent forgot" is not
an acceptable answer.

## Roadmap

- XLSX + supplier-invoice PDF ingestion; Postgres order tables in datapack
- Exception-case retrieval inside reconcile (recognise, don't re-investigate)
- Trace viewer page; artifact name-to-hash index persisted as memory
- Metrics re-run against the live Meko backend

## License & disclosure

MIT — see [LICENSE](LICENSE). Built with AI assistance (any model/MCP
client, per event rules); all reconciliation arithmetic is deterministic
code, all reported metrics are measured by running this repo, demo data
is synthetic. Fee rates in the knowledge seed are public list rates as of
2026-12 with verify-notes per chunk.
