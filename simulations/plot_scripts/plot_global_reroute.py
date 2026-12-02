#!/usr/bin/env python3
"""
GLOBAL geographic online run (starting from the AggNet plan): Client C P99 over time, showing the
live RE_ROUTE at t=19 (Tokyo->Singapore) that recovers C from breach to within SLA. No title
(caption supplied in LaTeX). Recovered level (~0.239 s) equals the static SBS placement value.

Run: /home/opp_env/.venv/bin/python plot_global_reroute.py
"""
import os, json, glob
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = os.path.dirname(os.path.abspath(__file__))
R = os.path.join(HERE, "../../src/configs/experiments/final/results/reports/")
OUT = os.path.join(HERE, "../../src/configs/experiments/final/results/plots/global_reroute_c.png")
SLA = 0.25
REROUTE_T = 19

stem = sorted(glob.glob(R + "*O-GLOBAL-AggNet_window_summary.jsonl"))[-1]
rows = [json.loads(l) for l in open(stem) if l.strip()]
t, p = [], []
for r in rows:
    for s in r["sinks"]:
        if s["sink"] == "si_C":
            t.append(r["sim_time_s"]); p.append(s["p99_s"])

fig, ax = plt.subplots(figsize=(7.4, 4.6))
ax.plot(t, p, color="#2c7fb8", lw=1.7, zorder=3, label="si_C window P99 latency")
ax.axvline(REROUTE_T, color="#2ca02c", ls="--", lw=1.6,
           label="RE_ROUTE agg_C @ t=19 s (Tokyo→Singapore)")
ax.axhline(SLA, color="#c0392b", ls="--", lw=1.4, label=f"Client C SLA = {SLA:.2f} s")
ax.set_xlim(0, 200)
ax.set_ylim(0, 0.45)
ax.set_xlabel("simulation time (s)")
ax.set_ylabel("si_C window P99 latency (s)")
ax.grid(alpha=0.25)
ax.legend(loc="upper right", fontsize=9)
fig.tight_layout()
os.makedirs(os.path.dirname(OUT), exist_ok=True)
fig.savefig(OUT, dpi=160, bbox_inches="tight")
print("wrote", OUT, "| from", os.path.basename(stem))
