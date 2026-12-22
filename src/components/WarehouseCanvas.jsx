import { useEffect, useRef, useState, useSyncExternalStore } from 'react';
import { GRID } from '../constants.js';
import { createWarehouseRenderer } from '../renderers/createWarehouseRenderer.js';

const AXIS_MARGIN = 20;
const MIN_MAP_HEIGHT = 420;
const KEY_DIRECTION = {
  KeyW: 'north',
  ArrowUp: 'north',
  KeyS: 'south',
  ArrowDown: 'south',
  KeyA: 'west',
  ArrowLeft: 'west',
  KeyD: 'east',
  ArrowRight: 'east',
};

function pointFromMouseEvent(event, canvas) {
  const rect = canvas.getBoundingClientRect();
  const scaleX = rect.width / GRID.CANVAS_WIDTH;
  const scaleY = rect.height / GRID.CANVAS_HEIGHT;
  const x = (event.clientX - rect.left) / scaleX - AXIS_MARGIN;
  const y = (event.clientY - rect.top) / scaleY - AXIS_MARGIN;
  return { x, y };
}

function cellFromPoint({ x, y }) {
  const col = Math.floor(x / GRID.CELL_SIZE);
  const row = Math.floor(y / GRID.CELL_SIZE);
  if (col < 0 || row < 0 || col >= GRID.WIDTH || row >= GRID.HEIGHT) {
    return null;
  }
  return { col, row };
}

// Robots glide between cells, so pick by where the robot is drawn and not by its cell.
function robotAtPoint(robots, point) {
  let nearest = null;
  let nearestDistance = GRID.CELL_SIZE * 0.75;
  for (const robot of robots) {
    const distance = Math.hypot(robot.pixelPos.x - point.x, robot.pixelPos.y - point.y);
    if (distance <= nearestDistance) {
      nearest = robot;
      nearestDistance = distance;
    }
  }
  return nearest;
}

export function WarehouseCanvas({ store }) {
  const viewportRef = useRef(null);
  const backgroundCanvasRef = useRef(null);
  const foregroundCanvasRef = useRef(null);
  const [canvasSize, setCanvasSize] = useState({
    width: GRID.CANVAS_WIDTH,
    height: GRID.CANVAS_HEIGHT,
  });
  const hud = useSyncExternalStore(store.subscribeHud, store.getHud, store.getHud);
  const heldId = hud.arcadeHeldRobotId;

  useEffect(() => {
    if (!store || !backgroundCanvasRef.current || !foregroundCanvasRef.current) {
      return undefined;
    }

    const renderer = createWarehouseRenderer({
      backgroundCanvas: backgroundCanvasRef.current,
      foregroundCanvas: foregroundCanvasRef.current,
      store,
    });

    return () => {
      renderer.dispose();
    };
  }, [store]);

  useEffect(() => {
    if (!viewportRef.current) {
      return undefined;
    }

    const updateCanvasSize = () => {
      const viewport = viewportRef.current;
      if (!viewport) {
        return;
      }

      const rect = viewport.getBoundingClientRect();
      const availableWidth = viewport.clientWidth > 0 ? viewport.clientWidth : GRID.CANVAS_WIDTH;
      // Measured from the top of the page, so the map keeps its size when the page is scrolled.
      const availableHeight = Math.max(MIN_MAP_HEIGHT, window.innerHeight - (rect.top + window.scrollY) - 92);
      const scale = Math.min(
        1,
        availableWidth / GRID.CANVAS_WIDTH,
        availableHeight / GRID.CANVAS_HEIGHT,
      );
      const nextSize = {
        width: Math.max(1, Math.floor(GRID.CANVAS_WIDTH * scale)),
        height: Math.max(1, Math.floor(GRID.CANVAS_HEIGHT * scale)),
      };

      setCanvasSize((current) => (
        current.width === nextSize.width && current.height === nextSize.height
          ? current
          : nextSize
      ));
    };

    updateCanvasSize();

    const resizeObserver = new ResizeObserver(() => {
      updateCanvasSize();
    });
    resizeObserver.observe(viewportRef.current);
    window.addEventListener('resize', updateCanvasSize);

    return () => {
      resizeObserver.disconnect();
      window.removeEventListener('resize', updateCanvasSize);
    };
  }, []);

  useEffect(() => {
    const onKeyDown = (event) => {
      const typing = event.target?.closest?.('input, select, textarea');
      if (event.metaKey || event.ctrlKey || event.altKey || typing || store.getStatus().replayActive) {
        return;
      }
      if (event.key === 'Escape' && heldId != null) {
        event.preventDefault();
        void store.releaseRobot(heldId);
        return;
      }
      const direction = KEY_DIRECTION[event.code];
      if (!direction || heldId == null) {
        return;
      }
      event.preventDefault();
      void store.commandRobot(heldId, { direction }).catch((error) => {
        console.warn(error);
      });
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [store, heldId]);

  const onCanvasClick = (event) => {
    const canvas = foregroundCanvasRef.current;
    if (!canvas) {
      return;
    }
    const point = pointFromMouseEvent(event, canvas);
    const cell = cellFromPoint(point);
    if (!cell) {
      return;
    }
    const snapshot = store.getFrame().currentSnapshot ?? {};
    const robots = snapshot.robots ?? [];
    const clickedRobot = robotAtPoint(robots, point);
    if (store.getStatus().replayActive) {
      store.selectRobot(clickedRobot?.id ?? null);
      return;
    }
    if (clickedRobot) {
      if (heldId === clickedRobot.id) {
        void store.releaseRobot(clickedRobot.id);
        return;
      }
      void store.takeRobot(clickedRobot.id);
      return;
    }
    if (heldId == null) {
      return;
    }
    void store.commandRobot(heldId, { cell }).catch((error) => {
      console.warn(error);
    });
  };

  return (
    <div ref={viewportRef} className="canvas-viewport">
      <div
        className="canvas-wrapper"
        style={{ width: `${canvasSize.width}px`, height: `${canvasSize.height}px` }}
      >
        <canvas ref={backgroundCanvasRef} style={{ gridArea: '1 / 1', display: 'block' }} />
        <canvas
          ref={foregroundCanvasRef}
          style={{ gridArea: '1 / 1', display: 'block', cursor: 'pointer' }}
          onClick={onCanvasClick}
        />
      </div>
      <p className={heldId != null ? 'arcade-hud driving' : 'arcade-hud'} role="status">
        {heldId != null
          ? `You are driving R${heldId}. Use WASD, the arrow keys or click the next cell. Press Esc to hand it back.`
          : 'Click a robot to see why it is doing what it does, and to drive it.'}
      </p>
      <p className="map-legend">
        Small squares are packages, coloured by item. A white ring is where a robot is going. A yellow rack has two items or fewer.
        Blue-grey strips are one-way aisles.
      </p>
    </div>
  );
}
