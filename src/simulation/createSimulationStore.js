import { SIMULATION } from '../constants.js';
import { createPlaceholderDashboard } from './staticWarehouse.js';
import { racksFromOccupancy } from './racksFromOccupancy.js';

// Optional chaining: Node unit tests load this module without Vite's import.meta.env.
const DEFAULT_BASE_URL = import.meta.env?.VITE_API_URL ?? 'http://127.0.0.1:8000';
const HEALTH_REFRESH_MS = 2000;
const MAX_REPLAY_HISTORY = 240;
const REPLAY_STEP_MS = 100;

function createPlaceholderFrame(staticDashboard) {
  return {
    snapshotId: 0,
    generatedAtMs: 0,
    currentTick: 0,
    simulationSeconds: 0,
    dockModes: { ...staticDashboard.dockModes },
    robots: [],
    workers: [],
    inboundQueue: [],
    inboundFlow: staticDashboard.inboundFlow,
    stagedInbound: [],
    outboundQueue: [],
    outboundFlow: staticDashboard.outboundFlow,
    primaryRacks: staticDashboard.primaryRacks,
    bufferRacks: staticDashboard.bufferRacks,
    safetySummary: staticDashboard.safetySummary,
    corridors: [],
    arcadeHeldRobotId: null,
  };
}

function createPlaceholderHealth() {
  return {
    status: 'unknown',
    paused: false,
    speed: 1,
    currentTick: 0,
  };
}

function mergeRackState(staticRacks, dynamicRacks) {
  if (!Array.isArray(dynamicRacks) || dynamicRacks.length === 0) {
    return staticRacks;
  }
  const dynamicById = new Map(dynamicRacks.map((rack) => [rack.id, rack]));
  return staticRacks.map((rack) => {
    const dynamicRack = dynamicById.get(rack.id);
    if (!dynamicRack) {
      return rack;
    }
    const incomingSlots = Array.isArray(dynamicRack.slots) ? dynamicRack.slots : [];
    const dynamicSlots = new Map(incomingSlots.map((slot) => [slot.index, slot]));
    return {
      ...rack,
      itemType: dynamicRack.itemType ?? rack.itemType,
      homeItemType: dynamicRack.homeItemType ?? rack.homeItemType,
      locationClass: dynamicRack.locationClass ?? rack.locationClass,
      stockLevel: dynamicRack.stockLevel ?? rack.stockLevel,
      occupancy: dynamicRack.occupancy ?? rack.occupancy,
      slots: incomingSlots.length
        ? rack.slots.map((slot) => ({
          ...slot,
          ...(dynamicSlots.get(slot.index) ?? {}),
        }))
        : rack.slots,
    };
  });
}

function mergeCorridorOccupancy(layoutCorridors, liveCorridors) {
  if (!Array.isArray(liveCorridors) || liveCorridors.length === 0) {
    return layoutCorridors ?? [];
  }
  const geoById = new Map((layoutCorridors ?? []).map((corridor) => [corridor.id, corridor]));
  return liveCorridors.map((corridor) => {
    const geo = geoById.get(corridor.id);
    if (!geo) {
      return corridor;
    }
    return {
      ...geo,
      ...corridor,
      cells: corridor.cells?.length ? corridor.cells : geo.cells,
      layByCells: corridor.layByCells?.length ? corridor.layByCells : geo.layByCells,
    };
  });
}

function mergeFrameSnapshot(staticDashboard, dynamicSnapshot) {
  return {
    snapshotId: dynamicSnapshot.snapshotId,
    generatedAtMs: dynamicSnapshot.generatedAtMs,
    currentTick: dynamicSnapshot.currentTick,
    simulationSeconds: dynamicSnapshot.simulationSeconds,
    dockModes: dynamicSnapshot.dockModes ?? staticDashboard.dockModes,
    robots: dynamicSnapshot.robots,
    workers: dynamicSnapshot.workers ?? [],
    inboundQueue: dynamicSnapshot.inboundQueue,
    inboundFlow: dynamicSnapshot.inboundFlow ?? staticDashboard.inboundFlow,
    stagedInbound: dynamicSnapshot.stagedInbound ?? [],
    outboundQueue: dynamicSnapshot.outboundQueue,
    outboundFlow: dynamicSnapshot.outboundFlow ?? staticDashboard.outboundFlow,
    primaryRacks: mergeRackState(staticDashboard.primaryRacks, dynamicSnapshot.primaryRacks),
    bufferRacks: mergeRackState(staticDashboard.bufferRacks, dynamicSnapshot.bufferRacks),
    safetySummary: dynamicSnapshot.safetySummary ?? staticDashboard.safetySummary,
    corridors: mergeCorridorOccupancy(staticDashboard.trafficSummary?.corridors, dynamicSnapshot.corridors),
    arcadeHeldRobotId: dynamicSnapshot.arcadeHeldRobotId ?? null,
  };
}

