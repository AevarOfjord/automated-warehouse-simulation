import { memo } from 'react';
import { formatEtaFromTick, formatTickClock, formatWarehouseClock } from '../utils/geometry';

function EmptyState({ message }) {
  return <p className="small-note">{message}</p>;
}

export const OperationsBoards = memo(function OperationsBoards({
  activeInboundTrucks = [],
  waitingInboundTrucks = [],
  outboundBacklogSummary = { orderCount: 0, lineCount: 0, unitsByItemType: {} },
  activeShippingWaves = [],
  dockAssignments = [],
  simulationSeconds = 0,
}) {
  const backlogItems = Object.entries(outboundBacklogSummary.unitsByItemType ?? {})
    .sort(([, a], [, b]) => b - a)
    .slice(0, 5);

  return (
    <section className="panel boards-panel">
      <div className="panel-header">
        <h2>Operations Boards</h2>
        <span className="panel-caption">Now {formatWarehouseClock(simulationSeconds)} · Truck manifests, backlog, waves, and dock ownership</span>
      </div>

      <div className="boards-grid">
        <div className="board-card">
          <div className="section-title-row">
            <h3>Inbound Trucks</h3>
            <span>{activeInboundTrucks.length} active</span>
          </div>
          {activeInboundTrucks.length === 0 ? <EmptyState message="No active inbound trucks" /> : activeInboundTrucks.map((truck) => (
            <div key={truck.truckId} className="board-row board-row-detail">
              <strong>{truck.truckId}</strong>
              <span>{truck.assignedDockId ?? 'Waiting'}</span>
              <span>{truck.remainingPackageCount} pkgs</span>
              <span>{truck.arrivalTick >= 0 ? `Arrived ${formatTickClock(truck.arrivalTick)}` : `ETA ${formatTickClock(truck.etaTick)}`}</span>
            </div>
          ))}
        </div>

        <div className="board-card">
          <div className="section-title-row">
            <h3>Inbound Queue</h3>
            <span>{waitingInboundTrucks.length} waiting</span>
          </div>
          {waitingInboundTrucks.length === 0 ? <EmptyState message="No trucks waiting for a receiving dock" /> : waitingInboundTrucks.map((truck) => (
            <div key={truck.truckId} className="board-row board-row-detail">
              <strong>{truck.truckId}</strong>
              <span>{truck.shiftName}</span>
              <span>{truck.remainingPackageCount} pkgs</span>
              <span>ETA {formatTickClock(truck.etaTick)} · {formatEtaFromTick(truck.etaTick, simulationSeconds)}</span>
            </div>
          ))}
        </div>

        <div className="board-card">
          <div className="section-title-row">
            <h3>Outbound Backlog</h3>
            <span>{outboundBacklogSummary.orderCount} orders</span>
          </div>
          <p className="board-kpi">{outboundBacklogSummary.lineCount} lines waiting for wave release</p>
          {backlogItems.length === 0 ? <EmptyState message="No backlog detail available" /> : backlogItems.map(([itemType, count]) => (
            <div key={itemType} className="board-row">
              <strong>{itemType}</strong>
              <span>{count} units</span>
            </div>
          ))}
        </div>

        <div className="board-card">
          <div className="section-title-row">
            <h3>Shipping Waves</h3>
            <span>{activeShippingWaves.length} active</span>
          </div>
          {activeShippingWaves.length === 0 ? <EmptyState message="No active shipping waves" /> : activeShippingWaves.map((wave) => (
            <div key={wave.waveId} className="board-row board-row-detail">
              <strong>{wave.waveId}</strong>
              <span>{wave.assignedDockId ?? 'Waiting'}</span>
              <span>{wave.activeOrderCount}/{wave.targetShipCount} orders</span>
              <span>Release {formatTickClock(wave.releaseTick)}</span>
            </div>
          ))}
        </div>
      </div>

      <div className="board-card">
        <div className="section-title-row">
          <h3>Dock Assignments</h3>
          <span>{dockAssignments.length} docks</span>
        </div>
        {dockAssignments.length === 0 ? <EmptyState message="No dock assignment data" /> : dockAssignments.map((dock) => (
          <div key={dock.dockId} className="board-row">
            <strong>{dock.dockId}</strong>
            <span>{dock.mode}</span>
            <span>{dock.entityType === 'idle' ? 'Idle' : `${dock.entityId} · ${dock.remainingCount}`}</span>
          </div>
        ))}
      </div>
    </section>
  );
});
