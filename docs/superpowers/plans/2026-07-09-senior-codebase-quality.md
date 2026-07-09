# Senior Codebase Quality Plan

> **For agentic workers:** Implement task-by-task. Prefer `subagent-driven-development` or `executing-plans`. Keep the suite green after every task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Evolve this repo so a hiring manager / senior reviewer can navigate it like intentional production software — clear boundaries, modular files, honest docs, and tests that prove behavior without depending on one 5.5k-line god class forever.

**Architecture approach:** **Strangler facade.** Keep `WarehouseSimulation` as the public façade (so API routes and 145 tests keep working), but extract domain types, pure helpers, and flow modules out of `engine.py` over multiple safe PRs. Do **not** rewrite the simulator. Do **not** add product features in this plan.

**Tech stack:** Python 3.11 + FastAPI + pytest; React 18 + Vite + Node test runner; existing orchestration package under `backend/orchestration/`.

**Success criteria (definition of “senior” for this repo):**

| Criterion | Target |
|-----------|--------|
| Green suite | `pytest backend/tests/` and `npm run test:unit` always pass |
| File size | No single source file > ~800 lines without a clear reason; `engine.py` shrinks in stages |
| Boundaries | Domain records, layout, inbound/outbound flow, snapshots, robot tick logic live in named modules |
| Tests | Split by domain; test factories for packages/orders/tasks; fewer ad-hoc private digs where easy |
| API | Routes grouped (sim control / studio / prerun) rather than one flat `app.py` |
| Docs | One accurate `ARCHITECTURE.md` + README that matches 36×27 / 12 robots / run commands |
| Reviewability | Each PR/commit is one concern and leaves tests green |

---

## Context — why this is not “senior” yet

The product is already ambitious and impressive. The **structure** still reads like a long research spike that worked:

| Hotspot | Reality |
|---------|---------|
| `backend/simulation/engine.py` | ~5.5k lines, **one class with ~322 methods** (`WarehouseSimulation`) plus domain records |
| `backend/tests/test_backend.py` | ~3.2k lines, **122 tests** in one file; **~268 calls** into private `simulation._*` methods |
| Orchestration package | Exists (`dispatch`, `traffic`, `charging`, …) but engine still owns most flow physics |
| Frontend | `createWarehouseRenderer.js` (~47 KB) and `createSimulationStore.js` (~28 KB) do many jobs |
| Docs | Roadmap phases “complete” but text lags (old robot counts / grid); README still has screenshot placeholder |
| API | Single `backend/api/app.py` mixes health/frame, studio ROI, prerun, CORS, globals |

Tests are green after the layout-drift fix. That green bar is the safety net for every extraction below.

---

## Recommended approach (and what we will not do)

### Do: incremental extraction behind a stable façade

```
API / tests / frontend
        │
        ▼
WarehouseSimulation  (thin façade: step, snapshots, reset, public control)
        │
        ├── domain/records.py          (PackageRecord, RobotRecord, …)
        ├── simulation/layout.py       (already good — keep as source of truth)
        ├── simulation/inbound_flow.py
        ├── simulation/outbound_flow.py
        ├── simulation/robot_runtime.py
        ├── simulation/snapshots.py
        └── orchestration/*            (already partially extracted)
```

### Do not

- Big-bang rewrite of the tick loop
- Introduce a new framework or DI container
- “Clean architecture” folder theater that breaks imports for no gain
- Refactor and feature-work in the same PR
- Chase 100% public-API tests before extraction (too expensive); improve factories first, then publicize only hot paths

### Alternatives considered

| Approach | Pros | Cons | Decision |
|----------|------|------|----------|
| **A. Strangler extraction (recommended)** | Safe, reviewable, interview-friendly story | Takes several PRs | **Choose** |
| B. Leave monolith, only docs/CI polish | Fast | Reviewers still open `engine.py` and bounce | Reject as primary |
| C. Full rewrite into services | Clean on paper | High regression risk; weeks of no demo | Reject |

---

## Critical files

