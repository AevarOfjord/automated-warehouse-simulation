import { execFileSync, spawnSync } from 'node:child_process';
import path from 'node:path';
import { describe, expect, it } from 'vitest';

const repoRoot = path.resolve(import.meta.dirname, '..');
const nativeExecutable = path.join(repoRoot, 'native', 'build', 'warehouse_core');

describe('native snapshot contract', () => {
  it('emits the frontend fields from the native executable', () => {
    const output = execFileSync(nativeExecutable, ['--ticks', '5'], {
      cwd: repoRoot,
      encoding: 'utf8',
    });
    const snapshot = JSON.parse(output);

    expect(snapshot.currentTick).toBeGreaterThanOrEqual(5);
    expect(snapshot.warehouse.canvasWidth).toBeGreaterThan(0);
    expect(snapshot.warehouse.dockZones.inbound.label).toBe('INBOUND');
    expect(snapshot.robots).toHaveLength(5);
    expect(Array.isArray(snapshot.primaryRacks)).toBe(true);
    expect(Array.isArray(snapshot.bufferRacks)).toBe(true);
    expect(snapshot.metrics.queueDepth).toEqual(
      expect.objectContaining({
        inbound: expect.any(Number),
        outbound: expect.any(Number),
        waitingInbound: expect.any(Number),
        waitingOutbound: expect.any(Number),
      }),
    );
    expect(Array.isArray(snapshot.eventLog)).toBe(true);
  });

  it('has no remaining source imports from the removed JS simulation tree', () => {
    const search = spawnSync('rg', ['-n', 'src/simulation|../simulation|./simulation', 'src', 'tests'], {
      cwd: repoRoot,
      encoding: 'utf8',
    });

    expect(search.status).toBe(1);
    expect(search.stdout).toBe('');
  });
});
