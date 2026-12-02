#!/usr/bin/env python3
"""
GLOBAL constrained-capacity run — one clean per-client P99 timeline telling the three stories:
Client A fixed by an early RE_ROUTE (NY->Frankfurt hub), Client B under-recovers after its spike
(split lands on a distant NY spare, settles > SLA), Client C is a flat latency artifact (far
Singapore gateway, SLA too tight). Verdicts live in the legend; only the key events are marked.
No title (LaTeX caption supplied).

Run: /home/opp_env/.venv/bin/python plot_global_constrained_story.py
"""
import os, json, statistics
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = os.path.dirname(os.path.abspath(__file__))
JSONL = os.path.join(HERE, "../../src/configs/experiments/final/results/reports/"
                     "20261017_205141_O-GLOBAL-Constrained_window_summary.jsonl")
OUT = os.path.join(HERE, "../../src/configs/experiments/final/results/plots/global_constrained_story.png")

rows = [json.loads(l) for l in open(JSONL) if l.strip()]
t = [r["sim_time_s"] for r in rows]
P = {s: [next(x for x in r["sinks"] if x["sink"] == s)["p99_s"] for r in rows]
     for s in ["si_A", "si_B", "si_C"]}
st = {s: statistics.median([p for tt, p in zip(t, P[s]) if tt >= 1000]) for s in P}

LAB = {"si_A": f"Client A — fixed by RE_ROUTE (pass, {st['si_A']:.2f} s)",
       "si_B": f"Client B — under-recovers (fail, {st['si_B']:.2f} s)",
       "si_C": f"Client C — latency artifact (fail, {st['si_C']:.2f} s)"}
STY = {"si_A": dict(color="#1f77b4", ls="-"),
       "si_B": dict(color="#d62728", ls="-"),
       "si_C": dict(color="#2ca02c", ls="-")}

fig, ax = plt.subplots(figsize=(9.2, 5.0))
for s in ["si_A", "si_B", "si_C"]:
    ax.plot(t, P[s], lw=1.6, label=LAB[s], **STY[s])
ax.set_yscale("log")

# SLA lines
ax.axhline(0.30, color="black", ls="--", lw=0.9, alpha=0.6)
ax.text(1498, 0.305, "SLA A/B 0.30 s", ha="right", va="bottom", fontsize=7.5)
ax.axhline(0.35, color="grey", ls="--", lw=0.9, alpha=0.6)
ax.text(1498, 0.355, "SLA C 0.35 s", ha="right", va="bottom", fontsize=7.5)

# key events
ax.axvline(12, color="#1f77b4", lw=1.3)
ax.annotate("RE_ROUTE agg_A @12 s\n(NY→Frankfurt hub)", xy=(12, 0.07), xytext=(120, 0.052),
            fontsize=8, color="#1f77b4", va="center",
            arrowprops=dict(arrowstyle="->", color="#1f77b4", lw=0.9))
for sp in (300, 800):
    ax.axvline(sp, color="grey", ls=":", lw=1.0, alpha=0.7)
ax.text(292, 1.9, "spike A @300 s\n(non-event: A on hub)", fontsize=7.5, color="grey",
        ha="right", va="top")
# Client-B command cluster (thin lines, one grouped label at the spike)
for ct in [803, 868, 888, 988]:
    ax.axvline(ct, color="#d62728", ls="-", lw=0.7, alpha=0.4)
ax.text(895, 0.048, "B spike @800 s → SPLIT×2, MERGE, re-SPLIT (803–988 s)",
        fontsize=7.5, color="#d62728", ha="center", va="bottom")

ax.set_xlim(0, 1500)
ax.set_ylim(0.045, 3.0)
ax.set_xlabel("simulation time (s)")
ax.set_ylabel("P99 end-to-end latency (s, log scale)")
ax.grid(alpha=0.25, which="both")
ax.legend(loc="upper center", fontsize=8.5, ncol=1, framealpha=0.9)
fig.tight_layout()
os.makedirs(os.path.dirname(OUT), exist_ok=True)
fig.savefig(OUT, dpi=160, bbox_inches="tight")
print("wrote", OUT, "| steady", {k: round(v, 3) for k, v in st.items()})
