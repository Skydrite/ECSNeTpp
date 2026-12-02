#!/usr/bin/env python3
"""Generate the final-set analysis plots (RQ1 feasibility, RQ2 cost-vs-P99, GLOBAL rescue).
Data is the measured 1500s offline runs + the 300s EU selectivity sweep (hard-coded from reports).
Output -> src/configs/experiments/final/results/plots/*.png
"""
import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

OUT = os.path.join(os.path.dirname(__file__),
                   "../../src/configs/experiments/final/results/plots")
os.makedirs(OUT, exist_ok=True)

SLA = {"A": 0.12, "B": 0.16, "C": 0.25}
C = {"A": "#4C78A8", "B": "#59A14F", "C": "#E15759"}

# ---- measured per-client P99 (s), 1500s ----
aggnet = {"EU": {"A": 0.090, "B": 0.091, "C": 0.081},
          "US": {"A": 0.126, "B": 0.109, "C": 0.080},
          "GLOBAL": {"A": 0.158, "B": 0.082, "C": 0.298}}
opt =    {"EU": {"A": 0.090, "B": 0.091, "C": 0.081},
          "US": {"A": 0.126, "B": 0.108, "C": 0.080},
          "GLOBAL": {"A": 0.159, "B": 0.083, "C": 0.240}}

# ============ Plot 1: RQ1 — AggNet per-client P99 across networks, with SLA lines ============
nets = ["EU", "US", "GLOBAL"]
clients = ["A", "B", "C"]
x = np.arange(len(nets)); w = 0.25
def make_feasibility(data, strategy, fname):
    fig, ax = plt.subplots(figsize=(8, 4.5))
    for i, cl in enumerate(clients):
        vals = [data[n][cl] for n in nets]
        bars = ax.bar(x + (i-1)*w, vals, w, label=f"Client {cl} (SLA {SLA[cl]}s)", color=C[cl])
        for b, v in zip(bars, vals):
            ax.text(b.get_x()+b.get_width()/2, v+0.004, f"{v:.3f}", ha="center", fontsize=7)
        ax.hlines(SLA[cl], -0.5, len(nets)-0.5, colors=C[cl], linestyles="--", lw=1, alpha=0.7)
    ax.set_xticks(x); ax.set_xticklabels(nets)
    ax.set_ylabel("E2E P99 latency (s)")
    ax.set_title(f"RQ1 — {strategy} SLA feasibility across geographies\n"
                 "(dashed = per-client SLA; bar above its line = breach)")
    ax.legend(fontsize=8); ax.set_ylim(0, 0.34); ax.grid(axis="y", alpha=0.3)
    fig.tight_layout(); fig.savefig(os.path.join(OUT, fname), dpi=140); plt.close(fig)

make_feasibility(aggnet, "AggNet", "rq1_sla_feasibility_aggnet.png")
make_feasibility(opt,    "SBS",    "rq1_sla_feasibility_sbs.png")

# ============ Plot 2: RQ2 — cost vs P99 tradeoff (EU selectivity sweep) ============
sel = ["1.0", "0.5", "0.2"]
cost = [0.004319, 0.002159, 0.000863]
p99 = [0.099, 0.089, 0.287]
fig, ax = plt.subplots(figsize=(7, 4.5))
ax.plot(cost, p99, "-o", color="#555")
for s, cx, py in zip(sel, cost, p99):
    ax.annotate(f"sel {s}", (cx, py), textcoords="offset points", xytext=(8, 6), fontsize=9)
ax.scatter([cost[1]], [p99[1]], s=180, facecolors="none", edgecolors="#E15759", lw=2, label="sweet spot (sel 0.5)")
ax.set_xlabel("Total WAN link cost (USD)")
ax.set_ylabel("E2E P99 latency (s)")
ax.set_title("RQ2 — Cost vs latency tradeoff of aggregation (EU)\nmore aggregation ← lower cost, but window-wait raises P99")
ax.legend(fontsize=8); ax.grid(alpha=0.3)
fig.tight_layout(); fig.savefig(os.path.join(OUT, "rq2_cost_vs_p99.png"), dpi=140); plt.close(fig)