| Path | Role in this plan |
|------|-------------------|
| `backend/simulation/engine.py` | Primary extraction source |
| `backend/simulation/layout.py` | Geometry source of truth — tests must follow this, not the reverse |
| `backend/orchestration/*` | Existing WCS services — call into, do not duplicate |
| `backend/api/app.py` | Split into routers later |
| `backend/domain/models.py` | API Pydantic models (keep separate from sim records) |
| `backend/tests/test_backend.py` | Split + shared `conftest` / factories |
| `backend/tests/test_phase1_layout.py` | Layout contract — keep green |
| `src/simulation/createSimulationStore.js` | Store + static warehouse placeholder |
| `src/renderers/createWarehouseRenderer.js` | Canvas draw modules |
| `README.md`, `Plan/11_…`, new `docs/ARCHITECTURE.md` | Truth and navigation |

**Reuse (do not reinvent):**

- `build_warehouse()`, `build_navigability_grid()`, conveyor/bin constants — `layout.py`
- `WarehouseControlSystem` — `backend/orchestration/core.py`
- `setup_function` / `teardown_function` / `_clear_background_workload` patterns in tests
- Existing pytest suite as regression oracle after every move

---

## Phase map (execution order)

```
Phase 0  Guardrails + docs truth          (1 short PR)
Phase 1  Extract domain records           (mechanical)
Phase 2  Split backend tests + factories  (makes later work safe)
Phase 3  Extract snapshot builders        (low behavior risk)
Phase 4  Extract inbound/outbound flow    (higher risk, smaller steps)
Phase 5  Extract robot runtime helpers    (optional if time)
Phase 6  API routers + prerun tests       (API clarity)
Phase 7  Frontend module split            (store/renderer)
Phase 8  Final polish + architecture doc  (hireable packaging of structure)
```

Each phase ends with: full `pytest backend/tests/` + `npm run test:unit` green, then commit.

---

## Phase 0 — Guardrails and honest documentation

**Why first:** Reviewers and future-you need a map before the file moves start.

### Task 0.1 — Architecture map doc

**Files:**
- Create: `docs/ARCHITECTURE.md`
- Modify: `README.md` (link to it; remove stale robot/grid claims if any remain)

Content outline (write for real, no TBD):

1. Runtime diagram (Python authority vs browser shell) — already in README, promote + refine  
2. Package map: `simulation` / `orchestration` / `domain` / `api` / `integration` / `analytics`  
3. Tick loop sequence: `step` → control pre-motion → motion → post-motion → replan  
4. Layout contract: `layout.py` is canonical; frontend static warehouse is bootstrap-only  
5. Explicit non-goals (no ROS, no multi-tenant auth yet)

- [ ] Write `docs/ARCHITECTURE.md` from actual code paths (`engine.step` → `_simulation_step` → `control_system.*`)
- [ ] Link from README “Architecture” section
- [ ] Fix remaining doc drift: 12 robots, 36×27 grid, 2 recv + 2 ship docks
- [ ] Commit: `docs: add architecture map and align README with current layout`

### Task 0.2 — Quality bar checklist (short)

**Files:**
- Create: `docs/ENGINEERING_STANDARDS.md` (1 page max)

Rules to encode:

- Prefer extract-over-grow for files > 800 lines  
- Layout numbers live only in `layout.py` (or derived from it)  
- New behavior needs a test in a **thematic** test module, not more spaghetti in a megafile  
- Public simulation API preferred; private `_` access allowed only in unit-style flow tests  

- [ ] Add the standards doc  
- [ ] Commit: `docs: engineering standards for modular simulation code`

---

## Phase 1 — Extract domain records out of `engine.py`

**Why:** Records are pure data. Moving them is low risk and immediately shrinks the god file’s top.

### Task 1.1 — `backend/simulation/records.py`

**Files:**
- Create: `backend/simulation/records.py`
- Modify: `backend/simulation/engine.py` (import + re-export for compatibility)
- Modify: any direct imports of records from `engine` (grep: `PackageRecord`, `TaskRecord`, `RobotRecord`, …)

Move these classes **as-is** (no behavior change):

- `PackageRecord`, `OrderLineRecord`, `OrderRecord`, `TaskRecord`
- `InboundManifestEntry`, `InboundTruckRecord`, `ShippingWaveRecord`
- `RobotRecord`, `StationRecord`, `WorkerRecord`

Plus any module-level constants that only exist for those records (keep tick/battery constants in engine or a new `backend/simulation/constants.py` if they are shared).

- [ ] Create `records.py` with moved dataclasses/classes  
- [ ] In `engine.py`: `from backend.simulation.records import *` (or explicit imports) and keep `__all__`-style re-exports so `from backend.simulation.engine import PackageRecord` still works  
- [ ] Run: `pytest backend/tests/ -q`  
  Expected: all pass  
