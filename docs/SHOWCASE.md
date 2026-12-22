# Demo guide

A short walk through the operator console and what each part shows.

## One-line pitch

> I built a server-authoritative warehouse control brain and operator console: multi-robot fulfillment simulation, exclusive corridor tokens, arcade take-over, explainable influence trees, swappable policies, and an ROI studio.

## 90-second click path (record this)

**Prep (2 minutes, before recording):**

```powershell
.\run.ps1
# or: make run
```

Open `http://localhost:5173/Automated-Warehouse/`. Set speed to **2×–4×**. Scenario **normal_day** (or **inbound_surge** for more contention).

There is no demo video URL in the README until you actually record one.

| Time | Click | Show / say |
|------|--------|------------|
| 0–15s | Full canvas | “Python FastAPI owns the warehouse; React only renders. Sim ticks run off the API loop so `/frame` stays lean.” |
| 15–30s | Watch one-way aisles | **Corridor tint:** owned 3-cell segments light up with `R{id}`. Exclusive N=1 tokens, waiters go to a lay-by. |
| 30–45s | Click a robot | **Arcade steal:** WASD / click adjacent cell. FastAPI is still the only motion authority. Esc or click again to release. |
| 45–65s | Same robot, **Why this robot** panel | **Influence tree:** Goal / Constraints / Decision / Influences (~6 nodes). Hover a yields/holds node — both robots tint on the canvas. Dashboard-rate updates, not a fat `/frame`. |
| 65–75s | Pause | **Why-stopped badge** on waiting/blocked robots (`waiting corridor`, `yielding`). Badges skip when draw time is high unless paused. |
| 75–90s | Operations Console → Compare Policies (balanced vs throughput) | **A/B:** (Start it before recording: it simulates two minutes per policy and takes about 40–100 s to run.) two metric columns plus static last-frames from `GET /compare`. No second live sim. Pre-run + Replay is the heavy playback path. |

**Still of the tree:** [docs/assets/influence-tree.svg](assets/influence-tree.svg)

**Recording tips (Windows):** Win+G or OBS → 1080p, 30fps, crop to browser. Upload unlisted YouTube or Loom only after you have a real file, then paste that URL into the README.

## Live click path (practice once out loud)

1. Open app → robots moving, corridor tints on transfer aisles  
2. Click a robot → arcade HUD + influence tree for that id  
3. Hover an influence node → both robots highlighted  
4. Pause → why-stopped badges on blocked/waiting AMRs  
5. Resume → **Compare Policies** → two columns + static canvases  
6. Optional: Pre-run a few minutes and scrub Replay  

Fallback API story: `GET /health`, `/frame` (lean, no influences), `/dashboard` (`influences[]`), `/compare`, `POST /robots/{id}/take`.
