#!/usr/bin/env python3
"""
EU Constrained-Capacity run — plots.

Reads the EU window_summary.jsonl and produces three PNGs that let a reader line up each optimizer
command with its effect on P99:

  1. eu_constrained_p99_timeline.png  — P99 of si_A/si_B/si_C vs time (log y), SLA line, spike markers,
                                        and a vertical marker + label for every optimizer command.
  2. eu_constrained_zoom.png          — two panels zoomed on each spike (A: 280-420s, B: 760-920s),
                                        linear y, with command markers and the breach region shaded.
  3. eu_constrained_cumviol.png       — cumulative SLA violations per client over time (step).

Usage:
    python3 plot_eu_constrained.py [path/to/EU_window_summary.jsonl]
(Run with a Python that has matplotlib — e.g. your plotting venv, same as plot_final_analysis.py.)
"""
import sys, os, json
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

DEFAULT_JSONL = os.path.join(
    os.path.dirname(__file__),
    "../../src/configs/experiments/final/results/reports/20261017_190316_O-EU-Constrained_window_summary.jsonl",
)
DEFAULT_SCA = os.path.join(
    os.path.dirname(__file__), "../../simulations/results/O-EU-Constrained-#0.sca")
OUTDIR = os.path.join(os.path.dirname(__file__), "../../src/configs/experiments/final/results/plots")
SLA = 0.30
STEADY_FROM = 1000.0  # all clients fully recovered by t=1000s → steady-state window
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
    # commands: dedup by (issue_time, command string)
    seen, cmds = set(), []
    for r in rows:
        for x in r["sinks"]:
            for c in x.get("recent_commands", []):
                k = (c.get("sim_time_s"), c.get("command"))
                if k not in seen:
                    seen.add(k)
                    parts = (c.get("command") or "").split()
                    cmds.append(dict(t=c.get("sim_time_s"), type=c.get("type"),
                                     op=parts[1] if len(parts) > 1 else "",
                                     target=parts[2] if len(parts) > 2 else "",
                                     sink=x["sink"]))
    cmds.sort(key=lambda d: d["t"])
    return t, series, cmds


def mark_commands(ax, cmds, y_for_label, tlo=None, thi=None):
    for c in cmds:
        if tlo is not None and not (tlo <= c["t"] <= thi):
            continue
        col = CMD_COLOR.get(c["type"], "#555555")
        ax.axvline(c["t"], color=col, ls="-", lw=1.2, alpha=0.8, zorder=1)
        lbl = f'{c["type"].split("_")[0]}\n{c["op"]}→{c["target"]}' if c["type"] != "RE_ROUTE" \
              else f'RE_ROUTE\n{c["op"]}'
        ax.text(c["t"], y_for_label, f'{lbl}\n@{int(c["t"])}s', rotation=90,
                va="top", ha="right", fontsize=6.5, color=col)


def plot_timeline(t, series, cmds):
    fig, ax = plt.subplots(figsize=(13, 5.2))
    for s in SINKS:
        ax.plot(t, series[s]["p99"], label=s, lw=1.6, **STYLE[s])
    ax.axhline(SLA, color="black", ls="--", lw=1.0, alpha=0.7)
    ax.text(t[-1], SLA * 1.03, "SLA 0.30 s", ha="right", fontsize=8)
    for sp in (300, 800):
        ax.axvline(sp, color="grey", ls=":", lw=1.0, alpha=0.6)
        ax.text(sp, ax.get_ylim()[1], f" spike@{sp}s", fontsize=7, color="grey", va="top")
    ax.set_yscale("log")
    mark_commands(ax, cmds, y_for_label=0.9 * max(max(series[s]["p99"]) for s in SINKS))
    ax.set_xlabel("simulation time (s)"); ax.set_ylabel("P99 end-to-end latency (s, log)")
    ax.set_title("EU constrained: per-client P99 and optimizer commands over time")
    ax.set_xlim(0, t[-1]); ax.legend(loc="upper right"); ax.grid(alpha=0.25, which="both")
    fig.tight_layout(); out = os.path.join(OUTDIR, "eu_constrained_p99_timeline.png")
    fig.savefig(out, dpi=140); plt.close(fig); return out


def plot_zoom(t, series, cmds):
    """One standalone figure per spike (separate files, each with its own legend)."""
    outs = []
    for lo, hi, who in [(280, 420, "si_A"), (760, 920, "si_B")]:
        fig, ax = plt.subplots(figsize=(7, 4.8))
        for s in SINKS:
            ax.plot(t, series[s]["p99"], label=s, lw=1.6, **STYLE[s])
        ax.axhline(SLA, color="black", ls="--", lw=1.0, alpha=0.7)
        ax.set_xlim(lo, hi); ax.set_ylim(0, None)
        ax.text(hi, SLA * 1.04, "SLA 0.30 s", ha="right", fontsize=8)
        mark_commands(ax, cmds, y_for_label=ax.get_ylim()[1] * 0.95, tlo=lo, thi=hi)
        ax.set_title(f"EU constrained: {who} spike -> command -> recovery")
        ax.set_xlabel("simulation time (s)"); ax.set_ylabel("P99 (s)")
        ax.grid(alpha=0.25); ax.legend(loc="upper right", fontsize=8)
        fig.tight_layout()
        tag = who.split("_")[1]  # A or B
        out = os.path.join(OUTDIR, f"eu_constrained_zoom_{tag}.png")
        fig.savefig(out, dpi=140); plt.close(fig); outs.append(out)
    return outs


