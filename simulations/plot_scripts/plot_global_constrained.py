#!/usr/bin/env python3
"""
GLOBAL Constrained-Capacity run — plots (mirrors plot_eu/us_constrained.py).

GLOBAL specifics: (a) PER-CLIENT SLA (A/B = 0.30 s, C = 0.35 s) → per-client SLA markers;
(b) Client A is fixed by a RE_ROUTE (NY->Frankfurt hub) at t=12 (not a split) → zoom_A is the
early reroute, not the t=300 spike (which is invisible once A is on the hub); (c) Client B's split
onto a distant NY spare under-recovers (settles ~0.34 > 0.30); (d) Client C is a steady ~0.52 s
latency artifact (far Singapore gateway, SLA too tight), independent of the spikes.

Figures (separate files, own legend):
  1. global_constrained_p99_timeline.png
  2. global_constrained_zoom_A.png   (si_A early RE_ROUTE, 0-60 s)
  3. global_constrained_zoom_B.png   (si_B spike + adjustments, 780-1020 s)
  4. global_constrained_cumviol.png
  5. global_constrained_p99_vs_sla.png

Usage: /home/opp_env/.venv/bin/python plot_global_constrained.py [jsonl] [sca]
"""
import sys, os, json, statistics
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

DEFAULT_JSONL = os.path.join(os.path.dirname(__file__),
    "../../src/configs/experiments/final/results/reports/20261017_205141_O-GLOBAL-Constrained_window_summary.jsonl")
DEFAULT_SCA = os.path.join(os.path.dirname(__file__), "../../simulations/results/O-GLOBAL-Constrained-#0.sca")
OUTDIR = os.path.join(os.path.dirname(__file__), "../../src/configs/experiments/final/results/plots")
PREFIX = "global_constrained"
NET = "GLOBAL"
SLA = {"si_A": 0.30, "si_B": 0.30, "si_C": 0.35}   # per-client
SLA_LINES = [(0.30, "SLA A/B 0.30 s"), (0.35, "SLA C 0.35 s")]
STEADY_FROM = 1000.0
SPIKES = [300, 800]
ZOOMS = [(0, 60, "si_A", "A"), (780, 1020, "si_B", "B")]
SINKS = ["si_A", "si_B", "si_C"]
STYLE = {"si_A": dict(color="#1f77b4", ls="-"),
         "si_B": dict(color="#d62728", ls="--"),
         "si_C": dict(color="#2ca02c", ls=":")}
CMD_COLOR = {"SPLIT_LOAD": "#2ca02c", "MERGE_LOAD": "#ff7f0e", "RE_ROUTE": "#1f77b4"}


def load(path):
    rows = [json.loads(l) for l in open(path) if l.strip()]
    t = [r["sim_time_s"] for r in rows]
    series = {s: {"p99": [], "cum": []} for s in SINKS}
    for r in rows:
        bysink = {x["sink"]: x for x in r["sinks"]}
        for s in SINKS:
            series[s]["p99"].append(bysink[s]["p99_s"])
            series[s]["cum"].append(bysink[s]["total_sla_violations"])
    seen, cmds = set(), []
    for r in rows:
        for x in r["sinks"]:
            for c in x.get("recent_commands", []):
                k = (c.get("sim_time_s"), c.get("command"))
                if k not in seen:
                    seen.add(k)
                    p = (c.get("command") or "").split()
                    cmds.append(dict(t=c.get("sim_time_s"), type=c.get("type"),
                                     op=p[1] if len(p) > 1 else "", target=p[2] if len(p) > 2 else ""))
    cmds.sort(key=lambda d: d["t"])
    return t, series, cmds


def read_sca_p99(path):
    import re
    out = {}
    try:
        txt = open(path).read()
    except FileNotFoundError:
        return out
    for sink, key in [("si_A", "si_A0"), ("si_B", "si_B0"), ("si_C", "si_C0")]:
        m = re.search(r'scalar \S*' + key + r' e2eP99:last ([0-9.eE+-]+)', txt)
        if m:
            out[sink] = float(m.group(1))
    return out


def avg_p99(t, series):
    return {s: statistics.mean([p for tt, p in zip(t, series[s]["p99"]) if tt >= 30.0]) for s in SINKS}


def steady_p99(t, series):
    return {s: statistics.median([p for tt, p in zip(t, series[s]["p99"]) if tt >= STEADY_FROM]) for s in SINKS}


def draw_sla_lines(ax, xr):
    for lvl, lab in SLA_LINES:
        ax.axhline(lvl, color="black", ls="--", lw=0.9, alpha=0.6)
        ax.text(xr, lvl * 1.02, lab, ha="right", fontsize=7)


def mark_commands(ax, cmds, y, tlo=None, thi=None):
    for c in cmds:
        if tlo is not None and not (tlo <= c["t"] <= thi):
            continue
        col = CMD_COLOR.get(c["type"], "#555")
        ax.axvline(c["t"], color=col, ls="-", lw=1.2, alpha=0.8)
        lbl = (f'{c["type"].split("_")[0]}\n{c["op"]}→{c["target"]}' if c["type"] != "RE_ROUTE"
               else f'RE_ROUTE\n{c["op"]}')
        ax.text(c["t"], y, f'{lbl}\n@{int(c["t"])}s', rotation=90, va="top", ha="right",
                fontsize=6.5, color=col)


