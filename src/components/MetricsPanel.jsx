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
    <div className={`mini-bars${bars.length > 12 ? ' dense' : ''}`} aria-hidden="true">
      {bars.map((bar) => (
        <div key={bar.name} className="mini-bar-column">
          <div className="mini-bar-track">
            <div className="mini-bar-fill" style={{ height: `${Math.max(4, bar.utilization)}%` }} />
          </div>
          <span>{bars.length > 12 ? bar.name.slice(1) : bar.name}</span>
        </div>
      ))}
    </div>
  );
}

function formatQueueAge(value) {
  return `${Number(value ?? 0).toFixed(1)}s`;
}

function MetricGroup({ title, note, rows }) {
  return (
    <div>
      <h3>{title}</h3>
      {rows.map(([label, value]) => (
        <p key={label}><span>{label}</span><strong>{value}</strong></p>
      ))}
      {note ? <p className="small-note">{note}</p> : null}
    </div>
  );
}

// Only values that change in the current layout. Packages never go through the pick, pack or
// exception stations and nothing is replenished, so those counters would always read zero.
export const MetricsPanel = memo(function MetricsPanel({
  metrics,
  primaryRacks,
  storagePolicy,
  ordersSummary,
  queueAges,
  trafficSummary,
}) {
  const robotUtilizationData = metrics.robotUtilization.map((robot) => ({
    name: `R${robot.id}`,
    utilization: Number(robot.utilization.toFixed(1)),
  }));
  const health = metrics.fleetHealthSummary;
  const stockoutRisks = (storagePolicy?.stockoutRisks ?? []).filter((risk) => risk.riskScore > 0);

  return (
    <section className="panel metrics-panel">
      <div className="panel-header">
        <h2>Metrics</h2>
        <span className="panel-caption">Since the last restart</span>
      </div>

      <div className="chart-row">
        <div className="chart-card">
          <div className="section-title-row">
            <h3>Packages shipped</h3>
            <span>In the last 60 s, now {Number(metrics.throughputHistory.at(-1)?.throughput ?? 0).toFixed(0)}</span>
          </div>
          <div className="chart-frame">
            <MiniLineChart points={metrics.throughputHistory} />
          </div>
        </div>

        <div className="chart-card">
          <div className="section-title-row">
            <h3>Robot busy time</h3>
            <span>Average {Number(metrics.avgRobotUtilization ?? 0).toFixed(0)}%</span>
          </div>
          <div className="chart-frame">
            <MiniBarChart bars={robotUtilizationData} />
          </div>
        </div>
      </div>

      <div className="metric-grid">
        <QueueMetric label="On delivery trucks" value={metrics.queueDepth.inbound} />
        <QueueMetric label="Ready to store" value={metrics.queueDepth.stowReady} />
        <QueueMetric label="Carried by robots" value={metrics.packagesInTransit} />
        <QueueMetric label="On outbound belt" value={metrics.queueDepth.outboundConveyor ?? 0} />
        <QueueMetric label="Orders at the docks" value={metrics.queueDepth.outbound} />
        <QueueMetric label="Waiting for stock" value={metrics.queueDepth.waitingOutbound} />
      </div>

      <div className="metrics-copy">
        <MetricGroup
          title="Orders"
          rows={[
            ['In backlog', ordersSummary.backlog],
            ['Allocated', ordersSummary.allocated],
            ['Being picked', ordersSummary.picking],
            ['Ready to ship', ordersSummary.readyToShip],
            ['Shipped', ordersSummary.shipped],
            ['Overdue', ordersSummary.overdue],
            ['Oldest open order', formatQueueAge(queueAges.outboundOrders)],
          ]}
        />
        <MetricGroup
          title="Fleet"
          rows={[
            ['Healthy', health.ok ?? 0],
            ['Low battery', health.low_battery ?? 0],
            ['Charging', health.charging ?? 0],
            ['On the way to charge', metrics.chargingQueueDepth],
            ['Blocked or stuck', (health.blocked ?? 0) + (health.stuck ?? 0)],
            ['Degraded or offline', (health.degraded ?? 0) + (health.offline ?? 0)],
            ['Average recovery time', `${metrics.failureRecoveryTime.toFixed(1)} s`],
          ]}
        />
        <MetricGroup
          title="Traffic and planning"
          rows={[
            ['Blocked moves', trafficSummary.blockedMoves],
            ['Robot waiting time', `${(trafficSummary.waitTicks / 10).toFixed(0)} s`],
            ['Choke points reserved', trafficSummary.activeChokeReservations],
            ['Replans', metrics.totalReplans],
            ['Nodes per plan', metrics.avgNodesExpanded.toFixed(0)],
            ['Longest path', `${metrics.longestPath} cells`],
            ['Distance driven', `${metrics.totalRobotDistance} cells`],
          ]}
        />
        <MetricGroup
          title="Stock"
          rows={[
            ['Slots filled', `${metrics.stockSummary.primary}/${primaryRacks.length * 5}`],
            ['Racks running low', metrics.racksAtThreshold],
            ...stockoutRisks.map((risk) => [
              `Item ${risk.itemType}, ${risk.riskLevel} risk`,
              `${risk.availableUnits} left`,
            ]),
          ]}
          note={stockoutRisks.length ? 'Risk compares stock with forecast demand.' : 'No item is at risk of running out.'}
        />
      </div>
    </section>
  );
});
