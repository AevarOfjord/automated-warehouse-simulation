import { memo } from 'react';
import { ITEM_COLORS } from '../utils/colors';

function renderSegments(occupied, total) {
  return Array.from({ length: total }, (_, index) => (
    <span key={index} className={index < occupied ? 'stock-segment filled' : 'stock-segment'} />
  ));
}

function bufferBreakdown(rack) {
  return rack.slots.reduce((result, slot) => {
    if (!slot.packageId || !slot.itemType) {
      return result;
    }
    result[slot.itemType] = (result[slot.itemType] ?? 0) + 1;
    return result;
  }, {});
}

export const RackStatusGrid = memo(function RackStatusGrid({ primaryRacks, bufferRacks }) {
  const orderedPrimary = [...primaryRacks].sort((a, b) => a.id.localeCompare(b.id));

  return (
    <section className="panel rack-panel">
      <div className="panel-header">
        <h2>Rack Status</h2>
        <span className="panel-caption">Live stock bars, popularity ranks, and replenishment pressure</span>
      </div>

      <div className="rack-grid">
        {orderedPrimary.map((rack) => {
          const status =
            rack.stockLevel === 0 ? 'EMPTY' : rack.stockLevel <= 2 ? 'REPLENISH' : rack.stockLevel === 5 ? 'FULL' : 'OK';

          return (
            <article key={rack.id} className="rack-card">
              <div className="rack-card-header">
                <h3>Rack {rack.id}</h3>
                <span className={`rack-badge ${status.toLowerCase()}`}>{status}</span>
              </div>
              <p className="rack-meta">
                Class <strong>{rack.locationClass?.replaceAll('_', ' ')}</strong> · Home{' '}
                <strong style={{ color: ITEM_COLORS[rack.homeItemType] }}>{rack.homeItemType}</strong>
              </p>
              <p className="rack-meta">
                Active item <strong style={{ color: ITEM_COLORS[rack.itemType] }}>{rack.itemType}</strong> · Pop #{rack.popularityRank}
              </p>
              <div className="stock-bar">{renderSegments(rack.stockLevel, 5)}</div>
              <p className="rack-meta">{rack.stockLevel}/5 occupied</p>
            </article>
          );
        })}

        {bufferRacks.map((rack) => {
          const breakdown = bufferBreakdown(rack);
          const summary = Object.keys(breakdown).length
            ? Object.entries(breakdown)
                .map(([itemType, count]) => `${itemType}:${count}`)
                .join(' ')
            : 'Empty';
          return (
            <article key={rack.id} className="rack-card buffer">
              <div className="rack-card-header">
                <h3>{rack.label}</h3>
                <span className="rack-badge buffer">{rack.locationClass?.replaceAll('_', ' ')}</span>
              </div>
              <p className="rack-meta">Storage class {rack.locationClass?.replaceAll('_', ' ')}</p>
              <div className="stock-bar">{renderSegments(rack.stockLevel, 5)}</div>
              <p className="rack-meta">{rack.stockLevel}/5 occupied</p>
              <p className="small-note">{summary}</p>
            </article>
          );
        })}
      </div>
    </section>
  );
});