- [ ] Commit: `refactor: extract simulation domain records from engine`

### Task 1.2 — Optional constants module

**Files:**
- Create: `backend/simulation/constants.py` if battery/tick constants clutter engine imports in tests

Move: `TICKS_PER_CELL`, `BATTERY_*`, `BLOCKED_THRESHOLD_TICKS`, conveyor tick constants, etc.

- [ ] Move constants; re-export from `engine` for test import stability  
- [ ] Run full backend tests  
- [ ] Commit: `refactor: centralize simulation constants`

---

## Phase 2 — Split tests and add factories (senior test hygiene)

**Why:** A 3.2k-line test file and 268 private digs make refactors scary. Split first so each extraction PR only touches related tests.

### Task 2.1 — Shared fixtures

**Files:**
- Create: `backend/tests/conftest.py`
- Create: `backend/tests/factories.py`

```python
# factories.py — sketch of required helpers
def make_package(sim, item_type="A", location="BIN", *, inventory_state="staged", **kwargs):
    pkg = sim._new_package(item_type, location, inventory_state=inventory_state)
    for k, v in kwargs.items():
        setattr(pkg, k, v)
    return pkg

def make_order(sim, item_type="A", **kwargs):
    order = sim._new_order(item_type)
    for k, v in kwargs.items():
        setattr(order, k, v)
    return order

def clear_workload(sim):
    # lift body from _clear_background_workload in test_backend.py
    ...
```

- [ ] Move `setup_function` / client / env setup patterns into `conftest.py`  
- [ ] Implement factories wrapping current private helpers  
- [ ] Keep one temporary import shim so old tests still collect  
- [ ] Commit: `test: add conftest and simulation factories`

### Task 2.2 — Split `test_backend.py` by theme

**Files (create, move tests without changing assertions):**

| New module | Themes (from current names) |
|------------|-----------------------------|
| `test_api_routes.py` | frame, health, reset, speed, policy, compare, experiment |
| `test_inbound_flow.py` | inbound conveyor, bins, trucks, receiving |
| `test_outbound_flow.py` | retrieve, placement band, checkout, shipping waves |
| `test_fleet_and_battery.py` | robots, charge, battery, blocked/stuck |
| `test_layout_and_nav.py` | navigability, docks, choke points (keep `test_phase1_layout.py` separate) |
| `test_orchestration.py` | control summary, predictive flow, WCS |
| `test_studio.py` | studio analyze/recommend if present |
| Shrink `test_backend.py` | delete after moves, or leave as thin re-export during transition |

- [ ] Move tests in chunks (1–2 modules per commit if needed)  
- [ ] After each chunk: `pytest backend/tests/ -q`  
- [ ] Final commit when `test_backend.py` is gone or < 200 lines of leftovers  

### Task 2.3 — Cover prerun (missing today)

**Files:**
- Create: `backend/tests/test_prerun.py`
- Modify: use `TestClient` against `/prerun` and `/prerun/frames` in `backend/api/app.py`

- [ ] Test: prerun with small minutes returns frames list with increasing ticks  
- [ ] Test: prerun sets ready flag / blocks conflicting ops if that is current behavior  
- [ ] Commit: `test: cover prerun endpoints`

---

## Phase 3 — Extract snapshot builders

**Why:** Snapshot methods are mostly pure “read state → dict”. Safe first behavior extraction.

### Task 3.1 — `backend/simulation/snapshots.py`

**Files:**
- Create: `backend/simulation/snapshots.py`
- Modify: `engine.py` methods `frame_snapshot`, `dashboard_snapshot`, and private `_*_snapshot` helpers

Pattern (keep `self` via functions taking simulation):

```python
def build_frame_snapshot(sim: "WarehouseSimulation") -> dict:
    sim._refresh_dock_modes()
    sim.snapshot_counter += 1
    return { ... }

def build_dashboard_snapshot(sim: "WarehouseSimulation") -> dict:
    ...
```

Façade:

```python
def frame_snapshot(self) -> dict[str, Any]:
    return build_frame_snapshot(self)
```

