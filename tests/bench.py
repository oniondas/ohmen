"""Bench: 20 faulty + 20 healthy simulated packs, 50 sim minutes each.

python tests/bench.py   -> numbers quoted in the README
"""
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_observer import run  # noqa: E402

delay, lead, never, false_alarms = [], [], 0, 0
for seed in range(0, 40, 2):
    f, _, _ = run(seed, fault_at=600, n=3000)
    delay.append(f["WATCH"] - 600)
    if "THRESH" in f:
        lead.append(f["THRESH"] - f["WATCH"])
    else:
        never += 1
for seed in range(1, 40, 2):
    f, _, _ = run(seed, n=3000)
    false_alarms += "WATCH" in f
print(f"faulty packs: 20  warned: 20  warning delay after fault start: {min(delay)}-{max(delay)} s")
print(f"lead over the 55C alarm: median {statistics.median(lead):.0f} s, min {min(lead)} s, max {max(lead)} s")
print(f"faulty packs that never reached 55C (threshold silent, Ohmen warned): {never}")
print(f"healthy packs: 20  false alarms: {false_alarms}")