# ============ Plot 3: GLOBAL rescue — Client C, AggNet (Tokyo) vs OPT (Singapore) ============
fig, ax = plt.subplots(figsize=(6, 4.5))
labels = ["AggNet\n(agg_C → Tokyo 109ms)", "OPT\n(agg_C → Singapore 79ms)"]
vals = [aggnet["GLOBAL"]["C"], opt["GLOBAL"]["C"]]
cols = ["#E15759", "#59A14F"]
bars = ax.bar(labels, vals, color=cols, width=0.55)
for b, v in zip(bars, vals):
    ax.text(b.get_x()+b.get_width()/2, v+0.005, f"{v:.3f}s", ha="center", fontsize=11, fontweight="bold")
ax.hlines(SLA["C"], -0.5, 1.5, colors="#333", linestyles="--", lw=1.5, label=f"Client C SLA = {SLA['C']}s")
ax.text(1.46, SLA["C"]+0.004, "SLA", ha="right", fontsize=9)
ax.set_ylabel("E2E P99 latency (s)")
ax.set_title("GLOBAL Client C — the optimizer's win\nsame WAN cost ($0.01083); OPT meets the SLA AggNet cannot")
ax.set_ylim(0, 0.34); ax.legend(fontsize=9); ax.grid(axis="y", alpha=0.3)
fig.tight_layout(); fig.savefig(os.path.join(OUT, "rq2_global_rescue.png"), dpi=140); plt.close(fig)

# ============ Plot 4: RQ1 EXTENT — feasibility matrix (clients x networks) ============
# Category per cell: 0 = feasible under both, 1 = feasible only with SBS, 2 = infeasible under both.
fig, ax = plt.subplots(figsize=(7.5, 4.2))
cat_colors = {0: "#A6D96A", 1: "#FDAE61", 2: "#F46D43"}
grid = np.zeros((len(clients), len(nets)))
for r, cl in enumerate(clients):
    for c, n in enumerate(nets):
        a, o = aggnet[n][cl], opt[n][cl]
        if a <= SLA[cl] and o <= SLA[cl]:
            cat = 0
        elif o <= SLA[cl] < a:
            cat = 1
        else:
            cat = 2
        grid[r, c] = cat
        ax.add_patch(plt.Rectangle((c, len(clients)-1-r), 1, 1, color=cat_colors[cat], ec="white", lw=2))
        best = min(a, o)
        budget = 100*best/SLA[cl]
        txt = f"P99 {best:.3f}s\n{budget:.0f}% of SLA"
        if cat == 1: txt += "\n(SBS only)"
        if cat == 2: txt += "\nINFEASIBLE"
        ax.text(c+0.5, len(clients)-1-r+0.5, txt, ha="center", va="center", fontsize=8)
ax.set_xlim(0, len(nets)); ax.set_ylim(0, len(clients))
ax.set_xticks([c+0.5 for c in range(len(nets))]); ax.set_xticklabels(nets)
ax.set_yticks([len(clients)-1-r+0.5 for r in range(len(clients))])
ax.set_yticklabels([f"Client {cl}\n(SLA {SLA[cl]}s)" for cl in clients])
ax.set_xticks([], minor=True); ax.tick_params(length=0)
from matplotlib.patches import Patch
ax.legend(handles=[Patch(color=cat_colors[0], label="feasible (both strategies)"),
                   Patch(color=cat_colors[1], label="feasible only with SBS"),
                   Patch(color=cat_colors[2], label="infeasible (any placement)")],
          loc="upper center", bbox_to_anchor=(0.5, -0.08), ncol=3, fontsize=8, frameon=False)
