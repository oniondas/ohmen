"""Synthetic EV pack: 1-RC Thevenin electrical model + lumped thermal model.

This is the *simulator's* ground truth. The observer in observer.py never
sees these parameters; it only sees what a BMS would report on the CAN bus
(pack voltage, current, temperature, SoC, speed, GPS).

Pack: 14S NMC delivery-scooter pack, ~52 V nominal, 30 Ah.
Sign convention: current > 0 is discharge.
"""
from __future__ import annotations

import math
import random

# OCV(SoC) for one NMC cell, 0..100 % in 10 % steps (typical datasheet curve).
_OCV_CELL = [3.30, 3.50, 3.60, 3.66, 3.72, 3.79, 3.87, 3.95, 4.03, 4.10, 4.18]
CELLS = 14
CAPACITY_AH = 30.0


def ocv(soc: float) -> float:
    """Pack open-circuit voltage for SoC in 0..1 (piecewise linear)."""
    s = min(max(soc, 0.0), 1.0) * 10.0
    i = min(int(s), 9)
    f = s - i
    return CELLS * (_OCV_CELL[i] + f * (_OCV_CELL[i + 1] - _OCV_CELL[i]))


def r_temp_factor(temp_c: float, k: float = 1500.0) -> float:
    """Arrhenius-style resistance factor, 1.0 at 25 C, higher when cold."""
    return math.exp(k * (1.0 / (temp_c + 273.15) - 1.0 / 298.15))


class Pack:
    def __init__(self, rng: random.Random, soc: float = 0.9, ambient_c: float = 34.0):
        self.rng = rng
        self.soc = soc
        self.ambient = ambient_c
        self.temp = ambient_c + rng.uniform(1.0, 3.0)
        # healthy spread across the fleet (cell ageing differs per vehicle)
        self.r0_25 = rng.uniform(0.050, 0.070)   # ohm
        self.r1 = rng.uniform(0.025, 0.035)      # ohm
        self.tau = rng.uniform(25.0, 40.0)       # s
        self.v1 = 0.0
        self.cth = 3000.0                          # J/K
        self.h = 5.0                               # W/K
        self.extra_r = 0.0                         # fault: high-resistance joint
        self.extra_r_target = 0.0
        self.extra_r_rate = 0.0                    # ohm per second

    def inject_hot_joint(self, target_ohm: float = 0.16, ramp_s: float = 240.0):
        """A loosening busbar / degrading cell interconnect: resistance creeps up."""
        self.extra_r_target = target_ohm
        self.extra_r_rate = target_ohm / max(ramp_s, 1.0)

    def clear_faults(self):
        self.extra_r = self.extra_r_target = self.extra_r_rate = 0.0

    @property
    def r0_true(self) -> float:
        return self.r0_25 * r_temp_factor(self.temp) + self.extra_r

    def step(self, current_a: float, dt: float = 1.0) -> dict:
        if self.extra_r < self.extra_r_target:
            self.extra_r = min(self.extra_r_target, self.extra_r + self.extra_r_rate * dt)
        r0 = self.r0_true
        alpha = math.exp(-dt / self.tau)
        # ZOH update of the RC branch with the previous current is folded in here
        v_term = ocv(self.soc) - r0 * current_a - self.v1
        # thermal: joule heat in R0 and R1, convective loss to ambient
        heat = current_a * current_a * r0 + (self.v1 * self.v1) / self.r1
        self.temp += dt * (heat - self.h * (self.temp - self.ambient)) / self.cth
        self.v1 = alpha * self.v1 + self.r1 * (1.0 - alpha) * current_a
        self.soc -= current_a * dt / (CAPACITY_AH * 3600.0)
        if self.soc < 0.08:   # swap station: fresh pack charge, same hardware
            self.soc = 0.95
        return {"v": v_term, "i": current_a, "t": self.temp, "soc": self.soc}


class DriveCycle:
    """Stop-and-go urban delivery duty: accelerate, cruise, regen, idle."""

    def __init__(self, rng: random.Random):
        self.rng = rng
        self.phase = "idle"
        self.left = rng.randint(2, 10)
        self.speed = 0.0
        self.base = rng.uniform(18.0, 30.0)

    def step(self) -> tuple[float, float]:
        r = self.rng
        self.left -= 1
        if self.left <= 0:
            self.phase = r.choices(["accel", "cruise", "brake", "idle"], [3, 4, 2, 1])[0]
            self.left = {"accel": r.randint(4, 10), "cruise": r.randint(8, 30),
                         "brake": r.randint(3, 6), "idle": r.randint(3, 15)}[self.phase]
        if self.phase == "accel":
            i = self.base * r.uniform(1.4, 2.2)
            self.speed = min(55.0, self.speed + r.uniform(2, 5))
        elif self.phase == "cruise":
            i = self.base * r.uniform(0.7, 1.1)
            self.speed = max(15.0, min(50.0, self.speed + r.uniform(-2, 2)))
        elif self.phase == "brake":
            i = -self.base * r.uniform(0.2, 0.5)   # regen
            self.speed = max(0.0, self.speed - r.uniform(6, 12))
        else:
            i = r.uniform(0.5, 1.5)                # lights, controller
            self.speed = 0.0
        return i, self.speed
