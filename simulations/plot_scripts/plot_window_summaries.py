#!/usr/bin/env python3
"""
plot_window_summaries.py
Spec-driven plotter for SLAG *_window_summary.jsonl files.

Instead of one hard-coded function per experiment, this reads a small JSON
"spec" that lists the runs to load (file + label + colour) and the plots to
produce. Every plot type is generic — it does not care which experiment the
data came from.

Usage:
    python plot_window_summaries.py --spec <spec.json>

See plot_window_summaries.md for the spec schema, colour palette, and the
plot-type reference.
"""

import argparse
import json
import os
import sys
from statistics import median

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as ticker

# ── Style ────────────────────────────────────────────────────────────────────
plt.rcParams.update({
    "figure.facecolor": "white",
    "axes.grid": True,
    "grid.alpha": 0.3,
    "font.size": 10,
})

NAMED_COLORS = {
    "red":    "#E53935", "orange": "#FB8C00", "green":  "#43A047",
    "blue":   "#1E88E5", "purple": "#8E24AA", "indigo": "#3949AB",
    "teal":   "#00897B", "grey":   "#78909C", "brown":  "#6D4C41",
    "pink":   "#D81B60", "cyan":   "#00ACC1", "amber":  "#FFB300",
}
# Auto-colour when a run omits "color".
DEFAULT_BY_LABEL = {"AGG": "red", "SAFA": "orange", "OPT": "green", "HOLD": "grey"}
PALETTE_ROTATION = ["blue", "purple", "teal", "brown", "pink", "cyan", "indigo", "amber"]

COMMAND_COLORS = {
    "RE_ROUTE":   "#1565C0",   # blue
    "SPLIT_LOAD": "#6A1B9A",   # purple
    "MERGE_LOAD": "#00695C",   # teal
}
DRAW_COMMANDS = set(COMMAND_COLORS)      # HOLD (and anything else) is never drawn

STATUS_COLORS = {"OK": "#43A047", "WARN": "#FB8C00", "BREACH": "#E53935"}

SLA_COLOR  = "#B71C1C"   # dark red  — SLA / breach line
WARN_COLOR = "#E65100"   # dark orange — warn line
MARKERS    = ["o", "s", "^", "D", "v", "P", "*", "X"]
DPI        = 200


# ── Colour resolution ────────────────────────────────────────────────────────

def resolve_color(label: str, color, idx: int) -> str:
    """A run's colour: explicit spec value (named or hex), else by label, else
    rotate through the palette."""
    if color:
        return NAMED_COLORS.get(color, color)     # named key or raw hex
    if label in DEFAULT_BY_LABEL:
        return NAMED_COLORS[DEFAULT_BY_LABEL[label]]
    return NAMED_COLORS[PALETTE_ROTATION[idx % len(PALETTE_ROTATION)]]


# ── Data loading ─────────────────────────────────────────────────────────────

def load_run(entry: dict, warmup_cutoff: float, idx: int) -> dict:
    """Load one run's JSONL into a dict {label, color, rows}. Rows earlier than
    warmup_cutoff (the startup transient) are dropped."""
    path = entry["file"]
    rows = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                r = json.loads(line)
            except json.JSONDecodeError:
                continue
            if r.get("sim_time_s", 0) >= warmup_cutoff:
                rows.append(r)
    return {
        "label": entry["label"],
        "color": resolve_color(entry["label"], entry.get("color"), idx),
        "rows":  rows,
    }


def derive_sla_targets(runs: list) -> dict:
    """Per-sink SLA target in seconds, derived as median(p99_s / (budget_pct/100))
    across every window of every run. The file rounds p99_s/budget_pct, so the
    ratio jitters slightly — the median is stable."""
    ratios = {}
    for run in runs:
        for r in run["rows"]:
            for s in r.get("sinks", []):
                b = s.get("budget_pct")
                if b:
                    ratios.setdefault(s["sink"], []).append(s["p99_s"] / (b / 100.0))
    return {sink: round(median(v), 4) for sink, v in ratios.items() if v}


