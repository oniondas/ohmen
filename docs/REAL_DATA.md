# Real-data check: NASA random-walk 18650 cells

**What:** the unchanged Ohmen RLS estimator, fed 11.4 million real 1 Hz samples (V, I, T) from NASA Ames PCoE's *Randomized Battery Usage 2: Room Temperature Random Walk* dataset (cells RW3-RW6, B. Bole, C. Kulkarni, M. Daigle; US Government work). Each cell was cycled with random 0.5-4 A discharge steps until its capacity fell from ~1.9 Ah to ~1.1 Ah.

**How:** `python -I tools/replay_nasa.py <folder with RW*.mat> docs/nasa_replay.json`. No OCV curve is known for these cells, so the replay feeds sample-to-sample differences (dV, dI): the slow open-circuit drift cancels and the RLS adapts on each current step (`edge_only=True`, `lam=0.98`, `min_excitation_a=0.2`). The estimator never sees capacity or the check values below.

**Checked against two things it never sees:** (1) capacity from NASA's 2 A reference discharges every 50 cycles, and (2) a textbook 1-second step read, dV/dI at each rest-to-discharge edge.

| Cell | Samples | Capacity first → last (Ah) | Ohmen R0 first → last (mΩ) | 1-s step read (mΩ) | r(Ohmen, step read) | r(Ohmen, capacity) |
|---|---|---|---|---|---|---|
| RW3 | 3.01 M | 1.94 → 1.06 | 78 → 104 | 79 → 142 | 0.95 | −0.94 |
| RW4 | 2.75 M | 1.88 → 1.14 | 79 → 99 | 80 → 130 | 0.95 | −0.95 |
| RW5 | 2.86 M | 1.89 → 1.12 | 82 → 101 | 83 → 130 | 0.93 | −0.93 |
| RW6 | 1.76 M | 1.86 → 1.30 | 96 → 108 | 100 → 119 | 0.98 | −0.90 |

Cost: about 5.6 µs per message in plain Python on one CPU core.

![NASA replay](nasa_replay.png)

**Service-due line (new, `ohmen/ageing.py`).** Because the fast alarm is built for sudden faults, a second, slow line runs on per-period medians of the same in-stream R0: SERVICE when a period's median is 10% above the pack's own first two periods. On these cells it fires at:

| Cell | SERVICE at capacity | % of new capacity |
|---|---|---|
| RW3 | 1.67 Ah | 86% |
| RW4 | 1.59 Ah | 84% |
| RW5 | 1.68 Ah | 89% |
| RW6 | 1.30 Ah | 70% |

Three of four cells are flagged before the common 80% end-of-life mark; RW6, whose resistance rose least, only at 70%. The 1.10 line was picked on these same four cells, so it is in-sample: it needs checking on other cells before anyone trusts it.

**What this shows:** on real cells the in-stream estimate starts within 1-4% of the step read and tracks ageing closely (r 0.93-0.98).

**Limits, stated plainly:**
- Ohmen's R0 rises less than the 1-s read (+24-33% vs +50-79%). The 1-s read also includes fast charge-transfer polarisation, which grows faster with age than pure ohmic resistance. Ohmen separates the two.
- So the fast WATCH line (R0 × 1.30 of the pack's own baseline) is crossed only by RW3 at end of life, which is why the slow SERVICE line above exists. The fast alert is tuned for faults such as a failing weld or cell, which this dataset does not contain.
- These are single lab cells at room temperature, not vehicle packs. The thermal forecast is not exercised here.
- Two estimator fixes came out of this replay and are now in `ohmen/observer.py`: the covariance matrix is kept symmetric with a reset if it turns indefinite (it went indefinite after ~2 M real samples), and an `edge_only` excitation option for differenced input.
