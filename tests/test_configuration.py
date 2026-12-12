import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import uuid

from csokimento.configuration import validate_config
from csokimento.model import Tunnel

ROOT = Path(__file__).resolve().parents[1]


class ConfigurationTests(unittest.TestCase):
    def setUp(self):
        self.config = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))

    def test_bad_values_are_rejected(self):
        for field, value in [("cop", 0), ("air_capacity_j_per_k", -1), ("wall_transfer_w_per_k", -1),
                             ("sensor_noise_sd_c", float("nan")), ("fixed_cooling", 2),
                             ("arrival_interval_s", 0), ("port", True), ("ambient_c", float("inf")),
                             ("host", "0.0.0.0"), ("seed", False)]:
            with self.subTest(field=field), self.assertRaises(ValueError):
                validate_config({**self.config, field: value})

    def test_valid_boundaries_and_negative_seed(self):
        config = {**self.config, "port": 1, "fixed_cooling": 0, "wall_transfer_w_per_k": 0, "seed": -1}
        self.assertEqual(validate_config(config), config)

    def test_invalid_config_fails_before_creating_results(self):
        run_id = uuid.uuid4().hex[:12]
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "config.json"
            path.write_text(json.dumps({**self.config, "cop": 0}), encoding="utf-8")
            result = subprocess.run([sys.executable, "-X", "utf8", "-m", "csokimento", "--run-id", run_id,
                                     "--config", str(path)], cwd=ROOT, capture_output=True, text=True,
                                    encoding="utf-8", timeout=10)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("cop", result.stderr)
        self.assertFalse((ROOT / "results" / run_id).exists())

    def test_invalid_model_input_does_not_change_state(self):
        for cooling, ambient in [(0.5, float("nan")), (float("nan"), 26), (True, 26), (0.5, float("inf"))]:
            with self.subTest(cooling=cooling, ambient=ambient):
                tunnel = Tunnel(self.config)
                with self.assertRaises(ValueError):
                    tunnel.advance(cooling, ambient)
                self.assertEqual(tunnel.time_s, 0)
                self.assertEqual(tunnel.energy_j, 0)
                self.assertEqual(tunnel.air_c, self.config["initial_air_c"])
