import unittest
from csokimento.monitor import ActuatorMonitor


class ActuatorMonitorTests(unittest.TestCase):
    def test_missing_command_does_not_clear_active_alarm(self):
        monitor = ActuatorMonitor()
        for _ in range(3):
            monitor.update(0.5, 0.0)
        self.assertTrue(monitor.active)
        monitor.missing_command()
        self.assertTrue(monitor.active)
        self.assertIsNone(monitor.update(0.5, 0.0))
        self.assertEqual(monitor.update(0.5, 0.5), "cleared")

    def test_missing_command_breaks_pending_mismatch_streak(self):
        monitor = ActuatorMonitor()
        monitor.update(0.5, 0.0)
        monitor.update(0.5, 0.0)
        monitor.missing_command()
        self.assertIsNone(monitor.update(0.5, 0.0))
        self.assertIsNone(monitor.update(0.5, 0.0))
        self.assertEqual(monitor.update(0.5, 0.0), "active")
    def test_alarm_and_recovery_only_on_transitions(self):
        monitor = ActuatorMonitor()
        self.assertIsNone(monitor.update(0.5, 0.5))
        self.assertIsNone(monitor.update(0.5, 0.0))
        self.assertIsNone(monitor.update(0.5, 0.0))
        self.assertEqual(monitor.update(0.5, 0.0), "active")
        self.assertIsNone(monitor.update(0.5, 0.0))
        self.assertEqual(monitor.update(0.5, 0.5), "cleared")
        self.assertIsNone(monitor.update(0.5, 0.5))

    def test_short_mismatch_does_not_trigger(self):
        monitor = ActuatorMonitor()
        for requested, applied in [(0.5, 0), (0.5, 0), (0.5, 0.5), (0.5, 0), (0.5, 0)]:
            self.assertIsNone(monitor.update(requested, applied))
