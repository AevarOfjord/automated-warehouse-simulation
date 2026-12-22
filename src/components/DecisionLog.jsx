import { memo } from 'react';

export const DecisionLog = memo(function DecisionLog({ entries = [] }) {
  return (
    <section className="panel decision-panel">
      <div className="panel-header">
        <h2>Control decisions</h2>
        <span className="panel-caption">Newest first</span>
      </div>
      <div className="decision-log">
        {entries.length === 0 ? (
          <p className="small-note">No decisions yet. They appear as the simulation runs.</p>
        ) : entries.slice(0, 20).map((entry) => (
          <p key={entry.id}>
            <span className="decision-kind">{entry.kind.replaceAll('_', ' ')}</span>
            {' '}{entry.summary}
          </p>
        ))}
      </div>
    </section>
  );
});
