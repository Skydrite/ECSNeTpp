# Final experiments (thesis)

The full description and results are in the thesis report. All scenarios are in `omnetpp.ini`;
run scripts are in `simulations/run_scripts/`, reports go to `results/`.

**Application** (`topology.txt`): 3 clients A, B, C. Each has 2 sources (edge, 10 events/s), a
pre-aggregator `preAgg_X` on the edge, an aggregator `agg_X` on a transit node and a sink `si_X`
in the cloud. SLAs (P99): A 0.120 s, B 0.160 s, C 0.250 s. Runs last 1500 s.

**Networks** (transit node delays to the router): EU London 8 ms, Amsterdam 6 ms, Frankfurt 1 ms;
US Chicago 26 ms, Dallas 15 ms, Los Angeles 1 ms; GLOBAL New York 42 ms, Frankfurt 1 ms,
Tokyo 109 ms. Each has a fourth transit node for replicas (GLOBAL: Singapore, 79 ms).

| Experiment | Scenarios | Run script |
|---|---|---|
| Offline: AggNet vs SLAG (OPT) | `F-{EU,US,GLOBAL}-{AggNet,OPT}` | `run_final_offline` (or `run_final_aggnet`, `run_final_opt`) |
| Cloud-only cost check | `F-EU-CloudOnly` | `run_cloud_only.sh` |
| Selectivity sweep | `F-EU-Sweep-S10`, `-S05`, `-S02` (300 s) | none; run with `-c <scenario>` |
| Online with SLAG | `O-{EU,US,GLOBAL}-AggNet`, `O-{EU,US,GLOBAL}-OPT-Online`; control `O-GLOBAL-AggNet-Offline` | `run_final_online`, `run_global_reroute` |
| Load spike (client B, 10 to 80 events/s at 300 s) | `O-EU-Spike-AggNet`, `O-EU-Spike-OPT`; control `O-EU-Spike-AggNet-Offline` | `run_spike_online`, `run_spike_online_opt`, `run_spike_control.sh` |
| Constrained capacity (1-core gateways, spikes at 300 s and 800 s) | `O-{EU,US,GLOBAL}-Constrained`, report-window variants `-W1`, `-W2`, `-W3` | `run_constrained_online`, `run_constrained_w{1,2,3}_online` |

**Folders**

- `eu/`, `us/`, `global/`: placement plans per network (`aggnet.xml`, SLAG's `plan_sla.xml`, spike,
  sweep and cloud-only variants) and the spike rate schedule.
- `constrained/`: topology, plan and rate schedule of the constrained-capacity experiments.
- `aggnet.py`, `aggnet_proof_of_concept/`: Python implementation of the AggNet (iCAPP) baseline and
  its output for the three networks.
- `mapdata/`: world map used by `plot_topologies_map.py`.
- `results/`: `reports/` (one `.md` report and one `*_window_summary.jsonl` per run),
  `results_log.csv` (one row per run), `plots/` (thesis figures).
