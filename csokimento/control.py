"""A vezérlő és a biztonsági felügyelet (Watchdog)."""
import math


class Watchdog:
    """Időzítési szempont-facet: Adat-elavulás és kommunikációs kiesés felügyelete.

    Követelmény: Ha az adatfrissítés (mérés vagy parancs) több mint timeout_s ideig kimarad,
    a rendszernek hibajelzést (trip) kell adnia és biztonsági üzemmódba (Fail-Safe) kell váltania.
    """
    def __init__(self, timeout_s=3.0, default_safe_value=0.5):
        self.timeout_s = timeout_s
        self.default_safe_value = default_safe_value
        self.last_beat_time = None
        self.tripped = False
        self.trip_count = 0

    def feed(self, timestamp_s):
        """Szívverés / friss adat érkezésének nyugtázása."""
        self.last_beat_time = timestamp_s
        if self.tripped:
            self.tripped = False

    def check(self, current_time_s):
        """Időzítés ellenőrzése. Igazat ad vissza, ha a watchdog leoldott (elavult adat)."""
        if self.last_beat_time is None:
            # Még nem érkezett adat
            return False
        elapsed = current_time_s - self.last_beat_time
        if elapsed > self.timeout_s:
            if not self.tripped:
                self.tripped = True
                self.trip_count += 1
            return True
        return False


class Controller:
    def __init__(self, strategy, fixed, watchdog_timeout_s=3.0):
        if strategy not in ("fixed", "feedback"):
            raise ValueError("Ismeretlen vezérlési stratégia")
        self.strategy, self.fixed = strategy, fixed
        self.value = 0.5 if strategy == "feedback" else fixed
        self.changed_at = -10
        self.watchdog = Watchdog(timeout_s=watchdog_timeout_s, default_safe_value=0.5)

    def decide(self, temp_c, time_s):
        if not math.isfinite(temp_c) or not -5 <= temp_c <= 50:
            raise ValueError("Érvénytelen hőmérséklet")
        
        # Watchdog táplálása érvényes méréssel
        self.watchdog.feed(time_s)

        target = self.fixed if self.strategy == "fixed" else (0.0 if temp_c < 15.5 else 1.0 if temp_c > 16.5 else 0.5)
        if target != self.value and time_s - self.changed_at >= 10:
            self.value, self.changed_at = target, time_s
        return self.value

    def get_safe_action(self, current_time_s):
        """Ha a watchdog leoldott, biztonsági hűtési értéket ad vissza."""
        if self.watchdog.check(current_time_s):
            return self.watchdog.default_safe_value
        return self.value

