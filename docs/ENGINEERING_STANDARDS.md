# Engineering standards

Short rules for keeping this repo reviewable and safe to change.

## File size and extraction

- Prefer **extract-over-grow** when a source file exceeds ~800 lines without a single clear responsibility.
- Keep `WarehouseSimulation` as a **stable façade** (`step`, `reset`, snapshots, control). Move internals behind modules; leave thin wrappers when tests still call `simulation._helper()`.
- Do not big-bang rewrite the tick loop. One concern per PR; suite green after each.

## Layout is single-source

- All grid geometry, dock coords, bin rows, conveyor paths, and charge cells live in (or are derived from) `backend/simulation/layout.py`.
- Tests assert against current `layout.py` values, not historical layouts.
- Frontend static warehouse must match backend layout for bootstrap rendering.

## Testing

- Run after every structural change:

  ```bash
  .venv/Scripts/python.exe -m pytest backend/tests/ -q   # Windows
  npm run test:unit
  ```

- Prefer thematic test modules (`test_outbound_flow.py`, `test_fleet_and_battery.py`, …) over growing a single megafile.
- Prefer `backend/tests/factories.py` for creating packages/orders/tasks once it exists. Private `_new_package` / `_new_order` access is allowed inside factories and deep unit tests, not scattered ad hoc across every test if avoidable.
- New behavior needs a test. Refactors should not weaken assertions to “make green.”

## API and domain models

- `backend/domain/models.py` = **HTTP/API** Pydantic contracts.
- `backend/simulation/records.py` = **in-sim** dataclasses. Do not merge them without a clear mapping layer.
- Route handlers stay thin: validate input, call simulation/analytics, return models.

## Commits and PRs

- One concern per commit when practical (`docs:`, `refactor:`, `test:`, `fix:`).
- Never mix feature work with large renames/extractions in the same change set.
- Record `engine.py` line count before/after large extractions in the PR description when relevant.

## What “done” looks like for structure work

- Imports still work (`uvicorn backend.app:app`, existing test imports).
- Full backend + frontend unit suites pass.
- A new contributor can open `docs/ARCHITECTURE.md` and find the tick loop and package map in under two minutes.
