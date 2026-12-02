#!/usr/bin/env python3
"""
Reporting-window sensitivity sweep — plots across 5 s / 3 s / 2 s windows x {EU, US, GLOBAL}.

Figures (separate files, own legend; captions below in Overleaf):
  1. sweep_violations_vs_window.png   — A+B SLA violations per network per window (headline).
  2. sweep_recovery_vs_window.png     — spike recovery time (si_A, si_B) vs window.
  3. sweep_commands_vs_window.png     — optimizer commands + MERGE flaps per window (churn).
  4. sweep_eu_p99_overlay_A.png       — EU si_A P99 around its spike, 5/3/2 s overlaid.
  5. sweep_eu_p99_overlay_B.png       — EU si_B P99 around its spike, 5/3/2 s overlaid.

Usage: /home/opp_env/.venv/bin/python plot_window_sweep.py
"""
import os, json, statistics
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = os.path.dirname(__file__)
R = os.path.join(HERE, "../../src/configs/experiments/final/results/reports/")
OUTDIR = os.path.join(HERE, "../../src/configs/experiments/final/results/plots")
SLA = 0.30
# (net, window_s, jsonl_stem)
RUNS = [
 ('EU', 5, '20261017_190316_O-EU-Constrained'),
 ('EU', 3, '20261019_132351_O-EU-Constrained-W3'),
 ('EU', 2, '20261019_084619_O-EU-Constrained-W2'),
 ('US', 5, '20261017_200654_O-US-Constrained'),
 ('US', 3, '20261019_140808_O-US-Constrained-W3'),
 ('US', 2, '20261019_093057_O-US-Constrained-W2'),
 ('GLOBAL', 5, '20261017_205141_O-GLOBAL-Constrained'),
 ('GLOBAL', 3, '20261019_145233_O-GLOBAL-Constrained-W3'),
 ('GLOBAL', 2, '20261019_101505_O-GLOBAL-Constrained-W2'),
]
WINDOWS = [5, 3, 2]
NETS = ['EU', 'US', 'GLOBAL']
NETCOL = {'EU': '#1f77b4', 'US': '#d62728', 'GLOBAL': '#2ca02c'}
WINCOL = {5: '#4c72b0', 3: '#dd8452', 2: '#55a868'}
SPIKE = {'si_A': 300, 'si_B': 800}


def load(stem):
    rows = [json.loads(l) for l in open(R + stem + '_window_summary.jsonl') if l.strip()]
    return rows


def sk(r, n):
    for s in r['sinks']:
        if s['sink'] == n:
            return s


def metrics(rows):
    cmds, seen = [], set()
    for r in rows:
        for s in r['sinks']:
            for c in s.get('recent_commands', []):
                k = (c.get('sim_time_s'), c.get('command'))
                if k not in seen:
                    seen.add(k); cmds.append((c.get('sim_time_s'), c.get('type')))
    nmerge = sum(1 for _, ty in cmds if ty == 'MERGE_LOAD')
    rec = {}
    viol = {}
    for s in ['si_A', 'si_B']:
        sp = SPIKE[s]
        ser = [(r['sim_time_s'], sk(r, s)['p99_s'], sk(r, s)['status']) for r in rows]
        bwin = [(t, st) for t, p, st in ser if t >= sp - 1 and st != 'OK']
        r_s = None
        if bwin:
            bstart = bwin[0][0]
            ok = [t for t, p, st in ser if t > bstart and st == 'OK']
            r_s = (ok[0] - sp) if ok else None
        rec[s] = r_s
        viol[s] = sk(rows[-1], s)['total_sla_violations']
    ev = {s: sk(rows[-1], s)['total_sink_events'] for s in ['si_A', 'si_B', 'si_C']}
    return dict(ncmd=len(cmds), nmerge=nmerge, rec=rec, viol=viol, ev=ev,
                ab=viol['si_A'] + viol['si_B'], ab_ev=ev['si_A'] + ev['si_B'])


DATA = {}
SERIES = {}
for net, w, stem in RUNS:
    rows = load(stem)
    DATA[(net, w)] = metrics(rows)
    SERIES[(net, w)] = [(r['sim_time_s'], sk(r, 'si_A')['p99_s'], sk(r, 'si_B')['p99_s']) for r in rows]