- [ ] Move frame + dashboard builders and their private helpers in **one** PR if tests stay green; if not, move helpers in groups (`_robot_snapshot`, flow snapshots, dock summaries)  
- [ ] Run full suite  
- [ ] Commit: `refactor: extract simulation snapshot builders`

---

## Phase 4 — Extract inbound / outbound flow modules

**Why:** These are the highest-value domain boundaries and the areas tests already stress.

### Task 4.1 — Outbound flow

**Files:**
- Create: `backend/simulation/outbound_flow.py`
- Move from engine (by name groups):
  - `_advance_outbound_flow`, `_inject_outbound_placement_band`
  - `_available_outbound_placement_cells`, `_set_outbound_placement_slot`
  - `_releasable_outbound_placement_candidates`
  - related checkout / sequencing helpers that only touch outbound slots

- [ ] Prefer functions `advance_outbound_flow(sim)` bound as methods or called from `_simulation_step`  
- [ ] Keep method names on façade during transition: `def _advance_outbound_flow(self): return advance_outbound_flow(self)` so tests calling `simulation._advance_outbound_flow()` keep working  
- [ ] Run outbound-themed tests first, then full suite  
- [ ] Commit: `refactor: extract outbound flow module`

### Task 4.2 — Inbound flow

**Files:**
- Create: `backend/simulation/inbound_flow.py`
- Move: `_advance_inbound_flow`, conveyor advance, bin injection, unload-from-dock helpers that are inbound-only

- [ ] Same façade-wrapper pattern as outbound  
- [ ] Run inbound + full suite  
- [ ] Commit: `refactor: extract inbound flow module`

**Risk control:** After each move, if a test fails, fix the move — do not “fix” by weakening assertions unless layout constants truly changed (we already aligned those).

---

## Phase 5 — Robot runtime extraction (timeboxed)

**Why:** Robot motion is ~29 methods; valuable but tangle-prone.

### Task 5.1 — `backend/simulation/robot_runtime.py`

Move only when Phase 4 is stable:

- `_robot_tick`, `_advance_robots`, path follow helpers
- battery drain helpers used only in motion
- blocked/stuck detection that is purely robot-local

Leave task generation / dispatch assignment in engine or orchestration (already partially in WCS).

- [ ] Extract with façade wrappers  
- [ ] Run fleet/battery tests + full suite  
- [ ] Commit: `refactor: extract robot runtime helpers`

**Stop condition:** If this phase starts needing behavior changes, park it and jump to Phase 6–8. Structural wins already land in 0–4.

---

## Phase 6 — API composition

### Task 6.1 — FastAPI routers

**Files:**
- Create: `backend/api/routes_sim.py` — health, frame, dashboard, reset, pause, resume, speed, policy, scenarios, compare, experiment, orchestration  
- Create: `backend/api/routes_studio.py` — studio_*  
- Create: `backend/api/routes_prerun.py` — prerun_*  
- Modify: `backend/api/app.py` — create app, middleware, include routers, lifespan runner  
- Keep: `backend/app.py` shim (`uvicorn backend.app:app`)

- [ ] Move handlers without changing paths or response shapes  
- [ ] Shared `simulation` instance stays in one module (e.g. `backend/api/deps.py` or `app.py`) to avoid circular imports  
- [ ] Run API-related tests + full suite  
- [ ] Commit: `refactor: split FastAPI routes by concern`

### Task 6.2 — Reduce module-level mutable prerun globals (light)

**Files:** `routes_prerun.py` / small `PrerunState` dataclass held on app state

- [ ] Replace bare `_prerun_*` globals with a single state object if easy  
- [ ] Tests from Task 2.3 must still pass  
- [ ] Commit: `refactor: encapsulate prerun state`

---

## Phase 7 — Frontend modularization

### Task 7.1 — Static warehouse bootstrap

**Files:**
- Create: `src/simulation/staticWarehouse.js` — `PRIMARY_LAYOUT`, `createStaticWarehouse`, rack helpers currently in `createSimulationStore.js`
- Modify: `createSimulationStore.js` to import them

- [ ] Move only; no visual change  
- [ ] Run `npm run test:unit`  
- [ ] Commit: `refactor: extract static warehouse bootstrap`

### Task 7.2 — Renderer draw modules

**Files:**
- Create: `src/renderers/drawLayout.js` — grid, aisles, docks, racks, zones  
- Create: `src/renderers/drawEntities.js` — robots, workers, packages, paths  
- Create: `src/renderers/drawFlows.js` — inbound/outbound flow overlays  
- Modify: `createWarehouseRenderer.js` — orchestration + RAF loop only  

