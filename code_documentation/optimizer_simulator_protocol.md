# Optimizer ↔ Simulator Communication Protocol

**Project:** SLAG — Geo-Distributed Streaming Aggregations based on Client Latency SLAs  
**Scope:** The messages between the Java optimizer (Windows) and the ECSNeTpp simulator
(WSL/OMNeT++): the reports the simulator sends (Simulator → Optimizer) and the commands
the optimizer sends back (Optimizer → Simulator), with their types and structure.  

---

## Message format

| Direction | Format | Rationale |
|---|---|---|
| Simulator → Optimizer | Newline-delimited JSON | Reports have nested per-hop data; JSON fits that and is easy to parse in Java. |
| Optimizer → Simulator | Plain space-delimited text | Commands are short (3–4 fields); no parser needed on either side. |

All messages (both directions) are terminated with `\n`.

---

## Architecture Overview

```
Java Optimizer (Windows)              ECSNeTpp Simulator (WSL / OMNeT++)
─────────────────────────             ──────────────────────────────────
                                          ┌─────────────────────────┐
                              TCP 9998    │  Report stream thread    │
  connect() ───────────────────────────►  │  (POSIX blocking accept) │
  readLine() ◄─── JSON reports ────────── │  stores reportClientFd   │
                                          └─────────────────────────┘
                                                       ▲ emitToClient()
                                          ┌────────────┴────────────┐
                              TCP 9999    │  OMNeT++ sim thread      │
  [Text command] ──────────────────────►  │  pollMsg self-message    │
  [Text ACK]     ◄──────────────────────  │  dispatches command      │
                                          │  sends ACK               │
                                          │                          │
                                          │  snapshotMsg (10s)  ─────┼──► GLOBAL_SNAPSHOT
                                          │  sink window close  ─────┼──► TRIGGER_REPORT
                                          └─────────────────────────┘
                                          ┌─────────────────────────┐
                              TCP 9999    │  Command listener thread │
  [Text command] ──────────────────────►  │  (POSIX blocking accept) │
  [Text ACK]     ◄──────────────────────  │  sets cmdLine, wakes sim │
                                          └─────────────────────────┘
```

**Port summary:**
| Port | Direction | Content |
|------|-----------|---------|
| 9998 | Simulator → Optimizer | Newline-delimited JSON reports (TRIGGER_REPORT, GLOBAL_SNAPSHOT). Optimizer connects once, reads indefinitely. |
| 9999 | Optimizer → Simulator | One plain-text command per connection. Simulator echoes ACK, closes. |

### Threading model

The Simulator has three concurrent threads: the OMNeT++ **simulation thread**, the
**TCP report stream thread** (port 9998, push), and the **TCP command listener thread**
(port 9999, receive). Both background threads are detached POSIX threads started during
`initialize()`.

**TCP listener thread** (`tcpServerLoop`)
- Blocks on `accept()` waiting for the Optimizer to connect.
- Reads exactly one `\n`-terminated command line from the accepted socket.
- Acquires `cmdMutex`, deposits `cmdLine` and `cmdClientFd`, sets `cmdPending = true`.
- Wakes the sim thread by sending a `pollMsg` self-message via `scheduleAt`.
- Blocks on `cmdCv.wait()` until the sim thread signals it after the ACK is sent.
- Closes the client socket, loops back to `accept()`.

**Simulation thread** (`handleMessage` on `pollMsg`)
- Picks up `cmdLine` and `cmdClientFd` under the mutex.
- Calls `dispatchCommand()` which executes the placement action (SPLIT_LOAD / RE_ROUTE / HOLD).
- Sends the plain-text ACK via `::send(cmdClientFd, ...)`.
- Closes `cmdClientFd`, notifies `cmdCv` to release the TCP thread.

OMNeT++ state (routing tables, module parameters, queue depths) is changed only on the
simulation thread; the TCP thread never touches it. OMNeT++ needs this to keep the
discrete-event run correct.

**TCP report stream thread** (`reportServerLoop`)
- Blocks on `accept()` on port 9998. When the Optimizer connects, stores the fd as
  `reportClientFd` (protected by `reportClientMutex`). Loops back to `accept()` to
  support reconnection.
- Only sends on this port; it never reads from the optimizer here (push-only).

**JSON reports** are emitted on the simulation thread via `emitToClient()`:
- `TRIGGER_REPORT` — emitted via `sink->reportEmitter(json)` at the end of each 5-second
  measurement window in `StreamingSink::handleMessage`. The `reportEmitter` lambda is
  wired to `ECSBuilder::emitToClient()` during `executeAllocationPlan()`.
