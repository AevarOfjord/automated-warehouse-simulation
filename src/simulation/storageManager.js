import { STORAGE } from '../constants';

function normalizeRack(definition, itemType, index, popularityRank) {
  const id = itemType ?? definition.id;
  const label = definition.label ?? id;
  const slots = definition.slotCells.map((cell, slotIndex) => ({
    id: `${id}-${slotIndex}`,
    rackId: id,
    label,
    index: slotIndex,
    itemType: itemType ?? null,
    packageId: null,
    cell: definition.slotAccessCells[slotIndex][1],
    accessCells: definition.slotAccessCells[slotIndex],
    visualCell: cell,
    reserved: false,
    reservedPackageId: null,
  }));

  return {
    id,
    label,
    itemType: itemType ?? null,
    positionId: definition.positionId ?? definition.id,
    popularityRank,
    slotCells: definition.slotCells,
    slotAccessCells: definition.slotAccessCells,
    colStart: definition.colStart,
    rowStart: definition.rowStart,
    colEnd: definition.colEnd,
    rowEnd: definition.rowEnd,
    distanceToOutbound: definition.distanceToOutbound,
    slots,
    stockLevel: 0,
    index,
  };
}

export function createStorageManager(warehouse) {
  let popularity = {};
  let primaryRacks = [];
  const bufferRacks = warehouse.bufferRackPositions.map((definition, index) =>
    normalizeRack(definition, null, index, null),
  );
  let slottingStats = {
    weightedAssignedDistance: 0,
    randomBaselineDistance: 0,
    gainPercent: 0,
  };

  function allRacks() {
    return [...primaryRacks, ...bufferRacks];
  }

  function updateRackStockLevels() {
    for (const rack of allRacks()) {
      rack.stockLevel = rack.slots.filter((slot) => slot.packageId).length;
    }
  }

  function getRack(rackId) {
    return allRacks().find((rack) => rack.id === rackId);
  }

  function getSlot(slotId) {
    for (const rack of allRacks()) {
      const slot = rack.slots.find((candidate) => candidate.id === slotId);
      if (slot) {
        return slot;
      }
    }
    return null;
  }

  function initABCSlotting(popularityOverride = null) {
    popularity = STORAGE.ITEM_TYPES.reduce((result, itemType) => {
      result[itemType] = popularityOverride?.[itemType] ?? Math.floor(Math.random() * 100) + 1;
      return result;
    }, {});

    const sortedItemTypes = [...STORAGE.ITEM_TYPES].sort((a, b) => popularity[b] - popularity[a]);
    const popularityRanks = Object.fromEntries(
      sortedItemTypes.map((itemType, index) => [itemType, index + 1]),
    );

    primaryRacks = warehouse.primaryRackPositions.map((definition, index) =>
      normalizeRack(definition, definition.itemType, index, popularityRanks[definition.itemType]),
    );
    updateRackStockLevels();

    const weightedAssignedDistance = primaryRacks.reduce(
      (sum, rack) => sum + popularity[rack.itemType] * rack.distanceToOutbound,
      0,
    );
    const averagePositionDistance =
      primaryRacks.reduce((sum, rack) => sum + rack.distanceToOutbound, 0) / primaryRacks.length;
    const totalWeight = Object.values(popularity).reduce((sum, value) => sum + value, 0) || 1;
    const randomBaselineDistance = averagePositionDistance * totalWeight;
    const gainPercent = ((randomBaselineDistance - weightedAssignedDistance) / randomBaselineDistance) * 100;

    slottingStats = {
      weightedAssignedDistance,
      randomBaselineDistance,
      gainPercent,
    };

    return {
      popularity,
      assignment: Object.fromEntries(primaryRacks.map((rack) => [rack.id, rack.positionId])),
      racks: primaryRacks,
      slottingStats,
    };
  }

  function getPrimaryRacks() {
    return primaryRacks;
  }

  function getBufferRacks() {
    return bufferRacks;
  }

  function findStorageSlot(itemType) {
    const primaryRack = primaryRacks.find((rack) => rack.itemType === itemType);
    if (primaryRack) {
      const primarySlot = primaryRack.slots.find((slot) => !slot.packageId && !slot.reserved);
      if (primarySlot) {
        return primarySlot;
      }
    }

    for (const rack of bufferRacks) {
      const bufferSlot = rack.slots.find((slot) => !slot.packageId && !slot.reserved);
      if (bufferSlot) {
        return bufferSlot;
      }
    }

    return null;
  }

  function findItemSlot(itemType) {
    const primaryRack = primaryRacks.find((rack) => rack.itemType === itemType);
    if (primaryRack) {
      const slot = [...primaryRack.slots].reverse().find((candidate) => candidate.packageId && !candidate.reserved);
      if (slot) {
        return slot;
      }
    }

    for (const rack of bufferRacks) {
      const slot = rack.slots.find(
        (candidate) => candidate.packageId && candidate.itemType === itemType && !candidate.reserved,
      );
      if (slot) {
        return slot;
      }
    }

    return null;
  }

  function findBufferItem(itemType) {
    for (const rack of bufferRacks) {
      const slot = rack.slots.find(
        (candidate) => candidate.packageId && candidate.itemType === itemType && !candidate.reserved,
      );
      if (slot) {
        return slot;
      }
    }
    return null;
  }

  function findEmptySlotInRack(rackId) {
    const rack = getRack(rackId);
    if (!rack) {
      return null;
    }
    return rack.slots.find((slot) => !slot.packageId && !slot.reserved) ?? null;
  }

  function reserveSlot(slotId, packageId = null) {
    const slot = getSlot(slotId);
    if (!slot) {
      return false;
    }
    slot.reserved = true;
    slot.reservedPackageId = packageId;
    return true;
  }

  function releaseSlotReservation(slotId) {
    const slot = getSlot(slotId);
    if (!slot) {
      return false;
    }
    slot.reserved = false;
    slot.reservedPackageId = null;
    return true;
  }

  function fillSlot(slotId, packageRecord) {
    const slot = getSlot(slotId);
    if (!slot) {
      return false;
    }
    slot.packageId = packageRecord.id;
    slot.itemType = packageRecord.itemType;
    slot.reserved = false;
    slot.reservedPackageId = null;
    updateRackStockLevels();
    return true;
  }

  function clearSlot(slotId) {
    const slot = getSlot(slotId);
    if (!slot) {
      return false;
    }
    slot.packageId = null;
    slot.reserved = false;
    slot.reservedPackageId = null;
    updateRackStockLevels();
    return true;
  }

  function getStockLevel(rackId) {
    const rack = getRack(rackId);
    return rack ? rack.slots.filter((slot) => slot.packageId).length : 0;
  }

  function getStockSummary() {
    const primary = primaryRacks.reduce((sum, rack) => sum + rack.stockLevel, 0);
    const buffer = bufferRacks.reduce((sum, rack) => sum + rack.stockLevel, 0);
    return { primary, buffer };
  }

  return {
    initABCSlotting,
    getPrimaryRacks,
    getBufferRacks,
    getRacks: allRacks,
    getRack,
    getSlot,
    getPopularity: () => popularity,
    getSlottingStats: () => slottingStats,
    findStorageSlot,
    findItemSlot,
    findBufferItem,
    findEmptySlotInRack,
    reserveSlot,
    releaseSlotReservation,
    fillSlot,
    clearSlot,
    getStockLevel,
    getStockSummary,
    updateRackStockLevels,
  };
}
