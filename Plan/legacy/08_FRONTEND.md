# Frontend Architecture

## Stack

- React 18 with hooks
- HTML5 Canvas API for warehouse rendering
- Recharts for metrics charts
- Vite for build tooling
- GitHub Pages for hosting

No external UI component library. Custom CSS only. Keep dependencies minimal.

---

## Component Tree

```
App
├── SimulationEngine (non-rendering, runs in useRef + requestAnimationFrame)
├── WarehouseCanvas         (Canvas — main visualization)
├── ControlBar
│   ├── SpeedControl        (slider + pause button)
│   └── ResetButton
├── MetricsPanel
│   ├── ThroughputChart     (Recharts line chart)
│   ├── UtilizationBars     (per-robot utilization)
│   ├── QueueDepthDisplay   (inbound/outbound queue counts)
│   └── CBSMetrics          (conflicts resolved, replans)
├── RackStatusGrid          (12 rack stock indicators)
└── EventLog                (scrolling task feed)
```

---

## Simulation Engine

The simulation engine runs outside React state to avoid unnecessary re-renders. It uses a ref to hold simulation state and drives the Canvas directly.

```javascript
// simulationEngine.js
export function createSimulationEngine() {
  const state = initSimulationState();
  let lastTimestamp = null;
  let speedMultiplier = 1;
  let paused = false;
  let accumulatedTicks = 0;

  function tick(timestamp) {
    if (!paused && lastTimestamp !== null) {
      const elapsedMs = timestamp - lastTimestamp;
      const newTicks = (elapsedMs / 1000) * TICK_RATE * speedMultiplier;
      accumulatedTicks += newTicks;

      // Run whole ticks
      while (accumulatedTicks >= 1) {
        simulationStep(state);
        accumulatedTicks -= 1;
      }
    }
    lastTimestamp = timestamp;
    return state; // return current state for rendering
  }

  return { tick, setSpeed: (s) => speedMultiplier = s, pause: () => paused = true,
           resume: () => paused = false, getState: () => state };
}
```

In App.jsx:
```javascript
const engineRef = useRef(createSimulationEngine());
const [renderState, setRenderState] = useState(null);

useEffect(() => {
  let animId;
  function frame(timestamp) {
    const state = engineRef.current.tick(timestamp);
    setRenderState({ ...state }); // shallow copy triggers re-render
    animId = requestAnimationFrame(frame);
  }
  animId = requestAnimationFrame(frame);
  return () => cancelAnimationFrame(animId);
}, []);
```

The Canvas renderer reads from `renderState` and draws every frame. Metrics components read from `renderState` and update via normal React re-renders (60fps — Recharts handles this fine).

---

## Canvas Renderer

```javascript
// WarehouseCanvas.jsx
function WarehouseCanvas({ state }) {
  const canvasRef = useRef(null);

  useEffect(() => {
    if (!state) return;
    const ctx = canvasRef.current.getContext('2d');
    drawWarehouse(ctx, state);
  }, [state]);

  return <canvas ref={canvasRef} width={768} height={576} />;
}

function drawWarehouse(ctx, state) {
  ctx.clearRect(0, 0, 768, 576);
  drawFloor(ctx, state);
  drawWalls(ctx);
  drawRacks(ctx, state);
  drawDocks(ctx, state);
  drawPaths(ctx, state);       // CBS paths as colored lines
  drawPackagesAtDock(ctx, state);
  drawRobots(ctx, state);
  drawRackLabels(ctx, state);
}
```

### Drawing order (back to front)
1. Floor (light gray fill)
2. Rack backgrounds (darker gray rectangles)
3. Rack slot contents (colored squares for stored items)
4. Rack stock level bars (right side of each rack)
5. Dock zones (colored rectangles with labels)
6. Packages queued at inbound dock
7. CBS paths (translucent colored lines per robot)
8. Robots (colored circles with ID labels)
9. Carried package indicators (small squares above robots)
10. Rack labels (A-J, BUF-1, BUF-2)
11. Low stock / replenishment indicators

---

## Speed Control

```jsx
function SpeedControl({ onSpeedChange, onPause, paused }) {
  const [speed, setSpeed] = useState(1);
  const speeds = [0.5, 1, 2, 5, 10, 20];

  return (
    <div className="speed-control">
      <button onClick={onPause}>{paused ? 'Resume' : 'Pause'}</button>
      <div className="speed-buttons">
        {speeds.map(s => (
          <button
            key={s}
            className={speed === s ? 'active' : ''}
            onClick={() => { setSpeed(s); onSpeedChange(s); }}
          >
            {s}x
          </button>
        ))}
      </div>
    </div>
  );
}
```

---

## Layout

```
┌─────────────────────────────────────────────────────────────┐
│  Warehouse Automation Simulation          [Pause] [1x][5x][20x] │
├──────────────────────────────┬──────────────────────────────┤
│                              │  Metrics                     │
│                              │  ┌──────────────────────┐   │
│   Warehouse Canvas           │  │ Throughput chart      │   │
│   768 x 576                  │  └──────────────────────┘   │
│                              │  Robot utilization           │
│                              │  R0 ████████░░ 82%           │
│                              │  R1 ██████░░░░ 61%           │
│                              │  R2 ███████░░░ 71%           │
│                              │                              │
│                              │  Queue depth                 │
│                              │  Inbound: 2  Outbound: 1     │
│                              │                              │
│                              │  CBS conflicts resolved: 47  │
├──────────────────────────────┤  Replans: 23                 │
│  Rack Status                 ├──────────────────────────────┤
│  A ████░ 4/5  B ███░░ 3/5   │  Event Log                   │
│  C ██░░░ 2/5* D █████ 5/5   │  → R0: Stored Item C → C-2  │
│  E ░░░░░ 0/5! F ████░ 4/5   │  → R1: Retrieved A → outbound│
│  ...                         │  → Replenish triggered: E    │
└──────────────────────────────┴──────────────────────────────┘
* = replenishment triggered   ! = empty / outbound blocked
```

---

## CSS Architecture

Use CSS custom properties for theming. Single stylesheet `src/styles.css`.

```css
:root {
  --color-floor: #F5F5F0;
  --color-wall: #2C2C2A;
  --color-aisle: #E8E6DF;
  --color-rack: #D3D1C7;
  --color-inbound: #27500A;
  --color-outbound: #0C447C;
  --color-robot-0: #D85A30;
  --color-robot-1: #1D9E75;
  --color-robot-2: #534AB7;
  --panel-bg: #ffffff;
  --panel-border: #D3D1C7;
  --text-primary: #1A1A1A;
  --text-secondary: #5F5E5A;
  --font: 'Inter', system-ui, sans-serif;
}
```

---

## GitHub Pages Deployment

```json
// package.json
{
  "scripts": {
    "dev": "vite",
    "build": "vite build",
    "preview": "vite preview",
    "deploy": "vite build && gh-pages -d dist"
  },
  "dependencies": {
    "react": "^18.0.0",
    "react-dom": "^18.0.0",
    "recharts": "^2.8.0"
  },
  "devDependencies": {
    "vite": "^5.0.0",
    "@vitejs/plugin-react": "^4.0.0",
    "gh-pages": "^6.0.0"
  }
}
```

```javascript
// vite.config.js
export default {
  base: '/warehouse-sim/', // GitHub Pages repo name
  plugins: [react()],
}
```

Deploy: `npm run deploy` — pushes `dist/` to `gh-pages` branch automatically.