function createReplayEntry(frameSnapshot, dashboardSnapshot, healthSnapshot, statusSnapshot) {
  return {
    frame: {
      previousSnapshot: frameSnapshot,
      currentSnapshot: frameSnapshot,
      previousReceivedAtMs: frameSnapshot.generatedAtMs ?? 0,
      currentReceivedAtMs: frameSnapshot.generatedAtMs ?? 0,
      lastAppliedSnapshotId: frameSnapshot.snapshotId ?? 0,
    },
    dashboard: dashboardSnapshot,
    health: healthSnapshot,
    status: statusSnapshot,
    tick: frameSnapshot.currentTick ?? dashboardSnapshot.currentTick ?? 0,
  };
}

// A pre-run records frames, not dashboards. Fill in what a frame knows so the clock,
// counters, trucks, racks and logs follow the timeline.
function prerunDashboard(dashboard, frame, snapshot, logs) {
  const { simulationSeconds, currentTick } = frame;
  const {
    activeInboundTrucks, waitingInboundTrucks, outboundBacklogSummary, activeShippingWaves, dockAssignments, metrics,
  } = snapshot;
  return {
    ...dashboard,
    simulationSeconds,
    currentTick,
    primaryRacks: racksFromOccupancy(dashboard.primaryRacks, snapshot.primaryRacks),
    bufferRacks: racksFromOccupancy(dashboard.bufferRacks, snapshot.bufferRacks),
    activeInboundTrucks: activeInboundTrucks ?? dashboard.activeInboundTrucks,
    waitingInboundTrucks: waitingInboundTrucks ?? dashboard.waitingInboundTrucks,
    outboundBacklogSummary: outboundBacklogSummary ?? dashboard.outboundBacklogSummary,
    activeShippingWaves: activeShippingWaves ?? dashboard.activeShippingWaves,
    dockAssignments: dockAssignments ?? dashboard.dockAssignments,
    metrics: { ...dashboard.metrics, ...metrics },
    influences: snapshot.influences ?? [],
    decisionLog: latestEntries(logs.decisions, currentTick),
    eventLog: latestEntries(logs.events, currentTick),
  };
}

const LOG_LENGTH = 50;

// The pre-run logs are oldest first. The panels want what had happened by this tick, newest first.
function latestEntries(log = [], tick) {
  let end = log.length;
  while (end > 0 && log[end - 1].tick > tick) end -= 1;
  return log.slice(Math.max(0, end - LOG_LENGTH), end).reverse();
}

async function fetchJson(baseUrl, path, options = {}) {
  const response = await fetch(`${baseUrl}${path}`, options);
  if (!response.ok) {
    throw new Error(`Python runtime request failed: ${response.status} ${response.statusText}`);
  }
  return response.json();
}

async function postJson(baseUrl, path, body) {
  return fetchJson(baseUrl, path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body ?? {}),
  });
}

function nowMs() {
  return typeof performance !== 'undefined' && typeof performance.now === 'function' ? performance.now() : Date.now();
}

