"""Teljes helyi üzenetkör tesztje egy valódi brokerrel és külön kliensekkel."""
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import unittest
from tools.ellenorizd_futast import audit_run


class IntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = Path(__file__).resolve().parents[1]
        cls.temp = tempfile.TemporaryDirectory()
        config = json.loads(Path(os.environ.get("CSOKIMENTO_TEST_CONFIG", str(root / "config.json"))).read_text(encoding="utf-8"))
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            config["port"] = sock.getsockname()[1]
        cls.config_path = str(Path(cls.temp.name) / "config.json")
        Path(cls.config_path).write_text(json.dumps(config), encoding="utf-8")

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def test_mqtt_pipeline_and_batch_exit(self):
        root = Path(__file__).resolve().parents[1]
        config = self.config_path
        process = subprocess.run([sys.executable, "-X", "utf8", "-m", "csokimento", "--duration", "301", "--strategy", "feedback", "--config", config],
                                 cwd=root, text=True, encoding="utf-8", capture_output=True, timeout=90)
        self.assertEqual(process.returncode, 0, process.stderr)
        summary = json.loads(process.stdout.strip().splitlines()[-1])
        self.assertTrue(summary["completed"])
        self.assertEqual(summary["duration_s"], 301)
        self.assertEqual(summary["exited"], 1)
        self.assertEqual(summary["entered"], summary["exited"] + summary["inside"])
        result_dir = Path(summary["result_directory"])
        messages = [json.loads(line) for line in (result_dir / "mqtt.jsonl").read_text(encoding="utf-8").splitlines()]
        samples = {m["payload"]["sample_id"] for m in messages if m["topic"].endswith("/telemetry/air")}
        commands = {m["payload"]["sample_id"] for m in messages if m["topic"].endswith("/command/cooling")}
        receipts = {m["payload"]["sample_id"] for m in messages if m["topic"].endswith("/state/cooling")}
        self.assertEqual(samples, set(range(301)))
        self.assertEqual(samples, commands)
        self.assertEqual(samples, receipts)
        self.assertTrue(any(m["payload"].get("event") == "exit" for m in messages))
        self.assertEqual(messages[-1]["payload"].get("event"), "end")
        self.assertNotIn("air_true_c", (result_dir / "mqtt.jsonl").read_text(encoding="utf-8"))
        self.assertEqual(len((result_dir / "reference.jsonl").read_text(encoding="utf-8").splitlines()), 301)
        audit = audit_run(result_dir)
        self.assertTrue(audit["ok"], audit)
        self.assertFalse(audit["warnings"])

    def test_fixed_strategy_uses_its_own_mqtt_commands(self):
        root = Path(__file__).resolve().parents[1]
        config_path = self.config_path
        process = subprocess.run([sys.executable, "-X", "utf8", "-m", "csokimento", "--duration", "12", "--strategy", "fixed", "--config", config_path],
                                 cwd=root, text=True, encoding="utf-8", capture_output=True, timeout=30)
        self.assertEqual(process.returncode, 0, process.stderr)
        result = json.loads(process.stdout.strip().splitlines()[-1])
        result_dir = Path(result["result_directory"])
        config = json.loads((result_dir / "config.json").read_text(encoding="utf-8"))
        messages = [json.loads(line) for line in (result_dir / "mqtt.jsonl").read_text(encoding="utf-8").splitlines()]
        values = [m["payload"]["cooling"] for m in messages if m["topic"].endswith("/state/cooling")]
        self.assertEqual(values, [config["fixed_cooling"]] * 12)
        self.assertEqual(result["switches"], 0)
        original = {name: (result_dir / name).read_bytes() for name in ("config.json", "mqtt.jsonl", "reference.jsonl", "summary.json")}
        retry = subprocess.run([sys.executable, "-X", "utf8", "-m", "csokimento", "--duration", "1",
                                "--run-id", result["run_id"], "--config", config_path],
                               cwd=root, text=True, encoding="utf-8", capture_output=True, timeout=10)
        self.assertNotEqual(retry.returncode, 0)
        self.assertEqual(original, {name: (result_dir / name).read_bytes() for name in original})

    def test_command_loss_fallback_and_recovery(self):
        root = Path(__file__).resolve().parents[1]
        process = subprocess.run([sys.executable, "-X", "utf8", "-m", "csokimento", "--duration", "8",
                                  "--strategy", "fixed", "--config", self.config_path,
                                  "--command-timeout", "0.3", "--drop-commands", "2:3"],
                                 cwd=root, text=True, encoding="utf-8", capture_output=True, timeout=30)
        self.assertEqual(process.returncode, 0, process.stderr)
        summary = json.loads(process.stdout.strip().splitlines()[-1])
        self.assertTrue(summary["completed"])
        self.assertEqual(summary["command_timeouts"], 2)
        messages = [json.loads(line) for line in (Path(summary["result_directory"]) / "mqtt.jsonl").read_text(encoding="utf-8").splitlines()]
        states = {m["payload"]["sample_id"]: m["payload"] for m in messages if m["topic"].endswith("/state/cooling")}
        self.assertEqual([states[n]["cooling"] for n in (1, 2, 3, 4)], [0.4, 0.0, 0.0, 0.4])
        self.assertEqual([states[n]["command_timeout"] for n in (1, 2, 3, 4)], [False, True, True, False])
        self.assertIsNone(states[2]["requested_cooling"])
        self.assertIsNone(states[3]["requested_cooling"])
        self.assertEqual(states[4]["requested_cooling"], 0.4)
        alerts = [m["payload"] for m in messages if m["topic"].endswith("/events/alert") and m["payload"].get("type") == "command_timeout"]
        self.assertEqual([a["state"] for a in alerts], ["active", "cleared"])
        audit = audit_run(Path(summary["result_directory"]))
        self.assertTrue(audit["ok"], audit)
        self.assertTrue(any("2 parancsidőtúllépés" in warning for warning in audit["warnings"]))

    def test_invalid_loss_range_rejected(self):
        root = Path(__file__).resolve().parents[1]
        process = subprocess.run([sys.executable, "-X", "utf8", "-m", "csokimento", "--duration", "5", "--drop-commands", "4:2"],
                                 cwd=root, text=True, encoding="utf-8", capture_output=True, timeout=10)
        self.assertNotEqual(process.returncode, 0)
        self.assertIn("kiesés formátuma", process.stderr)

    def test_timeout_does_not_clear_active_cooling_mismatch(self):
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as folder:
            control = Path(folder) / "control.json"
            control.write_text(json.dumps({"ambient_c": 26, "sensor_bias_c": 0, "cooling_fault": True}), encoding="utf-8")
            process = subprocess.run([sys.executable, "-X", "utf8", "-m", "csokimento", "--duration", "7",
                                      "--strategy", "fixed", "--config", self.config_path,
                                      "--control-file", str(control), "--command-timeout", "0.3", "--drop-commands", "4:4"],
                                     cwd=root, text=True, encoding="utf-8", capture_output=True, timeout=30)
        self.assertEqual(process.returncode, 0, process.stderr)
        summary = json.loads(process.stdout.strip().splitlines()[-1])
        messages = [json.loads(line) for line in (Path(summary["result_directory"]) / "mqtt.jsonl").read_text(encoding="utf-8").splitlines()]
        alerts = [m["payload"] for m in messages if m["topic"].endswith("/events/alert") and m["payload"].get("type") == "actuator_mismatch"]
        self.assertEqual([a["state"] for a in alerts], ["active"])


if __name__ == "__main__":
    unittest.main()
