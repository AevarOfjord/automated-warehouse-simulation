import { useEffect, useRef, useState } from 'react';
import { GRID } from '../constants.js';
import { createWarehouseRenderer } from '../renderers/createWarehouseRenderer.js';

export function WarehouseCanvas({ store }) {
  const viewportRef = useRef(null);
  const backgroundCanvasRef = useRef(null);
  const foregroundCanvasRef = useRef(null);
  const [canvasSize, setCanvasSize] = useState({
    width: GRID.CANVAS_WIDTH,
    height: GRID.CANVAS_HEIGHT,
  });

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

  return (
    <div ref={viewportRef} className="canvas-viewport">
      <div
        className="canvas-wrapper"
        style={{ width: `${canvasSize.width}px`, height: `${canvasSize.height}px` }}
      >
        <canvas ref={backgroundCanvasRef} style={{ gridArea: '1 / 1', display: 'block' }} />
        <canvas ref={foregroundCanvasRef} style={{ gridArea: '1 / 1', display: 'block' }} />
      </div>
    </div>
  );
}