def plot_timeline(t, series, cmds):
    fig, ax = plt.subplots(figsize=(13, 5.2))
    for s in SINKS:
        ax.plot(t, series[s]["p99"], label=s, lw=1.6, **STYLE[s])
    draw_sla_lines(ax, t[-1])
    for sp in SPIKES:
        ax.axvline(sp, color="grey", ls=":", lw=1.0, alpha=0.6)
        ax.text(sp, ax.get_ylim()[1], f" spike@{sp}s", fontsize=7, color="grey", va="top")
    ax.set_yscale("log")
    mark_commands(ax, cmds, 0.9 * max(max(series[s]["p99"]) for s in SINKS))
    ax.set_xlabel("simulation time (s)"); ax.set_ylabel("P99 end-to-end latency (s, log)")
    ax.set_title(f"{NET} constrained: per-client P99 and optimizer commands over time")
    ax.set_xlim(0, t[-1]); ax.legend(loc="center right"); ax.grid(alpha=0.25, which="both")
    fig.tight_layout(); out = os.path.join(OUTDIR, f"{PREFIX}_p99_timeline.png")
    fig.savefig(out, dpi=140); plt.close(fig); return out


def plot_zoom(t, series, cmds):
    outs = []
    for lo, hi, who, tag in ZOOMS:
        fig, ax = plt.subplots(figsize=(7, 4.8))
        for s in SINKS:
            ax.plot(t, series[s]["p99"], label=s, lw=1.6, **STYLE[s])
        wmax = max((p for s in SINKS for tt, p in zip(t, series[s]["p99"]) if lo <= tt <= hi),
                   default=0.6)
        ax.set_xlim(lo, hi); ax.set_ylim(0, wmax * 1.18)
        draw_sla_lines(ax, hi)
        mark_commands(ax, cmds, ax.get_ylim()[1] * 0.95, tlo=lo, thi=hi)
        label = {"A": "si_A early RE_ROUTE (NY→Frankfurt hub)",
                 "B": "si_B spike + splits (settles > SLA)"}.get(tag, who)
        ax.set_title(f"{NET} constrained: {label}")
        ax.set_xlabel("simulation time (s)"); ax.set_ylabel("P99 (s)")
        ax.grid(alpha=0.25); ax.legend(loc="upper right", fontsize=8)
        fig.tight_layout(); out = os.path.join(OUTDIR, f"{PREFIX}_zoom_{tag}.png")
        fig.savefig(out, dpi=140); plt.close(fig); outs.append(out)
    return outs


def plot_cumviol(t, series, cmds):
    fig, ax = plt.subplots(figsize=(13, 4.6))
    for s in SINKS:
        ax.step(t, series[s]["cum"], where="post", label=s, lw=1.8, **STYLE[s])
    for sp in SPIKES:
        ax.axvline(sp, color="grey", ls=":", lw=1.0, alpha=0.6)
    for c in cmds:
        ax.axvline(c["t"], color=CMD_COLOR.get(c["type"], "#555"), ls="-", lw=0.8, alpha=0.5)
    ax.set_xlabel("simulation time (s)"); ax.set_ylabel("cumulative SLA violations")
    ax.set_title(f"{NET} constrained: cumulative violations per client")
    ax.set_xlim(0, t[-1]); ax.legend(loc="center right"); ax.grid(alpha=0.25)
    fig.tight_layout(); out = os.path.join(OUTDIR, f"{PREFIX}_cumviol.png")
    fig.savefig(out, dpi=140); plt.close(fig); return out


def plot_p99_vs_sla(t, series, sca_p99):
    fig, ax = plt.subplots(figsize=(9, 5))
    avg = avg_p99(t, series); steady = steady_p99(t, series)
    x = range(len(SINKS)); w = 0.27
    defs = [("P99 whole-run (incl. spike transient)", "#d62728", [sca_p99.get(s, float("nan")) for s in SINKS]),
            ("P99 time-averaged (mean per-window)", "#ff7f0e", [avg[s] for s in SINKS]),
            ("P99 recovered (steady, t≥1000 s)", "#2ca02c", [steady[s] for s in SINKS])]
    for (lbl, col, vals), off in zip(defs, [-w, 0, w]):
        bars = ax.bar([i + off for i in x], vals, w, label=lbl, color=col)
        for r in bars:
            h = r.get_height()
            ax.annotate(f"{h:.3f}", (r.get_x() + r.get_width() / 2, h), textcoords="offset points",
                        xytext=(0, 3), ha="center", fontsize=7.5)
    for i, s in enumerate(SINKS):           # per-client SLA markers
        ax.plot([i - 0.45, i + 0.45], [SLA[s], SLA[s]], color="black", ls="--", lw=1.5)
        ax.text(i, SLA[s] * 1.07, f"SLA {SLA[s]:.2f}", ha="center", fontsize=8)
    ax.set_yscale("log"); ax.set_xticks(list(x)); ax.set_xticklabels(SINKS)
    ax.set_ylabel("E2E P99 latency (s, log)")
    ax.set_title(f"{NET} constrained: per-client P99 vs SLA (online/SBS)")
    ax.legend(loc="upper left", fontsize=8); ax.grid(axis="y", alpha=0.25, which="both")
    fig.tight_layout(); out = os.path.join(OUTDIR, f"{PREFIX}_p99_vs_sla.png")
    fig.savefig(out, dpi=140); plt.close(fig); return out


def main():
    jsonl = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_JSONL
    sca = sys.argv[2] if len(sys.argv) > 2 else DEFAULT_SCA
    os.makedirs(OUTDIR, exist_ok=True)
    t, series, cmds = load(jsonl)
    sca_p99 = read_sca_p99(sca)
    print(f"loaded {len(t)} windows, {len(cmds)} commands; sca P99 {sca_p99}")
    outs = ([plot_timeline(t, series, cmds)] + plot_zoom(t, series, cmds)
            + [plot_cumviol(t, series, cmds), plot_p99_vs_sla(t, series, sca_p99)])
    for f in outs:
        print("wrote", f)


if __name__ == "__main__":
    main()
