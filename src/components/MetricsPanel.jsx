import { memo } from 'react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';

function QueueMetric({ label, value }) {
  return (
    <div className="metric-chip">
      <span>{label}</span>
      <strong>{value}</strong>
    </div>
  );
}

export const MetricsPanel = memo(function MetricsPanel({ metrics, popularity }) {
  const robotUtilizationData = metrics.robotUtilization.map((robot) => ({
    name: `R${robot.id}`,
    utilization: Number(robot.utilization.toFixed(1)),
  }));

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
          <ResponsiveContainer width="100%" height={180}>
            <LineChart data={metrics.throughputHistory}>
              <CartesianGrid strokeDasharray="3 3" stroke="rgba(0,0,0,0.08)" />
              <XAxis dataKey="time" tickFormatter={(value) => `${value}s`} />
              <YAxis allowDecimals={false} />
              <Tooltip formatter={(value) => [`${value} pkg/min`, 'Throughput']} />
              <Line type="monotone" dataKey="throughput" stroke="#0C447C" strokeWidth={3} dot={false} />
            </LineChart>
          </ResponsiveContainer>
        </div>
      </div>

      <div className="chart-card">
        <div className="section-title-row">
          <h3>Robot Utilization</h3>
          <span>Target 60-80%</span>
        </div>
        <div className="chart-frame">
          <ResponsiveContainer width="100%" height={150}>
            <BarChart data={robotUtilizationData}>
              <CartesianGrid strokeDasharray="3 3" stroke="rgba(0,0,0,0.08)" />
              <XAxis dataKey="name" />
              <YAxis domain={[0, 100]} />
              <Tooltip formatter={(value) => [`${value}%`, 'Utilization']} />
              <Bar dataKey="utilization" fill="#D85A30" radius={[8, 8, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>

      <div className="metric-grid">
        <QueueMetric label="Inbound Queue" value={metrics.queueDepth.inbound} />
        <QueueMetric label="Outbound Queue" value={metrics.queueDepth.outbound} />
        <QueueMetric label="Waiting Inbound" value={metrics.queueDepth.waitingInbound} />
        <QueueMetric label="Waiting Outbound" value={metrics.queueDepth.waitingOutbound} />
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
          <p>Primary occupancy: {metrics.stockSummary.primary}/50</p>
          <p>Buffer occupancy: {metrics.stockSummary.buffer}/10</p>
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
