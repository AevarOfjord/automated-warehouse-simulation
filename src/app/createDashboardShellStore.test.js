import assert from 'node:assert/strict';
import test from 'node:test';

import { createDashboardShellStore } from './createDashboardShellStore.js';

test('createDashboardShellStore subscribes only to dashboard and status updates', () => {
  const dashboardListeners = new Set();
  const statusListeners = new Set();
  const dashboard = { currentTick: 4 };
  const status = { paused: false, speed: 2, connection: 'online' };
  let frameSubscriptionCount = 0;
  const store = {
    subscribeFrame() {
      frameSubscriptionCount += 1;
      return () => {};
    },
    subscribeDashboard(listener) {
      dashboardListeners.add(listener);
      return () => dashboardListeners.delete(listener);
    },
    subscribeStatus(listener) {
      statusListeners.add(listener);
      return () => statusListeners.delete(listener);
    },
    getDashboard() {
      return dashboard;
    },
    getStatus() {
      return status;
    },
  };

  const shellStore = createDashboardShellStore(store);
  const firstSnapshot = shellStore.getSnapshot();
  const secondSnapshot = shellStore.getSnapshot();
  let notifications = 0;
  const unsubscribe = shellStore.subscribe(() => {
    notifications += 1;
  });

  assert.equal(firstSnapshot, secondSnapshot);
  assert.equal(frameSubscriptionCount, 0);
  dashboardListeners.forEach((listener) => listener());
  assert.equal(notifications, 1);

  statusListeners.forEach((listener) => listener());
  assert.equal(notifications, 2);

  assert.deepEqual(shellStore.getSnapshot(), {
    dashboard,
    status,
  });

  unsubscribe();
  dashboardListeners.forEach((listener) => listener());
  statusListeners.forEach((listener) => listener());
  assert.equal(notifications, 2);
});
