import { EVENTS } from '../constants';

export function nextEventInterval(meanSeconds) {
  return -Math.log(1 - Math.random()) * meanSeconds * EVENTS.TICK_RATE;
}

export function weightedRandomItem(popularity) {
  const entries = Object.entries(popularity);
  const total = entries.reduce((sum, [, weight]) => sum + weight, 0);
  let threshold = Math.random() * total;

  for (const [itemType, weight] of entries) {
    threshold -= weight;
    if (threshold <= 0) {
      return itemType;
    }
  }

  return entries[entries.length - 1]?.[0] ?? 'A';
}

export function createEventGenerator(popularity) {
  let nextInboundTick = nextEventInterval(EVENTS.INBOUND_MEAN_INTERVAL_SEC);
  let nextOutboundTick = nextEventInterval(EVENTS.OUTBOUND_MEAN_INTERVAL_SEC);
  let inboundCounter = 0;
  let outboundCounter = 0;

  function createInboundEvent(currentTick) {
    inboundCounter += 1;
    return {
      type: 'INBOUND_ARRIVAL',
      itemType: weightedRandomItem(popularity),
      packageId: `seed_pkg_${String(inboundCounter).padStart(4, '0')}`,
      tick: currentTick,
    };
  }

  function createOutboundEvent(currentTick) {
    outboundCounter += 1;
    return {
      type: 'OUTBOUND_ORDER',
      itemType: weightedRandomItem(popularity),
      orderId: `seed_ord_${String(outboundCounter).padStart(4, '0')}`,
      tick: currentTick,
    };
  }

  function tick(currentTick) {
    const events = [];

    while (currentTick >= nextInboundTick) {
      events.push(createInboundEvent(currentTick));
      nextInboundTick += nextEventInterval(EVENTS.INBOUND_MEAN_INTERVAL_SEC);
    }

    while (currentTick >= nextOutboundTick) {
      events.push(createOutboundEvent(currentTick));
      nextOutboundTick += nextEventInterval(EVENTS.OUTBOUND_MEAN_INTERVAL_SEC);
    }

    return events;
  }

  return {
    tick,
    createInboundEvent,
    createOutboundEvent,
  };
}
