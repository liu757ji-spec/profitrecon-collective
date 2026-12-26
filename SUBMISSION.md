# ContextCon submission checklist — ProfitRecon Collective

Deadline **2027-01-17 23:59 PT** (target submit 2027-01-15).
Theme 07 Best auditability; awards open to all themes ($10,000 pool:
$4,000 / $2,500 / $1,500 / Best shared memory $1,000 / People's choice $1,000).
Judging: Use of Meko 30% · Impact 25% · Technical 20% · Innovation 15% ·
Presentation 10%.

## Done
- [x] Registered on HackerEarth, draft "ProfitRecon Collective" saved
- [x] Meko Cloud Free account; datapack `profitrecon-collective` created
- [x] Four-agent pipeline (ingest/map/reconcile/explain), Decimal arithmetic
- [x] Real Meko MCP backend (`meko_backend.py`) + offline mock wire-contract tests
- [x] Fee-rule knowledge seed (`knowledge/fee-rules.md`)
- [x] Metrics harness + measured table (`metrics.py` → `METRICS.md`)
- [x] README with architecture, quickstart, Meko usage, disclosure
- [x] Video script ≤5 min (`VIDEO-SCRIPT.md`)
- [x] Sample exports (`examples/`)

## Remaining (main session / browser)
- [ ] Push public GitHub repo (liu757ji-spec) — this directory, MIT
- [ ] Save Meko API key to Secure Vault (popup key lost → regenerate);
      set `MEKO_API_KEY` + datapack id, run `--check-meko`
- [ ] Live Meko demo run; fix any signature drift vs mock
      (memory_add id field, context_search bucket rows)
- [ ] Upload fee-rules seed to datapack knowledge base
- [ ] Record + upload demo video per VIDEO-SCRIPT.md; paste link in form
- [ ] Final HackerEarth submit (repo URL + video + docs) by 2027-01-15

## Paste-ready fields
Project name, one-liner, problem/solution/Meko-usage/impact text:
see `../contextcon-proposal.md` (English submission section).
AI disclosure: built with AI assistance; arithmetic deterministic;
metrics measured by running the repo; demo data synthetic.
