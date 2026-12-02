#!/usr/bin/env python3
"""
SLA-sensitivity / feasibility analysis (post-hoc, NO new runs).

The system's SLA is a P99 SLA, and we recorded per-window P99 for every client across each run.
So for ANY candidate SLA threshold X we can measure, exactly, the fraction of (post-warmup) windows
in which a client's P99 exceeded X. Sweeping X gives a per-client feasibility curve whose "knee" is
that client's minimum feasible SLA (its recovered/steady P99). This:
  - reveals a realistic per-client SLA instead of the uniform 0.30 s used for simplicity, and
  - shows how the breach rate collapses once the SLA clears a client's steady P99 (defends the
    transient-only violations at 0.30 s).

Uses the 2 s runs (finest/best) — the steady P99 (the knee) is window-independent, so this is
representative. One figure per network (separate files, own legend; captions below in Overleaf).

Usage: /home/opp_env/.venv/bin/python plot_sla_sensitivity.py
"""
import os, json
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = os.path.dirname(__file__)
R = os.path.join(HERE, "../../src/configs/experiments/final/results/reports/")
OUTDIR = os.path.join(HERE, "../../src/configs/experiments/final/results/plots")
RUNS = {  # 2 s runs
 'EU': '20261019_084619_O-EU-Constrained-W2',
 'US': '20261019_093057_O-US-Constrained-W2',
 'GLOBAL': '20261019_101505_O-GLOBAL-Constrained-W2',
}
SINKS = ['si_A', 'si_B', 'si_C']
COL = {'si_A': '#1f77b4', 'si_B': '#d62728', 'si_C': '#2ca02c'}
CUR_SLA = 0.30
THR = np.linspace(0.05, 0.90, 171)


def series(stem):
    rows = [json.loads(l) for l in open(R + stem + '_window_summary.jsonl') if l.strip()]
    out = {s: [] for s in SINKS}
    for r in rows:
        if r['sim_time_s'] < 30:  # skip warmup
            continue
        for x in r['sinks']:
            if x['sink'] in out:
                out[x['sink']].append(x['p99_s'])
    return {s: np.array(v) for s, v in out.items()}


def steady(stem):
    rows = [json.loads(l) for l in open(R + stem + '_window_summary.jsonl') if l.strip()]
    out = {}
    for s in SINKS:
        v = [[x for x in r['sinks'] if x['sink'] == s][0]['p99_s'] for r in rows if r['sim_time_s'] >= 1000]
        out[s] = float(np.median(v))
    return out


def plot_net(net, stem):
    ser = series(stem); st = steady(stem)
    fig, ax = plt.subplots(figsize=(8.5, 5.2))
    for s in SINKS:
        br = [100 * np.mean(ser[s] > x) for x in THR]
        ax.plot(THR, br, color=COL[s], lw=1.9, label=f"{s} (steady P99 {st[s]:.2f}s)")
        # mark the knee (steady P99)
        ax.axvline(st[s], color=COL[s], ls=':', lw=1.0, alpha=0.5)
    ax.axvline(CUR_SLA, color='black', ls='--', lw=1.3)
    ax.text(CUR_SLA, 102, "SLA used\n0.30 s", ha='center', va='bottom', fontsize=8)
    # breach rate at 0.30 for each client
    note = "; ".join(f"{s[-1]}:{100*np.mean(ser[s]>CUR_SLA):.1f}%" for s in SINKS)
    ax.set_xlabel("candidate P99 SLA threshold (s)")
    ax.set_ylabel("% of windows with P99 > SLA  (breach rate)")
    ax.set_title(f"{net}: SLA feasibility — breach rate vs SLA threshold\n"
                 f"(breach at 0.30 s → {note}; dotted = each client's steady-P99 knee)")
    ax.set_xlim(THR[0], THR[-1]); ax.set_ylim(0, 108)
    ax.legend(loc='upper right'); ax.grid(alpha=0.25)
    fig.tight_layout(); out = os.path.join(OUTDIR, f"sla_feasibility_{net.lower()}.png")
    fig.savefig(out, dpi=140); plt.close(fig); return out, st


def main():
    os.makedirs(OUTDIR, exist_ok=True)
    print(f"{'net':<8}{'si_A knee':>10}{'si_B knee':>10}{'si_C knee':>10}")
    for net, stem in RUNS.items():
        out, st = plot_net(net, stem)
        print(f"{net:<8}{st['si_A']:>10.2f}{st['si_B']:>10.2f}{st['si_C']:>10.2f}")
        print("wrote", out)


if __name__ == "__main__":
    main()
