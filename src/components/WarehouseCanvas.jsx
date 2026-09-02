import { useEffect, useRef, useState, useSyncExternalStore } from 'react';
import { GRID } from '../constants.js';
import { createWarehouseRenderer } from '../renderers/createWarehouseRenderer.js';

const AXIS_MARGIN = 20;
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

function cellFromMouseEvent(event, canvas) {
  const rect = canvas.getBoundingClientRect();
  const scaleX = rect.width / GRID.CANVAS_WIDTH;
  const scaleY = rect.height / GRID.CANVAS_HEIGHT;
  const x = (event.clientX - rect.left) / scaleX - AXIS_MARGIN;
  const y = (event.clientY - rect.top) / scaleY - AXIS_MARGIN;
  const col = Math.floor(x / GRID.CELL_SIZE);
  const row = Math.floor(y / GRID.CELL_SIZE);
  if (col < 0 || row < 0 || col >= GRID.WIDTH || row >= GRID.HEIGHT) {
    return null;
  }
  return { col, row };
}

function cellsEqual(a, b) {
  return a && b && a.col === b.col && a.row === b.row;
}

export function WarehouseCanvas({ store }) {
  const viewportRef = useRef(null);
  const backgroundCanvasRef = useRef(null);
  const foregroundCanvasRef = useRef(null);
  const [canvasSize, setCanvasSize] = useState({
    width: GRID.CANVAS_WIDTH,
    height: GRID.CANVAS_HEIGHT,
  });
  const frameState = useSyncExternalStore(store.subscribeFrame, store.getFrame, store.getFrame);
  const snapshot = frameState.currentSnapshot ?? {};
  const heldId = snapshot.arcadeHeldRobotId;
  const heldRobot = (snapshot.robots ?? []).find((robot) => robot.id === heldId);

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
      const availableHeight = window.innerHeight > rect.top + 24
        ? window.innerHeight - rect.top - 24
        : GRID.CANVAS_HEIGHT;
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
      if (event.metaKey || event.ctrlKey || event.altKey) {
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
    const cell = cellFromMouseEvent(event, canvas);
    if (!cell) {
      return;
    }
    const robots = snapshot.robots ?? [];
    const clickedRobot = robots.find((robot) => cellsEqual(robot.cell, cell));
    if (clickedRobot) {
      if (heldId === clickedRobot.id) {
        void store.releaseRobot(clickedRobot.id);
        return;
      }
      void store.takeRobot(clickedRobot.id);
      return;
    }
    if (heldId == null || !heldRobot) {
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
        <div className="arcade-hud">
          {heldRobot
            ? `Arcade R${heldRobot.id} — WASD / arrows / click adjacent cell · Esc or click robot to release`
            : 'Click a robot to take arcade control (WASD). FastAPI stays in charge.'}
        </div>
      </div>
    </div>
  );
}
