"""ohmen-dash: fleet console. Reads Condense output topics, serves a live page.

GET  /         the console
GET  /events   server-sent events, 4 snapshots per second
POST /api/control  {"cmd":"fault","vid":"WB07-E103"} -> <prefix>.control (sandbox only)
"""
from __future__ import annotations

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import kafka_io as kio

STATIC = Path(__file__).parent / "static"
LOCK = threading.Lock()
STATE = {"vehicles": {}, "alerts": [], "baseline": [], "metrics": {}, "topics": {}, "run": None}
HIST: dict[str, list] = {}   # vid -> [[ts, r0_25, baseline, truth_25, pack_t, t_ss], ...]


def _pump():
    topics = {k: kio.topic(k) for k in ("telemetry", "health", "alerts", "baseline", "metrics", "truth")}
    rev = {v: k for k, v in topics.items()}
    c = kio.consumer(f"dash-{int(time.time())}", list(topics.values()))
    rate = {k: 0 for k in topics}
    t0 = time.monotonic()
    STATE["topics"] = topics
    for msg in kio.messages(c, timeout=0.2):
        now = time.monotonic()
        if now - t0 >= 2:
            with LOCK:
                STATE["rates"] = {k: round(v / (now - t0), 1) for k, v in rate.items()}
            rate = {k: 0 for k in topics}
            t0 = now
        if msg is None:
            continue
        t, _, val = msg
        kind = rev.get(t)
        if not kind:
            continue
        rate[kind] += 1
        run = val.get("run")
        with LOCK:
            if run is not None and kind == "telemetry" and (STATE["run"] is None or run > STATE["run"]):
                STATE.update(run=run, vehicles={}, alerts=[], baseline=[])   # new demo run
                HIST.clear()
            if STATE["run"] is not None and (run is None or run < STATE["run"]):
                continue                                                      # stale run
            if kind in ("telemetry", "health", "truth"):
                v = STATE["vehicles"].setdefault(val.get("vid", "?"), {})
                v[kind] = val
                if kind == "health":
                    tr = v.get("truth", {}).get("r0_true_25_mohm")
                    te = v.get("telemetry", {})
                    h = HIST.setdefault(val.get("vid", "?"), [])
                    h.append([val.get("ts"), val.get("r0_25_mohm"), val.get("baseline_mohm"), tr,
                              te.get("pack_t"), val.get("t_ss_c")])
                    del h[:-3000]
            elif kind == "alerts":
                STATE["alerts"] = (STATE["alerts"] + [val])[-50:]
            elif kind == "baseline":
                STATE["baseline"] = (STATE["baseline"] + [val])[-50:]
            elif kind == "metrics":
                STATE["metrics"] = val


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, body: bytes, ctype="application/json"):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            return self._send(200, (STATIC / "index.html").read_bytes(), "text/html; charset=utf-8")
        if self.path == "/history":
            with LOCK:
                body = json.dumps(HIST, separators=(",", ":")).encode()
            return self._send(200, body)
        if self.path == "/healthz":
            return self._send(200, b'{"ok":true}')
        if self.path == "/events":
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            try:
                while True:
                    with LOCK:
                        snap = json.dumps(STATE, separators=(",", ":"))
                    self.wfile.write(b"data: " + snap.encode() + b"\n\n")
                    self.wfile.flush()
                    time.sleep(0.25)
            except (BrokenPipeError, ConnectionResetError):
                return
        self._send(404, b'{"error":"not found"}')

    def do_POST(self):
        if self.path != "/api/control":
            return self._send(404, b"{}")
        n = int(self.headers.get("Content-Length", 0) or 0)
        try:
            cmd = json.loads(self.rfile.read(min(n, 4096)) or b"{}")
        except ValueError:
            return self._send(400, b'{"error":"bad json"}')
        if cmd.get("cmd") not in ("fault", "clear"):
            return self._send(400, b'{"error":"cmd must be fault or clear"}')
        safe = {"cmd": cmd["cmd"], "vid": str(cmd.get("vid", ""))[:20], "ts": int(time.time() * 1000)}
        kio.send(H.producer, kio.topic("control"), safe["vid"] or "all", safe)
        H.producer.flush(5)
        self._send(200, json.dumps(safe).encode())


def run():
    H.producer = kio.producer()
    threading.Thread(target=_pump, daemon=True).start()
    port = int(kio.env("PORT", "OHMEN_PORT", default="8080"))
    print(f"[dash] http://0.0.0.0:{port}", flush=True)
    ThreadingHTTPServer(("0.0.0.0", port), H).serve_forever()
