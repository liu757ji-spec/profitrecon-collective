import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from metrics import DATASETS, fee_library_chars, run_mode, summarise  # noqa: E402


class MetricsTests(unittest.TestCase):
    def test_shared_memory_cuts_inference_calls(self):
        cold = summarise(run_mode("no-memory"), fee_library_chars())
        warm = summarise(run_mode("shared"), fee_library_chars())
        self.assertEqual(cold["mapping_inference_calls"], 9)
        self.assertEqual(warm["mapping_inference_calls"], len(DATASETS))
        # Arithmetic identical in both modes.
        self.assertEqual(cold["reconciliation_differences"],
                         warm["reconciliation_differences"])
        self.assertEqual(cold["exceptions_flagged"],
                         warm["exceptions_flagged"])

    def test_fee_library_seed_exists(self):
        self.assertGreater(fee_library_chars(), 1000)


if __name__ == "__main__":
    unittest.main()
