import json
import math
from pathlib import Path
import unittest

from csokimento.control import Controller
from csokimento.model import Tunnel


class ModelTests(unittest.TestCase):
    def setUp(self):
        self.config = json.loads((Path(__file__).resolve().parents[1] / "config.json").read_text())

    def test_energy_balance_without_external_heat(self):
        c = self.config.copy()
        c["wall_transfer_w_per_k"] = 0
        tunnel = Tunnel(c)
        batch = tunnel.enter()
        initial = c["air_capacity_j_per_k"] * tunnel.air_c + c["product_capacity_j_per_k"] * batch.temperature_c
        for _ in range(100):
            tunnel.advance(0, 26)
        final = c["air_capacity_j_per_k"] * tunnel.air_c + c["product_capacity_j_per_k"] * batch.temperature_c
        self.assertAlmostEqual(initial, final, places=5)
        self.assertLess(batch.temperature_c, 32)
        self.assertGreater(tunnel.air_c, 16)

    def test_entry_exit_and_energy(self):
        tunnel = Tunnel(self.config)
        tunnel.enter()
        for _ in range(299):
            self.assertEqual(tunnel.advance(0.4, 26), [])
        exited = tunnel.advance(0.4, 26)
        self.assertEqual(len(exited), 1)
        self.assertEqual((tunnel.entered, tunnel.exited, len(tunnel.batches)), (1, 1, 0))
        self.assertAlmostEqual(tunnel.energy_j, 300 * (30 + 1200 * 0.4 / 2), places=5)
        self.assertTrue(16 < exited[0].temperature_c < 32)

    def test_controller_hold_and_reject_invalid(self):
        controller = Controller("feedback", 0.4)
        self.assertEqual(controller.decide(17, 0), 1)
        self.assertEqual(controller.decide(15, 9), 1)
        self.assertEqual(controller.decide(15, 10), 0)
        with self.assertRaises(ValueError):
            controller.decide(math.nan, 11)


if __name__ == "__main__":
    unittest.main()
