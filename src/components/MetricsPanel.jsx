import { memo } from 'react';

function QueueMetric({ label, value }) {
  return (
    <div className="metric-chip">
      <span>{label}</span>
      <strong>{value}</strong>
    </div>
  );
}

function MiniLineChart({ points = [] }) {
  const width = 420;
  const height = 150;
  const padding = 16;
  const usableWidth = width - padding * 2;
  const usableHeight = height - padding * 2;
  const values = points.map((point) => Number(point.throughput ?? point.value ?? 0));
  const maxValue = Math.max(1, ...values);
  const path = points
    .map((point, index) => {
      const value = Number(point.throughput ?? point.value ?? 0);
      const x = padding + (points.length === 1 ? usableWidth / 2 : (usableWidth * index) / Math.max(points.length - 1, 1));
      const y = padding + usableHeight - (usableHeight * value) / maxValue;
      return `${x},${y}`;
    })
    .join(' ');

  return (
    <svg className="mini-line-chart" viewBox={`0 0 ${width} ${height}`} preserveAspectRatio="none" aria-hidden="true">
      <line x1={padding} y1={height - padding} x2={width - padding} y2={height - padding} className="mini-axis" />
      <line x1={padding} y1={padding} x2={padding} y2={height - padding} className="mini-axis" />
      {points.length > 1 ? <polyline points={path} className="mini-line" /> : null}
      {points.map((point, index) => {
        const value = Number(point.throughput ?? point.value ?? 0);
        const x = padding + (points.length === 1 ? usableWidth / 2 : (usableWidth * index) / Math.max(points.length - 1, 1));
        const y = padding + usableHeight - (usableHeight * value) / maxValue;
        return <circle key={`${point.time}-${index}`} cx={x} cy={y} r="3.5" className="mini-point" />;
      })}
    </svg>
  );
}

function MiniBarChart({ bars = [] }) {
  return (
    <div className="mini-bars" aria-hidden="true">
      {bars.map((bar) => (
        <div key={bar.name} className="mini-bar-column">
          <div className="mini-bar-track">
            <div className="mini-bar-fill" style={{ height: `${Math.max(4, bar.utilization)}%` }} />
          </div>
          <span>{bar.name}</span>
        </div>
      ))}
    </div>
  );
}

function formatQueueAge(value) {
  return `${Number(value ?? 0).toFixed(1)}s`;
}

