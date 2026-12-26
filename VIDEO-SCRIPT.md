# Demo video script — ProfitRecon Collective (≤5:00, target 4:30)

Format: screen recording, terminal + datapack portal. AI voiceover or
captions (disclose in description). One command per beat; no dead air.
Record at 1080p, terminal font ≥16pt, dark theme.

## 0:00–0:30 — Hook: the seller who can't tell what she earned
- Show a messy Etsy export (examples/etsy-export.csv), columns highlighted.
- VO: "She sold 104 dollars of mugs. What did she actually earn? Fees,
  shipping, a refund, a duplicate row — and one order quietly underpaid
  by two dollars. Four agents, one shared Meko datapack, every cent
  explained."

## 0:30–1:30 — Cold run: agents learn
- Run `python3 profitrecon_mcp.py --demo --backend meko` (live datapack
  `profitrecon-collective`; local fallback identical output).
- Narrate the four agents as traces print: ingest records provenance,
  map *infers* the column mapping and promotes it private → shared,
  reconcile proves the books and flags A-1004 (expected 23.00, got 21.00),
  explain reports true profit 46.60.
- Zoom: "Books balance check: 2.00" — "It doesn't silently balance. It
  shows you the two dollars, and stores the case as shared memory."

## 1:30–2:30 — Warm run: memory, not re-inference
- Same command, second run. Zoom: `Run 2 mapping: shared memory
  (relevance 1.0)`.
- VO: "Second month, same platform: the map agent retrieves the mapping
  from shared memory. Zero re-inference. A different agent, a different
  seller, same platform — they all start already knowing."
- Show Meko portal: datapack with promoted mapping in knowledge base,
  exception case memory, ledger artifact, conversation traces.

## 2:30–3:30 — "Why did the agent do that?" (auditability core)
- Query the trace: why was A-1004 flagged? Show expected vs actual, the
  fee rule retrieved from the knowledge base (one chunk, not the whole
  library), the mapping memory used, which agent learned what.
- VO: "Every decision is a trace lookup, not a re-run. That's the whole
  point of a context layer for money: mostly-remembering means
  mostly-balancing books."

## 3:30–4:15 — Measured, not claimed
- Run `python3 metrics.py`, show METRICS.md table.
- VO: "Nine runs, three platforms: inference calls drop nine to three;
  retrieval reads about fifty tokens instead of stuffing a
  thousand-token fee library into every prompt; arithmetic identical in
  both modes. Memory changes cost, never the books."

## 4:15–4:30 — Close
- README on screen, repo URL.
- VO: "ProfitRecon Collective: four agents, one shared memory, every
  cent explained. One command to run it yourself."

## Production checklist
- [ ] Fresh datapack state for cold run (or narrate honestly if warm)
- [ ] No API key visible on screen / in shell history
- [ ] Captions burned in; AI voiceover disclosed in description
- [ ] Upload public (YouTube unlisted→public), link into HackerEarth form
- [ ] Total runtime < 5:00 (hard limit)
