import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from meko_backend import McpHttpClient, MekoBackend, MekoError  # noqa: E402
from mock_meko import TEST_KEY, serve_mock  # noqa: E402
from profitrecon_mcp import SAMPLE_CSV, make_backend, run_pipeline  # noqa: E402


class MekoBackendTests(unittest.TestCase):
    def setUp(self):
        self.server, self.url, self.mock = serve_mock()

    def tearDown(self):
        self.server.shutdown(); self.server.server_close()

    def backend(self):
        client = McpHttpClient(self.url, TEST_KEY)
        return MekoBackend(datapack_id="dp-test-1", client=client)

    def test_pipeline_learns_across_runs_via_promoted_memory(self):
        pack = self.backend()
        first = run_pipeline(pack, SAMPLE_CSV)
        second = run_pipeline(pack, SAMPLE_CSV)
        self.assertEqual(first["mapping_source"], "inferred")
        # Run 2 finds the mapping in the knowledge_base (promoted) bucket.
        self.assertIn("shared memory", second["mapping_source"])
        self.assertEqual(second["result"]["totals"]["net"], "46.60")
        self.assertEqual(second["result"]["reconciliation_difference"], "2.00")

    def test_every_call_carries_datapack_and_agent(self):
        pack = self.backend()
        run_pipeline(pack, SAMPLE_CSV)
        scoped = [(t, a) for t, a in self.mock.calls
                  if t not in ("datapack_list", "datapack_search")]
        self.assertTrue(scoped)
        for tool, args in scoped:
            self.assertEqual(args["datapack_id"], "dp-test-1", tool)
            self.assertTrue(args["agent_id"].startswith("profitrecon-"), tool)

    def test_traces_flush_as_one_conversation_turn_per_run(self):
        pack = self.backend()
        before = len(self.mock.conversations)
        run_pipeline(pack, SAMPLE_CSV)
        self.assertEqual(len(self.mock.conversations), before + 1)
        conv = list(self.mock.conversations.values())[-1]
        self.assertEqual(len(conv["turns"]), 1)          # quota-aware batch
        self.assertEqual(len(conv["turns"][0]["plan"]), 4)  # four agents

    def test_artifact_roundtrip_by_content_hash(self):
        pack = self.backend()
        stored = pack.artifact_put("ledger.json", '{"net": "46.60"}')
        self.assertEqual(len(stored["content_hash"]), 64)
        got = pack.artifact_get("ledger.json")
        self.assertEqual(got["content"], '{"net": "46.60"}')

    def test_datapack_name_resolution(self):
        client = McpHttpClient(self.url, TEST_KEY)
        pack = MekoBackend(datapack_name="profitrecon-collective",
                           client=client)
        self.assertEqual(pack.datapack_id, "dp-test-1")

    def test_missing_key_fails_loudly_without_leaking(self):
        with patch.dict(os.environ, {"MEKO_API_KEY": ""}):
            with self.assertRaises(MekoError):
                McpHttpClient(self.url, "")

    def test_env_switch_selects_meko_backend(self):
        env = {"PROFITRECON_BACKEND": "meko", "MEKO_API_KEY": TEST_KEY,
               "MEKO_MCP_URL": self.url, "MEKO_DATAPACK_ID": "dp-test-1"}
        with patch.dict(os.environ, env):
            pack = make_backend()
        self.assertIsInstance(pack, MekoBackend)
        out = run_pipeline(pack, SAMPLE_CSV)
        self.assertEqual(out["result"]["orders_kept"], 4)

    def test_check_lists_datapacks(self):
        out = self.backend().check()
        self.assertEqual(out["datapacks"][0]["name"],
                         "profitrecon-collective")


if __name__ == "__main__":
    unittest.main()