- `GLOBAL_SNAPSHOT` — emitted via `emitToClient()` inside `ECSBuilder::emitGlobalSnapshot()`,
  triggered by a recurring `snapshotMsg` self-message every 10 sim-seconds.

`emitToClient()` always writes the line to stdout (so you can see it in the terminal) and,
if `reportClientFd >= 0`, also sends it over TCP. If the send hits a broken pipe, it clears
`reportClientFd`.

### Connection lifecycle

Each TCP connection carries exactly one command:

```
Optimizer                              Simulator (TCP thread)
─────────                              ──────────────────────
connect() ───────────────────────────► accept()
send("RE_ROUTE ...\n") ──────────────► read line
                                       → hand off to sim thread via mutex
                                       ← sim thread executes + sends ACK
recv("OK RE_ROUTE inflateOp 31.0\n") ◄─ ::send(ack)
close() ─────────────────────────────► close(clientFd)
```

Do not reuse a connection for a second command. Open a fresh TCP connection per command.

### WSL2 ↔ Windows port forwarding

WSL2 forwards TCP ports bound on `0.0.0.0` inside WSL to the Windows host on its own, so
the optimizer reaches the simulator at `localhost:9999` from Windows with no extra setup
(no `netsh` rules, no firewall changes). This is the default on Windows 11 and recent
Windows 10.

When the optimizer and simulator run on the same Windows machine, use address
`"127.0.0.1"`, port `9999`.

---

## Direction 1 — Simulator → Optimizer: JSON Reports (TCP port 9998)

Each report is one line of JSON terminated with `\n`, sent on TCP port 9998 (and echoed to stdout).
Message types: `TRIGGER_REPORT`, `STARTUP_MANIFEST` and `GLOBAL_SNAPSHOT`.

---

### TRIGGER_REPORT

Each sink sends this at the end of every measurement window (every 5 sim-seconds). It is
sent every window, whether or not the SLA is met — the optimizer reads `trigger_reason`
per path to decide whether to act.

A report can hold **several paths**: one sink window may see more than one route
(e.g. `so1→inflateOp@transitNodes[0]→si` and `so2→inflateOp@cloudNodes[1]→si`). Each route
has its own path object with its own P99, trend, and per-hop breakdown.

```json
{
  "type":           "TRIGGER_REPORT",
  "window_start_s": 1.0,
  "window_end_s":   6.0,
  "sink":           "si",
  "node":           "SimpleEdgeCloudEnvironment.cloudNodes[0]",
  "l_target_s":     2.000,
  "paths": [
    {
      "path_key":        "so1@pi3Bs[0]:inflateOp@transitNodes[0]:si@cloudNodes[0]",
      "events":          80,
      "p99_current_s":   2.295,
      "e2e_mean_s":      1.232,
      "p99_trend":       "STABLE",
      "budget_used_pct": 114.8,
      "trigger_reason":  "BREACH",
      "hops": [
        {
          "hop":           0,
          "to_op":         "inflateOp",
          "to_device":     "transitNodes[0]",
          "link_ms":       9.583,
          "processing_ms": 0.749,
          "cumulative_ms": 10.332,
          "queue_depth":   0,
          "bottleneck":    "OK"
        },
        {
          "hop":           1,
          "to_op":         "si",
          "to_device":     "cloudNodes[0]",
          "link_ms":       1171.893,
          "processing_ms": 0.163,
          "cumulative_ms": 1182.388,
          "queue_depth":   0,
          "bottleneck":    "NETWORK"
        }
      ]
    },
    {
      "path_key":        "so2@pi3Bs[1]:inflateOp@transitNodes[0]:si@cloudNodes[0]",
      "events":          76,
      "p99_current_s":   1.845,
      "e2e_mean_s":      1.103,
      "p99_trend":       "RISING",
      "budget_used_pct": 92.3,
      "trigger_reason":  "WARN",
      "hops": [
        {
          "hop":           0,
          "to_op":         "inflateOp",
          "to_device":     "transitNodes[0]",
          "link_ms":       9.102,
          "processing_ms": 0.749,
          "cumulative_ms": 9.851,
          "queue_depth":   0,
          "bottleneck":    "OK"
        },
        {
          "hop":           1,
          "to_op":         "si",
          "to_device":     "cloudNodes[0]",
          "link_ms":       982.400,
          "processing_ms": 0.163,
          "cumulative_ms": 992.414,
          "queue_depth":   0,
          "bottleneck":    "NETWORK"
        }
      ]
    }
  ]
}
```

