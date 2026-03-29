export function createDashboardShellStore(store) {
  let cachedDashboard = store.getDashboard();
  let cachedStatus = store.getStatus();
  let cachedSnapshot = {
    dashboard: cachedDashboard,
    status: cachedStatus,
  };

  return {
    subscribe(listener) {
      const unsubscribeDashboard = store.subscribeDashboard(listener);
      const unsubscribeStatus = store.subscribeStatus(listener);
      return () => {
        unsubscribeDashboard();
        unsubscribeStatus();
      };
    },

    getSnapshot() {
      const nextDashboard = store.getDashboard();
      const nextStatus = store.getStatus();
      if (nextDashboard === cachedDashboard && nextStatus === cachedStatus) {
        return cachedSnapshot;
      }

      cachedDashboard = nextDashboard;
      cachedStatus = nextStatus;
      cachedSnapshot = {
        dashboard: cachedDashboard,
        status: cachedStatus,
      };
      return cachedSnapshot;
    },
  };
}
