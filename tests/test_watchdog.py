"""Szempont-facet verifikáció: Adatfrissesség és kommunikációs hibatűrés (Watchdog)."""
import unittest
from csokimento.control import Watchdog, Controller


class WatchdogFacetTests(unittest.TestCase):
    """
    Facet érvelés tesztesete:
    1. Követelmény: A rendszernek észlelnie kell, ha a mért jel vagy parancs > 3 másodpercig kimarad,
       és ilyenkor biztonsági állapotot kell felvennie.
    2. Megvalósítás: A Watchdog időbélyeg-alapú felügyelet.
    3. Bizonyíték: Determinisztikus tesztesetek időzített és kieső adatokkal.
    """

    def test_watchdog_normal_operation(self):
        wd = Watchdog(timeout_s=3.0, default_safe_value=0.5)
        wd.feed(10.0)
        self.assertFalse(wd.check(11.0), "1 másodperc után még nem szabad leoldania")
        self.assertFalse(wd.check(12.5), "2.5 másodperc után sem szabad leoldania")
        self.assertFalse(wd.tripped)

    def test_watchdog_trips_on_stale_data(self):
        wd = Watchdog(timeout_s=3.0, default_safe_value=0.5)
        wd.feed(10.0)
        # 13.1 másodpercnél eltelt 3.1 másodperc -> le kell oldania!
        self.assertTrue(wd.check(13.1), "3 másodperc túllépése esetén le kell oldania (trip)")
        self.assertTrue(wd.tripped)
        self.assertEqual(wd.trip_count, 1)

    def test_watchdog_recovers_on_fresh_data(self):
        wd = Watchdog(timeout_s=3.0, default_safe_value=0.5)
        wd.feed(10.0)
        self.assertTrue(wd.check(14.0))
        # Új, friss adat érkezik:
        wd.feed(15.0)
        self.assertFalse(wd.check(16.0), "Friss adat után helyre kell állnia a normál üzemnek")
        self.assertFalse(wd.tripped)

    def test_controller_safe_action_on_timeout(self):
        ctrl = Controller(strategy="feedback", fixed=0.4, watchdog_timeout_s=3.0)
        # Normál döntés 16.8 foknál (magas hőmérséklet -> 1.0 hűtés)
        act = ctrl.decide(16.8, time_s=10)
        self.assertEqual(act, 1.0)
        self.assertEqual(ctrl.get_safe_action(11.0), 1.0)

        # Ha eltelik 4 másodperc új mérés nélkül:
        safe_act = ctrl.get_safe_action(current_time_s=14.5)
        self.assertEqual(safe_act, 0.5, "Watchdog leoldásakor a biztonsági 0.5 értéket kell adnia")


if __name__ == "__main__":
    unittest.main()
