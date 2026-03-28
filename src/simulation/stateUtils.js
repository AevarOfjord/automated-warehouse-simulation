import { EVENTS, SIMULATION } from '../constants';

export function nextPackageId(state) {
  state.counters.package += 1;
  return `pkg_${String(state.counters.package).padStart(4, '0')}`;
}

export function nextOrderId(state) {
  state.counters.order += 1;
  return `ord_${String(state.counters.order).padStart(4, '0')}`;
}

export function nextTaskId(state) {
  state.counters.task += 1;
  return `task_${String(state.counters.task).padStart(4, '0')}`;
}

export function appendEventLog(state, { message, level = 'info', category = 'system' }) {
  state.eventLog.unshift({
    id: `${category}_${state.currentTick}_${state.eventLog.length}`,
    tick: state.currentTick,
    timeSeconds: state.currentTick / EVENTS.TICK_RATE,
    level,
    category,
    message,
  });
  state.eventLog = state.eventLog.slice(0, SIMULATION.MAX_EVENT_LOG);
}

export function ensureWaitingEntry(list, item, key) {
  if (!list.some((entry) => entry[key] === item[key])) {
    list.push(item);
  }
}

export function removeWaitingEntry(list, item, key) {
  return list.filter((entry) => entry[key] !== item[key]);
}

export function activeTaskCount(tasks) {
  return tasks.filter((task) => task.status !== 'COMPLETE').length;
}

export function hasOpenTaskFor(tasks, predicate) {
  return tasks.some((task) => task.status !== 'COMPLETE' && predicate(task));
}
