# Phase 0 Metric Dictionary

## Purpose

This document freezes the meaning of the top-level metrics named in Phase 0 of [`11_AMAZON_STYLE_SYSTEM_ROADMAP.md`](./11_AMAZON_STYLE_SYSTEM_ROADMAP.md).

It exists so later phases can:

- extend metrics without silently redefining them
- distinguish current proxy metrics from future source-of-truth metrics
- keep dashboard language consistent with backend definitions

## Current Metric Surface

The current dashboard metric payload is produced in `backend/simulation/engine.py` and exposed through `backend/models.py` as `MetricsModel`.

The current live metric fields are:

- `inboundReceived`
- `outboundCompleted`
- `replenishmentsCompleted`
- `totalThroughput`
- `totalRobotDistance`
- `packagesInTransit`
- `robotsActive`
- `cbsConflictsResolved`
- `totalReplans`
- `avgNodesExpanded`
- `longestPath`
- `queueDepth`
- `racksAtThreshold`
- `throughputHistory`
- `bufferUtilizationHistory`
- `robotUtilization`
- `stockSummary`
- `avgRobotUtilization`
- `slotting`

## Frozen Top-Level Metrics

### 1. Throughput

Definition:

- customer-relevant completed work per simulated hour
- long term, broken down by `receive`, `stow`, `pick`, `pack`, and `ship`

Current proxy:

- `metrics.totalThroughput`
- `metrics.inboundReceived`
- `metrics.outboundCompleted`

Current limitation:

- current throughput is not true workflow throughput
- replenishment is counted, but station-stage completion does not exist yet

Future source of truth:

- workflow-stage completion events in the control layer and station model

### 2. On-Time Completion

Definition:

- fraction of customer orders completed within their committed SLA window

Current proxy:

- none

Current limitation:

- there are no real orders, SLAs, or completion deadlines yet

Future source of truth:

- order model, shipping timestamps, and SLA metadata

### 3. Travel Distance

Definition:

- total robot path length traveled
- plus future accounting for avoidable excess distance caused by congestion, detours, and churn

Current proxy:

- `metrics.totalRobotDistance`

Current limitation:

- current distance is raw traveled distance only
- there is no explicit decomposition into productive travel, wait-for-conflict time, or avoidable detour

Future source of truth:

- fleet metrics plus route-stability and congestion accounting

### 4. Dock Utilization

Definition:

- fraction of simulated time that each dock is actively occupied by receiving or shipping work

Current proxy:

- dock mode state exists, but no utilization metric exists

Current limitation:

- dock mode is not the same thing as dock occupancy or dock service time

Future source of truth:

- dock assignment timeline plus service start/end timestamps

### 5. Queue Age

Definition:

- waiting time distribution for dock queues, station queues, and order queues

Current proxy:

- queue depth only:
  - `metrics.queueDepth.inbound`
  - `metrics.queueDepth.outbound`
  - `metrics.queueDepth.waitingInbound`
  - `metrics.queueDepth.waitingOutbound`

Current limitation:

- queue size is visible, but queue age is not measurable

Future source of truth:

- timestamped queue entries and workflow-stage transitions

### 6. Congestion

Definition:

- contention cost caused by shared infrastructure, including:
  - wait ticks
  - blocked moves
  - queue spillback
  - route churn
  - detour distance

Current proxy:

- `metrics.cbsConflictsResolved`
- `metrics.totalReplans`
- `metrics.avgNodesExpanded`
- `metrics.longestPath`

Current limitation:

- current fields describe planning workload, not full operational congestion

Future source of truth:

- traffic management and scenario analytics instrumentation

### 7. Robot Utilization

Definition:

- fraction of simulated time robots spend in productive work

Current proxy:

- `metrics.robotUtilization`
- `metrics.avgRobotUtilization`
- `metrics.robotsActive`

Current limitation:

- current utilization is based on task/busy ticks
- it does not distinguish transport, wait, charging, blocked, fault, or idle-ready states

Future source of truth:

- richer robot state taxonomy with battery/fault awareness

### 8. Charging Uptime

Definition:

- fraction of fleet time that robots remain dispatchable with sufficient charge

Current proxy:

- none

Current limitation:

- no battery or charging model exists yet

Future source of truth:

- `BatteryState`, charger occupancy, and dispatch eligibility

### 9. Failure Recovery Time

Definition:

- elapsed time from fault onset to safe recovery, reassignment, or controlled shutdown

Current proxy:

- none

Current limitation:

- no explicit failure model exists yet

Future source of truth:

- fault events, exception handling workflow, and recovery timestamps

## Supporting Current Metrics

These are useful operational metrics in the current simulator, even though they are not the final Phase 0 scorecard:

| Metric | Why It Still Matters |
|--------|----------------------|
| `packagesInTransit` | Useful for understanding current robot carry load. |
| `racksAtThreshold` | Useful for current replenishment monitoring. |
| `stockSummary` | Useful for present-day storage visibility. |
| `bufferUtilizationHistory` | Useful while buffer racks remain part of the current model. |
| `slotting` | Useful as a placeholder layout-efficiency measure before adaptive slotting exists. |

## Naming Rules

Later phases should follow these rules when evolving metrics:

1. Do not silently reuse an old metric name for a different meaning.
2. If a current proxy becomes a richer future metric, document the transition in the roadmap and here.
3. Metrics shown in the UI should map directly to backend fields or documented derived values.
4. Derived frontend-only metrics should be labeled as derived, not source-of-truth.
5. New metrics should state:
   - definition
   - units
   - update cadence
   - source of truth

## Phase 1 Metric Impact

Phase 1 should not try to finish the whole metric system. It should focus on making these metrics more real:

- throughput
- queue age
- on-time completion

That means Phase 1 should introduce:

- real order timestamps
- workflow-stage timestamps
- queue entry timestamps
- station or staging completion events

Once those exist, the later phases can extend the metric surface without redefining the basics.
