import { memo } from 'react';
import { SIMULATION } from '../constants';

export const SpeedControl = memo(function SpeedControl({ speed, paused, disabled = false, onPauseToggle, onReset, onSpeedChange }) {
  return (
    <div className="control-card">
      <div className="control-actions">
        <button className="primary-button" type="button" disabled={disabled} onClick={onPauseToggle}>
          {paused ? 'Resume' : 'Pause'}
        </button>
        <button className="secondary-button" type="button" disabled={disabled} onClick={onReset}>
          Reset
        </button>
      </div>
      <div className="speed-buttons">
        {SIMULATION.SPEEDS.map((option) => (
          <button
            key={option}
            className={option === speed ? 'speed-button active' : 'speed-button'}
            type="button"
            disabled={disabled}
            aria-pressed={option === speed}
            onClick={() => onSpeedChange(option)}
          >
            {option}x
          </button>
        ))}
      </div>
    </div>
  );
});
