# Demo guide

A short walk through the operator console and what each part shows.

## One-line pitch

> I built a server-authoritative warehouse control brain and operator console: multi-robot fulfillment simulation, swappable policies, explainable ops tools, and an ROI studio that compares manual vs automated operations.

## 90-second demo script (record this)

**Prep (2 minutes, before recording):**

```powershell
.\run.ps1
# or: make run
```

Open `http://localhost:5173/Automated-Warehouse/`. Set speed to **2×–4×** so motion is visible. Use scenario **normal_day** (or **inbound_surge** if you want more chaos).

| Time | Show | Say (approx.) |
|------|------|----------------|
| 0–10s | Full canvas: docks, racks, robots, conveyors | “This is a mixed human–robot fulfillment sim. Python owns the warehouse; React only renders and controls.” |
| 10–30s | Zoom/pan attention on inbound → bins → robots stowing | “Packages flow receive → scan → bins → stow into 18 racks. Twelve AMRs with battery and health.” |
| 30–50s | Operations console / robot diagnostics on one robot | “Every robot is inspectable: task, path, battery, blocked reason. Control is a WCS layer, not a toy pathfinder.” |
| 50–70s | Reset / scenario, or **Pre-run** then replay | “Scenarios are seeded. Pre-run warms the system headlessly, then we replay frames — good for demos and analysis.” |
| 70–90s | Studio (or policy compare) | “Studio estimates robot count and ROI from a facility profile. Same codebase, business outcome.” |

**Recording tips (Windows):**

- Win+G (Xbox Game Bar) or OBS → 1080p, 30fps, crop to browser  
- Upload **unlisted** YouTube or Loom  
- Paste the link into the README “Demo video” line  

**Still capture (for README GIF):**

1. Win+Shift+S or ShareX/ScreenToGif  
2. Save under `docs/assets/console.gif` (create folder if needed)  
3. Uncomment the image line in `README.md`

## Live click path (practice once out loud)

1. Open app → confirm robots moving  
2. Open **Robot diagnostics** / ops panel → pick a busy robot  
3. **Pause** → scrub or explain queues → **Resume**  
4. **Reset** with a different scenario seed if UI allows  
5. **Pre-run** (if UI control present) or hit API then replay  
6. Open **Studio** / `demo.html` path → run analyze → show payback  

If anything fails, use the fallback API story: `GET /health`, `/frame`, `/dashboard`, `/compare`, `POST /studio/analyze`.