def plot_violations():
    fig, ax = plt.subplots(figsize=(9, 5))
    x = range(len(NETS)); w = 0.26
    for i, win in enumerate(WINDOWS):
        vals = [DATA[(net, win)]['ab'] for net in NETS]
        bars = ax.bar([xx + (i - 1) * w for xx in x], vals, w, label=f"{win} s window", color=WINCOL[win])
        for r in bars:
            ax.annotate(f"{int(r.get_height())}", (r.get_x() + r.get_width() / 2, r.get_height()),
                        textcoords="offset points", xytext=(0, 3), ha="center", fontsize=8)
    ax.set_xticks(list(x)); ax.set_xticklabels(NETS)
    ax.set_ylim(0, max(DATA[(net, win)]['ab'] for net in NETS for win in WINDOWS) * 1.22)
    ax.set_ylabel("Client A+B SLA violations (whole run)")
    ax.set_title("Reporting-window sweep: SLA violations vs window (lower = better)")
    ax.legend(title="reporting window", loc="upper center", ncol=3, fontsize=8); ax.grid(axis='y', alpha=0.25)
    fig.tight_layout(); out = os.path.join(OUTDIR, "sweep_violations_vs_window.png")
    fig.savefig(out, dpi=140); plt.close(fig); return out


def plot_violation_rate():
    fig, ax = plt.subplots(figsize=(9.5, 5.4))
    x = range(len(NETS)); w = 0.26
    ymax = max(100 * DATA[(net, win)]['ab'] / DATA[(net, win)]['ab_ev']
               for net in NETS for win in WINDOWS)
    for i, win in enumerate(WINDOWS):
        rates = [100 * DATA[(net, win)]['ab'] / DATA[(net, win)]['ab_ev'] for net in NETS]
        bars = ax.bar([xx + (i - 1) * w for xx in x], rates, w, label=f"{win} s window", color=WINCOL[win])
        for net, r in zip(NETS, bars):
            d = DATA[(net, win)]
            ax.annotate(f"{r.get_height():.2f}%\n{d['ab']}/{d['ab_ev'] // 1000}k",
                        (r.get_x() + r.get_width() / 2, r.get_height()),
                        textcoords="offset points", xytext=(0, 2), ha="center", fontsize=6.8)
    ax.set_xticks(list(x)); ax.set_xticklabels(NETS)
    ax.set_ylim(0, ymax * 1.25)
    ax.set_ylabel("Client A+B SLA violations  (% of A+B events)")
    ax.set_title("Reporting-window sweep: violation RATE vs window (violations / total events)")
    ax.legend(title="reporting window", loc="upper center", ncol=3, fontsize=8); ax.grid(axis='y', alpha=0.25)
    fig.tight_layout(); out = os.path.join(OUTDIR, "sweep_violation_rate_vs_window.png")
    fig.savefig(out, dpi=140); plt.close(fig); return out


def plot_rate_per_client():
    groups = [(net, s) for net in NETS for s in ['si_A', 'si_B']]
    labels = [f"{net}\n{s[-1]}" for net, s in groups]  # e.g. "EU\nA"
    fig, ax = plt.subplots(figsize=(12, 5.4))
    x = range(len(groups)); w = 0.26
    for i, win in enumerate(WINDOWS):
        rates = [100 * DATA[(net, win)]['viol'][s] / DATA[(net, win)]['ev'][s] for net, s in groups]
        bars = ax.bar([xx + (i - 1) * w for xx in x], rates, w, label=f"{win} s window", color=WINCOL[win])
        for (net, s), r in zip(groups, bars):
            d = DATA[(net, win)]
            ax.annotate(f"{r.get_height():.2f}%\n{d['viol'][s]}/{d['ev'][s] // 1000}k",
                        (r.get_x() + r.get_width() / 2, r.get_height()),
                        textcoords="offset points", xytext=(0, 2), ha="center", fontsize=6.3)
    ax.set_xticks(list(x)); ax.set_xticklabels(labels)
    ax.set_ylabel("SLA violations  (% of that client's events)")
    ax.set_title("Reporting-window sweep: per-client violation rate vs window  "
                 "(si_C omitted: 0% on EU/US; ~70% latency artifact on GLOBAL)")
    ax.legend(title="reporting window", fontsize=8); ax.grid(axis='y', alpha=0.25)
    fig.tight_layout(); out = os.path.join(OUTDIR, "sweep_violation_rate_per_client.png")
    fig.savefig(out, dpi=140); plt.close(fig); return out


