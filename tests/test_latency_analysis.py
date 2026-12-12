import json
from pathlib import Path
import tempfile
import unittest

from tools.elemzes_kesleltetes import analyze_run


class LatencyAnalysisTests(unittest.TestCase):
    def test_jitter_uses_sample_order_not_sorted_values(self):
        with tempfile.TemporaryDirectory() as directory:
            rows = []
            for sample, delay_ms in enumerate((1, 10, 2)):
                sent = sample * 100_000_000
                rows.extend([
                    {"topic": "x/telemetry/air", "received_monotonic_ns": sent,
                     "payload": {"sample_id": sample, "sent_monotonic_ns": sent}},
                    {"topic": "x/command/cooling", "received_monotonic_ns": sent,
                     "payload": {"sample_id": sample, "sent_monotonic_ns": sent}},
                    {"topic": "x/state/cooling", "received_monotonic_ns": sent + delay_ms * 1_000_000,
                     "payload": {"sample_id": sample}},
                ])
            Path(directory, "mqtt.jsonl").write_text("\n".join(map(json.dumps, rows)), encoding="utf-8")
            stats = analyze_run(directory)
            self.assertEqual(stats["count"], 3)
            self.assertEqual(stats["jitter_ms"], 8.5)

    def test_timeout_missing_timestamp_and_slow_roundtrip(self):
        rows = []
        def append(sample, part, received, **extra):
            rows.append({"topic": "x/" + part, "received_monotonic_ns": received,
                         "payload": {"sample_id": sample, **extra}})
        append(0, "telemetry/air", 0, sent_monotonic_ns=0)
        append(0, "state/cooling", 2_500_000_000, command_timeout=True)
        append(1, "telemetry/air", 3_000_000_000)  # küldési időbélyeg hiányzik
        append(1, "command/cooling", 3_100_000_000, sent_monotonic_ns=3_100_000_000)
        append(1, "state/cooling", 3_200_000_000)
        append(2, "telemetry/air", 4_000_000_000, sent_monotonic_ns=4_000_000_000)
        append(2, "command/cooling", 4_100_000_000, sent_monotonic_ns=4_100_000_000)
        append(2, "state/cooling", 6_500_000_000)
        with tempfile.TemporaryDirectory() as directory:
            Path(directory, "mqtt.jsonl").write_text("\n".join(map(json.dumps, rows)), encoding="utf-8")
            stats = analyze_run(directory)
        self.assertEqual(stats["count"], 1)
        self.assertEqual(stats["max_rtt_ms"], 2500)
        self.assertEqual(stats["excluded"]["timeout"], 1)
        self.assertEqual(stats["excluded"]["missing_timestamp"], 1)
        self.assertIsNone(stats["jitter_ms"])
