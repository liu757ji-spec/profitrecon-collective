import json
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from profitrecon_mcp import Datapack, SAMPLE_CSV, run_pipeline  # noqa: E402


class PipelineTests(unittest.TestCase):
    def test_reconciliation_proof_and_exceptions(self):
        pack = Datapack()
        out = run_pipeline(pack, SAMPLE_CSV)
        result = out["result"]
        self.assertEqual(result["orders_kept"], 4)          # duplicate dropped
        self.assertEqual(result["totals"]["net"], "46.60")  # 14.50+18.10-7+21
        # A-1004 net is 2.00 short, so the books differ by exactly 2.00.
        self.assertEqual(result["reconciliation_difference"], "2.00")
        issues = [e["issue"] for e in result["exceptions"]]
        self.assertIn("duplicate row dropped", issues)
        self.assertIn("net mismatch", issues)

    def test_second_run_reuses_shared_mapping(self):
        pack = Datapack()
        first = run_pipeline(pack, SAMPLE_CSV)
        second = run_pipeline(pack, SAMPLE_CSV)
        self.assertEqual(first["mapping_source"], "inferred")
        self.assertIn("shared memory", second["mapping_source"])

    def test_exception_case_is_searchable_by_other_agents(self):
        pack = Datapack()
        run_pipeline(pack, SAMPLE_CSV)
        hits = pack.context_search("exception case net mismatch A-1004")
        self.assertTrue(any(h["kind"] == "exception_case" for h in hits))

    def test_decision_traces_cover_all_agents(self):
        pack = Datapack()
        run_pipeline(pack, SAMPLE_CSV)
        self.assertEqual([t["agent"] for t in pack.traces],
                         ["ingest", "map", "reconcile", "explain"])

    def test_mcp_stdio_roundtrip(self):
        proc = subprocess.run(
            [sys.executable, str(Path(__file__).parent.parent / "profitrecon_mcp.py")],
            input="\n".join([
                json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/list"}),
                json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/call",
                            "params": {"name": "reconcile_csv",
                                       "arguments": {"csv": SAMPLE_CSV}}}),
            ]),
            capture_output=True, text=True, timeout=30)
        lines = [json.loads(l) for l in proc.stdout.strip().splitlines()]
        self.assertEqual(len(lines[0]["result"]["tools"]), 6)
        self.assertEqual(lines[1]["result"]["result"]["orders_kept"], 4)


if __name__ == "__main__":
    unittest.main()
