import { memo } from 'react';
import { formatSimTime } from '../utils/geometry';

export const EventLog = memo(function EventLog({ events }) {
  return (
    <section className="panel event-panel">
      <div className="panel-header">
        <h2>Event Log</h2>
        <span className="panel-caption">Newest events first</span>
      </div>

      <div className="event-list">
        {events.map((event) => (
          <div key={event.id} className={`event-row ${event.level}`}>
            <span className="event-time">[{formatSimTime(event.timeSeconds)}]</span>
            <span className="event-message">{event.message}</span>
          </div>
        ))}
      </div>
    </section>
  );
});