def discover_sinks(runs: list) -> list:
    sinks = set()
    for run in runs:
        for r in run["rows"]:
            for s in r.get("sinks", []):
                sinks.add(s["sink"])
    return sorted(sinks)


def sink_series(rows: list, sink: str, metric: str):
    """(times, values) of `metric` for a named sink."""
    t, v = [], []
    for r in rows:
        for s in r.get("sinks", []):
            if s["sink"] == sink and metric in s:
                t.append(r["sim_time_s"])
                v.append(s[metric])
    return t, v


def top_series(rows: list, field: str):
    """(times, values) of a top-level window field (total_events, total_cost_usd)."""
    t = [r["sim_time_s"] for r in rows if field in r]
    v = [r[field] for r in rows if field in r]
    return t, v


def run_commands(rows: list) -> list:
    """Deduplicated, drawable (non-HOLD) commands for one run, earliest-first.
    Identical command strings are collapsed to their first occurrence."""
    seen, out = set(), []
    for r in rows:
        for c in r.get("recent_commands", []):
            ctype = c["command"].split()[0]
            if ctype not in DRAW_COMMANDS:
                continue
            if c["command"] in seen:
                continue
            seen.add(c["command"])
            out.append({"time": c["sim_time_s"], "type": ctype, "command": c["command"]})
    return sorted(out, key=lambda x: x["time"])


# ── Helpers ──────────────────────────────────────────────────────────────────

def metric_ylabel(metric: str) -> str:
    return {"p99_s": "E2E P99 Latency (s)",
            "budget_pct": "SLA Budget Used (%)"}.get(metric, metric)


def resolved_sinks(spec: dict, runs: list) -> list:
    want = spec.get("sinks")
    return want if want else discover_sinks(runs)


def dedup_legend(ax, **kw):
    handles, labels = ax.get_legend_handles_labels()
    uniq = dict(zip(labels, handles))
    if uniq:
        ax.legend(uniq.values(), uniq.keys(), **kw)


def savefig(fig, out_dir: str, name: str):
    os.makedirs(out_dir, exist_ok=True)
    out = os.path.join(out_dir, name + ".png")
    fig.savefig(out, dpi=DPI, bbox_inches="tight")
    plt.close(fig)
    print(f"Saved: {out}")


# ── Plot: timeseries (covers requirements 1, 2, 3, 7) ────────────────────────

def _add_command_bubbles(ax, run, sink, metric, commands):
    """Callout bubbles floating above the run's line — no vertical lines.
    Heights are staggered so clustered commands don't overlap."""
    t, v = sink_series(run["rows"], sink, metric)
    if not t:
        return
    lookup = dict(zip(t, v))
    lo, hi = ax.get_ylim()
    levels = [0.94, 0.82, 0.70]
    for i, c in enumerate(commands):
        # nearest sampled point to the command time
        near = min(lookup, key=lambda x: abs(x - c["time"]))
        y_pt = lookup[near]
        y_bub = lo + (hi - lo) * levels[i % len(levels)]
        col = COMMAND_COLORS[c["type"]]
        ax.annotate(
            c["type"], xy=(c["time"], y_pt), xytext=(c["time"], y_bub),
            ha="center", va="center", fontsize=7, color=col, fontweight="bold",
            bbox=dict(boxstyle="round,pad=0.3", fc="white", ec=col, lw=1.0),
            arrowprops=dict(arrowstyle="-", color=col, lw=0.9, alpha=0.8),
            zorder=6,
        )


