# `plot_window_summaries.py` — Usage

A **spec-driven** plotter for SLAG `*_window_summary.jsonl` files. You describe a
plotting job in a small JSON file — which runs to load and which plots to draw —
and the script produces them. Nothing in the plotter is experiment-specific.

## Prerequisites

`matplotlib` lives in the project venv at `/home/opp_env/.venv/`, **not** in the
Nix system `python3`. The `run_plots` wrapper handles this for you.

## Running

From `simulations/`:

```sh
./plot_scripts/run_plots my_spec.json
```

Or call the venv python directly:

```sh
/home/opp_env/.venv/bin/python plot_scripts/plot_window_summaries.py --spec my_spec.json
```

PNGs are written to the spec's `out_dir` (one file per plot, named by `name`).
File paths **inside** a spec are resolved relative to the `simulations/`
directory (where `run_plots` runs).

Starter specs live in `plot_specs/` (`onl1`, `onl2`, `onl3`, `onl4`) — copy one
and edit.

---

## Spec file schema

```jsonc
{
  "out_dir": "plots/onl3",          // where PNGs go
  "warmup_cutoff_s": 30,            // drop windows before this sim time (default 30)
  "sla_targets": { "si_TOK": 0.2 }, // OPTIONAL per-sink SLA override, in seconds
  "sink_labels": { "si_TOK": "Client TOK (113ms link)" }, // OPTIONAL nicer titles

  "runs": [
    {"file": "<path>_window_summary.jsonl", "label": "AGG", "color": "red"},
    {"file": "<path>_window_summary.jsonl", "label": "SAFA"}   // color optional
  ],

  "plots": [
    {"type": "timeseries", "metric": "p99_s", "name": "onl3_p99"}
    // ... more plot entries
  ]
}
```

### Run entries (`runs[]`)
| Field | Required | Notes |
|-------|----------|-------|
| `file`  | yes | Path to a `_window_summary.jsonl`, relative to `simulations/`. |
| `label` | yes | Legend label, e.g. `AGG` / `SAFA` / `OPT`. |
| `color` | no  | Named colour or `#RRGGBB` (see palette). Auto-assigned if omitted. |

### Global fields
- `warmup_cutoff_s` — windows before this sim time are dropped at load (removes
  the pipeline-fill startup transient). Purely cosmetic; does not affect the real
  statistics in `parse_results.py`. Default **30**.
- `sla_targets` — per-sink SLA in **seconds**. Optional; by default the target is
  derived per sink as `median(p99_s / (budget_pct/100))` across all windows.
- `sink_labels` — map of sink → display name for subplot titles / axes.

---

## Plot types

Every plot entry needs a `type` and a `name` (output filename stem). Options are
per-entry.

| `type` | What it draws | Options |
|--------|---------------|---------|
| `timeseries` | One subplot per sink, one line per run. | `metric` (`p99_s`\|`budget_pct`, default `p99_s`), `secondary_metric` (`budget_pct` → adds a right-hand budget% axis + 95% warn line), `xlim` (`[start,end]` zoom), `yscale` (`log`), `commands_from` (a run label → callout bubbles on that run's line), `sinks` (subset + ordering), `title` |
| `status_stack` | Stacked bar per run: % of windows OK / WARN / BREACH (top-level `system_status`). | `title` |
| `cost_over_time` | Cumulative `total_cost_usd` vs time, one line per run. | `xlim`, `title` |
| `events` | `total_events` per window vs time, one line per run. | `xlim`, `title` |
| `final_p99_bars` | Grouped bars: one group per sink, one bar per run, per-group SLA line. | `agg` (`mean` default \| `final`), `sinks`, `title` |
| `cost_vs_p99` | Scatter: one point per run×sink. X = total cost, Y = mean P99. Shape = strategy, colour = sink. | `sinks`, `title` |

### Mapping to the thesis plot list
- **P99 over time** → `timeseries`, `metric: "p99_s"`
- **Budget % over time** → `timeseries`, `metric: "budget_pct"`
- **Command timeline** → `timeseries` with `commands_from` (and usually `secondary_metric: "budget_pct"`)
- **Recovery zoom** → same, plus `xlim: [start, end]`
- **Status distribution** → `status_stack`
- **Cost over time** → `cost_over_time`
- **Events per window** → `events`
- **Final P99 bars** → `final_p99_bars`
- **Cost vs P99 Pareto** → `cost_vs_p99`

### Notes
- **Command bubbles** are single-run by design (`commands_from` names one run).
  Only `RE_ROUTE` / `SPLIT_LOAD` / `MERGE_LOAD` are drawn — `HOLD` never is.
  Repeated identical commands collapse to their first occurrence, and heights
  stagger so clustered commands don't overlap.
- **Sink order** is alphabetical by default. To fix an order (or plot a subset),
  add `"sinks": ["si_NY", "si_FRA", "si_TOK"]` to the plot entry.
- **`status_stack`** uses the window-level `system_status`, which is BREACH if
  *any* sink breaches — so a run can read 100% BREACH even when only one client
  is over its SLA.

---

## Colour palette

`color` accepts a **named key** or a raw hex string (`"#43A047"`).

| Name | Hex | | Name | Hex |
|------|-----|--|------|-----|
| `red`    | #E53935 | | `teal`  | #00897B |
| `orange` | #FB8C00 | | `grey`  | #78909C |
| `green`  | #43A047 | | `brown` | #6D4C41 |
| `blue`   | #1E88E5 | | `pink`  | #D81B60 |
| `purple` | #8E24AA | | `cyan`  | #00ACC1 |
| `indigo` | #3949AB | | `amber` | #FFB300 |

If `color` is omitted: `AGG`→red, `SAFA`→orange, `OPT`→green, `HOLD`→grey; any
other label rotates through blue, purple, teal, brown, pink, cyan, indigo, amber.
