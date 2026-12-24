// A frame only carries one character per slot: the item type, or "_" when the slot is empty.
export function racksFromOccupancy(racks, frameRacks = []) {
  const byId = new Map(frameRacks.map((rack) => [rack.id, rack]));
  return racks.map((rack) => {
    const { occupancy, stockLevel, itemType } = byId.get(rack.id) ?? {};
    if (typeof occupancy !== 'string') {
      return rack;
    }
    return {
      ...rack,
      itemType,
      stockLevel,
      slots: rack.slots.map((slot, index) => {
        const stored = occupancy[index] ?? '_';
        return stored === '_' ? { ...slot, packageId: null } : { ...slot, itemType: stored, packageId: `${rack.id}-${index}` };
      }),
    };
  });
}
