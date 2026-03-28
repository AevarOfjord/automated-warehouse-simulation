# Storage System

## Overview

The storage system manages all 60 storage slots across 12 racks and decides where every package goes when it enters the warehouse.

---

## Data Structures

### Slot

```javascript
{
  id: 'A-2',              // rackId + slot index, e.g. "A-2", "BUF1-0"
  rackId: 'A',            // which rack
  index: 2,               // slot 0-4 within rack
  itemType: 'A',          // item type stored here, null if empty
  packageId: 'pkg_0042',  // unique package instance ID, null if empty
  cell: { col: 19, row: 3 } // grid cell for rendering
}
```

### Rack

```javascript
{
  id: 'A',                    // 'A'-'J' for primary, 'BUF1'/'BUF2' for buffer
  itemType: 'A',              // primary racks only — null for buffer
  slots: [ ...Slot ],         // array of 5 slots
  pickupCell: { col, row },   // cell where robot stands to access this rack
  popularityRank: 1,          // 1 = most popular (primary racks only)
  stockLevel: 3,              // computed: count of occupied slots
}
```

### Package

```javascript
{
  id: 'pkg_0042',       // unique ID
  itemType: 'B',        // item type A-J
  location: 'inbound' | 'outbound' | 'rack' | 'robot' | 'buffer',
  slotId: 'B-1',        // if location === 'rack' or 'buffer'
  robotId: 0,           // if location === 'robot'
  createdAt: 1234567,   // simulation tick when created
}
```

---

## Primary Rack Rules

- Each primary rack (A-J) stores ONLY its assigned item type
- 5 slots per rack
- Slots fill from index 0 upward (bottom to top visually)
- When full (5/5): new inbound packages of this type go to buffer
- When at or below REPLENISHMENT_THRESHOLD (default: 2): replenishment task generated if buffer has matching item

---

## Buffer Rack Rules

- BUF-1 and BUF-2 store any item type (mixed)
- 5 slots each = 10 total buffer slots
- Assignment: fill nearest empty slot across both buffer racks (BUF-1 first, then BUF-2)
- Buffer is checked for outbound fulfillment when primary rack is empty
- Buffer is source for replenishment tasks

### Buffer overflow
If both buffer racks are full (10/10 occupied) and a new inbound package arrives:
- Package enters the WAITING_INBOUND queue
- Robot holds at inbound dock until a buffer slot opens
- This situation is displayed as a warning in the event log

---

## ABC Slotting

### Initialization (run once at simulation start)

```javascript
function initABCSlotting(itemTypes, rackPositions) {
  // 1. Assign random popularity weights
  const popularity = {};
  itemTypes.forEach(type => {
    popularity[type] = Math.random() * 100;
  });

  // 2. Sort items by popularity descending
  const sorted = itemTypes.sort((a, b) => popularity[b] - popularity[a]);

  // 3. Sort rack positions by distance to outbound dock ascending
  const sortedPositions = rackPositions.sort((a, b) =>
    a.distanceToOutbound - b.distanceToOutbound
  );

  // 4. Assign: most popular item -> closest rack position
  const assignment = {};
  sorted.forEach((itemType, i) => {
    assignment[itemType] = sortedPositions[i];
  });

  return { popularity, assignment };
}
```

### Effect on outbound fulfillment time

Because popular items are closer to the outbound dock, the average robot travel time for outbound tasks is lower than random assignment. This improvement is measurable and should be displayed in metrics as "slotting efficiency gain" (compare actual avg travel vs. random assignment travel).

---

## Storage Assignment Decision Tree

When an inbound package of type X arrives:

```
Is primary rack X full (5/5)?
├── NO  → assign to primary rack X, nearest empty slot
└── YES → Is any buffer slot available?
          ├── YES → assign to buffer (BUF-1 first, then BUF-2)
          └── NO  → add to WAITING_INBOUND queue, display warning
```

When an outbound order for type X arrives:

```
Does primary rack X have stock (>0)?
├── YES → assign from primary rack X, slot with highest index (LIFO)
└── NO  → Does buffer contain type X?
          ├── YES → assign from buffer slot containing type X
          └── NO  → add to WAITING_OUTBOUND queue, display warning
```

---

## Stock Level Display

Each rack renders a stock level indicator:
- 5/5 to 4/5: green bar
- 3/5: yellow-green
- 2/5 (replenishment threshold): yellow, pulsing border
- 1/5: orange
- 0/5: red, "EMPTY" label

Buffer racks show total occupancy (0-10) with same color scale.

---

## Constants

```javascript
const STORAGE = {
  SLOTS_PER_PRIMARY_RACK: 5,
  SLOTS_PER_BUFFER_RACK: 5,
  PRIMARY_RACK_COUNT: 10,
  BUFFER_RACK_COUNT: 2,
  REPLENISHMENT_THRESHOLD: 2,    // trigger replenishment when stock <= this
  ITEM_TYPES: ['A','B','C','D','E','F','G','H','I','J'],
};
```
