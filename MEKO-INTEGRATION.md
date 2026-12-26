# Meko integration — ProfitRecon Collective

Verified against official docs (docs.mekodata.ai/integrations/ and
/reference/mcp-server/, crawled 2026-12-26). Deadline: ContextCon
submissions due **2027-01-17 23:59 PT**. Account signup is done by the
main session in the browser; this file is the exact checklist + config.

## 1. Register (browser, ~10 min)

1. Sign up for **Meko Cloud Free** at the Meko portal (cloud.mekodata.ai).
   Free plan: no credit card, 10 datapacks. Lifetime (non-resetting)
   quotas: 1,000 conversation turns, 10,000 memory adds, 1,000 searches
   of each type (memory / knowledge base / context). Deleting data does
   not restore quota — do not burn calls on throwaway datapacks.
2. Create datapack **`profitrecon-collective`** (Datapacks → Add Datapack).
   Note its **datapack_id** (portal / Connect dialog). Deleting a datapack
   does not free the slot, so name it right the first time.
3. **Settings → API Keys → Generate API key**, name it e.g.
   `profitrecon-collective`. Keys start with `mko_tkn_`, are shown **once**
   (copy/download before closing), max 10 active, expire after 1 year,
   account-scoped (any key reaches all your datapacks).
4. Store the key in the Secure Vault / password manager. Never paste it
   into chat, code, git, or this repo. If lost: revoke + regenerate.

## 2. Configure (environment only)

```sh
export PROFITRECON_BACKEND=meko
export MEKO_API_KEY='mko_tkn_...'          # from step 1.3, env only
export MEKO_DATAPACK_ID='<datapack id>'    # or MEKO_DATAPACK_NAME=profitrecon-collective
# optional: MEKO_MCP_URL=https://mcp.mekodata.ai/mcp   (this is the default)
```

See `.env.example`. `.gitignore` already excludes `.env*`.

## 3. Verify + run

```sh
python3 profitrecon_mcp.py --check-meko     # datapack_list smoke test
python3 profitrecon_mcp.py --demo --backend meko
python3 -m unittest discover -s tests -v    # 13 tests, offline mock, no key needed
```

Expected demo behaviour on real Meko: run 1 infers the column mapping,
promotes it to shared knowledge; run 2 retrieves it via `context_search`
(knowledge_base bucket) and reports `shared memory ...`. The exception
case and the four decision traces land in the datapack; the ledger is a
content-addressed artifact.

## 4. Wire contract (what the code implements)

- Endpoint: `https://mcp.mekodata.ai/mcp` for every account/datapack;
  each tool call carries `datapack_id` + `agent_id`
  (`profitrecon-ingest/map/reconcile/explain`).
- Auth headers on every request: `Authorization: Bearer <key>` **and**
  `User-Agent: ...`. Meko rejects requests missing either. OAuth exists
  but CLI clients with a `127.0.0.1` callback get 403 — API key is the
  right choice for this program; never configure both for one client.
- MCP streamable HTTP: `initialize` → `notifications/initialized` →
  `tools/call`; replies may be JSON or SSE frames; `Mcp-Session-Id` is
  echoed back when the server issues one. Stdlib `urllib` only.

| Prototype op | Real Meko tool | Notes / differences that matter |
|---|---|---|
| `context_search` | `context_search(query, datapack_id, agent_id, limit)` | Returns `memory` / `knowledge_base` / `conversation` buckets + `match_quality`; backend flattens to hits, knowledge_base ⇒ shared |
| `memory_add` | `memory_add(text, datapack_id, agent_id, metadata)` | Verbatim, no dedupe, always private; no kind/visibility fields — encoded in a `[profitrecon kind=.. author=..]` header + metadata |
| `memory_promote` | `memory_promote(memory_ids[], datapack_id, agent_id)` | One-way, owner/maintainer only, removes private copy; promoted hits come from knowledge_base, not `memory_search` |
| `artifact_put/get` | `artifact_put(filename, content_base64, content_type, ...)` / `artifact_get(content_hash)` | Content-addressed (SHA-256), idempotent, ≤5 MB; backend keeps name→hash index in-process |
| decision traces | `conversation_create(session_id, title)` + `conversation_add_message(input, output, reasoning, plan, seed)` | One conversation per run, traces flushed as **one** turn (plan = 4 decisions) to conserve the 1,000-turn Free quota |
| datapack lookup | `datapack_search(name)` / `datapack_list` | Name resolution when only `MEKO_DATAPACK_NAME` is set |

## 5. Quota budget (Free, lifetime)

Per pipeline run: 1 context_search, ≤2 memory_add (mapping on cold run +
exception cases), 1–2 promotes, 1 artifact_put, 1 conversation turn.
≈ 5 metered calls/run → the demo + metrics harness (dozens of runs) fits
comfortably; avoid search-in-a-loop patterns. Limit errors return
`free_tier_limit_reached` with `metric_name`.

## 6. Troubleshooting

- `401/403` on every call → missing `User-Agent`, missing `Bearer `
  prefix, or OAuth+key both configured (client picks OAuth identity with
  no Meko account). Fix headers; use key only.
- Run 2 still "inferred" → promote failed (key owner must be datapack
  owner/maintainer) or indexing lag; check the knowledge_base bucket in
  the portal, re-run once before debugging code.
- `artifact_get` returns nothing by name → expected: real Meko keys by
  content hash; the name index lives in the backend process. Persist it
  (e.g. a memory) before multi-process use.
- Key leaked → revoke immediately in Settings → API Keys (instant),
  generate a new one, update env.

## 7. Still to do after signup

1. `--check-meko` with the real key; fix any signature drift vs mock.
2. Seed fee-rule knowledge (`knowledgebase_upload_document`, presigned
   upload) from the calculator suite.
3. Persist artifact name→hash index; XLSX/PDF ingestion; trace viewer.
4. Cold-vs-Meko metrics harness; public GitHub repo; <5 min demo video;
   submit before 2027-01-17 PT (target Jan 15).

AI disclosure: code/docs drafted with an AI assistant; mock tests run
offline against a local stand-in of the documented wire contract — no
real Meko account was used for the results in this repo yet.