export const MetricsPanel = memo(function MetricsPanel({
  metrics,
  popularity,
  primaryRacks,
  bufferRacks,
  storagePolicy,
  ordersSummary,
  stations,
  workers,
  queueAges,
  trafficSummary,
  safetySummary,
  exceptionSummary,
}) {
  const robotUtilizationData = metrics.robotUtilization.map((robot) => ({
    name: `R${robot.id}`,
    utilization: Number(robot.utilization.toFixed(1)),
  }));
  const primaryCapacity = primaryRacks.length * 5;
  const bufferCapacity = bufferRacks.length * 5;

  const popularityEntries = Object.entries(popularity)
    .sort(([, a], [, b]) => b - a)
    .slice(0, 5);
  const stockoutRisks = storagePolicy?.stockoutRisks ?? [];
  const itemProfiles = storagePolicy?.itemProfiles ?? [];

  return (
    <section className="panel metrics-panel">
      <div className="panel-header">
        <h2>Metrics</h2>
        <span className="panel-caption">Live system health and planner load</span>
      </div>

      <div className="chart-card">
        <div className="section-title-row">
          <h3>Throughput</h3>
          <span>Rolling 60s window</span>
        </div>
        <div className="chart-frame">
          <MiniLineChart points={metrics.throughputHistory} />
        </div>
      </div>

      <div className="chart-card">
        <div className="section-title-row">
          <h3>Robot Utilization</h3>
          <span>Target 60-80%</span>
        </div>
        <div className="chart-frame">
          <MiniBarChart bars={robotUtilizationData} />
        </div>
      </div>

      <div className="metric-grid">
        <QueueMetric label="Truck Deliveries" value={metrics.queueDepth.inbound} />
        <QueueMetric label="Receiving Staged" value={metrics.queueDepth.stagedInbound} />
        <QueueMetric label="Stow Queue" value={metrics.queueDepth.stowQueue} />
        <QueueMetric label="Stow Ready" value={metrics.queueDepth.stowReady} />
        <QueueMetric label="Truck Pickups" value={metrics.queueDepth.outbound} />
        <QueueMetric label="Pick Queue" value={metrics.queueDepth.pickQueue} />
        <QueueMetric label="Pack Queue" value={metrics.queueDepth.packQueue} />
        <QueueMetric label="Shipping Queue" value={metrics.queueDepth.shippingQueue} />
        <QueueMetric label="Ship Ready" value={metrics.queueDepth.shippingReady} />
        <QueueMetric label="Awaiting Storage" value={metrics.queueDepth.waitingInbound} />
        <QueueMetric label="Awaiting Stock" value={metrics.queueDepth.waitingOutbound} />
      </div>

      <div className="metrics-copy">
        <div>
          <h3>CBS Planner</h3>
          <p>Conflicts resolved: {metrics.cbsConflictsResolved}</p>
          <p>Replans: {metrics.totalReplans}</p>
          <p>Avg. nodes expanded: {metrics.avgNodesExpanded.toFixed(1)}</p>
          <p>Longest path: {metrics.longestPath} cells</p>
        </div>
        <div>
          <h3>Workflow</h3>
          <p>On-time completion: {metrics.onTimeCompletionRate.toFixed(1)}%</p>
          <p>Charging uptime: {metrics.chargingUptime.toFixed(1)}%</p>
          <p>Recovery time: {metrics.failureRecoveryTime.toFixed(1)}s</p>
          <p>Received / staged: {metrics.workflowCounts.received} / {metrics.workflowCounts.staged}</p>
          <p>Stow-ready / stored: {metrics.workflowCounts.stowReady} / {metrics.workflowCounts.stored}</p>
          <p>Picked / packed / ship-ready: {metrics.workflowCounts.picked} / {metrics.workflowCounts.packed} / {metrics.workflowCounts.readyToShip}</p>
        </div>
      </div>

      <div className="metrics-copy">
        <div>
          <h3>Orders</h3>
          <p>Total / queued / allocated: {ordersSummary.total} / {ordersSummary.queued} / {ordersSummary.allocated}</p>
          <p>Picking / packing: {ordersSummary.picking} / {ordersSummary.packing}</p>
          <p>Ready to ship / shipped: {ordersSummary.readyToShip} / {ordersSummary.shipped}</p>
          <p>Overdue / exception: {ordersSummary.overdue} / {ordersSummary.exception}</p>
        </div>
        <div>
          <h3>Storage</h3>
          <p>Primary occupancy: {metrics.stockSummary.primary}/{primaryCapacity}</p>
          <p>Buffer occupancy: {metrics.stockSummary.buffer}/{bufferCapacity}</p>
          <p>Packages in transit: {metrics.packagesInTransit}</p>
          <p>Racks at threshold: {metrics.racksAtThreshold}</p>
          <p>Fast-pick fill: {metrics.slotting.fastPickFillPercent.toFixed(1)}%</p>
        </div>
      </div>

      <div className="metrics-copy">
        <div>
          <h3>Stations</h3>
          {stations.map((station) => (
            <p key={station.id}>
              {station.label}: q{station.queueDepth}, {station.laborState}, svc {station.remainingServiceTicks > 0 ? `${station.remainingServiceTicks}t` : 'idle'}
            </p>
          ))}
        </div>
        <div>
          <h3>Fleet Health</h3>
          <p>Healthy / charging: {metrics.fleetHealthSummary.ok ?? 0} / {metrics.fleetHealthSummary.charging ?? 0}</p>
          <p>Low battery / degraded: {metrics.fleetHealthSummary.low_battery ?? 0} / {metrics.fleetHealthSummary.degraded ?? 0}</p>
          <p>Blocked / offline: {metrics.fleetHealthSummary.blocked ?? 0} / {metrics.fleetHealthSummary.offline ?? 0}</p>
          <p>Charge queue depth: {metrics.chargingQueueDepth}</p>
        </div>
      </div>

      <div className="metrics-copy">
        <div>
          <h3>Queue Ages</h3>
          <p>Receiving / stow: {formatQueueAge(queueAges.receiving)} / {formatQueueAge(queueAges.stow)}</p>
          <p>Pick / pack: {formatQueueAge(queueAges.pick)} / {formatQueueAge(queueAges.pack)}</p>
          <p>Shipping / ship-ready: {formatQueueAge(queueAges.shipping)} / {formatQueueAge(queueAges.shippingReady)}</p>
          <p>Orders waiting: {formatQueueAge(queueAges.outboundOrders)}</p>
        </div>
        <div>
          <h3>Traffic</h3>
          <p>Blocked moves: {trafficSummary.blockedMoves}</p>
          <p>Wait ticks: {trafficSummary.waitTicks}</p>
          <p>Route churn: {trafficSummary.routeChurn}</p>
          <p>Choke reservations: {trafficSummary.activeChokeReservations}</p>
        </div>
        <div>
          <h3>Task Totals</h3>
          <p>Inbound received: {metrics.inboundReceived}</p>
          <p>Outbound fulfilled: {metrics.outboundCompleted}</p>
          <p>Replenishments: {metrics.replenishmentsCompleted}</p>
          <p>Exceptions: {metrics.manualExceptionsHandled}</p>
          <p>Robot distance: {metrics.totalRobotDistance} cells</p>
        </div>
      </div>

      <div className="metrics-copy">
        <div>
          <h3>Dock Approach</h3>
          {Object.entries(trafficSummary.dockApproachLoad).map(([dockId, load]) => (
            <p key={dockId}>{dockId}: {load}</p>
          ))}
        </div>
        <div>
          <h3>Demand Profile</h3>
          <p>Layout score: {metrics.slotting.gainPercent.toFixed(0)}%</p>
          <p>Weighted distance: {metrics.slotting.weightedAssignedDistance.toFixed(0)}</p>
          <p>Random baseline: {metrics.slotting.randomBaselineDistance.toFixed(0)}</p>
          <p>Stockout risks: {metrics.slotting.stockoutRiskCount}</p>
          <p className="small-note">Top demand: {popularityEntries.map(([item]) => item).join(', ')}</p>
        </div>
      </div>

      <div className="metrics-copy">
        <div>
          <h3>Storage Classes</h3>
          {Object.entries(storagePolicy?.stockByLocationClass ?? {}).map(([classId, count]) => (
            <p key={classId}>{classId.replaceAll('_', ' ')}: {count}</p>
          ))}
        </div>
        <div>
          <h3>Stockout Risk</h3>
          {stockoutRisks.length ? stockoutRisks.map((risk) => (
            <p key={risk.itemType}>
              {risk.itemType}: {risk.riskLevel} ({risk.availableUnits}/{risk.forecastDemandUnits.toFixed(1)})
            </p>
          )) : <p>No active risk signals</p>}
        </div>
      </div>

      <div className="metrics-copy">
        <div>
          <h3>Slotting Policy</h3>
          <p>Policy refresh tick: {storagePolicy?.lastRefreshTick ?? 0}</p>
          <p>Cadence: {storagePolicy?.optimizationCadenceTicks ?? 0} ticks</p>
          {itemProfiles.slice(0, 3).map((profile) => (
            <p key={profile.itemType}>
              {profile.itemType}: {profile.targetLocationClass} @ {profile.demandVelocityPerHour.toFixed(0)}/h
            </p>
          ))}
        </div>
      </div>

      <div className="metrics-copy">
        <div>
          <h3>Workers</h3>
          {workers.map((worker) => (
            <p key={worker.id}>
              {worker.name}: {worker.stationType} {worker.state} ({worker.utilization.toFixed(0)}%)
            </p>
          ))}
        </div>
        <div>
          <h3>Safety</h3>
          <p>Active crossing: {safetySummary.activeCrossingLabel || 'none'}</p>
          <p>Slow-zone load: {safetySummary.slowZoneLoad}</p>
          <p>Shared-area blocks: {safetySummary.sharedAreaBlocks}</p>
          <p>Worker-priority stops: {safetySummary.workerPriorityStops}</p>
        </div>
        <div>
          <h3>Exceptions</h3>
          <p>Active packages: {exceptionSummary.activePackages}</p>
          <p>Active orders: {exceptionSummary.activeOrders}</p>
          <p>Queue depth: {exceptionSummary.queueDepth}</p>
          <p>Handled: {exceptionSummary.manualExceptionsHandled}</p>
        </div>
      </div>
    </section>
  );
});
