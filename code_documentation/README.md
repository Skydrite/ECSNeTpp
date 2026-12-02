# ECSNeT++ (SLAG fork): developer guide

An OMNeT++/INET simulator of a streaming application (sources, operators, sinks) running on an
edge, transit and cloud network. It deploys the tasks from an XML placement plan and measures,
per sink, the P99 latency (against an SLA) and the WAN link cost. The placements and the online
re-placement commands come from the separate Java optimizer SLAG.

## Environment

| Component | Version or location |
|---|---|
| OMNeT++ | 5.5.2, used inside `opp_env` (`opp_env shell omnetpp-5.5.2` from the workspace) |
| INET | 3.6.5 |
| TinyXML2 | `/home/opp_env/tinyxml2-local` (linked in `Makefile`) |
| Python 3 (matplotlib, numpy, geopandas) | only for plots; venv at `/home/opp_env/.venv/bin/python`. geopandas is used by the topology-map plot only. |

The NED path in the run scripts (`-n .:../../ecsnetpp:../../inet-3.6.5/src:../src`) expects this
workspace layout: `<workspace>/{omnetpp-5.5.2, inet-3.6.5, ecsnetpp, ECSNeTpp}`.

## Build and run

```sh
make                              # in the repo root; builds src/ and links ./ECSNeTpp
simulations/run_scripts/run       # example: config AggNet-Simple from simulations/omnetpp.ini (50 s)
```

`src/Makefile` was generated with `opp_makemake`. On another machine, adjust the INET and
TinyXML2 paths in the Makefiles. All run scripts work from `simulations/`: the simulator writes
raw results to `simulations/results/`, then `parse_results.py` writes
`results/reports/<time>_<config>.md` and adds a row to `results/results_log.csv`.

## Code map (`src/`)

| Directory | Contents |
|---|---|
| `builder/` | `ECSBuilder`, the `taskbuilder` module of the network. Reads the plan and topology, deploys the tasks, adds dormant replicas, applies the rate schedule, runs the TCP server for online mode (sends `STARTUP_MANIFEST` and `GLOBAL_SNAPSHOT`, applies commands) and writes `*_window_summary.jsonl`. `TaskBuilder` is the original upstream builder and is not used. |
| `stask/` | Streaming tasks: `ISTask` (base), `StreamingSource`, `StreamingOperator` (selectivity, productivity, link cost), `StreamingSink` (end-to-end latency, P99, SLA check per window, sends `TRIGGER_REPORT`), `StreamingSupervisor` (routing inside a host), `Acker`. |
| `networks/` | `simpleedgecloudenvironment.ned`: edge devices connect over WiFi to one router (`albacore5`), which connects to `transitNodes[]` and `cloudNodes[]`. Defines the cost per GB and the delays of each tier. |
| `host/` | `RaspberryPiModel3B/2B` (edge, WiFi only) and `CloudNodeA` (cloud and transit nodes, with a `linkDelay` parameter). |
| `cpu/` | `CPUCore`, and in `scheduling/` the `ICpuCoreScheduler` interface with a round-robin scheduler. |
| `model/` | Distributions for operator selectivity and productivity, and for source event rate and message size. |
| `common/`, `global/`, `msg/`, `power/` | Simulation stop controller, global supervisor, message definitions, energy models. |
| `configs/` | Input files (next section). |

## Files and who uses them

| File | Used by | Role |
|---|---|---|
| `omnetpp.ini`: `simulations/` (example), `src/configs/experiments/final/` (thesis) | OMNeT++ (`-f`), `parse_results.py`, SLAG (`--ini`) | Node counts, CPU, delays, link costs, source rates, SLA per sink (`**.<sink>0.slaLatency`) and the `taskbuilder.*` parameters below. |
| Topology `.txt`, set by `taskbuilder.dspTopologyFile` | `ECSBuilder`, `parse_results.py`, SLAG | Edges of the streaming DAG, one `sender receiver selectivity` per line. |
| Plan `.xml`, set by `taskbuilder.allocationPlanFile` | `ECSBuilder`, `parse_results.py`; written by SLAG or by hand | Which task runs on which device. Schema: `src/configs/placement-plan-schema.xsd`. |
| `*_with_replicas.xml` | written by `ECSBuilder` | The plan plus generated dormant replicas (`taskbuilder.replicasPerOperator`). Not in git. |
| Rate schedule `.txt`, set by `taskbuilder.rateScheduleFile` | `ECSBuilder` | Optional changes of source rates during the run. |
| `src/configs/ec_sim_mirror.xml` | INET `configurator` | IP addresses of all node arrays. Needed by every config. |
| `simulations/results/*.sca, *.vec, *.vci` | written by OMNeT++, read by `parse_results.py` | Raw results. Not in git, except the three `O-*-Constrained-#0.sca` used for plots. |
| `*_window_summary.jsonl` | written by `ECSBuilder`, moved to `reports/` by `parse_results.py`, read by the plot scripts | One JSON record per report window. |
| `simulations/run_scripts/` | you | Each script runs one or more configs (`-f <ini> -c <config>`), then `parse_results.py`. |
| `simulations/plot_scripts/` | you | Plot scripts (see Plots). |

## Running with SLAG

SLAG and the simulator are separate programs; we ran SLAG on Windows and ECSNeTpp in WSL. They
are connected through **one shared `omnetpp.ini`**, the **plan XML** that SLAG writes, and (online
only) **two TCP ports**. `src/configs/experiments/final/` is a complete working example, used for
the thesis results. SLAG's repository has a copy of this folder under `experiments/final/`.