#### Top-level field definitions

| Field | Type | Description |
|---|---|---|
| `type` | string | Always `"TRIGGER_REPORT"` |
| `window_start_s` | float | Simulation time at start of measurement window |
| `window_end_s` | float | Simulation time at end of measurement window |
| `sink` | string | Logical sink name (e.g. `"si"`) |
| `node` | string | Full OMNeT++ module path of the sink node |
| `l_target_s` | float | SLA latency target in seconds |
| `paths` | array | One object per distinct observed path through the network this window |

#### Path object field definitions

| Field | Type | Description |
|---|---|---|
| `path_key` | string | Full route id: `"sourceLabel:hop0Label:hop1Label:..."`, where each label is `"taskName@deviceName[idx]"`. This is the full physical route. |
| `events` | int | Event count on this path in this window |
| `p99_current_s` | float | P99 E2E latency for this path this window |
| `e2e_mean_s` | float | Mean E2E latency for this path this window |
| `p99_trend` | string | `"RISING"` / `"STABLE"` / `"FALLING"` — vs previous window (±5% threshold) |
| `budget_used_pct` | float | `(p99_current_s / l_target_s) × 100` |
| `trigger_reason` | string | `"OK"` / `"WARN"` (≥ 95% budget) / `"BREACH"` (> 100% budget) |
| `hops` | array | Per-hop breakdown along this path |

#### Hop field definitions

| Field | Type | Description |
|---|---|---|
| `hop` | int | Zero-indexed hop number |
| `to_op` | string | Logical operator/sink name at the destination of this hop |
| `to_device` | string | Physical device hosting `to_op` (e.g. `"transitNodes[0]"`) |
| `link_ms` | float | Mean one-way link delay arriving at `to_op` in milliseconds |
| `processing_ms` | float | Mean processing delay at `to_op` in milliseconds |
| `cumulative_ms` | float | Running sum of all `link_ms + processing_ms` up to and including this hop |
| `queue_depth` | int | Mean CPUCore queue depth at `to_op` over this window |
| `bottleneck` | string | `"OK"` / `"NETWORK"` / `"COMPUTE"` / `"BOTH"` |

**Note:** `from_op`/`from_device` are left out of each hop. The full route is already in
`path_key`, so the optimizer can read it from there to get the source→op→sink chain.

#### Bottleneck classification (implemented in Simulator)

```
fair_share_ms = (l_target_s * 1000) / num_hops

network_flag = link_ms     > fair_share_ms * 0.5
compute_flag = queue_depth >= 5

if network_flag AND compute_flag → "BOTH"
elif network_flag                → "NETWORK"
elif compute_flag                → "COMPUTE"
else                             → "OK"
```

---

### STARTUP_MANIFEST

Sent **once**, as soon as the optimizer connects to port 9998. It is the first message on
that connection, before any TRIGGER_REPORT or GLOBAL_SNAPSHOT. It holds the full replica
map from the placement XML, so the optimizer knows which devices are valid RE_ROUTE and
SPLIT_LOAD targets without having to guess.

```json
{
  "type": "STARTUP_MANIFEST",
  "sim_time_s": 0.000,
  "replicas_per_operator": 2,
  "operators": [
    {
      "operator": "inflateOp",
      "instances": [
        {"name": "inflateOp",    "device": "transitNodes[0]", "active": true},
        {"name": "inflateOp_r2", "device": "cloudNodes[1]",   "active": false}
      ]
    }
  ]
}
```

#### Field definitions

| Field | Type | Description |
|---|---|---|
| `type` | string | Always `"STARTUP_MANIFEST"` |
| `sim_time_s` | float | Always `0.000` — emitted before simulation advances |
| `replicas_per_operator` | int | Value of the `replicasPerOperator` ini parameter (1 active + N-1 dormant) |
| `operators` | array | One entry per operator category that has at least one instance |
| `operator` | string | Logical operator category name (e.g. `"inflateOp"`) |
| `instances` | array | All instances of this operator across all devices |
| `name` | string | Instance name from the placement XML (active = same as category; replicas = `category_r2`, `category_r3`, …) |
| `device` | string | Physical device in `name[index]` format (e.g. `"transitNodes[0]"`) |
| `active` | bool | `true` = receiving traffic at startup; `false` = dormant replica, available for RE_ROUTE or SPLIT_LOAD |

