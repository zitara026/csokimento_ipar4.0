"""Egyszerű, léptetett hőmérleg. Hőmérsékletek Celsiusban, idő másodpercben."""
from dataclasses import dataclass
import math


@dataclass
class Batch:
    id: str
    entered_s: int
    temperature_c: float


class Tunnel:
    def __init__(self, config):
        self.c = config
        self.time_s = 0
        self.air_c = config["initial_air_c"]
        self.batches = []
        self.energy_j = 0.0
        self.entered = 0
        self.exited = 0

    def enter(self):
        self.entered += 1
        batch = Batch(f"CH-{self.entered:04d}", self.time_s, self.c["inlet_product_c"])
        self.batches.append(batch)
        return batch

    def advance(self, cooling, ambient_c):
        if isinstance(cooling, bool) or not isinstance(cooling, (int, float)) or not math.isfinite(cooling) or not 0 <= cooling <= 1:
            raise ValueError("A hűtési igény 0 és 1 közötti szám legyen")
        if isinstance(ambient_c, bool) or not isinstance(ambient_c, (int, float)) or not math.isfinite(ambient_c):
            raise ValueError("A környezeti hőmérséklet véges szám legyen")
        c = self.c
        dt = 0.1
        for _ in range(10):
            heat = [c["product_heat_transfer_w_per_k"] * (b.temperature_c - self.air_c)
                    for b in self.batches]
            wall = c["wall_transfer_w_per_k"] * (ambient_c - self.air_c)
            self.air_c += (wall + sum(heat) - c["cooling_capacity_w"] * cooling) * dt / c["air_capacity_j_per_k"]
            for batch, q in zip(self.batches, heat):
                batch.temperature_c -= q * dt / c["product_capacity_j_per_k"]
            self.energy_j += (c["fan_w"] + c["cooling_capacity_w"] * cooling / c["cop"]) * dt
        self.time_s += 1
        exited = [b for b in self.batches if self.time_s - b.entered_s >= c["residence_s"]]
        self.batches = [b for b in self.batches if self.time_s - b.entered_s < c["residence_s"]]
        self.exited += len(exited)
        return exited