def plot_timeseries(runs, spec, sla, out_dir):
    metric    = spec.get("metric", "p99_s")
    secondary = spec.get("secondary_metric")          # e.g. "budget_pct"
    xlim      = spec.get("xlim")
    yscale    = spec.get("yscale")                     # e.g. "log"
    cmd_from  = spec.get("commands_from")              # a run label
    sinks     = resolved_sinks(spec, runs)
    labels    = spec.get("sink_labels", {})

    n = len(sinks)
    fig, axes = plt.subplots(n, 1, figsize=(11, 3.3 * n), sharex=True, squeeze=False)
    axes = axes[:, 0]
    if "title" in spec:
        fig.suptitle(spec["title"], fontsize=12, fontweight="bold")

    for ax, sink in zip(axes, sinks):
        for run in runs:
            t, v = sink_series(run["rows"], sink, metric)
            if t:
                ax.plot(t, v, color=run["color"], linewidth=1.5, label=run["label"])

        target = sla.get(sink)
        if metric == "p99_s" and target:
            ax.axhline(target, color=SLA_COLOR, ls="--", lw=1.2,
                       label=f"SLA ({target * 1000:.0f} ms)")
            if secondary == "budget_pct":
                ax.axhline(0.95 * target, color=WARN_COLOR, ls=":", lw=1.0,
                           label="WARN (95%)")
        elif metric == "budget_pct":
            ax.axhline(100, color=SLA_COLOR,  ls="--", lw=1.2, label="Breach (100%)")
            ax.axhline(95,  color=WARN_COLOR, ls=":",  lw=1.0, label="WARN (95%)")
            ax.yaxis.set_major_formatter(ticker.PercentFormatter(xmax=100, decimals=0))

        if yscale:
            ax.set_yscale(yscale)
        ax.set_ylabel(metric_ylabel(metric), fontsize=9)
        ax.set_title(labels.get(sink, sink), fontsize=10)
        if xlim:
            ax.set_xlim(xlim)

        # secondary right axis: the % budget scale (only meaningful for p99 + target)
        if secondary == "budget_pct" and metric == "p99_s" and target:
            sec = ax.secondary_yaxis(
                "right",
                functions=(lambda y, s=target: y * 100.0 / s,
                           lambda b, s=target: b * s / 100.0))
            sec.set_ylabel("SLA Budget (%)", fontsize=9)
            sec.yaxis.set_major_formatter(ticker.PercentFormatter(xmax=100, decimals=0))

        # command callout bubbles from one chosen run
        if cmd_from:
            run = next((r for r in runs if r["label"] == cmd_from), None)
            if run:
                _add_command_bubbles(ax, run, sink, metric, run_commands(run["rows"]))

        dedup_legend(ax, fontsize=8, loc="upper left")

    axes[-1].set_xlabel("Simulation Time (s)", fontsize=9)
    fig.tight_layout()
    savefig(fig, out_dir, spec["name"])


# ── Plot: status_stack (requirement 4) ───────────────────────────────────────

def plot_status_stack(runs, spec, out_dir):
    order = ["OK", "WARN", "BREACH"]
    fig, ax = plt.subplots(figsize=(1.6 * len(runs) + 3, 5))
    if "title" in spec:
        fig.suptitle(spec["title"], fontsize=12, fontweight="bold")

    x = range(len(runs))
    for i, run in enumerate(runs):
        counts = {k: 0 for k in order}
        for r in run["rows"]:
            st = r.get("system_status")
            if st in counts:
                counts[st] += 1
        total = sum(counts.values()) or 1
        bottom = 0.0
        for st in order:
            pct = 100.0 * counts[st] / total
            ax.bar(i, pct, bottom=bottom, color=STATUS_COLORS[st], width=0.6,
                   label=st if i == 0 else None)
            bottom += pct

    ax.set_xticks(list(x))
    ax.set_xticklabels([r["label"] for r in runs])
    ax.set_ylabel("Windows (%)", fontsize=9)
    ax.set_ylim(0, 100)
    ax.yaxis.set_major_formatter(ticker.PercentFormatter(xmax=100, decimals=0))
    ax.legend(fontsize=8, loc="lower right")
    fig.tight_layout()
    savefig(fig, out_dir, spec["name"])


