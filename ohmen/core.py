"""ohmen-core: the physics observer, deployed as a Condense custom transform.

in : <prefix>.telemetry  (BMS frames)
out: <prefix>.health     (per-frame model state: R0, ratio, thermal ETA, status)
     <prefix>.alerts     (only on status change; deterministic EN/HI driver text)
     <prefix>.metrics    (every 10 s: throughput, CPU us/msg, cost per vehicle-day)
"""
from __future__ import annotations

import time

from . import kafka_io as kio
from .observer import Config, Observer, driver_message

# cost assumption shown on screen: 1 vCPU-hour ~ Rs 4 (on-demand ARM vCPU, Nov 2026)
RS_PER_VCPU_HOUR = float(kio.env("OHMEN_RS_PER_VCPU_HOUR", default="4.0"))


def run():
    cfg = Config(t_ambient=float(kio.env("OHMEN_T_AMBIENT", default="34")),
                 t_limit=float(kio.env("OHMEN_T_LIMIT", default="55")))
    ob = Observer(cfg)
    t_in = kio.topic("telemetry")
    t_health, t_alerts, t_metrics = kio.topic("health"), kio.topic("alerts"), kio.topic("metrics")
    c = kio.consumer("core", [t_in])
    p = kio.producer()
    print(f"[core] {t_in} -> {t_health}, {t_alerts}", flush=True)
    n, cpu, last = 0, 0.0, time.monotonic()
    runs: dict = {}
    for msg in kio.messages(c):
        if msg is not None:
            _, key, f = msg
            run = f.get("run")
            if run is not None and runs.get(f.get("vid")) != run:
                ob.v.pop(f.get("vid"), None)      # simulator restarted: relearn this pack
                runs[f.get("vid")] = run
            try:
                t0 = time.perf_counter()
                st = ob.update(f["vid"], float(f["pack_v"]), float(f["pack_i"]),
                               float(f["pack_t"]), float(f["soc"]))
                cpu += time.perf_counter() - t0
                n += 1
            except (KeyError, TypeError, ValueError):
                continue
            st["ts"] = f.get("ts")
            st["pack_t"] = f.get("pack_t")
            st["run"] = f.get("run")
            changed = st.pop("changed")
            kio.send(p, t_health, st["vid"], st)
            if changed and st["status"] in ("WATCH", "ALERT", "OK") and st["prev_status"] != "LEARNING":
                alert = {"vid": st["vid"], "ts": st["ts"], "level": st["status"],
                         "from": st["prev_status"], "ratio": st["ratio"],
                         "eta_cutoff_s": st["eta_cutoff_s"], "pack_t": st["pack_t"],
                         "source": "ohmen-core", "run": st["run"], "text": driver_message(st["vid"], st)}
                kio.send(p, t_alerts, st["vid"], alert)
                print(f"[core] {st['vid']} {st['prev_status']} -> {st['status']} ratio={st['ratio']}", flush=True)
        now = time.monotonic()
        if now - last >= 10 and n:
            us = cpu / n * 1e6
            veh_day_msgs = 86400  # 1 Hz
            rs_per_vehicle_day = us * 1e-6 * veh_day_msgs / 3600 * RS_PER_VCPU_HOUR
            kio.send(p, t_metrics, "core", {
                "ts": int(time.time() * 1000), "msgs": n, "window_s": round(now - last, 1),
                "us_per_msg": round(us, 1), "vehicles": len(ob.v),
                "rs_per_vehicle_day": round(rs_per_vehicle_day, 5),
                "rs_per_1000_vehicle_day": round(rs_per_vehicle_day * 1000, 2),
                "llm_calls": 0,
            })
            n, cpu, last = 0, 0.0, now
