"""Replay NASA's real random-walk 18650 data through the unchanged Ohmen observer.

Data: NASA Ames PCoE "Randomized Battery Usage 2: Room Temperature Random Walk"
(RW3-RW6, B. Bole, C. Kulkarni, M. Daigle; US Government work, public domain).
Download the zip from data.nasa.gov and pass the folder holding RW*.mat.

The observer sees only what a BMS would stream: V, I, T at 1 Hz, every step in
order (random-walk discharges, rests, charges, reference tests). No OCV curve is
known for these cells, so the replay feeds sample-to-sample differences
(dV, dI) into the unchanged observer: the slow open-circuit drift cancels and
the same RLS fits dV = a*dV_prev + R0*dI + b1*dI_prev. Samples more than 1.5 s
apart (the 0.1 Hz reference logs) are not differenced.

Independent check, not used by the observer: at every rest->discharge edge of
the random walk, R_edge = dV/dI over one sample, a textbook ohmic-resistance read.
Capacity: amp-hours of each 2 A reference discharge to 3.2 V.

Usage: python -I tools/replay_nasa.py <folder with RW*.mat> [out.json]
"""
from __future__ import annotations

import json
import statistics as stx
import sys
import time
from pathlib import Path

import numpy as np
import scipy.io as sio

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ohmen.ageing import service_due  # noqa: E402
from ohmen.observer import Config, Observer  # noqa: E402

CELL_CFG = dict(min_excitation_a=0.2, warmup=300, baseline_n=1, max_err_v=8.0, edge_only=True, lam=0.98)


def arr(x):
    return np.atleast_1d(np.asarray(x, dtype=float))


def replay(path: Path) -> dict:
    steps = sio.loadmat(path, simplify_cells=True)["data"]["step"]
    cell = path.stem
    obs = Observer(Config(**CELL_CFG))
    epochs, cur = [], {"ohmen": [], "edge": [], "cap_ah": None, "t0_h": None}
    n_msgs, t_run = 0, 0.0
    prev_rest_v = None
    last = None
    for s in steps:
        t, v, i, T = arr(s["time"]), arr(s["voltage"]), arr(s["current"]), arr(s["temperature"])
        if t.size == 0:
            continue
        com = s["comment"]
        if com == "reference discharge":
            # close an epoch at each capacity check
            cap = float(np.sum(i[1:] * np.diff(t)) / 3600.0)
            cur["cap_ah"] = round(cap, 4)
            epochs.append(cur)
            cur = {"ohmen": [], "edge": [], "cap_ah": None, "t0_h": round(float(t[0]) / 3600, 1)}
        if com == "discharge (random walk)" and prev_rest_v is not None and t.size > 2 and i[1] > 0.4:
            cur["edge"].append((prev_rest_v - v[1]) / i[1])
        prev_rest_v = float(v[-1]) if com == "rest (random walk)" else None
        t1 = time.perf_counter()
        for k in range(t.size):
            tk, vk, ik = float(t[k]), float(v[k]), float(i[k])
            if last is not None and 0 < tk - last[0] <= 1.5:
                out = obs.update(cell, vk - last[1], ik - last[2], float(T[k]), None, ts=tk, ocv_v=0.0)
                if com == "discharge (random walk)" and k == t.size - 1 and obs.v[cell].n > CELL_CFG["warmup"]:
                    cur["ohmen"].append(out["r0_mohm"] / 1000.0)
            last = (tk, vk, ik)
        t_run += time.perf_counter() - t1
        n_msgs += t.size
    rows = []
    for e in epochs:
        if len(e["ohmen"]) < 20 or len(e["edge"]) < 20:
            continue
        rows.append({"cap_ah": e["cap_ah"], "ohmen_mohm": round(stx.median(e["ohmen"]) * 1000, 1),
                     "edge_mohm": round(stx.median(e["edge"]) * 1000, 1), "n": len(e["ohmen"])})
    return {"cell": cell, "msgs": n_msgs, "us_per_msg": round(t_run / n_msgs * 1e6, 1), "epochs": rows}


def summarise(r: dict) -> dict:
    ep = r["epochs"]
    o = np.array([e["ohmen_mohm"] for e in ep]); g = np.array([e["edge_mohm"] for e in ep])
    c = np.array([e["cap_ah"] for e in ep])
    base = o[0]
    watch = next((e for e in ep if e["ohmen_mohm"] / base >= 1.30), None)
    k = service_due([float(x) for x in o])
    svc = ep[k]["cap_ah"] if k is not None else None
    return {
        "cell": r["cell"], "msgs": r["msgs"], "us_per_msg": r["us_per_msg"], "epochs": len(ep),
        "cap_first_last_ah": [float(c[0]), float(c[-1])],
        "ohmen_first_last_mohm": [float(o[0]), float(o[-1])],
        "edge_first_last_mohm": [float(g[0]), float(g[-1])],
        "corr_ohmen_vs_edge": round(float(np.corrcoef(o, g)[0, 1]), 3),
        "corr_ohmen_vs_capacity": round(float(np.corrcoef(o, c)[0, 1]), 3),
        "median_abs_err_vs_edge_pct": round(float(np.median(np.abs(o - g) / g) * 100), 1),
        "watch_at_capacity_ah": watch["cap_ah"] if watch else None,
        "service_due_at_capacity_ah": svc,
        "service_due_at_pct_of_new": round(svc / float(c[0]) * 100, 1) if svc else None,
    }


if __name__ == "__main__":
    folder = Path(sys.argv[1]); out = Path(sys.argv[2]) if len(sys.argv) > 2 else None
    res = []
    for p in sorted(folder.glob("RW*.mat")):
        r = replay(p); s = summarise(r); res.append({"summary": s, "epochs": r["epochs"]})
        print(json.dumps(s))
    if out:
        out.write_text(json.dumps(res, indent=1))
