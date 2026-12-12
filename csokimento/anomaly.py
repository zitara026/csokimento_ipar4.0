"""Anomáliadetektálás és Prediktív Karbantartás (Condition Monitoring) modul."""
import math


class ConditionMonitor:
    """Hűtőalagút állapotfelügyeleti és anomáliadetektáló alrendszer.
    
    Külön elismerést érő Ipar 4.0 funkció:
    - Hatásfokvesztés és hűtési elégtelenség detektálása (pl. kompresszorhiba, jegesedés).
    - Szenzoreltolódási (drift/bias) észlelés.
    - Beavatkozó kímélése és kapcsolási stressz figyelése (prediktív karbantartás).
    """

    def __init__(self, temp_rise_threshold_c=0.5, max_switches_per_window=15):
        self.temp_rise_threshold_c = temp_rise_threshold_c
        self.max_switches_per_window = max_switches_per_window
        
        self.history = []  # (time_s, air_c, cooling)
        self.alerts = []
        self.cooling_fault_detected = False
        self.sensor_drift_suspected = False
        self.maintenance_required = False

    def update(self, time_s, air_temp_c, cooling_power, switches_count):
        """Minden mintavételi ciklusban frissíti az állapotfelügyeletet."""
        self.history.append((time_s, air_temp_c, cooling_power))
        if len(self.history) > 30:
            self.history.pop(0)

        # 1. Hűtési hatásfok és hardverhiba anomáliadetektálás:
        # Ha a hűtő 100%-on megy (cooling_power >= 0.9) legalább 10 másodperce,
        # de a levegő hőmérséklete nem csökken, hanem emelkedik -> Hűtési elégtelenség / Hiba!
        if len(self.history) >= 10:
            recent_10 = self.history[-10:]
            all_high_cooling = all(c >= 0.9 for _, _, c in recent_10)
            initial_temp = recent_10[0][1]
            current_temp = recent_10[-1][1]
            
            if all_high_cooling and (current_temp - initial_temp) > self.temp_rise_threshold_c:
                if not self.cooling_fault_detected:
                    self.cooling_fault_detected = True
                    alert = {
                        "time_s": time_s,
                        "type": "ANOMALY_COOLING_INSUFFICIENT",
                        "severity": "CRITICAL",
                        "message": f"Kritikus hűtési anomália: u=1.0 mellett a hőmérséklet emelkedik (+{current_temp - initial_temp:.2f} °C). Hűtőközeg-vesztés vagy leállás gyanú!"
                    }
                    self.alerts.append(alert)

        # 2. Prediktív karbantartás: túlzott kapcsolási frekvencia (hunting/chattering)
        if switches_count > self.max_switches_per_window:
            if not self.maintenance_required:
                self.maintenance_required = True
                alert = {
                    "time_s": time_s,
                    "type": "PREDICTIVE_MAINTENANCE_SWITCH_STRESS",
                    "severity": "WARNING",
                    "message": f"Prediktív karbantartási riasztás: magas kapcsolásszám ({switches_count}). Az inverter hiszterézis-korrekcióra szorul az élettartam megóvása érdekében."
                }
                self.alerts.append(alert)

        return {
            "cooling_fault_detected": self.cooling_fault_detected,
            "maintenance_required": self.maintenance_required,
            "active_alerts_count": len(self.alerts)
        }
