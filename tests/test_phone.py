import unittest
from unittest.mock import patch
import json
from pathlib import Path
import tempfile
import threading
import time
from csokimento.phone import LiveState, follow_log


class PhoneStateTests(unittest.TestCase):
    def test_missing_command_is_not_displayed_as_zero_request(self):
        state = LiveState("test")
        state.consume({"topic": "z/state/cooling", "payload": {"run_id": "test", "sample_id": 0,
                      "sim_time_s": 0, "cooling": 0.0, "requested_cooling": None, "command_timeout": True}})
        data = state.snapshot()
        self.assertIsNone(data["requested_cooling"])
        self.assertEqual(data["control_history"], [[0, None, 0.0]])
    def test_only_new_air_samples_refresh_data_age(self):
        state = LiveState("test")
        def send(topic, **payload):
            state.consume({"topic": topic, "payload": {"run_id": "test", **payload}})
        with patch("csokimento.phone.time.monotonic", return_value=10.0):
            send("z/telemetry/air", sample_id=0, temperature_c=16, sim_time_s=0)
        with patch("csokimento.phone.time.monotonic", return_value=18.0):
            send("z/state/cooling", sample_id=0, cooling=0.5)
            send("z/telemetry/air", sample_id=0, temperature_c=16, sim_time_s=0)
            self.assertEqual(state.snapshot()["age_s"], 8.0)
            send("z/telemetry/air", sample_id=1, temperature_c=16, sim_time_s=1)
            self.assertEqual(state.snapshot()["age_s"], 0.0)

    def test_follow_log_buffers_partial_utf8_record(self):
        state = LiveState("test")
        done = threading.Event()
        class Process:
            def poll(self):
                return 0 if done.is_set() else None
        record = {"topic": "z/events/batch", "payload": {"run_id": "test", "event": "enter", "id": "csoki-á", "sim_time_s": 0}}
        encoded = (json.dumps(record, ensure_ascii=False) + "\n").encode("utf-8")
        split = encoded.index("á".encode("utf-8")) + 1
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "mqtt.jsonl"
            path.write_bytes(encoded[:split])
            thread = threading.Thread(target=follow_log, args=(state, Process(), path))
            thread.start()
            try:
                time.sleep(0.25)
                with path.open("ab") as stream:
                    stream.write(encoded[split:])
                deadline = time.monotonic() + 3
                while state.snapshot()["entered"] == 0 and time.monotonic() < deadline:
                    time.sleep(0.02)
                self.assertEqual(state.snapshot()["entered"], 1)
                self.assertIn("csoki-á", state.snapshot()["batches"])
            finally:
                done.set()
                thread.join(3)
            self.assertFalse(thread.is_alive())

    def test_missing_cooling_sample_marks_energy_incomplete(self):
        state = LiveState("test")
        def send(sample):
            state.consume({"topic": "z/state/cooling", "payload": {"run_id": "test", "sample_id": sample, "cooling": 0.5}})
        send(0)
        send(2)
        send(1)  # A későn érkező minta nem kerül az energiaösszegbe.
        data = state.snapshot()
        self.assertEqual(data["missing_state_samples"], 1)
        self.assertAlmostEqual(data["energy_kwh"], 660 / 3600000)

    def test_duplicate_alerts_do_not_duplicate_events(self):
        state = LiveState("test")
        item = {"topic": "z/events/alert", "payload": {"run_id": "test", "type": "command_timeout", "state": "active", "sim_time_s": 4}}
        state.consume(item)
        state.consume(item)
        self.assertEqual(len(state.snapshot()["events"]), 1)

    def test_repeated_mqtt_messages_do_not_inflate_counts_or_energy(self):
        state = LiveState("test")
        def send(topic, **payload):
            state.consume({"topic": topic, "payload": {"run_id": "test", **payload}})
        for _ in range(2):
            send("z/events/batch", event="enter", id="CH-0001", sim_time_s=0)
            send("z/telemetry/air", sample_id=0, temperature_c=16.0, sim_time_s=0)
            send("z/state/cooling", sample_id=0, cooling=0.5)
        data = state.snapshot()
        self.assertEqual(data["entered"], 1)
        self.assertEqual(len(data["history"]), 1)
        self.assertAlmostEqual(data["energy_kwh"], 330 / 3600000)
        self.assertEqual(len(data["batches"]), 1)
        self.assertEqual(data["control_history"], [[0, 0.5, 0.5]])


if __name__ == "__main__":
    unittest.main()