def read_sca_p99(path):
    """Whole-run per-sink E2E P99 from the .sca (e2eP99:last scalar)."""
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


def steady_p99(t, series):
    """Representative recovered P99 = median of per-window P99 for t >= STEADY_FROM."""
    import statistics
    out = {}
    for s in SINKS:
        vals = [p for tt, p in zip(t, series[s]["p99"]) if tt >= STEADY_FROM]
        out[s] = statistics.median(vals) if vals else float("nan")
    return out


def avg_p99(t, series):
    """Time-averaged P99 = mean of the per-window P99 (post-warmup, t >= 30 s)."""
    out = {}
    for s in SINKS:
        vals = [p for tt, p in zip(t, series[s]["p99"]) if tt >= 30.0]
        out[s] = sum(vals) / len(vals) if vals else float("nan")
    return out


def plot_p99_vs_sla(t, series, sca_p99):
    """Per-client P99 vs SLA (EU, SBS/online only): whole-run P99 (incl. spike transient),
    time-averaged P99, and recovered steady-state P99, against the SLA line."""
    fig, ax = plt.subplots(figsize=(9, 5))
    avg = avg_p99(t, series); steady = steady_p99(t, series)
    x = range(len(SINKS)); w = 0.27
    series_defs = [
        ("P99 whole-run (incl. spike transient)", "#d62728", [sca_p99.get(s, float("nan")) for s in SINKS]),
        ("P99 time-averaged (mean per-window)", "#ff7f0e", [avg[s] for s in SINKS]),
        ("P99 recovered (steady, t≥1000 s)", "#2ca02c", [steady[s] for s in SINKS]),
    ]
    offs = [-w, 0, w]
    for (lbl, col, vals), off in zip(series_defs, offs):
        bars = ax.bar([i + off for i in x], vals, w, label=lbl, color=col)
        for r in bars:
            h = r.get_height()
            ax.annotate(f"{h:.3f}", (r.get_x() + r.get_width() / 2, h),
                        textcoords="offset points", xytext=(0, 3), ha="center", fontsize=7.5)
    ax.axhline(SLA, color="black", ls="--", lw=1.2)
    ax.text(len(SINKS) - 0.5, SLA * 1.05, "SLA 0.30 s", ha="right", fontsize=9)
    ax.set_yscale("log")
    ax.set_xticks(list(x)); ax.set_xticklabels(SINKS)
    ax.set_ylabel("E2E P99 latency (s, log)")
    ax.set_title("EU constrained: per-client P99 vs SLA (online/SBS)")
    ax.legend(loc="upper right", fontsize=8); ax.grid(axis="y", alpha=0.25, which="both")
    fig.tight_layout(); out = os.path.join(OUTDIR, "eu_constrained_p99_vs_sla.png")
    fig.savefig(out, dpi=140); plt.close(fig); return out


def plot_cumviol(t, series, cmds):
    fig, ax = plt.subplots(figsize=(13, 4.6))
    for s in SINKS:
        ax.step(t, series[s]["cum"], where="post", label=s, lw=1.8, **STYLE[s])
    for sp in (300, 800):
        ax.axvline(sp, color="grey", ls=":", lw=1.0, alpha=0.6)
    for c in cmds:
        ax.axvline(c["t"], color=CMD_COLOR.get(c["type"], "#555"), ls="-", lw=0.8, alpha=0.5)
    ax.set_xlabel("simulation time (s)"); ax.set_ylabel("cumulative SLA violations")
    ax.set_title("EU constrained: cumulative violations per client (accrue during breach, then flat)")
    ax.set_xlim(0, t[-1]); ax.legend(loc="center right"); ax.grid(alpha=0.25)
    fig.tight_layout(); out = os.path.join(OUTDIR, "eu_constrained_cumviol.png")
    fig.savefig(out, dpi=140); plt.close(fig); return out


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_JSONL
    os.makedirs(OUTDIR, exist_ok=True)
    t, series, cmds = load(path)
    sca_p99 = read_sca_p99(sys.argv[2] if len(sys.argv) > 2 else DEFAULT_SCA)
    print(f"loaded {len(t)} windows, {len(cmds)} commands from {os.path.basename(path)}; "
          f"sca P99 {sca_p99}")
    outs = ([plot_timeline(t, series, cmds)] + plot_zoom(t, series, cmds)
            + [plot_cumviol(t, series, cmds), plot_p99_vs_sla(t, series, sca_p99)])
    for f in outs:
        print("wrote", f)


if __name__ == "__main__":
    main()
