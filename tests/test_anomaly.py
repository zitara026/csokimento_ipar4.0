"""Anomáliadetektálás és Prediktív Karbantartás tesztesetei."""
import unittest
from csokimento.anomaly import ConditionMonitor


class AnomalyTests(unittest.TestCase):
    def test_normal_operation_no_alerts(self):
        monitor = ConditionMonitor()
        # Normál hűlés 1.0 hűtés mellett
        for t in range(15):
            temp = 20.0 - (t * 0.2)  # csökken a hőmérséklet
            status = monitor.update(time_s=t, air_temp_c=temp, cooling_power=1.0, switches_count=2)
            
        self.assertFalse(status["cooling_fault_detected"])
        self.assertFalse(status["maintenance_required"])
        self.assertEqual(len(monitor.alerts), 0)

    def test_cooling_fault_anomaly_detected(self):
        monitor = ConditionMonitor(temp_rise_threshold_c=0.4)
        # Hiba szimulálása: 1.0 hűtést kér a vezérlő, de a hőmérséklet melegszik (kiesett a kompresszor)
        for t in range(12):
            temp = 20.0 + (t * 0.1)  # melegszik
            monitor.update(time_s=t, air_temp_c=temp, cooling_power=1.0, switches_count=1)
            
        self.assertTrue(monitor.cooling_fault_detected)
        self.assertTrue(any(a["type"] == "ANOMALY_COOLING_INSUFFICIENT" for a in monitor.alerts))

    def test_predictive_maintenance_high_switch_stress(self):
        monitor = ConditionMonitor(max_switches_per_window=10)
        status = monitor.update(time_s=50, air_temp_c=18.0, cooling_power=0.5, switches_count=15)
        self.assertTrue(status["maintenance_required"])
        self.assertTrue(any(a["type"] == "PREDICTIVE_MAINTENANCE_SWITCH_STRESS" for a in monitor.alerts))


if __name__ == "__main__":
    unittest.main()
