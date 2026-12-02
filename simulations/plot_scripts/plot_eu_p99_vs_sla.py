#!/usr/bin/env python3
"""
EU static experiment — per-client P99 vs per-client SLA (the single §5.2 figure).

On EU, AggNet and SBS produce identical placements (P99 differs by <1 ms), so one set of three
bars — one per client — against each client's SLA line tells the whole story; a cost figure is
omitted because cost is identical across clients and schedulers. Values are the whole-run P99 from
the F-EU reports (si_A/si_B/si_C0).

Run: /home/opp_env/.venv/bin/python plot_eu_p99_vs_sla.py
"""
import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "../../src/configs/experiments/final/results/plots/eu_p99_vs_sla.png")

CLIENTS = ["Client A", "Client B", "Client C"]
P99 = [0.090, 0.091, 0.081]        # whole-run P99 (AggNet == SBS on EU)
SLA = [0.120, 0.160, 0.250]        # per-client SLA budget
COL = ["#3b76b0", "#4a9d47", "#c0392b"]


def main():
    fig, ax = plt.subplots(figsize=(7.0, 4.6))
    x = range(len(CLIENTS))
    bars = ax.bar(x, P99, width=0.5, color=COL, edgecolor="black", linewidth=0.6, zorder=3)

    for i, (p, s) in enumerate(zip(P99, SLA)):
        # per-client SLA budget as a dashed cap over that bar
        ax.hlines(s, i - 0.33, i + 0.33, color=COL[i], ls="--", lw=1.8, zorder=4)
        ax.annotate(f"SLA {s:.2f}s", (i + 0.34, s), color=COL[i], fontsize=9,
                    ha="left", va="center")
        ax.annotate(f"{p:.3f}s", (i, p), xytext=(0, 3), textcoords="offset points",
                    ha="center", va="bottom", fontsize=10)
        head = (s - p) / s * 100
        ax.annotate(f"{head:.0f}% headroom", (i, p / 2), color="white", fontsize=9,
                    ha="center", va="center", zorder=5)

    ax.set_xticks(list(x)); ax.set_xticklabels(CLIENTS, fontsize=11)
    ax.set_ylabel("End-to-end P99 latency (s)", fontsize=11)
    ax.set_ylim(0, 0.29)
    ax.set_title("EU: per-client P99 vs SLA (AggNet ≡ SBS; all clients pass)", fontsize=12)
    ax.grid(axis="y", alpha=0.25, zorder=0)
    # one legend entry explaining the dashed cap
    ax.plot([], [], ls="--", color="0.3", label="per-client SLA budget")
    ax.legend(loc="upper left", fontsize=9)
    fig.tight_layout()
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    fig.savefig(OUT, dpi=160, bbox_inches="tight")
    print("wrote", OUT)


if __name__ == "__main__":
    main()
