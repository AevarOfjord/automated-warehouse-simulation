import { memo, useSyncExternalStore } from 'react';
import { formatCellRef, summarizeRobotDiagnostics } from './robotDiagnostics.js';

function diagnosticLabel(liveStatus) {
  switch (liveStatus) {
    case 'faulted':
      return 'Faulted';
    case 'blocked':
      return 'Blocked';
    case 'replanning':
      return 'Replanning';
    case 'charging':
      return 'Charging';
    case 'waiting':
      return 'Waiting';
    case 'moving':
      return 'Moving';
    default:
      return 'Idle';
  }
}

function RobotDiagnosticRow({ robot, store, driveDisabled }) {
  const taskType = robot.task?.type ?? (robot.assignedTaskId ? 'WORK' : 'PARK');
  const targetCell = robot.chargingTargetCell ?? robot.goalCell;

  return (
    <div
      className={`robot-diagnostic-row ${robot.liveStatus}${robot.selected ? ' selected' : ''}`}
      onClick={() => store?.selectRobot(robot.id)}
    >
      <div className="robot-diagnostic-header">
        <div>
          <strong>R{robot.id}</strong>
          <span className="robot-diagnostic-subtitle">
            {taskType} · {robot.state}{robot.arcadeHeld ? ' · driven by you' : ''}{robot.corridorId ? ` · ${robot.corridorId}` : ''}
          </span>
        </div>
        <span className={`robot-status-badge ${robot.liveStatus}`}>{diagnosticLabel(robot.liveStatus)}</span>
      </div>

      <p>
        Goal: {formatCellRef(targetCell)} · Battery: {Math.round(robot.batteryState?.levelPercent ?? 0)}%
      </p>
      <p>
        Health: {robot.health?.status ?? 'ok'}
        {robot.health?.blockedTicks ? ` · blocked for ${(robot.health.blockedTicks / 10).toFixed(1)} s` : ''}
        {robot.assignedTaskId ? ` · task ${robot.assignedTaskId}` : ''}
      </p>
      {store ? (
        <button
          type="button"
          className="arcade-take-btn"
          disabled={driveDisabled}
          onClick={(event) => {
            event.stopPropagation();
            if (robot.arcadeHeld) {
              void store.releaseRobot(robot.id);
            } else {
              void store.takeRobot(robot.id);
            }
          }}
        >
          {robot.arcadeHeld ? 'Hand back' : 'Drive'}
        </button>
      ) : null}
      <p className="robot-diagnostic-detail">
        {robot.blockageReason
          ? `Reason: ${robot.blockageReason}`
          : robot.chargingTargetCell
            ? `Charging target: ${formatCellRef(robot.chargingTargetCell)}`
            : robot.goalCell
              ? `Target cell: ${formatCellRef(robot.goalCell)}`
              : 'No active goal'}
      </p>
    </div>
  );
}

export const RobotDiagnosticsPanel = memo(function RobotDiagnosticsPanel({ store }) {
  const diagnostics = useSyncExternalStore(store.subscribeDiagnostics, store.getDiagnostics, store.getDiagnostics);
  const hud = useSyncExternalStore(store.subscribeHud, store.getHud, store.getHud);
  const status = useSyncExternalStore(store.subscribeStatus, store.getStatus, store.getStatus);
  const robots = diagnostics.robots ?? [];
  const { counts, spotlight } = summarizeRobotDiagnostics(robots);
  const selectedId = hud.selectedRobotId ?? hud.arcadeHeldRobotId ?? null;

  return (
    <section className="panel robot-diagnostics-panel">
      <div className="panel-header">
        <h2>Robot diagnostics</h2>
        <span className="panel-caption">Problems first</span>
      </div>

      <div className="robot-diagnostics-summary">
        <div className="metric-chip">
          <span>Faulted</span>
          <strong>{counts.faulted}</strong>
        </div>
        <div className="metric-chip">
          <span>Blocked</span>
          <strong>{counts.blocked}</strong>
        </div>
        <div className="metric-chip">
          <span>Replanning</span>
          <strong>{counts.replanning}</strong>
        </div>
        <div className="metric-chip">
          <span>Charging</span>
          <strong>{counts.charging}</strong>
        </div>
        <div className="metric-chip">
          <span>Waiting</span>
          <strong>{counts.waiting}</strong>
        </div>
      </div>

      <div className="robot-diagnostics-list">
        {spotlight.length ? spotlight.map((robot) => (
          <RobotDiagnosticRow key={robot.id} robot={{ ...robot, selected: robot.id === selectedId }} store={store} driveDisabled={status.replayActive} />
        )) : <p className="small-note robot-diagnostics-empty">No active robot exceptions or in-flight work.</p>}
      </div>
    </section>
  );
});
