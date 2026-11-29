"""ohmen-pulse: synthetic fleet telemetry (Condense custom input connector).

Emits one BMS/CAN-style frame per vehicle per simulated second to <prefix>.telemetry.
Listens on <prefix>.control for sandbox fault injection ({"cmd":"fault","vid":...}).
Everything here is simulated; no real vehicle is read or controlled.
"""
from __future__ import annotations

import math
import random
import time

from . import kafka_io as kio
from .physics import Pack, DriveCycle, r_temp_factor

DEPOT = (22.5735, 88.3110)  # Howrah, synthetic depot


class Vehicle:
    def __init__(self, vid: str, rng: random.Random):
        self.vid, self.rng = vid, rng
        self.pack = Pack(rng, soc=rng.uniform(0.6, 0.95), ambient_c=34.0)
        self.cycle = DriveCycle(rng)
        self.lat = DEPOT[0] + rng.uniform(-0.03, 0.03)
        self.lon = DEPOT[1] + rng.uniform(-0.03, 0.03)
        self.heading = rng.uniform(0, 2 * math.pi)
        self.odo = rng.uniform(1200, 9000)
        self.seq = 0

    def step(self, ts_ms: int) -> dict:
        i, speed = self.cycle.step()
        m = self.pack.step(i)
        d_km = speed / 3600.0
        self.odo += d_km
        self.heading += self.rng.uniform(-0.25, 0.25)
        self.lat += d_km / 111.0 * math.cos(self.heading)
        self.lon += d_km / 103.0 * math.sin(self.heading)
        # stay inside the city sandbox
        if abs(self.lat - DEPOT[0]) > 0.06 or abs(self.lon - DEPOT[1]) > 0.06:
            self.heading += math.pi
        self.seq += 1
        r = self.rng
        return {
            "vid": self.vid, "ts": ts_ms, "seq": self.seq,
            "pack_v": round(m["v"] + r.gauss(0, 0.02), 3),     # BMS ADC noise
            "pack_i": round(m["i"] + r.gauss(0, 0.2), 2),      # hall sensor noise
            "pack_t": round(m["t"] + r.gauss(0, 0.1), 1),
            "soc": round(m["soc"], 4),
            "speed_kmph": round(speed, 1),
            "lat": round(self.lat, 6), "lon": round(self.lon, 6),
            "odo_km": round(self.odo, 2),
        }


def run():
    n = int(kio.env("OHMEN_VEHICLES", default="8"))
    speed = float(kio.env("OHMEN_SIM_SPEED", default="1"))
    seed = int(kio.env("OHMEN_SEED", default="7"))
    auto = kio.env("OHMEN_AUTO_FAULT", default="")  # e.g. "WB07-E103@420" (sim seconds)
    rng = random.Random(seed)
    fleet = [Vehicle(f"WB07-E{101 + k}", random.Random(rng.random())) for k in range(n)]
    by_id = {v.vid: v for v in fleet}
    auto_faults = []
    for part in filter(None, auto.split(",")):
        vid, _, at = part.partition("@")
        auto_faults.append((vid.strip(), int(at or 0)))

    p = kio.producer()
    t_tel, t_truth, t_ctl = kio.topic("telemetry"), kio.topic("truth"), kio.topic("control")
    ctl = kio.consumer("pulse-control", [t_ctl])
    ctl_iter = kio.messages(ctl, timeout=0)
    print(f"[pulse] {n} vehicles -> {t_tel} at {speed}x, control on {t_ctl}", flush=True)

    sim_s = 0
    ts = int(time.time() * 1000)
    run = ts // 1000          # lets consumers tell a fresh demo run from an old one
    next_tick = time.monotonic()
    while True:
        # drain control messages (non-blocking)
        for _ in range(20):
            msg = next(ctl_iter)
            if msg is None:
                break
            _, _, cmd = msg
            v = by_id.get(cmd.get("vid", ""))
            if cmd.get("cmd") == "fault" and v:
                v.pack.inject_hot_joint(float(cmd.get("ohm", 0.16)), float(cmd.get("ramp_s", 240)))
                print(f"[pulse] fault injected on {v.vid}", flush=True)
            elif cmd.get("cmd") == "clear":
                for x in ([v] if v else fleet):
                    x.pack.clear_faults()
                print("[pulse] faults cleared", flush=True)
        for vid, at in auto_faults:
            if sim_s == at and vid in by_id:
                by_id[vid].pack.inject_hot_joint()
                print(f"[pulse] auto fault on {vid} at sim {at}s", flush=True)

        ts += 1000
        for v in fleet:
            kio.send(p, t_tel, v.vid, {**v.step(ts), "run": run})
            if sim_s % 5 == 0:   # simulator ground truth, for honest scoring only
                kio.send(p, t_truth, v.vid, {"vid": v.vid, "ts": ts, "run": run,
                                             "r0_true_mohm": round(v.pack.r0_true * 1000, 2),
                                             "r0_true_25_mohm": round(v.pack.r0_true / r_temp_factor(v.pack.temp) * 1000, 2),
                                             "fault_ohm": round(v.pack.extra_r, 4)})
        sim_s += 1
        next_tick += 1.0 / speed
        delay = next_tick - time.monotonic()
        if delay > 0:
            time.sleep(delay)
        else:
            next_tick = time.monotonic()
        p.poll(0)
