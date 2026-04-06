# AnyLogic Integration Architecture

## Intent

Prepare this repository to use AnyLogic as the warehouse environment while this codebase becomes the external robot-control brain.

The split should be:

- AnyLogic owns facility simulation:
  - conveyors
  - stations
  - workers
  - package flow
  - travel timing
  - facility animation
- This codebase owns orchestration:
  - task generation
  - dispatch
  - traffic policy
  - charging policy
  - deadlock recovery
  - prioritization
  - KPI logic

## Architectural Boundary

The new AnyLogic-facing boundary is the orchestration snapshot contract exposed by:

- `GET /orchestration/snapshot`

This endpoint is intentionally warehouse-control-centric rather than renderer-centric.

It exposes:

- robot execution state
- active tasks
- station queue state
- charge-slot ownership
- traffic state
- backlog state
- policy/strategy identity

This is the starting point for a future adapter where AnyLogic provides the environment state and consumes control decisions from this codebase.

## Responsibility Split

### AnyLogic should own

- facility geometry
- conveyor movement
- worker movement and service timing
- station occupancy
- item travel and handling simulation
- dock timing and throughput
- visual warehouse animation

### This codebase should own

- orchestration state machine
- task eligibility rules
- task arbitration
- robot dispatch
- congestion policy
- corridor ownership policy
- charging and parking policy
- recovery and deadlock handling
- performance metrics and policy comparison

## Integration Shape

The target production loop is:

1. AnyLogic advances simulated environment state
2. AnyLogic sends or makes available a normalized environment snapshot
3. This orchestration service evaluates workload, dispatch, traffic, charge, and recovery decisions
4. The service returns a decision payload
5. AnyLogic applies those decisions to robots and environment entities
6. Repeat on a deterministic step/event cadence

## MVP Adapter Contract

### Snapshot input

The control engine needs, at minimum:

- robots:
  - id
  - current location
  - battery
  - carried load
  - assigned task
  - health and blockage state
- tasks:
  - pending
  - assigned
  - blocked
  - completed
- stations:
  - queue depth
  - worker assignment
  - active work
- charging:
  - slot ownership
  - occupancy
- traffic:
  - congestion
  - blocked cells or corridor facts
- backlog:
  - inbound
  - stow
  - outbound

### Decision output

The next contract to add should return:

- task assignments
- route intents
- corridor reservations
- charge directives
- recovery directives
- priority overrides

## Migration Plan

### Step 1

Keep the current visual warehouse as a legacy demo surface.

### Step 2

Use the new orchestration snapshot endpoint as the stable backend-facing control contract.

### Step 3

Add a parallel decision contract for external environments.

### Step 4

Move current orchestration logic off simulator-specific assumptions and toward normalized environment inputs.

### Step 5

Treat the current browser warehouse as a demo client, not the primary architecture.

## Notes

- The current React warehouse remains valuable as a demo and debugging surface.
- It should no longer drive architectural decisions.
- The current visual shell is preserved under `legacy/visual-warehouse/`.
