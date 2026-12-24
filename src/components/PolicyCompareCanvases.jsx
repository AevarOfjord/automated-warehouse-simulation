import { memo, useEffect, useRef } from 'react';
import { drawDynamicScene, drawStaticScene, setupCanvas } from '../renderers/createWarehouseRenderer.js';

// The snapshot has no stock, and the live racks belong to another run, so draw the racks empty.
function emptied(racks = []) {
  return racks.map((rack) => ({
    ...rack,
    stockLevel: 0,
    slots: rack.slots.map((slot) => ({ ...slot, packageId: null })),
  }));
}

function paint(background, foreground, warehouse, lastFrame, racks) {
  if (!background || !foreground || !warehouse || !lastFrame) {
    return;
  }
  const bgCtx = setupCanvas(background, 1);
  const fgCtx = setupCanvas(foreground, 1);
  const robots = (lastFrame.robots ?? []).map((robot) => ({
    plannedPath: robot.plannedPath ?? [robot.cell],
    pixelPos: robot.pixelPos ?? { x: 0, y: 0 },
    targetPixelPos: robot.targetPixelPos ?? robot.pixelPos ?? { x: 0, y: 0 },
    batteryState: robot.batteryState ?? { levelPercent: 100 },
    health: robot.health ?? { status: 'ok', blockedTicks: 0 },
    ...robot,
  }));
  // The compared runs can have another fleet size than the live one, so draw their own chargers.
  const chargers = robots.map((robot) => robot.homeCell);
  const state = {
    warehouse: {
      ...warehouse,
      chargingArea: { ...warehouse.chargingArea, cells: chargers, serviceCells: chargers },
      parkingSpots: chargers,
    },
    primaryRacks: emptied(racks.primaryRacks),
    bufferRacks: emptied(racks.bufferRacks),
    dockModes: lastFrame.dockModes ?? {},
    inboundQueue: [],
    stagedInbound: [],
    inboundFlow: null,
    outboundFlow: null,
    outboundQueue: [],
    robots,
    workers: [],
    corridors: lastFrame.corridors ?? [],
  };
  drawStaticScene(bgCtx, state);
  drawDynamicScene(fgCtx, state, { reducedQuality: true, paused: false });
}

const SnapshotCanvas = memo(function SnapshotCanvas({ title, lastFrame, warehouse, racks }) {
  const backgroundRef = useRef(null);
  const foregroundRef = useRef(null);

  useEffect(() => {
    paint(backgroundRef.current, foregroundRef.current, warehouse, lastFrame, racks ?? {});
  }, [warehouse, lastFrame, racks]);

  if (!lastFrame) {
    return (
      <div className="policy-ab-canvas-empty">
        <p className="small-note">No snapshot yet. Run Compare Policies.</p>
      </div>
    );
  }

  return (
    <div className="policy-ab-canvas">
      <div className="policy-ab-canvas-label">{title}</div>
      <div className="policy-ab-canvas-stack">
        <canvas ref={backgroundRef} />
        <canvas ref={foregroundRef} />
      </div>
    </div>
  );
});

export const PolicyCompareCanvases = memo(function PolicyCompareCanvases({
  comparison,
  baselineLabel,
  candidateLabel,
  warehouse,
  primaryRacks,
  bufferRacks,
}) {
  const racks = { primaryRacks, bufferRacks };
  return (
    <div className="policy-ab-canvases">
      <SnapshotCanvas
        title={baselineLabel}
        lastFrame={comparison?.baselineReport?.lastFrame}
        warehouse={warehouse}
        racks={racks}
      />
      <SnapshotCanvas
        title={candidateLabel}
        lastFrame={comparison?.candidateReport?.lastFrame}
        warehouse={warehouse}
        racks={racks}
      />
    </div>
  );
});
