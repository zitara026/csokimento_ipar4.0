"""Szimulált beavatkozó-visszajelzés felügyelete modellidőben."""


class ActuatorMonitor:
    """Három egymást követő eltérő minta után jelez; egyezéskor helyreáll."""

    def __init__(self, threshold=0.1, consecutive=3):
        self.threshold = threshold
        self.consecutive = consecutive
        self.mismatches = 0
        self.active = False

    def update(self, requested, applied):
        self.mismatches = self.mismatches + 1 if abs(requested - applied) > self.threshold else 0
        new_active = self.mismatches >= self.consecutive
        if new_active != self.active:
            self.active = new_active
            return "active" if self.active else "cleared"
        return None

    def missing_command(self):
        """Ismeretlen kérésnél nem állítható helyre egy aktív riasztás."""
        if not self.active:
            self.mismatches = 0