# ── Plot: cost_over_time (requirement 5) ─────────────────────────────────────

def plot_cost_over_time(runs, spec, out_dir):
    fig, ax = plt.subplots(figsize=(11, 5))
    if "title" in spec:
        fig.suptitle(spec["title"], fontsize=12, fontweight="bold")
    for run in runs:
        t, v = top_series(run["rows"], "total_cost_usd")
        if t:
            ax.plot(t, v, color=run["color"], linewidth=1.6, label=run["label"])
    ax.set_ylabel("Cumulative Link Cost (USD)", fontsize=9)
    ax.set_xlabel("Simulation Time (s)", fontsize=9)
    if spec.get("xlim"):
        ax.set_xlim(spec["xlim"])
    dedup_legend(ax, fontsize=9, loc="upper left")
    fig.tight_layout()
    savefig(fig, out_dir, spec["name"])


# ── Plot: events (requirement 6) ─────────────────────────────────────────────

def plot_events(runs, spec, out_dir):
    fig, ax = plt.subplots(figsize=(11, 5))
    if "title" in spec:
        fig.suptitle(spec["title"], fontsize=12, fontweight="bold")
    for run in runs:
        t, v = top_series(run["rows"], "total_events")
        if t:
            ax.plot(t, v, color=run["color"], linewidth=1.4, label=run["label"])
    ax.set_ylabel("Events per Window", fontsize=9)
    ax.set_xlabel("Simulation Time (s)", fontsize=9)
    if spec.get("xlim"):
        ax.set_xlim(spec["xlim"])
    dedup_legend(ax, fontsize=9, loc="upper left")
    fig.tight_layout()
    savefig(fig, out_dir, spec["name"])


# ── Plot: final_p99_bars (requirement 8) ─────────────────────────────────────

def _p99_per_sink(run, sink, agg):
    t, v = sink_series(run["rows"], sink, "p99_s")
    if not v:
        return None
    return v[-1] if agg == "final" else sum(v) / len(v)


def plot_final_p99_bars(runs, spec, sla, out_dir):
    agg   = spec.get("agg", "mean")            # "mean" | "final"
    sinks = resolved_sinks(spec, runs)
    labels = spec.get("sink_labels", {})
    n_bars = len(runs)
    width  = 0.8 / n_bars

    fig, ax = plt.subplots(figsize=(2.2 * len(sinks) + 3, 5))
    ttl = spec.get("title", f"P99 by Strategy ({agg})")
    fig.suptitle(ttl, fontsize=12, fontweight="bold")

    for j, run in enumerate(runs):
        xs, ys = [], []
        for i, sink in enumerate(sinks):
            val = _p99_per_sink(run, sink, agg)
            if val is not None:
                xs.append(i + (j - (n_bars - 1) / 2) * width)
                ys.append(val)
        ax.bar(xs, ys, width=width, color=run["color"], label=run["label"])

    # per-group SLA line (each sink can have a different target)
    for i, sink in enumerate(sinks):
        target = sla.get(sink)
        if target:
            ax.hlines(target, i - 0.45, i + 0.45, color=SLA_COLOR, ls="--", lw=1.2,
                      label="SLA target" if i == 0 else None)

    ax.set_xticks(range(len(sinks)))
    ax.set_xticklabels([labels.get(s, s) for s in sinks])
    ax.set_ylabel(f"E2E P99 Latency (s) — {agg}", fontsize=9)
    dedup_legend(ax, fontsize=8, loc="upper left")
    fig.tight_layout()
    savefig(fig, out_dir, spec["name"])


# ── Plot: cost_vs_p99 (requirement 9) ────────────────────────────────────────