def plot_recovery():
    fig, ax = plt.subplots(figsize=(9, 5))
    styles = {('EU', 'si_A'): ('#1f77b4', '-', 'o'), ('EU', 'si_B'): ('#1f77b4', '--', 's'),
              ('US', 'si_A'): ('#d62728', '-', 'o'), ('US', 'si_B'): ('#d62728', '--', 's')}
    for (net, s), (col, ls, mk) in styles.items():
        ys = [DATA[(net, win)]['rec'][s] for win in WINDOWS]
        ax.plot(WINDOWS, ys, color=col, ls=ls, marker=mk, label=f"{net} {s}")
        for xw, yv in zip(WINDOWS, ys):
            if yv is not None:
                ax.annotate(f"{yv:.0f}", (xw, yv), textcoords="offset points", xytext=(0, 6), fontsize=7, ha='center')
    ax.set_xticks(WINDOWS); ax.invert_xaxis()
    ax.set_xlabel("reporting window (s)  —  finer →")
    ax.set_ylabel("spike recovery time (s)")
    ax.legend(); ax.grid(alpha=0.25)
    fig.tight_layout(); out = os.path.join(OUTDIR, "sweep_recovery_vs_window.png")
    fig.savefig(out, dpi=140); plt.close(fig); return out


def plot_commands():
    fig, ax = plt.subplots(figsize=(9, 5))
    x = range(len(NETS)); w = 0.26
    for i, win in enumerate(WINDOWS):
        tot = [DATA[(net, win)]['ncmd'] for net in NETS]
        mrg = [DATA[(net, win)]['nmerge'] for net in NETS]
        pos = [xx + (i - 1) * w for xx in x]
        bars = ax.bar(pos, tot, w, label=f"{win} s: total", color=WINCOL[win])
        ax.bar(pos, mrg, w, color=WINCOL[win], alpha=0.45, hatch='//',
               label=f"{win} s: MERGE (flap)")
        for r, m in zip(bars, mrg):
            ax.annotate(f"{int(r.get_height())}", (r.get_x() + r.get_width() / 2, r.get_height()),
                        textcoords="offset points", xytext=(0, 3), ha="center", fontsize=7.5)
    ax.set_xticks(list(x)); ax.set_xticklabels(NETS)
    ax.set_ylabel("optimizer commands (whole run)")
    ax.set_title("Reporting-window sweep: command count & MERGE flaps vs window (churn)")
    ax.legend(fontsize=7, ncol=3); ax.grid(axis='y', alpha=0.25)
    fig.tight_layout(); out = os.path.join(OUTDIR, "sweep_commands_vs_window.png")
    fig.savefig(out, dpi=140); plt.close(fig); return out


def plot_overlay(sink, lo, hi, idx):
    fig, ax = plt.subplots(figsize=(8, 5))
    for win in WINDOWS:
        ser = SERIES[('EU', win)]
        xs = [t for t, a, b in ser if lo <= t <= hi]
        ys = [(a if sink == 'si_A' else b) for t, a, b in ser if lo <= t <= hi]
        ax.plot(xs, ys, color=WINCOL[win], lw=1.7, label=f"{win} s window")
    ax.axhline(SLA, color="black", ls="--", lw=1.0, alpha=0.7)
    ax.text(hi, SLA * 1.04, "SLA 0.30 s", ha="right", fontsize=8)
    ax.axvline(SPIKE[sink], color="grey", ls=":", lw=1.0)
    ax.set_xlim(lo, hi)
    ax.set_xlabel("simulation time (s)"); ax.set_ylabel(f"EU {sink} P99 (s)")
    ax.set_title(f"Reporting-window sweep: EU {sink} recovery, 5/3/2 s overlaid")
    ax.legend(title="reporting window"); ax.grid(alpha=0.25)
    fig.tight_layout(); out = os.path.join(OUTDIR, f"sweep_eu_p99_overlay_{idx}.png")
    fig.savefig(out, dpi=140); plt.close(fig); return out


def main():
    os.makedirs(OUTDIR, exist_ok=True)
    for f in (plot_violations(), plot_violation_rate(), plot_rate_per_client(),
              plot_recovery(), plot_commands(),
              plot_overlay('si_A', 280, 460, 'A'), plot_overlay('si_B', 780, 960, 'B')):
        print("wrote", f)


if __name__ == "__main__":
    main()
