import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from csokimento.experiment import baseline_settings, validate
from csokimento.automatic import AutomatedTests
from csokimento.phone import LiveState

class ExperimentTests(unittest.TestCase):
    def test_dashboard_uses_configured_baseline(self):
        root = Path(__file__).resolve().parents[1]
        config = json.loads((root / 'config.json').read_text(encoding='utf-8'))
        config['ambient_c'] = 31
        self.assertEqual(baseline_settings(config)['ambient_c'], 31)
        state = LiveState('test', config)
        self.assertEqual(state.snapshot()['experiment']['ambient_c'], 31)
        state.consume({'topic': 'z/events/experiment', 'payload': {'run_id': 'test', 'settings': baseline_settings(config), 'sim_time_s': 0}})
        self.assertEqual(state.snapshot()['events'][-1]['message'], 'Zavarok alaphelyzetben')

    def test_automatic_comparison_uses_configured_baseline(self):
        root = Path(__file__).resolve().parents[1]
        config = json.loads((root / 'config.json').read_text(encoding='utf-8'))
        config['ambient_c'] = 31
        captured = []
        def fake_run(command, **kwargs):
            path = Path(command[command.index('--control-file') + 1])
            captured.append(json.loads(path.read_text(encoding='utf-8'))['ambient_c'])
            row = {'completed': True, 'inside': 0, 'exits': [{'measured_c': 18}], 'run_id': 'test',
                   'energy_kwh': 1, 'exited': 1, 'switches': 0, 'command_timeouts': 0}
            return SimpleNamespace(returncode=0, stdout=json.dumps(row), stderr='')
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            (path / 'config.json').write_text(json.dumps(config), encoding='utf-8')
            tests = AutomatedTests(path)
            with patch('csokimento.automatic.free_port', return_value=12345), patch('csokimento.automatic.subprocess.run', side_effect=fake_run):
                tests._run('compare', baseline_settings(config))
            self.assertEqual(tests.snapshot()['status'], 'done')
            self.assertEqual(captured, [31, 31])
            self.assertEqual(tests.snapshot()['result']['settings']['ambient_c'], 31)

    def test_comparison_rejects_timeout_or_missing_timeout_count(self):
        root = Path(__file__).resolve().parents[1]
        config = json.loads((root / 'config.json').read_text(encoding='utf-8'))
        for timeout_count in (2, None):
            with self.subTest(timeout_count=timeout_count), tempfile.TemporaryDirectory() as temp:
                path = Path(temp)
                (path / 'config.json').write_text(json.dumps(config), encoding='utf-8')
                row = {'completed': True, 'inside': 0, 'exits': [{'measured_c': 18}], 'run_id': 'test',
                       'energy_kwh': 1, 'exited': 1, 'switches': 0, 'command_timeouts': timeout_count}
                tests = AutomatedTests(path)
                with patch('csokimento.automatic.free_port', return_value=12345), patch('csokimento.automatic.subprocess.run', return_value=SimpleNamespace(returncode=0, stdout=json.dumps(row), stderr='')):
                    tests._run('compare', baseline_settings(config))
                self.assertEqual(tests.snapshot()['status'], 'failed')
                self.assertIn('parancsidőtúllépést', tests.snapshot()['error'])
    def test_valid_fractional_settings_and_boundary_values(self):
        self.assertEqual(validate({'ambient_c': 37.5, 'sensor_bias_c': -2.5, 'cooling_fault': True})['sensor_bias_c'], -2.5)
        self.assertEqual(validate({'ambient_c': 15, 'sensor_bias_c': 5, 'cooling_fault': False})['ambient_c'], 15)
    def test_invalid_settings_are_rejected(self):
        valid = {'ambient_c': 26, 'sensor_bias_c': 0, 'cooling_fault': False}
        for change in ({'ambient_c': 41}, {'ambient_c': float('nan')}, {'sensor_bias_c': -5.1}, {'sensor_bias_c': True}, {'cooling_fault': 1}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                validate({**valid, **change})
    def test_exit_summary_counts_each_event_once(self):
        state = LiveState('test')
        def send(event, batch, temp):
            state.consume({'topic': 'z/events/batch', 'payload': {'run_id':'test', 'event':event, 'id':batch, 'sim_time_s':300, 'temperature_c':temp}})
        send('exit', 'CH-1', 18)
        send('exit', 'CH-2', 22)
        send('exit', 'CH-2', 22)
        data = state.snapshot()
        self.assertEqual((data['exited'], data['outside'], len(data['exits'])), (2, 1, 2))
