import json
from pathlib import Path
import tempfile
import unittest

from tools.ellenorizd_futast import audit_run


class RunAuditTests(unittest.TestCase):
    def test_missing_files_are_reported(self):
        with tempfile.TemporaryDirectory() as temp:
            result = audit_run(temp)
            self.assertFalse(result["ok"])
            self.assertTrue(result["errors"])

    def test_missing_samples_and_incomplete_run_are_reported(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp) / "abc"
            folder.mkdir()
            (folder / "config.json").write_text('{}', encoding='utf-8')
            (folder / "summary.json").write_text(json.dumps({"run_id": "abc", "duration_s": 2, "completed": False, "command_timeouts": 0}), encoding='utf-8')
            (folder / "reference.jsonl").write_text(json.dumps({"sim_time_s": 0}) + '\n', encoding='utf-8')
            (folder / "mqtt.jsonl").write_text('', encoding='utf-8')
            result = audit_run(folder)
            self.assertFalse(result['ok'])
            self.assertTrue(any('referenciaállapot' in e for e in result['errors']))
            self.assertTrue(any('telemetry/air' in e for e in result['errors']))
            self.assertTrue(any('záróesemény' in e for e in result['errors']))
