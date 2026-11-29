"""Offline checks of the observer against the simulator's hidden ground truth.

Run: python -m pytest -q   (or python tests/test_observer.py)
"""
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ohmen.observer import Observer, driver_message  # noqa: E402
from ohmen.physics import DriveCycle, Pack, r_temp_factor  # noqa: E402


def run(seed, fault_at=None, n=2400):
    rng = random.Random(seed)
    p, d, ob = Pack(rng), DriveCycle(rng), Observer()
    first, errs = {}, []
    for k in range(n):
        if fault_at is not None and k == fault_at:
            p.inject_hot_joint()
        i, _ = d.step()
        m = p.step(i)
        s = ob.update("x", m["v"] + rng.gauss(0, 0.02), m["i"] + rng.gauss(0, 0.2), m["t"], m["soc"])
        if k > 300 and fault_at is None:
            errs.append(abs(s["r0_25_mohm"] / (p.r0_true / r_temp_factor(m["t"]) * 1000) - 1))
        for st in ("WATCH", "ALERT"):
            if s["status"] == st and st not in first:
                first[st] = k
        if m["t"] >= 55 and "THRESH" not in first:
            first["THRESH"] = k
    return first, errs, s


def test_no_false_alarms_on_healthy_packs():
    for seed in range(1, 13, 2):
        first, _, _ = run(seed)
        assert "WATCH" not in first and "ALERT" not in first, (seed, first)


def test_resistance_estimate_tracks_truth():
    for seed in (1, 3, 5):
        _, errs, _ = run(seed)
        assert sum(errs) / len(errs) < 0.08   # mean error under 8 %


def test_warns_well_before_threshold():
    leads = []
    for seed in range(0, 12, 2):
        first, _, _ = run(seed, fault_at=600)
        assert first.get("WATCH", 10**9) - 600 < 240, (seed, first)   # within 4 sim minutes
        if "THRESH" in first:
            leads.append(first["THRESH"] - first["WATCH"])
    assert leads and min(leads) > 120        # always ahead of the 55 C alarm (bench: median 7.4 min)


def test_driver_message_is_deterministic():
    st = {"status": "ALERT", "ratio": 1.8, "eta_cutoff_s": 420}
    a, b = driver_message("WB07-E103", st), driver_message("WB07-E103", st)
    assert a == b and "7 min" in a["en"] and "80%" in a["en"] and a["hi"]


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)


def test_service_due_line():
    from ohmen.ageing import service_due
    assert service_due([80, 80, 82, 85, 88.5, 90]) == 4
    assert service_due([80, 80, 81, 82]) is None
    assert service_due([80]) is None