| File (in `src/configs/experiments/final/`) | Used by | Purpose |
|---|---|---|
| `omnetpp.ini` | both | Scenarios `F-*` (offline) and `O-*` (online) for the EU, US and GLOBAL networks. |
| `topology.txt` | both | 3 clients (A, B, C), each: 2 sources, `preAgg_X` (edge), `agg_X` (transit), sink `si_X`. |
| `{eu,us,global}/plan_sla.xml` | simulator | Plans made by SLAG (OPT). |
| `{eu,us,global}/aggnet.xml` | simulator | AggNet baseline plans. `global/online_aggnet.xml` adds a dormant replica of `agg_C` for online re-routing. |
| `constrained/` | both | Constrained-capacity variant with its own topology, plan and rate schedule. |

### What must match on both sides

| Setting | Simulator side (`omnetpp.ini`) | SLAG side |
|---|---|---|
| Scenario | run with `-f <ini> -c <Config>` | `--ini <same file> --scenario <Config>` |
| Devices and links | the `[Config]` section | read from the same section |
| Task names | `<name>` entries in the plan XML | node names in `--topology` (SLAG writes the plan from them) |
| SLA per sink | `**.si_A0.slaLatency = 0.120s` (sink module = name + index) | `--sla si_A=0.120` |
| Plan file | `*.taskbuilder.allocationPlanFile = "<path>"`, relative to `simulations/` | written to `<--output>/plan_sla.xml` |
| Online ports | `*.taskbuilder.tcpReportPort = 9998`, `*.taskbuilder.tcpOptimizerPort = 9999` (`0` = offline) | `--report-port 9998 --cmd-port 9999` |
| Replicas (online) | `*.taskbuilder.replicasPerOperator = 1`, plus dormant replicas declared in the plan XML | nothing; SLAG learns them from `STARTUP_MANIFEST` |
| Load changes (optional) | `*.taskbuilder.rateScheduleFile = "<path>"` | nothing |

Keep every scenario in **one** ini file: SLAG's parser follows `extends` inside the file, but not
`include`.

### Offline: simulate a plan made by SLAG

1. Generate the plan with SLAG (command in SLAG's README, "Running with the ECSNeTpp simulator").
2. Copy it to the path in the scenario's `allocationPlanFile`, e.g.
   `src/configs/experiments/final/eu/plan_sla.xml` for `F-EU-OPT`.
3. Run `simulations/run_scripts/run_final_opt` (the three `F-*-OPT` scenarios) or
   `run_final_offline` (AggNet and OPT for all three networks). Reports go to
   `src/configs/experiments/final/results/reports/`.

### Online: SLAG changes the placement while the simulation runs

The simulator is the TCP server and SLAG is the client, so **start SLAG first**. It retries the
connection for about 60 s.

1. Start SLAG with `--online` for the scenario (single run), or SLAG's
   `scripts/run_experiments_final_online.ps1` for all six online experiments.
2. Start the simulator: `simulations/run_scripts/run_global_reroute` for the single
   `O-GLOBAL-AggNet` run, or `run_final_online` for all six. `run_final_online` runs them in the
   same order as SLAG's script and pauses 15 s between runs (`PAUSE=20 ...` to change it; SLAG's
   `-BetweenRunsSeconds` must match).
3. Keep both programs running until the simulation ends. If SLAG disconnects mid-run, that run
   is not valid.

With WSL2, SLAG on Windows reaches the simulator at `127.0.0.1`. Message formats:
`optimizer_simulator_protocol.md`.

## Thesis experiments

`src/configs/experiments/final/` contains the ini, the topology, the plans per network (`eu/`,
`us/`, `global/`, `constrained/`), `aggnet.py` (Python implementation of the AggNet/iCAPP
baseline, used in `aggnet_proof_of_concept/`), the results (`results/reports`,
`results/results_log.csv`, `results/plots`) and a short `README.md` describing the experiments. Their run scripts in
`simulations/run_scripts/` are `run_final_*`, `run_constrained_*`, `run_global_reroute`,
`run_spike_*` and `run_cloud_only.sh`.

## Plots

- The thesis figures were made with `simulations/plot_scripts/plot_*.py` (run them with the venv
  python). They read the `*_window_summary.jsonl` files of the final set; the three
  `plot_*_constrained.py` scripts also read the `.sca` files kept in `simulations/results/`.
- `plot_window_summaries.py` (with `run_plots` and `plot_window_summaries.md`) is a generic plotter
  driven by a JSON spec. It is incomplete and not very useful at the moment.
- For a new plot, writing a small script for that plot is usually faster. Claude can generate one
  if you give it a `*_window_summary.jsonl` file and an existing script as an example, such as
  `plot_global_reroute.py` or `plot_eu_spike.py`.

## Observations to be aware of

- OMNeT++ 5.5 ignores channel delay settings in the ini. Use `*.transitNodes[i].linkDelay` instead.
- Edge devices have no `ethg` gate. Check `isGateVector("ethg")` before reading a link's cost.
- All edge devices share one router, so `linkDelay` is the distance of a transit node from that
  router, not a delay per source.
- SLAG's ini parser does not follow `include`, so keep each scenario in a single ini file.
- `parse_results.py` does not compute the cost per data record.
