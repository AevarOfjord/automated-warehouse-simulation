import { useEffect, useRef } from 'react';
import { createWarehouseRenderer } from '../renderers/createWarehouseRenderer.js';

export function WarehouseCanvas({ store }) {
  const backgroundCanvasRef = useRef(null);
  const foregroundCanvasRef = useRef(null);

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

  return (
    <div className="canvas-wrapper">
      <canvas ref={backgroundCanvasRef} style={{ gridArea: '1 / 1', display: 'block' }} />
      <canvas ref={foregroundCanvasRef} style={{ gridArea: '1 / 1', display: 'block' }} />
    </div>
  );
}
