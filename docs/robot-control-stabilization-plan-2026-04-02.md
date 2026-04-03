# Robot-Control Stabilization Plan

> Date: April 2, 2026
>
> Canonical execution plan for the next round of warehouse robot-control work. This document is separate from `docs/superpowers/plans/2026-03-31-warehouse-rebuild-template.md`, which remains historical architecture context and should not be rewritten as part of this effort.

## 1. Title And Intent

This plan breaks the warehouse robot-control overhaul into sequential phases and sets the execution rule for the next workstream: one phase at a time, with tests and measurable acceptance criteria before advancing.

The purpose is not to cosmetically tune robot motion. The purpose is to improve realistic warehouse behavior under load by fixing control correctness first, then relieving hotspot traffic, then reworking charging and dispatch balance, then replacing weak conflict handling, and finally upgrading the control architecture.

**Active phase:** Complete

## 2. Current System Diagnosis

The current system has a stronger warehouse flow model than traffic-control model.

- Inbound, bin staging, rack storage, outbound placement, conveyor flow, and worker ownership are now modeled explicitly.
- Robot planning uses prioritized path planning with local conflict handling, but it does not yet behave like a proper shared-resource traffic manager.
- The system is vulnerable in narrow shared areas, especially the outbound/right-side aisle and support-row approaches.
- Priority exists, but narrow-lane loser behavior is still only partially explicit and needs stronger corridor-level control.
- Charging and home behavior still create avoidable congestion and deadheading.
- Idle robots can remain in live traffic lanes instead of evacuating to safe lay-by positions.
- Dispatch logic still needs to balance store, retrieve, and charge pressure more deliberately under mixed load.
- The frontend contract now exposes core robot-state detail, but downstream tooling still needs clearer corridor and recovery semantics.

### Known Root-Cause Buckets

- **Control correctness gaps**
  - Dispatch starvation when fleet-cap accounting is wrong
  - No-path livelock when a robot keeps replanning without escalation
  - Payload-stranding risk when a faulted robot still owns live work
- **Traffic-control gaps**
  - No explicit corridor ownership
  - No mandatory backout-to-refuge behavior for losing robots
  - Weak narrow-aisle clearing rules
- **Charging and parking gaps**
  - Home/charge behavior is too tightly coupled
  - Support-zone traffic is not admission-controlled
  - Idle parking is not traffic-aware enough under load
- **Observability gaps**
  - Snapshot consumers can now distinguish core runtime states, but traffic-specific intent and recovery semantics are still coarse

### Phase 1 Status At Plan Start

The first three correctness items have already started landing in code:

- inflight-task counting for dispatch gating
- no-path escalation for robots with unmet pickup/dropoff goals
- recovery handling for robots that fault while still tied to active work
- frame-level robot observability fields are now exposed in the backend contract for:
  - `state`
  - `assignedTaskId`
  - `goalCell`
  - `blockageReason`
  - `chargingTargetCell`
- frontend diagnostics now consume the new frame-level robot fields to distinguish:
  - blocked robots
  - replanning robots
  - charging robots
  - faulted robots
  - waiting robots
- regression coverage now explicitly verifies:
  - blockage reasons clear after real robot progress
  - no-path dropoff failures retain payload ownership and recover back into dropoff flow
  - frame snapshots expose the richer robot observability surface
- a deterministic backend stall-diagnosis scenario now exists for repeated narrow-aisle blockage:
  - blocked ticks climb across repeated frame snapshots
  - `blockageReason` stays stable
  - `goalCell` stays stable
  - traffic heat and blocked-move counters reflect the same stall

Phase 1 is not complete because the new robot-state surface still needs broader regression coverage and any remaining frontend compatibility cleanup beyond the initial diagnostics panel and contract tests.

### Phase 1 Status

Phase 1 is complete enough to move on.

