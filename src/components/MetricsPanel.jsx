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

export const MetricsPanel = memo(function MetricsPanel({ metrics, popularity, primaryRacks, bufferRacks }) {
  const robotUtilizationData = metrics.robotUtilization.map((robot) => ({
    name: `R${robot.id}`,
    utilization: Number(robot.utilization.toFixed(1)),
  }));
  const primaryCapacity = primaryRacks.length * 5;
  const bufferCapacity = bufferRacks.length * 5;

  const popularityEntries = Object.entries(popularity)
    .sort(([, a], [, b]) => b - a)
    .slice(0, 5);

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
        <QueueMetric label="Truck Pickups" value={metrics.queueDepth.outbound} />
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
          <h3>Storage</h3>
          <p>Primary occupancy: {metrics.stockSummary.primary}/{primaryCapacity}</p>
          <p>Buffer occupancy: {metrics.stockSummary.buffer}/{bufferCapacity}</p>
          <p>Packages in transit: {metrics.packagesInTransit}</p>
          <p>Racks at threshold: {metrics.racksAtThreshold}</p>
        </div>
      </div>

      <div className="metrics-copy">
        <div>
          <h3>Task Totals</h3>
          <p>Inbound received: {metrics.inboundReceived}</p>
          <p>Outbound fulfilled: {metrics.outboundCompleted}</p>
          <p>Replenishments: {metrics.replenishmentsCompleted}</p>
          <p>Robot distance: {metrics.totalRobotDistance} cells</p>
        </div>
        <div>
          <h3>Demand Profile</h3>
          <p>Layout score: {metrics.slotting.gainPercent.toFixed(0)}%</p>
          <p>Weighted distance: {metrics.slotting.weightedAssignedDistance.toFixed(0)}</p>
          <p>Random baseline: {metrics.slotting.randomBaselineDistance.toFixed(0)}</p>
          <p className="small-note">Top demand: {popularityEntries.map(([item]) => item).join(', ')}</p>
        </div>
      </div>
    </section>
  );
});
