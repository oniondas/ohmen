"""Plain threshold alarm, the thing every BMS already does: pack_t >= 55 C.

On Condense this rule runs as the prebuilt Alert Utility on <prefix>.telemetry.
This file is the same rule for running the demo on a laptop broker, so the
dashboard can race Ohmen against it either way.
"""
from __future__ import annotations

from . import kafka_io as kio


def run():
    limit = float(kio.env("OHMEN_T_LIMIT", default="55"))
    t_in, t_out = kio.topic("telemetry"), kio.topic("baseline")
    c, p = kio.consumer("baseline", [t_in]), kio.producer()
    fired: set[str] = set()
    print(f"[baseline] {t_in}: pack_t >= {limit} -> {t_out}", flush=True)
    for msg in kio.messages(c):
        if msg is None:
            continue
        _, _, f = msg
        hot = float(f.get("pack_t", 0)) >= limit
        vid = f.get("vid", "")
        if hot and vid not in fired:
            fired.add(vid)
            kio.send(p, t_out, vid, {"vid": vid, "ts": f.get("ts"), "pack_t": f.get("pack_t"),
                                      "rule": f"pack_t >= {limit}", "source": "threshold", "run": f.get("run")})
        elif not hot and float(f.get("pack_t", 0)) < limit - 3:
            fired.discard(vid)
