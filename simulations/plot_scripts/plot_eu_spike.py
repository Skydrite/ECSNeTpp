#!/usr/bin/env python3
"""
EU controlled spike (§5.5.1): Client B P99 over time, online optimizer vs no-optimizer control.
Same AggNet placement and same 8x spike (10->80 ev/s at t=300) in both runs; the only difference is
whether the optimizer is enabled. The online run clears the spike with one SPLIT_LOAD at t=308; the
control's queue runs away.

Run: /home/opp_env/.venv/bin/python plot_eu_spike.py
"""
import os, json
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = os.path.dirname(os.path.abspath(__file__))
R = os.path.join(HERE, "../../src/configs/experiments/final/results/reports/")
OUT = os.path.join(HERE, "../../src/configs/experiments/final/results/plots/eu_spike_p99.png")

ONLINE = "20261017_144901_O-EU-Spike-AggNet"
CONTROL = "20261012_112740_O-EU-Spike-AggNet-Offline"
SLA = 0.160
SINK = "si_B"


def series(stem):
    rows = [json.loads(l) for l in open(R + stem + "_window_summary.jsonl") if l.strip()]
    t, p = [], []
    for r in rows:
        for s in r["sinks"]:
            if s["sink"] == SINK:
                t.append(r["sim_time_s"]); p.append(s["p99_s"])
    return t, p


def main():
    to, po = series(ONLINE)
    tc, pc = series(CONTROL)
    fig, ax = plt.subplots(figsize=(7.4, 4.6))
    ax.plot(tc, pc, color="#c0392b", lw=1.9, label="control (optimizer off)")
    ax.plot(to, po, color="#2c7fb8", lw=1.9, label="online (optimizer on)")
    ax.axhline(SLA, color="0.3", ls="--", lw=1.4, label=f"SLA {SLA:.2f} s")
    ax.axvline(300, color="#888", ls=":", lw=1.2)
    ax.annotate("spike ($t=300$)", (300, 0.95), xytext=(296, 0.95),
                textcoords=("data", "axes fraction"), ha="right", va="top", fontsize=8.5, color="#555")
    ax.axvline(308, color="#2c7fb8", ls=":", lw=1.2)
    ax.annotate("SPLIT_LOAD ($t=308$)", xy=(310, 0.195), xytext=(360, 0.165),
                textcoords="data", ha="left", va="center", fontsize=8.5, color="#2c7fb8",
                arrowprops=dict(arrowstyle="->", color="#2c7fb8", lw=1.0))
    ax.set_xlim(250, 380)
    ax.set_xlabel("simulation time (s)")
    ax.set_ylabel(f"{SINK} P99 end-to-end latency (s)")
    ax.grid(alpha=0.25)
    ax.legend(loc="upper left", fontsize=9)
    fig.tight_layout()
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    fig.savefig(OUT, dpi=160, bbox_inches="tight")
    print("wrote", OUT, "| control max p99 =", round(max(pc), 3), "| online max p99 =", round(max(po), 3))


if __name__ == "__main__":
    main()