- [ ] Preserve exported factory API used by tests  
- [ ] Run unit tests  
- [ ] Commit: `refactor: split warehouse renderer by layer`

### Task 7.3 — Env access hardening

**Files:** `src/studio/api/studioApi.js`, `src/studio/StudioApp.jsx`

- [ ] Use `import.meta.env?.VITE_*` consistently (same pattern as store fix)  
- [ ] Commit: `fix: safe Vite env access outside Vite runtime`

---

## Phase 8 — Final senior polish

### Task 8.1 — Public simulation test surface (small)

**Files:**
- Modify: `engine.py` — promote 2–3 factories used everywhere:

```python
def new_package_for_tests(self, ...):  # or keep _new_package but document as supported for tests
```

Prefer: document in `ENGINEERING_STANDARDS.md` that `factories.py` is the supported test API, and factories may call `_new_package` internally.

- [ ] Update factories to be the only place that touches the rawest private constructors where practical  
- [ ] Commit: `test: route package/order creation through factories`

### Task 8.2 — README / Plan truth pass

**Files:** `README.md`, `Plan/11_AMAZON_STYLE_SYSTEM_ROADMAP.md` (baseline section only)

- [ ] Align fleet size, grid, docks  
- [ ] Replace screenshot placeholder with instructions or a committed asset path under `docs/assets/` if you add images later  
- [ ] Commit: `docs: align roadmap baseline with current simulator`

### Task 8.3 — CI confidence

**Files:** `.github/workflows/ci.yml`

- [ ] Ensure CI runs the same commands as local (`pytest backend/tests/`, `npm run test:unit`)  
- [ ] Optional: add `npm run build` so broken Vite config fails CI  
- [ ] Commit: `ci: build frontend on PR`

---

## Verification (every phase)

```powershell
# Backend
.\.venv\Scripts\python.exe -m pytest backend/tests/ -q

# Frontend
npm run test:unit

# Optional smoke after API/router changes
.\.venv\Scripts\python.exe -c "from backend.app import app; print(app.title)"
```

Expected baseline (current): **145** backend tests pass; **12** frontend unit tests pass. Counts may grow with prerun tests; never drop.

Manual smoke (after Phase 6–7):

```powershell
.\run.ps1
# open http://localhost:5173/Automated-Warehouse/
# reset scenario, confirm robots move, open operations console
```

---

## Suggested PR / commit cadence (for GitHub history story)

1. Docs map + standards  
2. Extract records (+ constants)  
3. Test conftest/factories  
4. Split tests (can be 2–3 commits)  
5. Snapshots extract  
6. Outbound extract  
7. Inbound extract  
8. API routers  
9. Frontend splits  
10. CI + docs truth  

That history **itself** is senior signal: deliberate, reversible, green.

---

## Out of scope (explicit)

- AnyLogic integration implementation  
- New simulation features / layout redesign  
- Full type migration to mypy strict  
- WebSocket realtime protocol  
- Auth, multi-tenant, cloud deploy  
- Rewriting orchestration package  

---

## Effort guide

| Phase | Rough effort | Risk |
|-------|--------------|------|
| 0 Docs | 0.5 day | Low |
| 1 Records | 0.5 day | Low |
| 2 Tests split + factories + prerun | 1–2 days | Low–med |
| 3 Snapshots | 0.5–1 day | Low |
| 4 In/out flow | 1–2 days | Med |
| 5 Robot runtime | 1 day | Med–high |
| 6 API routers | 0.5 day | Low |
| 7 Frontend split | 1 day | Low |
| 8 Polish | 0.5 day | Low |

**Minimum hireable slice:** Phases **0–3 + 2.3 prerun tests + 8.2 docs** — reviewers see structure and discipline without finishing every extract.

**Full slice:** Through Phase 7.

---

## Execution notes for agents

1. Never mix a refactor PR with behavior changes.  
2. When moving methods, prefer **wrapper left behind** on `WarehouseSimulation` until all tests import from new modules.  
3. Grep for symbol names before deleting old definitions.  
4. If `engine.py` line count is the metric: record it in the PR description before/after.  
5. If a private method is only used by tests, prefer a factory over making it public forever.