ax.set_title("RQ1 EXTENT — of 9 client-SLAs: 6 feasible by both, 1 only via SBS, 2 infeasible")
fig.tight_layout(); fig.savefig(os.path.join(OUT, "rq1_extent_matrix.png"), dpi=140, bbox_inches="tight"); plt.close(fig)

# ============ Plot 5: RQ2 — WAN cost varies with AGGREGATION, not strategy (EU sweep) ============
fig, ax = plt.subplots(figsize=(7, 4.3))
labels = ["no aggregation\n(sel 1.0)", "moderate\n(sel 0.5)", "aggressive\n(sel 0.2)"]
bars = ax.bar(labels, cost, color=["#9E9E9E", "#4C78A8", "#2C5F8A"], width=0.6)
for b, v in zip(bars, cost):
    ax.text(b.get_x()+b.get_width()/2, v+6e-5, f"${v:.5f}", ha="center", fontsize=9, fontweight="bold")
ax.annotate("", xy=(2, cost[2]+2e-4), xytext=(0, cost[0]+2e-4),
            arrowprops=dict(arrowstyle="->", color="#333"))
ax.text(1, cost[0]+2.6e-4, "5x cost swing", ha="center", fontsize=9, color="#333")
ax.set_ylabel("Total WAN link cost (USD)")
ax.set_title("RQ2 — WAN cost is set by the AGGREGATION decision, not the strategy\n"
             "(AggNet = SBS at any fixed selectivity; cost moves 5x across selectivity)")
ax.grid(axis="y", alpha=0.3)
fig.tight_layout(); fig.savefig(os.path.join(OUT, "rq2_cost_variation.png"), dpi=140); plt.close(fig)

# ============ Plot 6: AggNet vs SBS — full E2E latency metrics (aggregate, per network) ============
# aggregate E2E (mean, p99, max) per network per strategy
agg_m = {"EU":     {"AggNet": (0.0747, 0.0875, 0.1088), "SBS": (0.0747, 0.0873, 0.1057)},
         "US":     {"AggNet": (0.0927, 0.1047, 0.1433), "SBS": (0.0927, 0.1048, 0.1429)},
         "GLOBAL": {"AggNet": (0.1671, 0.1794, 0.3051), "SBS": (0.1484, 0.1607, 0.2495)}}
metrics = ["E2E mean", "E2E P99", "E2E max"]
fig, axes = plt.subplots(1, 3, figsize=(11, 4), sharey=True)
for ax, n in zip(axes, nets):
    xm = np.arange(len(metrics)); bw = 0.38
    a = agg_m[n]["AggNet"]; s = agg_m[n]["SBS"]
    ax.bar(xm-bw/2, a, bw, label="AggNet", color="#E15759")
    ax.bar(xm+bw/2, s, bw, label="SBS", color="#59A14F")
    for i,(av,sv) in enumerate(zip(a,s)):
        ax.text(i-bw/2, av+0.004, f"{av:.3f}", ha="center", fontsize=7)
        ax.text(i+bw/2, sv+0.004, f"{sv:.3f}", ha="center", fontsize=7)
    ax.set_xticks(xm); ax.set_xticklabels(metrics, fontsize=8)
    ax.set_title(n); ax.grid(axis="y", alpha=0.3)
axes[0].set_ylabel("E2E latency (s)"); axes[0].legend(fontsize=8)
fig.suptitle("AggNet vs SBS — end-to-end latency (aggregate): identical on EU/US, SBS lower on GLOBAL (same cost & throughput)")
fig.tight_layout(); fig.savefig(os.path.join(OUT, "cmp_e2e_latency_metrics.png"), dpi=140); plt.close(fig)

print("Wrote plots to", os.path.abspath(OUT))
for p in ["rq1_sla_feasibility_aggnet.png", "rq1_sla_feasibility_sbs.png", "rq1_extent_matrix.png",
          "rq2_cost_vs_p99.png", "rq2_global_rescue.png", "rq2_cost_variation.png",
          "cmp_e2e_latency_metrics.png"]:
    print("  -", p)