**Note:** Sources and sinks are never replicated and do not appear in this message. Only
`StreamingOperator` instances are listed.

**Note on reconnection:** if the optimizer disconnects and reconnects to port 9998, the
simulator sends `STARTUP_MANIFEST` again on the new connection. The map still shows the
startup state — the active/inactive flags do NOT include any RE_ROUTE or SPLIT_LOAD applied
since then. The optimizer should keep track of those changes from the ACKs it gets.

---

### GLOBAL_SNAPSHOT

Sent every N sim-seconds (configurable, default 10s), whether or not the SLA is met. It
gives the optimizer the load and link details of every device, so it can rank target
devices for RE_ROUTE and SPLIT_LOAD.

```json
{
  "type":       "GLOBAL_SNAPSHOT",
  "sim_time_s": 23.4,
  "devices": [
    {
      "device":                "transitNodes[0]",
      "cores_total":           4,
      "queue_depth_total":     89,
      "link_delay_ms":         10.5,
      "observed_link_delay_ms": 16.2,
      "link_cost_per_gb":      0.08
    },
    {
      "device":                "transitNodes[1]",
      "cores_total":           4,
      "queue_depth_total":     2,
      "link_delay_ms":         10.4,
      "observed_link_delay_ms": 10.8,
      "link_cost_per_gb":      0.08
    },
    {
      "device":                "cloudNodes[0]",
      "cores_total":           8,
      "queue_depth_total":     0,
      "link_delay_ms":         8.6,
      "observed_link_delay_ms": 8.6,
      "link_cost_per_gb":      0.20
    }
  ]
}
```

#### Device field definitions

| Field | Type | Description |
|---|---|---|
| `device` | string | OMNeT++ array name + index (e.g. `"transitNodes[0]"`) |
| `cores_total` | int | Number of CPUCore submodules on this node (from ini config) |
| `queue_depth_total` | int | Sum of all CPUCore queue depths on this node at snapshot time. Use as saturation indicator: 0 = idle, high = overloaded. |
| `link_delay_ms` | float | WAN delay from the shared edge router to this node (static, from ini config) |
| `observed_link_delay_ms` | float | Average actual link delay to this node measured from live traffic in the most recent sink window. Includes queuing and transmission effects not captured by the static value. **Use this for RE_ROUTE candidate scoring — it is more accurate than `link_delay_ms`.** Falls back to `link_delay_ms` if no traffic has passed through yet. |
| `link_cost_per_gb` | float | Egress cost in USD/GB (static: transit = 0.08, cloud = 0.20, edge = 0.00) |

**Note:** `cores_used` is left out. In OMNeT++, the useful load metric is
`queue_depth_total`: it is how many events are waiting to be processed. High queue
depth = compute bottleneck.

---

## Direction 2 — Optimizer → Simulator: Text Commands (TCP port 9999)

Commands are plain space-delimited text, one per TCP connection, terminated with `\n`.
The Optimizer connects, sends one command line, waits for the ACK line, then closes.

### Pre-creation constraint (applies to RE_ROUTE and SPLIT_LOAD)

RE_ROUTE and SPLIT_LOAD both need a **dormant replica** already on the target device.
`ECSBuilder` places the replicas at startup when it builds the extended placement XML, so
the valid `to_device` targets are fixed at startup and cannot be added to during the run.

If the optimizer targets a device with no replica, the simulator returns an ERROR ACK
(`ERROR RE_ROUTE inflateOp no replica pre-deployed on transitNodes[1]`). So the optimizer
must drop devices with no replica from its candidate list before sending a command. If the
list is then empty, no action is possible and it should send a HOLD.

The optimizer gets the replica map from the STARTUP_MANIFEST above; the same map is also
logged to the simulator's stdout at startup. (In a `path_key`, a device used as a hop for
an operator is active; a device in no path is a replica candidate or unused.)

### Command types

---

#### SPLIT_LOAD

Activate a pre-created dormant replica and begin round-robin load sharing with the original.

```
SPLIT_LOAD <operator> <replica> <strategy>
```

| Token | Description |
|---|---|
| `operator` | Logical name of the original operator (e.g. `inflateOp`) |
| `replica` | Logical name of the pre-created dormant replica (e.g. `inflateOp_r2`) |
| `strategy` | Load distribution strategy. Currently only `ROUND_ROBIN` supported. |

**Example:**
```
SPLIT_LOAD inflateOp inflateOp_r2 ROUND_ROBIN
```