- dispatch-capacity gating now counts true inflight work
- no-path pickup and dropoff failures now escalate instead of silently livelocking
- payload-carrying recovery paths are covered for fault and no-path cases
- backend frame snapshots expose diagnosable robot runtime state
- frontend diagnostics and replay/store paths consume the richer robot-state contract
- deterministic stall-diagnosis coverage exists at the backend level

### Phase 2 Status At Start

The first hotspot-relief slice has now landed:

- outbound placement-band cells are explicitly marked as chokepoints
- right-side rack-to-outbound access cells are explicitly marked as chokepoints
- support-row approach cells are explicitly marked as chokepoints
- choke-point penalty has been increased so these hotspots influence dispatch and planning earlier
- idle robots now evacuate live chokepoints under pending work instead of waiting for a no-work parking cycle
- chokepoint conflict losers now receive explicit refuge/backout paths instead of only waiting in place
- evacuation is covered for both:
  - outbound/right-wall chokepoints
  - support-row chokepoints
- conflict backout is now covered for both:
  - contested chokepoint targets
  - head-on chokepoint swaps
- a deterministic right-wall hotspot scenario now verifies:
  - idle blockers start evacuating immediately
  - retrieve robots reach the placement band without accumulating blockage
  - the blocker exits the chokepoint on a bounded timeline
- short-horizon choke reservations now protect active right-wall and support-lane traffic from lower-priority robots entering already-claimed hotspot cells
- hotspot ownership now also gates entry at the segment boundary for:
  - the outbound/right-wall placement corridor
  - the support-row approach corridor
- deterministic throughput scenarios now verify:
  - multi-robot right-wall pressure keeps blockage bounded while retrieve robots still reach the placement band
  - support-approach yielding stays bounded and does not escalate into blocked/stuck health under local traffic pressure

### Phase 2 Status

Phase 2 is complete enough to move on.

- known outbound/right-wall and support-row hotspots are explicitly marked in the geometry
- hotspot penalties, refuge backout, idle evacuation, short-horizon cell claims, and segment-boundary ownership are all active
- idle blockers clear live choke lanes under pending work
- lower-priority robots are stopped at hotspot boundaries often enough to keep active traffic moving
- deterministic hotspot scenarios now cover:
  - immediate idle-blocker evacuation
  - bounded blockage under multi-robot right-wall load
  - bounded narrow-corridor yielding on the support approach

### Phase 3 Status At Start

The first charging-and-dispatch balancing slice has now landed:

- parking target selection is now conceptually separate from charger assignment
- charge dispatch now uses charger admission control:
  - prefer a free charging service cell
  - fall back to a queue cell when service cells are full
- low-battery robots are no longer treated as a blanket assignment ban:
  - safe one-more-task feasibility is now checked before charge recall
  - unsafe low-battery robots still get charge targets immediately
- fleet dispatch now evaluates task assignment before charge recall so safe low-battery robots can still be considered for pending work
- task assignment now has explicit workload-balancing floors under mixed backlog:
  - reserve store capacity when inbound/stow pressure exists
  - reserve retrieve capacity when outbound pressure exists
- task assignment now also applies a small charge-pressure reserve when multiple low-battery robots are waiting, so normal work does not consume all inflight capacity while charge demand is rising
- floor normalization now preserves the stronger side of mixed backlog pressure instead of deleting it while squeezing into the inflight cap
- inbound-heavy mixed load now raises store floors more aggressively when:
  - stow or waiting-inbound backlog has aged materially
  - predictive storage pressure is higher than outbound pressure
  - storage backlog is clearly outgrowing outbound backlog
- regression coverage now verifies:
  - low-battery robots still divert to charge and recover normally
  - safe low-battery work remains assignment-feasible
  - unsafe low-battery work is rejected and falls through to charge dispatch
  - a queue target is used when all charger service cells are occupied
  - mixed store/retrieve backlog no longer collapses into retrieve-only assignment under a tight inflight cap
  - charge pressure can reserve one inflight task slot when multiple low-battery robots are waiting
  - a safe low-battery robot keeps accepted stow work instead of being recalled home to charge
  - aged inbound-heavy mixed load can force full store-slot usage under a three-robot dispatch cap

