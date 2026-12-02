#!/usr/bin/env python3
"""
US Constrained-Capacity run — plots (mirrors plot_eu_constrained.py).

US specifics vs EU: (a) Client A sits on a far gateway (Chicago 26 ms) + heavy agg, so it is
chronically marginal (recovered P99 ~0.28, in the WARN band); (b) Client B has a LATE second
episode — a premature MERGE@1253 that re-breaches until a re-split@1273 — which gets its own zoom.

Figures (each a separate file, own legend):
  1. us_constrained_p99_timeline.png
  2. us_constrained_zoom_A.png        (si_A spike, 280-420 s)
  3. us_constrained_zoom_B.png        (si_B spike, 760-920 s)
  4. us_constrained_zoom_B_late.png   (si_B late MERGE/re-split, 1230-1300 s)   [US-specific]
  5. us_constrained_cumviol.png
  6. us_constrained_p99_vs_sla.png

Usage: /home/opp_env/.venv/bin/python plot_us_constrained.py [jsonl] [sca]
"""
import sys, os, json, statistics
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

DEFAULT_JSONL = os.path.join(os.path.dirname(__file__),
    "../../src/configs/experiments/final/results/reports/20261017_200654_O-US-Constrained_window_summary.jsonl")
DEFAULT_SCA = os.path.join(os.path.dirname(__file__), "../../simulations/results/O-US-Constrained-#0.sca")
OUTDIR = os.path.join(os.path.dirname(__file__), "../../src/configs/experiments/final/results/plots")
PREFIX = "us_constrained"
NET = "US"
SLA = 0.30                       # uniform across clients for US
STEADY_FROM = 1000.0
SPIKES = [300, 800]
ZOOMS = [(280, 420, "si_A", "A"), (760, 920, "si_B", "B"), (1230, 1300, "si_B", "B_late")]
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
    ax.axhline(SLA, color="black", ls="--", lw=1.0, alpha=0.7)
    ax.text(t[-1], SLA * 1.03, f"SLA {SLA:.2f} s", ha="right", fontsize=8)
    for sp in SPIKES:
        ax.axvline(sp, color="grey", ls=":", lw=1.0, alpha=0.6)
        ax.text(sp, ax.get_ylim()[1], f" spike@{sp}s", fontsize=7, color="grey", va="top")
    ax.set_yscale("log")
    mark_commands(ax, cmds, 0.9 * max(max(series[s]["p99"]) for s in SINKS))
    ax.set_xlabel("simulation time (s)"); ax.set_ylabel("P99 end-to-end latency (s, log)")
    ax.set_title(f"{NET} constrained: per-client P99 and optimizer commands over time")
    ax.set_xlim(0, t[-1]); ax.legend(loc="upper right"); ax.grid(alpha=0.25, which="both")
    fig.tight_layout(); out = os.path.join(OUTDIR, f"{PREFIX}_p99_timeline.png")
    fig.savefig(out, dpi=140); plt.close(fig); return out


def plot_zoom(t, series, cmds):
    outs = []
    for lo, hi, who, tag in ZOOMS:
        fig, ax = plt.subplots(figsize=(7, 4.8))
        for s in SINKS:
            ax.plot(t, series[s]["p99"], label=s, lw=1.6, **STYLE[s])
        ax.axhline(SLA, color="black", ls="--", lw=1.0, alpha=0.7)
        wmax = max((p for s in SINKS for tt, p in zip(t, series[s]["p99"]) if lo <= tt <= hi),
                   default=SLA)
        ax.set_xlim(lo, hi); ax.set_ylim(0, wmax * 1.18)  # scale to THIS window, not the whole run
        ax.text(hi, SLA * 1.04, f"SLA {SLA:.2f} s", ha="right", fontsize=8)
        mark_commands(ax, cmds, ax.get_ylim()[1] * 0.95, tlo=lo, thi=hi)
        label = {"A": "si_A spike", "B": "si_B spike",
                 "B_late": "si_B late MERGE/re-split"}.get(tag, who)
        ax.set_title(f"{NET} constrained: {label} -> command -> recovery")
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
    ax.axhline(SLA, color="black", ls="--", lw=1.2)
    ax.text(len(SINKS) - 0.5, SLA * 1.05, f"SLA {SLA:.2f} s", ha="right", fontsize=9)
    ax.set_yscale("log"); ax.set_xticks(list(x)); ax.set_xticklabels(SINKS)
    ax.set_ylabel("E2E P99 latency (s, log)")
    ax.set_title(f"{NET} constrained: per-client P99 vs SLA (online/SBS)")
    ax.legend(loc="upper right", fontsize=8); ax.grid(axis="y", alpha=0.25, which="both")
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