**Simulator behaviour:** Looks up the `replica`'s IP address and adds it to the upstream
supervisor's round-robin list for `operator`. Messages already in flight on the old path
finish as normal; from now on, new messages are split evenly across both destinations.

**Pairs with MERGE_LOAD:** `SPLIT_LOAD` adds a replica; `MERGE_LOAD` removes one. You can
send several `SPLIT_LOAD` commands (one per dormant replica). Each `MERGE_LOAD` takes one
replica out of the active pool and puts it back in the dormant pool so it can be used again
later. Do not send `MERGE_LOAD` when only one active instance is left — the simulator
rejects it with `ERROR MERGE_LOAD ... only one active instance`.

---

#### RE_ROUTE

Move a logical operator from its current device to a different device by activating
the pre-created replica there and stopping traffic to the original.

```
RE_ROUTE <operator> <from_device> <to_device>
```

| Token | Description |
|---|---|
| `operator` | Logical name of the operator to move (e.g. `inflateOp`) |
| `from_device` | Current physical device in `name[index]` format (e.g. `transitNodes[0]`) |
| `to_device` | Target physical device (e.g. `transitNodes[1]`) |

**Example:**
```
RE_ROUTE inflateOp transitNodes[0] transitNodes[1]
```

**Simulator behaviour:** Turns on the replica on `to_device`, points all upstream
supervisor routing tables at the new device only, and turns off the original (takes it out
of routing). Messages already in flight on the old path finish on their own; the old queue
is not force-drained.

---

#### MERGE_LOAD

Undo a SPLIT_LOAD: take a replica out of the upstream round-robin pool and put it back in
the dormant list. From the next event on, traffic is split evenly across the instances that
are left.

```
MERGE_LOAD <operator> <device>
```

| Token | Description |
|---|---|
| `operator` | Logical operator category name (e.g. `inflateOp`) |
| `device` | Physical device hosting the replica to deactivate (e.g. `cloudNodes[1]`) |

**Example:**
```
MERGE_LOAD inflateOp cloudNodes[1]
```

**Simulator behaviour:** Removes `device` from the upstream supervisor's round-robin list
and resets the round-robin counter so the remaining instances share load evenly. Puts the
node back in `inactiveReplicaNodePaths` so a later SPLIT_LOAD can reuse it. Messages already
in flight on that path finish as normal.

**Guard:** Returns `ERROR` if `device` is the only active instance for `operator` —
deactivating the last node would orphan all traffic.

---

#### HOLD

The optimizer read the trigger report and decided to do nothing.

```
HOLD <reason>
```

| Token | Description |
|---|---|
| `reason` | One-word reason. Suggested values: `COMPUTE_SATURATED_NO_CAPACITY`, `TREND_SELF_CORRECTING`, `NO_BETTER_DEVICE` |

**Example:**
```
HOLD TREND_SELF_CORRECTING
```

**Simulator behaviour:** Logs the reason with current sim_time. No placement change.

---

### ACK response (Simulator → Optimizer, plain text)

Every command receives a single-line ACK before the TCP connection closes.

**Success:**
```
OK <action> <operator> <sim_time>
```

**Failure:**
```
ERROR <action> <operator> <reason...>
```

| Token | Description |
|---|---|
| `OK` / `ERROR` | Result status |
| `action` | Echoes the action keyword |
| `operator` | Echoes the operator name (use `-` for HOLD) |
| `sim_time` | Current simulation time in seconds (OK only) |
| `reason...` | Error description, may contain spaces (ERROR only) |

**Examples:**
```
OK SPLIT_LOAD inflateOp 23.4
OK RE_ROUTE inflateOp 31.0
OK HOLD - 18.0
ERROR SPLIT_LOAD inflateOp no dormant replica found for inflateOp
ERROR RE_ROUTE inflateOp no replica pre-deployed on transitNodes[1]
```

---

## Command send pattern (optimizer side)

SLAG's `nl.tue.optimizer.online` package is the client side; how it picks commands is
described in its `OnlineDecisionEngine` class.

```
FOR EACH trigger report received:
  1. Find worst-breaching path
  2. Identify bottleneck hop
  3. Query cached GLOBAL_SNAPSHOT for candidate devices
  4. Filter candidates against known replica map
  5. Select best candidate (min link_delay or min queue_depth)
  6. Build command string
  7. Open TCP connection to localhost:9999
  8. Write "COMMAND ...\n"
  9. Read ACK line
  10. Close connection
  11. Log command + ACK
```
