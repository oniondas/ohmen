"""Ohmen observer: an online-fitted battery model that lives inside the stream.

Per vehicle, from nothing but BMS telemetry (V, I, T, SoC) at 1 Hz:

1. Recursive least squares fits a discrete 1-RC Thevenin model
       e_k = a*e_{k-1} + b0*I_k + b1*I_{k-1} + c,   e = OCV(SoC) - V
   where b0 = R0 (ohmic resistance), a = exp(-dt/tau), c absorbs SoC/OCV offset.
2. R0 is normalised to 25 C (so a warm pack is not mistaken for a healthy one),
   then compared with that vehicle's own learned baseline.
3. A first-order thermal forecast turns "resistance went up" into
   "this pack reaches the 55 C cut-off in N minutes at its current duty".

Cost: ~120 floating-point operations per message. No model calls, no GPU.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from .physics import ocv, r_temp_factor

NP = 4  # parameters: a, b0, b1, c


@dataclass
class Config:
    lam: float = 0.995          # RLS forgetting factor (~200 s memory)
    warmup: int = 90            # samples before trusting the fit
    baseline_n: int = 240       # samples used to learn this pack's healthy R0
    watch_ratio: float = 1.30   # R0 / baseline
    alert_ratio: float = 1.70
    t_limit: float = 55.0       # the BMS thermal cut-off a plain alarm would use
    t_ambient: float = 34.0     # fleet config: city ambient
    h_w_per_k: float = 5.0      # pack datasheet: convective loss
    cth_j_per_k: float = 3000.0 # pack datasheet: heat capacity
    eta_alert_s: float = 900.0  # alert if cut-off is < 15 min away
    min_excitation_a: float = 3.0
    max_err_v: float = 8.0      # reject a sample whose prediction error is absurd (sensor glitch)
    max_gap_s: float = 5.0      # a longer gap in the stream breaks the regression chain
    p_cap: float = 1e4          # covariance blow-up guard
    edge_only: bool = False     # adapt only on a current step (used for differenced real-cell replays)


@dataclass
class VehicleState:
    theta: list = field(default_factory=lambda: [0.95, 0.06, -0.05, 0.0])
    P: list = field(default_factory=lambda: [[(100.0 if i == j else 0.0) for j in range(NP)] for i in range(NP)])
    e_prev: float | None = None
    i_prev: float = 0.0
    n: int = 0
    r0_ewma: float | None = None
    base_sum: float = 0.0
    base_n: int = 0
    i2_ewma: float = 0.0
    status: str = "LEARNING"
    resid_ewma: float = 0.0
    ts_prev: float | None = None


class Observer:
    def __init__(self, cfg: Config | None = None):
        self.cfg = cfg or Config()
        self.v: dict[str, VehicleState] = {}

    def update(self, vid: str, v: float, i: float, temp: float, soc: float | None,
               ts: float | None = None, ocv_v: float | None = None) -> dict:
        """One BMS frame. soc=None with ocv_v=<constant> runs without an OCV curve:
        the bias term then absorbs the (slowly drifting) open-circuit voltage."""
        cfg = self.cfg
        s = self.v.setdefault(vid, VehicleState())
        e = (ocv_v if ocv_v is not None else ocv(soc)) - v
        out = {"vid": vid}
        if ts is not None and s.ts_prev is not None and ts - s.ts_prev > cfg.max_gap_s:
            s.e_prev = None                      # stream gap: restart the chain, keep the fit
        s.ts_prev = ts
        if s.e_prev is not None:
            phi = [s.e_prev, i, s.i_prev, 1.0]
            th = s.theta
            pred = sum(p * t for p, t in zip(phi, th))
            err = e - pred
            # only adapt when the current actually excites the dynamics
            excite = abs(i) if cfg.edge_only else abs(i) + abs(s.i_prev)
            if excite > cfg.min_excitation_a and abs(err) < cfg.max_err_v:
                P = s.P
                Pphi = [sum(P[r][c] * phi[c] for c in range(NP)) for r in range(NP)]
                denom = cfg.lam + sum(phi[r] * Pphi[r] for r in range(NP))
                k = [x / denom for x in Pphi]
                s.theta = [th[r] + k[r] * err for r in range(NP)]
                Pn = [[(P[r][c] - k[r] * Pphi[c]) / cfg.lam for c in range(NP)] for r in range(NP)]
                # keep P symmetric; rounding can otherwise make it indefinite on long real streams
                s.P = [[0.5 * (Pn[r][c] + Pn[c][r]) for c in range(NP)] for r in range(NP)]
                if sum(s.P[r][r] for r in range(NP)) > cfg.p_cap or min(s.P[r][r] for r in range(NP)) <= 0.0:
                    s.P = [[(100.0 if r == c else 0.0) for c in range(NP)] for r in range(NP)]
            s.resid_ewma = 0.98 * s.resid_ewma + 0.02 * min(abs(err), cfg.max_err_v)
            s.n += 1
        s.e_prev, s.i_prev = e, i

        a, b0, b1, _c = s.theta
        r0 = max(b0, 1e-4)
        r0_25 = r0 / r_temp_factor(temp)
        s.r0_ewma = r0_25 if s.r0_ewma is None else 0.97 * s.r0_ewma + 0.03 * r0_25
        s.i2_ewma = 0.99 * s.i2_ewma + 0.01 * i * i

        if s.n >= cfg.warmup and s.base_n < cfg.baseline_n:
            s.base_sum += s.r0_ewma
            s.base_n += 1
        baseline = s.base_sum / s.base_n if s.base_n else None
        ratio = s.r0_ewma / baseline if baseline and s.base_n >= cfg.baseline_n else None

        # thermal forecast at the current resistance and duty
        heat = s.i2_ewma * r0
        t_ss = cfg.t_ambient + heat / cfg.h_w_per_k
        tau_th = cfg.cth_j_per_k / cfg.h_w_per_k
        eta = None
        if temp >= cfg.t_limit:
            eta = 0.0
        elif t_ss > cfg.t_limit and t_ss > temp:
            eta = -tau_th * math.log((t_ss - cfg.t_limit) / (t_ss - temp))

        prev = s.status
        if ratio is None:
            status = "LEARNING"
        elif ratio >= cfg.alert_ratio or (ratio >= cfg.watch_ratio and eta is not None and eta < cfg.eta_alert_s):
            status = "ALERT"
        elif prev in ("WATCH", "ALERT") and ratio >= cfg.watch_ratio - 0.08:
            status = prev          # hysteresis: no flicker around the line
        elif ratio >= cfg.watch_ratio:
            status = "WATCH"
        else:
            status = "OK"
        s.status = status

        tau = -1.0 / math.log(a) if 0.0 < a < 1.0 else None
        r1 = (b1 + a * b0) / (1.0 - a) if 0.0 < a < 1.0 else None
        out.update({
            "r0_mohm": round(r0 * 1000, 2),
            "r0_25_mohm": round(s.r0_ewma * 1000, 2),
            "baseline_mohm": round(baseline * 1000, 2) if baseline else None,
            "ratio": round(ratio, 3) if ratio else None,
            "r1_mohm": round(r1 * 1000, 2) if r1 is not None else None,
            "tau_s": round(tau, 1) if tau is not None else None,
            "resid_mv": round(s.resid_ewma * 1000, 1),
            "heat_w": round(heat, 1),
            "t_ss_c": round(t_ss, 1),
            "eta_cutoff_s": round(eta) if eta is not None else None,
            "status": status,
            "changed": status != prev,
            "prev_status": prev,
        })
        return out


ALERT_TEXT = {
    "WATCH": {
        "en": "{vid}: battery resistance up {pct}% vs its own normal. Finish this drop, then go to the depot for a check.",
        "hi": "{vid}: बैटरी का रेज़िस्टेंस सामान्य से {pct}% ज़्यादा है। यह डिलीवरी पूरी करके डिपो पर जाँच कराएँ।",
    },
    "ALERT": {
        "en": "{vid}: pack is heating abnormally ({pct}% higher resistance). {eta_en} Slow down and head to the nearest swap station.",
        "hi": "{vid}: पैक असामान्य रूप से गर्म हो रहा है ({pct}% ज़्यादा रेज़िस्टेंस)। {eta_hi} धीरे चलें और नज़दीकी स्वैप स्टेशन जाएँ।",
    },
}


def driver_message(vid: str, state: dict) -> dict:
    """Deterministic, template-based driver alert (₹0 per alert, no model call)."""
    level = state["status"]
    t = ALERT_TEXT.get(level)
    if not t:
        return {}
    pct = round(((state.get("ratio") or 1.0) - 1.0) * 100)
    eta = state.get("eta_cutoff_s")
    if eta is not None:
        mins = max(1, round(eta / 60))
        eta_en = f"At this load it reaches the 55°C cut-off in about {mins} min."
        eta_hi = f"इसी लोड पर लगभग {mins} मिनट में 55°C कट-ऑफ़ आ जाएगा।"
    else:
        eta_en = "It is still below the 55°C cut-off, but heat is building with every trip."
        eta_hi = "अभी 55°C कट-ऑफ़ से नीचे है, पर हर ट्रिप में गर्मी बढ़ रही है।"
    return {k: v.format(vid=vid, pct=pct, eta_en=eta_en, eta_hi=eta_hi) for k, v in t.items()}
