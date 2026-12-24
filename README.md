# Automated Warehouse Simulation

**A warehouse robot control simulation with a live operator console.** A Python control system runs a fleet of 4 to 24 robots through receiving, storage, and shipping: it assigns their work, plans their paths, manages traffic and charging, and recovers from faults.

| | |
|---|---|
| **Stack** | Python 3.11 · FastAPI · React 18 · Vite · Canvas · pytest · GitHub Actions |
| **Scale** | 36×27 grid · 4 to 24 AMRs (12 by default) · 8 dock workers · 18 racks · receive→store→ship flow |
| **Repo** | [github.com/AevarOfjord/automated-warehouse-simulation](https://github.com/AevarOfjord/automated-warehouse-simulation) |

![Demo: robots at work, a robot driven by hand, and a paused robot explaining why it waits](docs/assets/demo.gif)

**[Watch the full demo](docs/assets/demo.mp4)**, or follow the same steps yourself in the [demo guide](docs/SHOWCASE.md).

```
Truck → receive → label/scan → bins → robot put-away → racks
      → robot retrieval → outbound conveyor → checkout scan → ship
         (+ battery charging, robot faults and recovery)
```

### Result: finding what held the fleet back

At twice the normal order volume the same 12 robots now ship **40% more packages**, and on a normal day 88% of orders leave on time instead of 80%. No robots were added and none were made faster.

| Average of several random seeds, 10 simulated minutes each | Before | After |
|---|---|---|
| Normal day: orders on time | 79.6% | **88.2%** |
| Double volume: packages shipped | 72 | **101** |
| Double volume: orders on time | 16% | **45%** |
| Robots taken out of service, normal day | 28.5 | **9.2** |
| Robots overlapping another robot, counted every tick, normal day | 558 | **0** |

The cause was right of way, not robot count. A robot could be told to wait for a cell that was reserved by the robot *behind* it, so neither moved until both were declared stuck and taken out of service. The fixes:

- A reservation no longer holds back a robot that is ahead of the one that made it.
- A robot waits when the robot in front of it is told to wait, instead of driving into the same cell.
- Several robots can drop off side by side at the outbound wall, which used to serve one at a time.
- Idle robots move out of the way, and idle outbound robots help with put-away.
- Put-away counts the real driving distance, and an order for an item that is out of rack stock is served straight from the inbound bin.

Normal day uses 8 seeds and double volume uses 4. None of them were used while tuning. In the other seven scenarios (4 seeds each, shorter runs) the average on-time rate went up in six and stayed level in the robot fault burst. Most orders that are still late are waiting for an item that has not arrived at the warehouse yet.

### Result: planning robots together instead of one by one

The **Joint planning** policy plans all moving robots together with conflict-based search (CBS). It uses the same settings as **Balanced**, so comparing the two in the console shows what the planner alone changes.

| Average of 16 random seeds, 10 simulated minutes each | One by one | Together |
|---|---|---|
| Normal day: orders on time | 84.1% | 83.3% (no real difference) |
| Normal day: time robots spend waiting | 723 | **626** |
| Double volume: orders on time | 36.2% | **43.4%** |
| Double volume: packages shipped | 93.5 | **97.8** |
| Double volume: time robots spend waiting | 889 | **607** |
| Double volume: robots declared stuck | 1.6 | **0.4** |

Waiting is in robot-ticks. The seeds were not used while building or tuning the planner.

**It only pays off when the floor is busy.** To see how much any planner could gain, I also ran the same seeds with robots that drive straight through each other. That shipped no more on a normal day and 4% more at double volume, with 43.4% on time. Joint planning does as well as that, so with 12 robots on this floor there is little left for a planner to win. In shorter runs of the other seven scenarios (6 seeds each), the on-time rate rose clearly in one, low stock (78% to 85%), and stayed within the noise in the rest. Balanced is still the default: it does as well on a normal day and plans faster.

### Result: how many robots, and when planning together matters

The fleet can be any size from 4 to 24 robots. I ran both planners on several fleet sizes and three order volumes, with the same 16 seeds and 10 simulated minutes each.

| Orders on time, one by one → together | 12 robots | 16 robots | 20 robots | 24 robots |
|---|---|---|---|---|
| Normal volume | 84% → 83% | 86% → 89% | not run | 88% → 89% |
| Double volume | 44% → 48% | 78% → 79% | 80% → 80% | 78% → 79% |
| Triple volume | 13% → 15% | 21% → 25% | 43% → **64%** | 63% → **74%** |

- **More robots help until the orders run out.** At double volume, going from 12 to 16 robots takes on-time orders from 44% to 78%, and more robots than that add nothing. On a normal day 8 robots do about as well as 24.
- **Planning together matters when a large fleet is also busy.** At triple volume with 20 robots it ships 166 packages instead of 154 and cuts waiting almost in half. With 24 robots, 0.3 robots per run get declared stuck instead of 6.9.
- **Everywhere else it changes little.** Robots always wait less, but at normal and double volume the on-time differences are small and mostly within the noise. A large fleet alone is not enough, because robots without work don't get in each other's way.

Here, double and triple volume multiply trucks, orders and shipping waves. The double volume in the section above kept the normal number of waves, so orders arrived in larger batches and its on-time rates are lower. Repeat the study with `python scripts/fleet_study.py --seeds 301-316 --volumes 1,2,3`.

### What I built (portfolio highlights)

- **Python simulation authority** with a thin React shell — browser never owns sim truth; frame/dashboard polling + RAF canvas rendering  
- **WCS-style orchestration** — inventory truth, flow control, task generation, fleet dispatch, traffic management  
- **Multi-robot operations** — roles (inbound/flex/outbound), battery/charging, blockage recovery, choke points, prioritized space-time A* and conflict-based search planners (C++ with a Python fallback)  
- **Ops tooling** — scenario presets, seeded policy A/B compare (metrics + static frames), replay/pre-run, influence tree, robot diagnostics  
- **Engineering hygiene** — backend (pytest) and frontend (Node) test suites run in CI, modular extract of flows/API/docs ([architecture](docs/ARCHITECTURE.md))

---

## Quick start (Windows)

`make` on Windows often fails because older Makefiles assumed Linux paths (`.venv/bin/python`, bash, `lsof`). This repo supports Windows, but the **reliable** path is PowerShell:

```powershell
# once (if deps missing)
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
npm install

# every time — backend :8000 + frontend :5173
.\run.ps1
```

Open **http://localhost:5173/Automated-Warehouse/**

**Arcade:** click a robot on the canvas, then WASD or click an adjacent cell. Esc releases it back to WCS. Corridor ownership is tinted on the floor and listed on `GET /frame` as `corridors`. The live viewer stays smooth because sim ticks run off the API event loop. Details: [docs/ARCADE_AND_CORRIDORS.md](docs/ARCADE_AND_CORRIDORS.md).

Optional with Make (requires GNU Make; now Windows-aware):

```powershell
make install
make run          # delegates to run.ps1 on Windows
make back         # backend only
make front        # frontend only
make test
```

macOS / Linux: `make install` then `make run`.

---

## What it models

### End-to-end fulfillment workflow

```
Truck arrives → receiving conveyor → label/scan gates → loop conveyor → inbound bins
  → robot put-away → storage racks
  → robot retrieval → outbound conveyor → checkout gate
  → shipping dock → truck pickup
```

Battery charging, random robot faults, and recovery run alongside the main flow.

### Warehouse layout (36 × 27 grid)

- **18 storage racks** — 3 levels × 6 racks, 5 slots each, `reserve` location class
- **2 receiving docks + 2 shipping docks** — shared truck-facing bays at the bottom edge
- **Inbound flow** — straight conveyor → label gate → scan gate → loop conveyor → 18 inbound bins
- **Outbound flow** — placement column → outbound conveyor → checkout gate → shipping workers
- **Charging** — one home/charge cell per robot, in vertical stacks of four. The default fleet uses three stacks, and larger fleets open up to three more
- **Maintenance** — 2-spot bay near charging, where offline or stuck robots return to service

### Fleet — 4 to 24 robots

The default is 12. Pick another size in the console, or pass `robots` to the API, and the run restarts with it. A third of the robots prefer inbound work, a third outbound, and the rest are flex. Each has explicit battery and health state, and its own charger. The limit on tasks in progress grows with the fleet. The orders, workers and conveyors stay the same. The roles are preferences: flex robots do both kinds of work, and outbound robots help with put-away when no order is waiting, keeping two in reserve. Health is one of `ok`, `low_battery`, `charging`, `blocked`, `degraded`, `offline`, `stuck`. Faulted robots recover automatically. Robots move slower when loaded, turning, degraded, or in the charging and maintenance areas.

### Workers — 8 people

Four receiving and four shipping workers move packages between the docks and conveyors. They take breaks, which limits dock throughput, and robots stop rather than enter a cell a worker is standing in.

### Storage

Each put-away scores every free slot by the driving distance from the bin to the slot and on to the outbound wall, local congestion, how full the rack is, and whether nearby racks hold items often ordered with it. Demand velocity, a short-term forecast, and stockout risk are recalculated on a fixed cadence and shown on the dashboard.

**Cross-docking.** When an order needs an item that is out of rack stock but waiting in an inbound bin, a robot takes it straight to the outbound conveyor instead of storing it first.

### Traffic management

One-way transfer lanes, choke-point reservations with right of way for the robot in front, **exclusive corridor tokens (one robot per 3-cell aisle segment)**, congestion-weighted routing, and a decaying congestion heatmap.

**By default, path planning is prioritized space-time A\*.** Robots are planned one at a time in task-priority order. Each path reserves its cells and moves over time, and every later robot plans around those reservations. This is fast and simple, but it isn't optimal or complete: a low-priority robot can be left without a path and has to wait for a later replan. The planner looks 96–140 time steps ahead, depending on the policy, and replans as tasks and blockages change.

**The Joint planning policy uses conflict-based search instead.** Each robot starts on the route it would take alone. Where two routes collide, the search tries letting either robot give way and carries on from the most promising set of routes. Robots already on their way can give way too, which the default planner never asks of them. It also knows the one-robot-per-aisle-segment rule, which the default planner finds out about only when a robot is stopped at the entrance.

Real robots drift from a plan, because loaded, turning, and degraded robots are slower. So the plan is carried out by its *order* rather than its clock: a robot enters a cell once everyone planned before it has left. If that ever takes too long, the normal right-of-way rules take over.

Limits: it resolves collisions in the next 24 steps and gives up after 64 attempts (24 in Python), then uses the default planner for that replan. That happened in about 4% of replans in a check of the C++ version. Long waits for one robot in a narrow lane are its weak spot. Routes are good but not guaranteed to be the cheapest. A replan takes about 8 ms on average in C++, against 4 to 6 ms for the default planner. The Python version averages about 45 ms, with occasional pauses of up to a second.

Both planners are written in C++ and compiled on first run when a compiler is available. Otherwise equivalent Python versions run, which is what to expect on Windows. CI tests the Python versions.

See [docs/ARCADE_AND_CORRIDORS.md](docs/ARCADE_AND_CORRIDORS.md).

### Arcade take-over

Click a robot (or `POST /robots/{id}/take`) and drive it with WASD / click-to-adjacent cell. Release returns it to the WCS. FastAPI is the only motion authority.

### Warehouse Control System (WCS)

The control logic is split into separate service objects:

| Service | Responsibility |
|---|---|
| Inventory truth | Package state and storage statistics |
| Predictive flow control | Balance inbound and outbound pressure |
| Task generation | Create and queue robot work |
| Fleet dispatch | Assign tasks, charging, and recovery |
| Traffic management | Corridor ownership and replanning |
| Station scheduling | Worker breaks and station queues |

Control state is exposed at `GET /orchestration/snapshot` as a structured contract suitable for bridging to external simulators.

### Policies

Four policy bundles (`balanced`, `joint_planning`, `throughput`, `distance_efficient`) can be swapped while the simulation runs. A bundle changes how many tasks run at once, the minimum work reserved for storing and retrieving, how many items each shipping worker can have on the way, how often robots replan, how far ahead they plan and reserve, and whether they are planned one by one or together. Bundles also name a slotting and a station-scheduling policy, but those two are labels only for now: every bundle uses the same slotting and station logic.

### Not active yet

Some parts exist in the code but don't run in the current layout:

- **Pick, pack, and exception stations.** Robots deliver straight to the outbound conveyor, so no package is routed through these stations. The console leaves out their counters, and no scenario depends on them.
- **Replenishment.** It moves stock into fast-pick racks, and all 18 racks are currently reserve storage.

### Analytics and operations console

- **Replay** of the last 25 seconds, and a fast **pre-run** of up to 30 simulated minutes, both with a timeline you can scrub
- **Fleet size** from 4 to 24 robots
- **Seeded scenario presets** (normal day, inbound surge, outbound cutoff rush, low stock, blocked aisle, charger congestion, worker breaks, robot fault burst). Order volume is sized for 12 robots; the cutoff rush and low stock presets are stress cases that are expected to run late.
- **Before/after policy comparison** — same scenario and seed, two policies
- **Dock use, dock worker and fleet** dashboards
- **Throughput by workflow stage** and queue ages

### Reproducible experiments

Seeded scenario catalog (`config/scenarios/catalog.json`) and policy bundles (`config/policies/catalog.json`). `make experiment` saves a structured run artifact to `artifacts/runs/`; `GET /experiment` returns the same artifact without saving it. Benchmark harnesses for backend tick throughput and renderer frame budget.

---

## Architecture

```
Python FastAPI backend              Browser React shell
──────────────────────              ───────────────────
WarehouseSimulation                 createSimulationStore
  └─ WarehouseControlSystem           polls /frame      (100 ms)
       inventory_truth                polls /dashboard  (1.5 s)
       task_generation                polls /health     (2 s)
       fleet_dispatch               createWarehouseRenderer
       traffic_management             imperative RAF canvas loop
       station_scheduling           React panels
  └─ Path planner                     OperationsConsole + replay
       prioritized space-time A*      MetricsPanel
       or conflict-based search       RobotDiagnosticsPanel
       C++, or Python as fallback     RackStatusGrid + EventLog
```

The Python backend is the only simulation authority. The browser is a rendering and control shell — simulation state never lives in the frontend.

**Deeper map:** [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) (tick loop, package boundaries, layout contract).  
**How we change code:** [docs/ENGINEERING_STANDARDS.md](docs/ENGINEERING_STANDARDS.md).

---

## More commands

```bash
make install       # create .venv, install Python + Node deps
make run           # FastAPI :8000 + Vite :5173
make back          # backend only
make front         # frontend only (backend must be running)
make test          # pytest + frontend unit tests
make bench         # structured JSON benchmark reports
make experiment    # save a run artifact to artifacts/runs/
python scripts/fleet_study.py --help   # compare policies across fleet sizes and seeds
```

---

## HTTP API

| Route | Description |
|---|---|
| `GET /health` | Paused state, speed, current tick |
| `GET /frame` | Robot positions, rack stock, queue snapshots |
| `GET /dashboard` | Full operational dashboard, including typed `influences[]` |
| `GET /orchestration/snapshot` | WCS control state |
| `GET /reset?scenario&seed&policy&robots` | Reset with config |
| `GET /pause` / `/resume` | Simulation control |
| `GET /speed?value` | Live speed multiplier (0.5×–4×; use pre-run for fast-forward) |
| `GET /policy?value` | Swap the active policy bundle |
| `GET /scenarios` | Scenario and policy catalog |
| `GET /compare?...` | Before/after policy benchmark (identical seed) |
| `GET /experiment?...` | Structured run artifact (returned, not saved) |
| `POST /robots/{id}/take` | Arcade take-over (one robot) |
| `POST /robots/{id}/command` | WASD / adjacent-cell drive command |
| `POST /robots/{id}/release` | Return the robot to WCS |

---

## Tech stack

| Layer | Technology |
|---|---|
| Simulation engine | Python 3.11, FastAPI, uvicorn |
| Path planner | Prioritized space-time A* with cell and edge reservations, or conflict-based search; C++ extension, Python fallback |
| Frontend framework | React 18, Vite |
| Rendering | HTML5 Canvas, imperative RAF loop |
| Tests | pytest (backend), Node built-in test runner (frontend) |
| CI | GitHub Actions |

---

## Project structure

```
backend/
  api/                      FastAPI app + routers (sim, prerun)
  simulation/
    engine.py               WarehouseSimulation façade + tick loop
    layout.py               Canonical geometry
    records.py              Domain dataclasses
    inbound_flow.py / outbound_flow.py
    snapshots.py            Frame/dashboard builders
    pathfinding.py / joint_planning.py / planner.py
  orchestration/            WCS services
  domain/                   API models, scenarios, policies
  analytics/                Benchmarks and experiment artifacts
src/
  simulation/               Polling store + staticWarehouse bootstrap
  renderers/                Canvas renderer
  components/               Operator panels
docs/
  ARCHITECTURE.md  ENGINEERING_STANDARDS.md  SHOWCASE.md
```
