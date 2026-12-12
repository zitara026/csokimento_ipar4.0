import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import uuid

from csokimento.experiment import DEFAULT, save


class ManualIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = Path(__file__).resolve().parents[1]
        cls.config_dir = tempfile.TemporaryDirectory()
        config = json.loads(Path(os.environ.get("CSOKIMENTO_TEST_CONFIG", str(root / "config.json"))).read_text(encoding="utf-8"))
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            config["port"] = sock.getsockname()[1]
        cls.config_path = str(Path(cls.config_dir.name) / "config.json")
        Path(cls.config_path).write_text(json.dumps(config), encoding="utf-8")

    @classmethod
    def tearDownClass(cls):
        cls.config_dir.cleanup()

    def test_fault_is_applied_and_logged_over_mqtt(self):
        root = Path(__file__).resolve().parents[1]
        run_id = uuid.uuid4().hex[:12]
        config = self.config_path
        with tempfile.TemporaryDirectory() as temp:
            control = Path(temp) / "control.json"
            save(control, DEFAULT)
            proc = subprocess.Popen([sys.executable, "-X", "utf8", "-m", "csokimento", "--duration", "50", "--delay", "0.04",
                                     "--run-id", run_id, "--strategy", "fixed", "--config", config, "--control-file", str(control)],
                                    cwd=root, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8")
            try:
                log = root / "results" / run_id / "mqtt.jsonl"
                deadline = time.monotonic() + 10
                while (not log.exists() or not log.stat().st_size) and time.monotonic() < deadline:
                    time.sleep(0.02)
                self.assertTrue(log.exists(), "MQTT-napló nem keletkezett")
                save(control, {"ambient_c": 32, "sensor_bias_c": 2, "cooling_fault": True})
                stdout, stderr = proc.communicate(timeout=30)
                self.assertEqual(proc.returncode, 0, stderr)
                summary = json.loads(stdout.strip().splitlines()[-1])
                self.assertTrue(summary["completed"])
                messages = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]
                changed = [m["payload"] for m in messages if m["topic"].endswith("/events/experiment")]
                self.assertTrue(changed)
                self.assertEqual(changed[-1]["settings"], {"ambient_c": 32, "sensor_bias_c": 2, "cooling_fault": True})
                states = [m["payload"] for m in messages if m["topic"].endswith("/state/cooling") and m["payload"].get("cooling_fault")]
                self.assertTrue(states)
                self.assertTrue(all(row["cooling"] == 0 and row["requested_cooling"] == 0.4 for row in states))
                alerts = [m["payload"] for m in messages if m["topic"].endswith("/events/alert")]
                self.assertEqual(len(alerts), 1)
                self.assertEqual(alerts[0]["state"], "active")
                self.assertEqual(alerts[0]["source"], "simulated_actuator_feedback")
            finally:
                if proc.poll() is None:
                    proc.terminate()
                    proc.wait(timeout=5)


if __name__ == "__main__":
    unittest.main()