function createSubscriptionSet() {
  const listeners = new Set();
  return {
    subscribe(listener) {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
    notify() {
      listeners.forEach((listener) => listener());
    },
  };
}

export function createSimulationStore() {
  const baseUrl = ((import.meta.env?.VITE_SIM_API_URL) ?? DEFAULT_BASE_URL).replace(/\/$/, '');
  const initialDashboard = createPlaceholderDashboard();
  const initialFrame = createPlaceholderFrame(initialDashboard);
  const initialHealth = createPlaceholderHealth();

  let dashboard = initialDashboard;
  let health = initialHealth;
  let frameState = {
    previousSnapshot: initialFrame,
    currentSnapshot: initialFrame,
    previousReceivedAtMs: 0,
    currentReceivedAtMs: 0,
    lastAppliedSnapshotId: 0,
  };
  let runtimeStatus = {
    paused: false,
    speed: 1,
    connection: 'connecting',
    started: false,
    replayActive: false,
    replayPlaying: false,
    replayIndex: -1,
    replayLength: 0,
    prerunLoading: false,
    prerunMode: false,
    scenarioCatalog: {
      defaultScenarioId: 'normal_day',
      defaultPolicyId: 'balanced',
      fleetSize: { min: 4, max: 24, default: 12 },
      scenarios: [{
        id: 'normal_day',
        label: 'Normal day',
        description: 'Balanced workload',
        defaultSeed: 1337,
        parameters: { inboundMeanSeconds: 5.5, outboundMeanSeconds: 4.5 },
      }],
      policies: [{
        id: 'balanced',
        label: 'Balanced',
        description: 'Balanced tradeoffs',
        plugins: {
          dispatch: 'dispatch_balanced_v1',
          slotting: 'slotting_adaptive_v1',
          traffic: 'traffic_balanced_v1',
          stationScheduling: 'station_scheduling_balanced_v1',
        },
        tuning: {
          maxTasksInFlight: 18,
          replanMinIntervalTicks: 6,
          dockApproachLimit: 3,
          storagePolicyIntervalTicks: 60,
        },
      }],
    },
    scenarioId: 'normal_day',
    policyId: 'balanced',
    seed: 1337,
    fleetSize: 12,
    comparison: null,
    comparisonInFlight: false,
    notice: '',
  };
  let replayHistory = [];
  let replayStep = null;

  let frameTimer = null;
  let dashboardTimer = null;
  let healthTimer = null;
  let replayTimer = null;
  let frameInFlight = null;
  let dashboardInFlight = null;
  let healthInFlight = null;
  let scenarioCatalogInFlight = null;
  let comparisonInFlight = null;
  let pollingToken = 0;
  let controlVersion = 0;

  const frameListeners = createSubscriptionSet();
  const dashboardListeners = createSubscriptionSet();
  const healthListeners = createSubscriptionSet();
  const statusListeners = createSubscriptionSet();
  const hudListeners = createSubscriptionSet();
  const diagnosticsListeners = createSubscriptionSet();
  const HUD_REFRESH_MS = 200;

  let hud = { arcadeHeldRobotId: null, selectedRobotId: null, hoverRobotIds: [] };
  let diagnostics = { robots: [] };
  let diagnosticsTimer = null;
  let lastDiagnosticsNotifyMs = 0;

  function setStatus(patch) {
    const nextStatus = { ...runtimeStatus, ...patch };
    const changed = Object.keys(nextStatus).some((key) => nextStatus[key] !== runtimeStatus[key]);
    if (!changed) {
      return;
    }
    const replayChanged = nextStatus.replayIndex !== runtimeStatus.replayIndex
      || nextStatus.replayActive !== runtimeStatus.replayActive;
    runtimeStatus = nextStatus;
    statusListeners.notify();
    if (replayChanged) {
      // The canvas and panels read the replay entry, so they have to hear about index changes too.
      frameListeners.notify();
      dashboardListeners.notify();
      syncHud();
      publishDiagnostics(true);
    }
  }

  function setConnection(connection) {
    setStatus({ connection });
  }

  function currentFrameSnapshot() {
    return (currentReplayEntry()?.frame ?? frameState).currentSnapshot ?? {};
  }

  function syncHud() {
    const { arcadeHeldRobotId, robots = [] } = currentFrameSnapshot();
    const nextId = arcadeHeldRobotId ?? null;
    // A restart with fewer robots can take the selected one away.
    const stillThere = robots.length === 0 || robots.some((robot) => robot.id === hud.selectedRobotId);
    const selectedRobotId = (stillThere ? hud.selectedRobotId : null) ?? nextId;
    if (nextId === hud.arcadeHeldRobotId && selectedRobotId === hud.selectedRobotId) {
      return;
    }
    hud = { ...hud, arcadeHeldRobotId: nextId, selectedRobotId };
    hudListeners.notify();
  }

  function selectRobot(robotId) {
    const nextId = robotId == null ? null : Number(robotId);
    if (nextId === hud.selectedRobotId) {
      return;
    }
    hud = { ...hud, selectedRobotId: nextId };
    hudListeners.notify();
  }

  function setHoverRobots(robotIds) {
    const next = Array.isArray(robotIds) ? robotIds.filter((id) => id != null) : [];
    const same = next.length === (hud.hoverRobotIds ?? []).length
      && next.every((id, index) => id === hud.hoverRobotIds[index]);
    if (same) {
      return;
    }
    hud = { ...hud, hoverRobotIds: next };
    hudListeners.notify();
  }

  function publishDiagnostics(force = false) {
    const robots = currentFrameSnapshot().robots ?? [];
    const now = nowMs();
    if (!force && now - lastDiagnosticsNotifyMs < HUD_REFRESH_MS) {
      if (diagnosticsTimer == null) {
        diagnosticsTimer = setTimeout(() => {
          diagnosticsTimer = null;
          publishDiagnostics(true);
        }, HUD_REFRESH_MS - (now - lastDiagnosticsNotifyMs));
      }
      return;
    }
    lastDiagnosticsNotifyMs = now;
    diagnostics = { robots };
    diagnosticsListeners.notify();
  }

  function currentReplayEntry() {
    if (!runtimeStatus.replayActive || replayHistory.length === 0) {
      return null;
    }
    const index = Math.min(Math.max(runtimeStatus.replayIndex, 0), replayHistory.length - 1);
    return replayHistory[index] ?? null;
  }

  function applyDashboardSnapshot(snapshot) {
    dashboard = {
      ...snapshot,
      warehouse: snapshot.warehouse ?? dashboard.warehouse ?? initialDashboard.warehouse,
      controlSummary: snapshot.controlSummary ?? dashboard.controlSummary ?? initialDashboard.controlSummary,
      analyticsSummary: snapshot.analyticsSummary ?? dashboard.analyticsSummary ?? initialDashboard.analyticsSummary,
    };
    if (snapshot.controlSummary) {
      setStatus({
        scenarioId: snapshot.controlSummary.currentScenarioId ?? runtimeStatus.scenarioId,
        policyId: snapshot.controlSummary.currentPolicyId ?? runtimeStatus.policyId,
        fleetSize: snapshot.controlSummary.currentFleetSize || runtimeStatus.fleetSize,
      });
    }
    dashboardListeners.notify();
  }

  function applyHealthSnapshot(snapshot) {
    health = snapshot;
    healthListeners.notify();
    setStatus({
      paused: snapshot.paused,
      speed: snapshot.speed,
    });
  }

  function applyFrameSnapshot(dynamicSnapshot) {
    const merged = mergeFrameSnapshot(initialDashboard, dynamicSnapshot);
    if (merged.snapshotId <= frameState.lastAppliedSnapshotId) {
      return false;
    }

    const receivedAtMs = nowMs();
    frameState = {
      previousSnapshot: frameState.currentSnapshot,
      currentSnapshot: merged,
      previousReceivedAtMs: frameState.currentReceivedAtMs,
      currentReceivedAtMs: receivedAtMs,
      lastAppliedSnapshotId: merged.snapshotId,
    };
    // Live frames keep arriving during replay. Recording them would shift or replace what is on screen.
    if (!runtimeStatus.replayActive && !runtimeStatus.prerunLoading) {
      replayHistory = [...replayHistory.slice(-(MAX_REPLAY_HISTORY - 1)), createReplayEntry(merged, dashboard, health, runtimeStatus)];
    }
    frameListeners.notify();
    syncHud();
    publishDiagnostics();
    return true;
  }

  function clearTimer(timerId) {
    if (timerId !== null) {
      clearTimeout(timerId);
    }
    return null;
  }

  function clearReplayTimer() {
    replayTimer = clearTimer(replayTimer);
  }

  function scheduleFramePoll(delayMs, token) {
    frameTimer = clearTimer(frameTimer);
    frameTimer = setTimeout(() => {
      void requestFrame(token);
    }, delayMs);
  }

  function scheduleDashboardPoll(delayMs, token) {
    dashboardTimer = clearTimer(dashboardTimer);
    dashboardTimer = setTimeout(() => {
      void requestDashboard(token);
    }, delayMs);
  }

  function scheduleHealthPoll(delayMs, token) {
    healthTimer = clearTimer(healthTimer);
    healthTimer = setTimeout(() => {
      void requestHealth(token);
    }, delayMs);
  }

  // While playing, the map glides from the entry before instead of jumping ten times a second.
  function playbackStep(from, to) {
    const now = nowMs();
    return {
      entry: to,
      frame: {
        ...to.frame,
        previousSnapshot: from.frame.currentSnapshot,
        previousReceivedAtMs: now - REPLAY_STEP_MS,
        currentReceivedAtMs: now,
      },
    };
  }

  function scheduleReplayStep() {
    clearReplayTimer();
    replayTimer = setTimeout(() => {
      const nextIndex = Math.min(runtimeStatus.replayIndex + 1, replayHistory.length - 1);
      replayStep = playbackStep(replayHistory[runtimeStatus.replayIndex], replayHistory[nextIndex]);
      if (nextIndex >= replayHistory.length - 1) {
        setStatus({ replayIndex: nextIndex, replayPlaying: false });
        clearReplayTimer();
        return;
      }
      setStatus({ replayIndex: nextIndex });
      scheduleReplayStep();
    }, REPLAY_STEP_MS);
  }

  async function requestFrame(token = pollingToken) {
    if (frameInFlight) {
      return frameInFlight;
    }
    frameInFlight = fetchJson(baseUrl, '/frame')
      .then((snapshot) => {
        if (token !== pollingToken) {
          return frameState.currentSnapshot;
        }
        applyFrameSnapshot(snapshot);
        setConnection('online');
        return frameState.currentSnapshot;
      })
      .catch((error) => {
        console.error(error);
        setConnection('offline');
        return frameState.currentSnapshot;
      })
      .finally(() => {
        frameInFlight = null;
        if (runtimeStatus.started && token === pollingToken) {
          scheduleFramePoll(SIMULATION.FRAME_REFRESH_MS, token);
        }
      });

    return frameInFlight;
  }

  async function requestDashboard(token = pollingToken) {
    if (dashboardInFlight) {
      return dashboardInFlight;
    }
    dashboardInFlight = fetchJson(baseUrl, '/dashboard')
      .then((snapshot) => {
        if (token !== pollingToken) {
          return dashboard;
        }
        applyDashboardSnapshot(snapshot);
        setConnection('online');
        return dashboard;
      })
      .catch((error) => {
        console.error(error);
        setConnection('offline');
        return dashboard;
      })
      .finally(() => {
        dashboardInFlight = null;
        if (runtimeStatus.started && token === pollingToken) {
          scheduleDashboardPoll(SIMULATION.DASHBOARD_REFRESH_MS, token);
        }
      });

    return dashboardInFlight;
  }

  async function requestHealth(token = pollingToken) {
    if (healthInFlight) {
      return healthInFlight;
    }
    const controlVersionAtRequest = controlVersion;
    healthInFlight = fetchJson(baseUrl, '/health')
      .then((snapshot) => {
        if (token !== pollingToken || controlVersionAtRequest < controlVersion) {
          return health;
        }
        applyHealthSnapshot(snapshot);
        setConnection('online');
        return health;
      })
      .catch((error) => {
        console.error(error);
        setConnection('offline');
        return health;
      })
      .finally(() => {
        healthInFlight = null;
        if (runtimeStatus.started && token === pollingToken) {
          scheduleHealthPoll(HEALTH_REFRESH_MS, token);
        }
      });

    return healthInFlight;
  }

  async function requestScenarioCatalog() {
    if (scenarioCatalogInFlight) {
      return scenarioCatalogInFlight;
    }
    scenarioCatalogInFlight = fetchJson(baseUrl, '/scenarios')
      .then((catalog) => {
        setStatus({
          scenarioCatalog: catalog,
          scenarioId: runtimeStatus.scenarioId || catalog.defaultScenarioId,
          policyId: runtimeStatus.policyId || catalog.defaultPolicyId,
        });
        return catalog;
      })
      .catch((error) => {
        console.error(error);
        return runtimeStatus.scenarioCatalog;
      })
      .finally(() => {
        scenarioCatalogInFlight = null;
      });
    return scenarioCatalogInFlight;
  }

  function refreshAll(token = pollingToken) {
    return Promise.all([
      requestFrame(token),
      requestDashboard(token),
      requestHealth(token),
    ]);
  }

  async function sendControl(path, { paused, speed, refreshDashboardAfter = false } = {}) {
    controlVersion += 1;
    if (typeof paused === 'boolean') {
      setStatus({ paused });
    }
    if (typeof speed === 'number') {
      setStatus({ speed });
    }

    try {
      const snapshot = await fetchJson(baseUrl, path);
      applyFrameSnapshot(snapshot);
      setConnection('online');
      if (refreshDashboardAfter) {
        void requestDashboard(pollingToken);
      }
      void requestHealth(pollingToken);
      return snapshot;
    } catch (error) {
      console.error(error);
      setConnection('offline');
      throw error;
    }
  }

  function reset() {
    exitReplay();
    return sendControl('/reset', { paused: false, refreshDashboardAfter: true });
  }

  function pause() {
    return sendControl('/pause', { paused: true });
  }

  function resume() {
    return sendControl('/resume', { paused: false });
  }

  function setSpeed(speed) {
    return sendControl(`/speed?value=${speed}`, { speed });
  }

  function applyScenario({ scenarioId, seed, fleetSize = runtimeStatus.fleetSize }) {
    const nextSeed = Number(seed) || runtimeStatus.seed || 1337;
    exitReplay();
    setStatus({ scenarioId, seed: nextSeed, fleetSize });
    return sendControl(`/reset?scenario=${encodeURIComponent(scenarioId)}&seed=${nextSeed}&robots=${fleetSize}`, {
      paused: false,
      refreshDashboardAfter: true,
    });
  }

  function setPolicy(policyId) {
    setStatus({ policyId });
    return sendControl(`/policy?value=${encodeURIComponent(policyId)}`, { refreshDashboardAfter: true });
  }

  async function runComparison({ scenarioId, seed, fleetSize = runtimeStatus.fleetSize, baselinePolicyId, candidatePolicyId }) {
    if (comparisonInFlight) {
      return comparisonInFlight;
    }
    setStatus({ comparisonInFlight: true, notice: '' });
    comparisonInFlight = fetchJson(
      baseUrl,
      `/compare?scenario=${encodeURIComponent(scenarioId)}&seed=${Number(seed) || 1337}&robots=${fleetSize}&baseline_policy=${encodeURIComponent(baselinePolicyId)}&candidate_policy=${encodeURIComponent(candidatePolicyId)}`,
    )
      .then((comparison) => {
        setStatus({ comparison, comparisonInFlight: false });
        return comparison;
      })
      .catch((error) => {
        console.error(error);
        setStatus({ comparisonInFlight: false, notice: `Policy comparison failed. ${error.message}` });
        return null;
      })
      .finally(() => {
        comparisonInFlight = null;
      });
    return comparisonInFlight;
  }

  async function startPrerun({ minutes = 5, scenario, seed, policy } = {}) {
    if (runtimeStatus.prerunLoading) return;
    clearReplayTimer();
    setStatus({ prerunLoading: true, notice: '' });
    try {
      const params = new URLSearchParams({ minutes: String(minutes) });
      if (scenario) params.set('scenario', scenario);
      if (seed) params.set('seed', String(seed));
      if (policy) params.set('policy', policy);

      await postJson(baseUrl, `/prerun?${params}`);
      const result = await fetchJson(baseUrl, '/prerun/frames');

      const loadedFrames = (result.frames ?? []).map((snapshot, index) => {
        const frame = { ...mergeFrameSnapshot(initialDashboard, snapshot), generatedAtMs: index * REPLAY_STEP_MS };
        return createReplayEntry(frame, prerunDashboard(dashboard, frame, snapshot, result), health, runtimeStatus);
      });

      replayHistory = loadedFrames;
      setStatus({
        prerunLoading: false,
        prerunMode: true,
        replayActive: true,
        replayPlaying: false,
        replayIndex: 0,
        replayLength: loadedFrames.length,
      });
    } catch (error) {
      console.error('Pre-run failed:', error);
      setStatus({ prerunLoading: false, notice: `Pre-run failed. ${error.message}` });
    }
  }

  function enterReplay() {
    if (replayHistory.length === 0) {
      return;
    }
    setStatus({
      replayActive: true,
      replayPlaying: false,
      replayIndex: replayHistory.length - 1,
      replayLength: replayHistory.length,
    });
  }

  function exitReplay() {
    if (!runtimeStatus.replayActive) {
      return;
    }
    clearReplayTimer();
    if (runtimeStatus.prerunMode) {
      replayHistory = [];
    }
    setStatus({
      replayActive: false,
      replayPlaying: false,
      replayIndex: replayHistory.length - 1,
      replayLength: replayHistory.length,
      prerunMode: false,
    });
  }

  function setReplayIndex(index) {
    if (replayHistory.length === 0) {
      return;
    }
    clearReplayTimer();
    setStatus({
      replayActive: true,
      replayPlaying: false,
      replayIndex: Math.min(Math.max(index, 0), replayHistory.length - 1),
      replayLength: replayHistory.length,
    });
  }

  function toggleReplayPlayback() {
    if (!runtimeStatus.replayActive) {
      enterReplay();
      return;
    }
    if (runtimeStatus.replayPlaying) {
      clearReplayTimer();
      setStatus({ replayPlaying: false });
      return;
    }
    setStatus({ replayPlaying: true });
    scheduleReplayStep();
  }

  return {
    start() {
      if (runtimeStatus.started) {
        return;
      }
      pollingToken += 1;
      setStatus({ started: true, connection: 'connecting' });
      void requestScenarioCatalog();
      scheduleFramePoll(0, pollingToken);
      scheduleDashboardPoll(0, pollingToken);
      scheduleHealthPoll(0, pollingToken);
    },

    stop() {
      if (!runtimeStatus.started) {
        return;
      }
      pollingToken += 1;
      frameTimer = clearTimer(frameTimer);
      dashboardTimer = clearTimer(dashboardTimer);
      healthTimer = clearTimer(healthTimer);
      diagnosticsTimer = clearTimer(diagnosticsTimer);
      clearReplayTimer();
      setStatus({ started: false });
    },

    reset,

    applyScenario,

    pause,

    resume,

    togglePause() {
      return runtimeStatus.paused ? resume() : pause();
    },

    setSpeed,

    selectRobot,

    setHoverRobots,

    takeRobot(robotId) {
      selectRobot(robotId);
      return postJson(baseUrl, `/robots/${robotId}/take`).then((snapshot) => {
        applyFrameSnapshot(snapshot);
        return snapshot;
      });
    },

    releaseRobot(robotId) {
      return postJson(baseUrl, `/robots/${robotId}/release`).then((snapshot) => {
        applyFrameSnapshot(snapshot);
        return snapshot;
      });
    },

    commandRobot(robotId, payload) {
      return postJson(baseUrl, `/robots/${robotId}/command`, payload).then((snapshot) => {
        applyFrameSnapshot(snapshot);
        return snapshot;
      });
    },


    setPolicy,

    runComparison,

    startPrerun,

    enterReplay,

    exitReplay,

    setReplayIndex,

    toggleReplayPlayback,

    refresh() {
      return refreshAll(pollingToken);
    },

    getFrame() {
      const entry = currentReplayEntry();
      return (entry && replayStep?.entry === entry ? replayStep.frame : entry?.frame) ?? frameState;
    },

    getDashboard() {
      return currentReplayEntry()?.dashboard ?? dashboard;
    },

    getHealth() {
      return currentReplayEntry()?.health ?? health;
    },

    getStatus() {
      return runtimeStatus;
    },

    subscribeFrame(listener) {
      return frameListeners.subscribe(listener);
    },

    subscribeDashboard(listener) {
      return dashboardListeners.subscribe(listener);
    },

    subscribeHealth(listener) {
      return healthListeners.subscribe(listener);
    },

    subscribeStatus(listener) {
      return statusListeners.subscribe(listener);
    },

    subscribeHud(listener) {
      return hudListeners.subscribe(listener);
    },

    getHud() {
      return hud;
    },

    subscribeDiagnostics(listener) {
      return diagnosticsListeners.subscribe(listener);
    },

    getDiagnostics() {
      return diagnostics;
    },
  };
}
