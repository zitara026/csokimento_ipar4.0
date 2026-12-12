import json
from pathlib import Path
import unittest

from csokimento.campaign import run_single_simulation


class CampaignResultTests(unittest.TestCase):
    def test_no_exits_has_no_quality_or_per_product_metric(self):
        config = json.loads((Path(__file__).resolve().parents[1] / "config.json").read_text(encoding="utf-8"))
        result = run_single_simulation("fixed", config, duration_s=1)
        self.assertEqual(result["exited"], 0)
        self.assertIsNone(result["in_band_pct"])
        self.assertIsNone(result["specific_energy_kwh_per_kg"])
        self.assertIsNone(result["mean_exit_c"])

    def test_metrics_exist_when_product_exits(self):
        config = json.loads((Path(__file__).resolve().parents[1] / "config.json").read_text(encoding="utf-8"))
        result = run_single_simulation("fixed", config, duration_s=301)
        self.assertGreater(result["exited"], 0)
        self.assertIsNotNone(result["in_band_pct"])
        self.assertIsNotNone(result["specific_energy_kwh_per_kg"])
        self.assertIsNotNone(result["mean_exit_c"])