### Phase 3 Status

Phase 3 is complete enough to move on.

- charging target selection is separated from idle parking target selection
- charger admission uses service cells first and queue cells when the support row is full
- low-battery robots only preempt to charge when task completion plus charge reachability is no longer safe
- task assignment now reserves capacity across store, retrieve, and charge pressure instead of behaving like one greedy global queue
- inbound-heavy stow pressure now survives floor normalization and drives more aggressive store assignment under mixed load
- regression coverage now proves both:
  - safe low-battery robots can keep working
  - aged inbound pressure drains store work harder instead of collapsing back into retrieve bias

### Phase 4 Status At Start

The first deadlock-recovery slice has now landed:

- the movement loop now builds a wait-edge graph for robot-vs-robot blocking cases
- direct wait cycles are now detected before traffic-induced fault escalation
- a deterministic deadlock victim is selected from the cycle instead of letting every robot age into `stuck`
- the victim is assigned an explicit refuge/backout path even outside chokepoint-only logic
- regression coverage now verifies a non-chokepoint head-on deadlock resolves into:
  - higher-priority robot holding position
  - lower-priority robot entering `deadlock recovery`
  - lower-priority robot receiving a real backout path rather than only accumulating blocked ticks

### Phase 4 Status

Phase 4 is complete enough to move on.

- hotspot segment ownership from Phase 2 now combines with explicit wait-edge tracking in the movement loop
- direct robot-vs-robot wait cycles are detected before they age into traffic-induced `stuck`
- deadlock victim selection now favors protecting:
  - payload-carrying robots
  - higher-priority task classes
  - robots with tighter task-deadline slack
- lower-priority victims now receive explicit recovery/backout paths both:
  - in chokepoint conflicts
  - in non-chokepoint head-on corridor deadlocks
- regression coverage now proves:
  - multi-node wait-cycle detection works at the graph level
  - non-chokepoint deadlock recovery respects deadline slack
  - repeated head-on conflicts recover without escalating into `stuck` or `OFFLINE` from traffic alone

## 3. Phase Roadmap Table

| Phase | Title | Primary Goal | Main Output | Advancement Gate |
| --- | --- | --- | --- | --- |
| 1 | Control Correctness And Observability | Fix correctness bugs and expose diagnosable robot state | Stable robot-state contract and regression coverage | No silent no-path stall, no hidden stranded payload, diagnosable robot runtime state |
| 2 | Hotspot Traffic Relief | Reduce worst live congestion without replacing the planner | Chokepoint-aware traffic relief and idle evacuation | Lower right-side congestion and better narrow-lane clearing |
| 3 | Charging, Parking, And Dispatch Balancing | Stop energy behavior from starving throughput | Workload-aware charge and dispatch balancing | Fewer unnecessary charge returns and better stow backlog drain |
| 4 | Conflict Resolution And Deadlock Recovery | Replace weak local yielding with explicit traffic management | Corridor ownership, refuge backout, deadlock recovery | Deterministic recovery from corridor conflicts and multi-robot cycles |
| 5 | Major Control-Architecture Upgrade | Replace heuristic control coupling with a clearer subsystem design | Separated control services and experiment-ready policy surfaces | Testable dispatch/traffic/recovery architecture under repeatable load |

## 4. Detailed Phase Specs

### Phase 1: Control Correctness And Observability

Focus on correctness bugs and missing visibility before broader architectural work.

#### Work Items

- Fix dispatch gating so only true inflight work counts against fleet capacity
- Escalate no-path robots instead of allowing silent replan livelock
- Ensure robots carrying payloads never strand work on fault or offline transitions
- Expose richer robot runtime state in snapshots:
  - `state`
  - `assignedTaskId`
  - `goalCell`
  - `blockageReason`
  - `blockedTicks`
  - `chargingTargetCell` or equivalent