def plot_cost_vs_p99(runs, spec, sla, out_dir):
    """One point per strategy×sink. X = run's total cost, Y = mean P99 for that
    sink. Shape encodes strategy, colour encodes sink."""
    sinks  = resolved_sinks(spec, runs)
    labels = spec.get("sink_labels", {})
    sink_color = {s: NAMED_COLORS[PALETTE_ROTATION[i % len(PALETTE_ROTATION)]]
                  for i, s in enumerate(sinks)}

    fig, ax = plt.subplots(figsize=(9, 6))
    if "title" in spec:
        fig.suptitle(spec["title"], fontsize=12, fontweight="bold")

    for j, run in enumerate(runs):
        _, costs = top_series(run["rows"], "total_cost_usd")
        cost = costs[-1] if costs else 0.0
        marker = MARKERS[j % len(MARKERS)]
        for sink in sinks:
            val = _p99_per_sink(run, sink, "mean")
            if val is not None:
                ax.scatter(cost, val, marker=marker, s=90,
                           color=sink_color[sink], edgecolor="black", linewidth=0.5,
                           zorder=3)

    ax.set_xlabel("Total Link Cost (USD)", fontsize=9)
    ax.set_ylabel("Mean E2E P99 Latency (s)", fontsize=9)
    ax.ticklabel_format(axis="x", style="plain", useOffset=False)

    # two legends, both outside the axes so they never cover data points
    from matplotlib.lines import Line2D
    strat_handles = [Line2D([0], [0], marker=MARKERS[j % len(MARKERS)], color="grey",
                            linestyle="", markersize=8, label=run["label"])
                     for j, run in enumerate(runs)]
    sink_handles = [Line2D([0], [0], marker="o", color=sink_color[s], linestyle="",
                           markersize=8, label=labels.get(s, s)) for s in sinks]
    leg1 = ax.legend(handles=strat_handles, title="Strategy", fontsize=8,
                     loc="upper left", bbox_to_anchor=(1.02, 1.0))
    ax.add_artist(leg1)
    ax.legend(handles=sink_handles, title="Sink", fontsize=8,
              loc="upper left", bbox_to_anchor=(1.02, 0.6))
    fig.tight_layout()
    savefig(fig, out_dir, spec["name"])


# ── Dispatch & CLI ───────────────────────────────────────────────────────────

DISPATCH = {
    "timeseries":     lambda runs, p, sla, out: plot_timeseries(runs, p, sla, out),
    "status_stack":   lambda runs, p, sla, out: plot_status_stack(runs, p, out),
    "cost_over_time": lambda runs, p, sla, out: plot_cost_over_time(runs, p, out),
    "events":         lambda runs, p, sla, out: plot_events(runs, p, out),
    "final_p99_bars": lambda runs, p, sla, out: plot_final_p99_bars(runs, p, sla, out),
    "cost_vs_p99":    lambda runs, p, sla, out: plot_cost_vs_p99(runs, p, sla, out),
}


def main():
    ap = argparse.ArgumentParser(description="Spec-driven window_summary plotter")
    ap.add_argument("--spec", required=True, help="Path to a JSON plotting spec")
    args = ap.parse_args()

    with open(args.spec, encoding="utf-8") as f:
        spec = json.load(f)

    out_dir       = spec.get("out_dir", "plots")
    warmup_cutoff = spec.get("warmup_cutoff_s", 30)

    runs = [load_run(e, warmup_cutoff, i) for i, e in enumerate(spec["runs"])]
    runs = [r for r in runs if r["rows"]]
    if not runs:
        sys.exit("No runs with data after warmup filtering — check spec file paths.")

    sla = dict(derive_sla_targets(runs))
    sla.update(spec.get("sla_targets", {}))    # optional per-sink override (seconds)

    # per-plot options inherit spec-level sink_labels unless overridden
    default_labels = spec.get("sink_labels", {})

    for plot in spec["plots"]:
        ptype = plot.get("type")
        if ptype not in DISPATCH:
            print(f"Skipping unknown plot type: {ptype!r}")
            continue
        plot.setdefault("sink_labels", default_labels)
        DISPATCH[ptype](runs, plot, sla, out_dir)


if __name__ == "__main__":
    main()
