import assert from 'node:assert/strict';
import test from 'node:test';

import {
  buildInfluenceTree,
  flattenInfluenceTree,
  hoverRobotIdsForNode,
  influencesForRobot,
} from './influenceTree.js';

function robot(overrides = {}) {
  return {
    id: 3,
    state: 'TO_DROPOFF',
    task: { type: 'RETRIEVE' },
    assignedTaskId: 't1',
    goalCell: { col: 18, row: 5 },
    blockageReason: 'waiting for corridor one-way-r5-west-c18-20',
    chargingTargetCell: null,
    ...overrides,
  };
}

test('influencesForRobot filters dashboard records by selected robot', () => {
  const mine = influencesForRobot([
    { robotId: 3, kind: 'holds_corridor', summary: 'holds', factors: [] },
    { robotId: 1, kind: 'yields_to', summary: 'yields', factors: [] },
  ], 3);
  assert.equal(mine.length, 1);
  assert.equal(mine[0].kind, 'holds_corridor');
});

test('buildInfluenceTree exposes Goal Constraints Decision Influences (~6 nodes)', () => {
  const tree = buildInfluenceTree({
    robot: robot(),
    influences: [
      {
        robotId: 3,
        kind: 'holds_corridor',
        corridorId: 'one-way-r5-west-c18-20',
        summary: 'R3 holds aisle',
        factors: ['corridor_token'],
      },
      {
        robotId: 3,
        kind: 'yields_to',
        otherRobotId: 0,
        corridorId: 'one-way-r5-west-c18-20',
        summary: 'R3 yields to R0',
        factors: ['corridor_wait'],
      },
    ],
    decisionLog: [{
      kind: 'dispatch',
      summary: 'Assigned R3 (outbound) → RETRIEVE t1',
      details: { robotId: 3, reason: 'near_sla' },
    }],
  });

  assert.equal(tree.label, 'R3');
  assert.deepEqual(tree.children.map((node) => node.label), ['Goal', 'Constraints', 'Decision', 'Influences']);
  assert.match(tree.children[0].summary, /RETRIEVE/);
  assert.equal(tree.children[2].summary.includes('Assigned R3'), true);
  const flat = flattenInfluenceTree(tree, 6);
  assert.ok(flat.length <= 6);
  assert.ok(flat.length >= 4);
  assert.equal(flat[0].label, 'R3');
});

test('hoverRobotIdsForNode tints selected robot and the other robot', () => {
  assert.deepEqual(
    hoverRobotIdsForNode(3, { otherRobotId: 0 }),
    [3, 0],
  );
  assert.deepEqual(hoverRobotIdsForNode(3, { otherRobotId: null }), [3]);
});

test('buildInfluenceTree explains an assignment instead of repeating the decision', () => {
  const summary = 'Assigned R3 (outbound) → RETRIEVE t1';
  const tree = buildInfluenceTree({
    robot: robot(),
    influences: [{ robotId: 3, kind: 'assigned_because', summary, factors: ['fifo', 'RETRIEVE', 'outbound'] }],
    decisionLog: [{ kind: 'dispatch', summary, details: { robotId: 3 } }],
  });
  assert.equal(tree.children[3].children[0].summary, 'oldest waiting task · RETRIEVE · outbound');
});

test('buildInfluenceTree puts what stops the robot first and lists nothing twice', () => {
  const holds = (corridorId) => ({ robotId: 3, kind: 'holds_corridor', corridorId, summary: `R3 holds ${corridorId}` });
  const tree = buildInfluenceTree({
    robot: robot(),
    influences: [holds('a'), holds('b'), { robotId: 3, kind: 'yields_to', otherRobotId: 0, summary: 'R3 yields to R0' }],
  });
  assert.equal(tree.children[1].children[0].summary, 'R3 yields to R0');
  const rows = [...tree.children[1].children, ...tree.children[3].children].map((node) => node.summary);
  assert.equal(new Set(rows).size, rows.length);
});