- Add regression coverage for:
  - dispatch starvation
  - no-path escalation
  - carried-payload recovery
  - stuck and offline recovery paths
  - snapshot contract coverage for new robot observability fields

#### Expected Deliverables

- Backend snapshot contract updated first in `backend/models.py`
- Backend snapshot payloads updated in `backend/simulation/engine.py`
- Frontend/runtime consumers adjusted only where needed for contract compatibility
- Backend tests proving no silent no-path stall and no hidden payload stranding

#### Acceptance Criteria

- Idle dispatchable robots do not sit unused while pending work exists because of task-cap accounting
- No robot remains in `TO_PICKUP` or `TO_DROPOFF` with no progress and no escalation beyond the configured threshold
- No offline robot retains a live payload without an explicit recovery path
- Frontend snapshot consumers can distinguish waiting, blocked, replanning, charging, and faulted robots

### Phase 2: Hotspot Traffic Relief

Focus on reducing the worst live congestion without replacing the whole planner.

#### Work Items

- Mark outbound/right-wall aisle, support-row approaches, and placement-band entries as explicit chokepoints
- Add stronger penalties or soft reservations for hotspot cells
- Add idle-robot evacuation to lay-by or refuge cells when robots are sitting in active traffic lanes
- Prevent low-priority or idle robots from camping on choke cells
- Add throughput-oriented tests around outbound/right-side congestion and narrow-corridor clearing

#### Expected Deliverables

- Updated choke-point map in layout and planner inputs
- Traffic-cost or reservation logic that specifically targets known hotspots
- Idle-robot relocation behavior for active-load scenarios
- One deterministic hotspot scenario for before/after comparison

#### Acceptance Criteria

- Right-wall congestion duration decreases under load scenarios
- Idle robots relocate out of choke lanes when work is active
- Lower-priority robots clear enough space to let active traffic pass in narrow areas more consistently

### Phase 3: Charging, Parking, And Dispatch Balancing

Separate energy behavior from traffic blocking and backlog starvation.

#### Work Items

- Split charging behavior from home and parking behavior conceptually and in control logic
- Add charger admission control and queue cells instead of direct uncontrolled homing
- Add workload-aware charging dispatch:
  - finish task if safe
  - preempt to charge if not safe
- Reserve robot capacity across store, retrieve, and charge instead of using a single greedy pending-task pool
- Bias dispatch toward draining stow backlog when inbound pressure is rising

#### Expected Deliverables

- Explicit charging assignment policy
- Support-zone queue behavior that reflects capacity
- Dispatch quotas or equivalent balancing policy across store, retrieve, and charge
- One deterministic mixed-load scenario for charge-versus-throughput validation

#### Acceptance Criteria

- Robots do not return home or charge while stow work is waiting unless battery margin requires it
- Charging and support cells stop behaving as general congestion magnets
- Stow backlog drains more aggressively during inbound-heavy scenarios

### Phase 4: Conflict Resolution And Deadlock Recovery

Replace weak local yielding with explicit traffic management.

#### Work Items

- Introduce corridor ownership or token-based reservation for narrow shared segments
- Add refuge-cell search and forced backout behavior for losing robots
- Build a wait-for graph from blocked robots and detect cycles
- Add victim-selection rules for deadlock recovery based on priority, payload state, and SLA pressure
- Replan on meaningful triggers:
  - token loss
  - repeated blockage
  - cycle detection
  - destination invalidation

#### Expected Deliverables

- Corridor-control subsystem for the most failure-prone shared segments first
- Deterministic deadlock-recovery path for both corridor conflicts and multi-robot cycles
- Stress scenario for head-to-head corridor contention
- Stress scenario for cycle recovery

#### Acceptance Criteria

- Head-to-head corridor conflicts resolve by backing one robot to a refuge instead of indefinite waiting
- Multi-robot cycles are broken deterministically before robots fault from traffic alone
- Blocked time and fault rate fall materially in stress scenarios

### Phase 5: Major Control-Architecture Upgrade

Move from heuristic traffic behavior to a clearer control stack.

#### Work Items

- Split logic into:
  - `Workload Manager`
  - `Dispatcher`
  - `Planner`
  - `Traffic Manager`
  - `Charge Manager`
  - `Recovery Manager`
- Make corridor reservation a first-class control subsystem instead of a planner side effect
- Move to hierarchical planning where corridor routing and local pathing are distinct decisions
- Replace decorative policy and config surfaces with real pluggable decision points
- Expand experiment scenarios and benchmark harnesses to compare policies under load

#### Expected Deliverables

- Clear subsystem boundaries with testable inputs and outputs
- Policy-comparison scenarios in the experiment harness
- Reduced dependence on giant engine-local heuristics for behavior tuning

#### Acceptance Criteria

- Core dispatch, traffic, and recovery decisions are separated and testable
- Scenario experiments can compare policy choices without editing engine internals
- Load behavior improves in a measurable, repeatable way rather than through visual tuning

### Phase 5 Status

Phase 5 is complete.

- control orchestration now uses explicit internal managers for:
  - workload
  - dispatch
  - charge
  - recovery
  - planner construction
- existing policy IDs now resolve to real dispatch and traffic strategy metadata instead of functioning only as decorative labels
- dispatch and traffic strategies now feed live control parameters into the engine for:
  - dispatch floor bias
  - charge reserve behavior
  - segment reservation horizon
  - choke-cell reservation horizon
- planner creation is now routed through a planner manager and a planner facade instead of direct engine-local planner instantiation
- the planner facade now performs distinct:
  - corridor waypoint planning for hotspot corridors
  - local path planning for each route leg
- benchmark output now exposes planner-strategy and split corridor/local planning metrics for experiment comparison
- control-summary output now exposes the new internal manager and strategy IDs without breaking the existing contract
- backend regression coverage now proves:
  - Phase 1 through Phase 4 behavior remains intact
  - manager/planner metadata is present in the backend contract
  - benchmark output exposes comparable planner metrics
  - the full backend test suite passes after the architecture refactor

## 5. Acceptance Metrics

Every phase must define at least one deterministic scenario and one regression suite addition. Do not advance a phase on visual improvement alone.

### Mandatory Metrics

- blocked ticks per completed robot task
- no-path escalation count
- carried-payload fault count
- right-wall congestion dwell time
- support-row congestion dwell time
- stow backlog drain time under inbound-heavy load
- retrieve completion latency under mixed load
- charge queue wait time
- faulted or offline robot count caused by traffic

### Phase Gates

- **Phase 1 gate:** robot-state contract is diagnosable and correctness regressions are covered
- **Phase 2 gate:** hotspot congestion shows measurable improvement in deterministic stress runs
- **Phase 3 gate:** charge behavior no longer starves stow throughput under mixed load
- **Phase 4 gate:** deadlocks and corridor conflicts recover deterministically before traffic-induced faulting
- **Phase 5 gate:** major control subsystems are separated enough to compare strategies experimentally

## 6. Execution Rules

- Only one phase is implemented at a time.
- Each phase must land with tests before the next phase starts.
- Do not start architectural replacement work before Phase 1 correctness and observability are complete.
- Do not mix frontend and backend cleanup into Phase 1 except where required for snapshot-contract compatibility.
- When a phase starts, capture its deterministic scenario and success metrics first so the result can be measured, not guessed.
- Keep this document updated with phase status and advancement notes as work lands.

## Assumptions

- This document is the canonical execution plan for robot-control work starting April 2, 2026.
- `docs/superpowers/plans/2026-03-31-warehouse-rebuild-template.md` remains in place as historical architecture context.
- Phase 1 is the next implementation target.
- Frontend and backend drift cleanup remains a separate follow-on workstream unless Phase 1 snapshot changes require touch points.
