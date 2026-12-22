import { formatCellRef } from './robotDiagnostics.js';

export const INFLUENCE_KINDS = [
  'blocked_by',
  'yields_to',
  'follows',
  'holds_corridor',
  'assigned_because',
  'charging_ahead',
  'sla',
];

export function influencesForRobot(influences = [], robotId) {
  if (robotId == null) {
    return [];
  }
  return influences.filter((entry) => entry.robotId === robotId);
}

const ASSIGNMENT_REASONS = {
  fifo: 'oldest waiting task',
};

function describeAssignment([reason, ...rest]) {
  const text = ASSIGNMENT_REASONS[reason] ?? String(reason).replace(/_/g, ' ');
  return [text, ...rest.map((factor) => String(factor).replace(/_/g, ' '))].join(' · ');
}

function goalSummary(robot) {
  if (!robot) {
    return 'Select a robot';
  }
  if (robot.chargingTargetCell) {
    return `Charge ${formatCellRef(robot.chargingTargetCell)}`;
  }
  const taskType = robot.task?.type ?? (robot.assignedTaskId ? 'WORK' : 'PARK');
  if (robot.goalCell) {
    return `${taskType} → ${formatCellRef(robot.goalCell)}`;
  }
  return `${taskType} · ${robot.state ?? 'IDLE'}`;
}

function constraintNodes(robot, mine) {
  const nodes = [];
  const seen = new Set();
  // Two rows fit here, so what stops the robot goes before the segments it owns.
  const ordered = [...mine].sort((a, b) => (a.kind === 'holds_corridor') - (b.kind === 'holds_corridor'));
  for (const entry of ordered) {
    if (!['blocked_by', 'yields_to', 'holds_corridor', 'charging_ahead', 'sla'].includes(entry.kind)) {
      continue;
    }
    const key = `${entry.kind}:${entry.otherRobotId ?? ''}:${entry.corridorId ?? ''}`;
    if (seen.has(key)) {
      continue;
    }
    seen.add(key);
    nodes.push({
      id: `constraint-${key}`,
      label: entry.kind.replace(/_/g, ' '),
      summary: entry.summary,
      otherRobotId: entry.otherRobotId ?? null,
      kind: entry.kind,
    });
  }
  if (nodes.length === 0 && robot?.blockageReason) {
    nodes.push({
      id: 'constraint-blockage',
      label: 'blocked',
      summary: robot.blockageReason,
      otherRobotId: null,
      kind: 'blocked_by',
    });
  }
  return nodes.slice(0, 2);
}

function latestDecision(decisionLog = [], robotId) {
  if (robotId == null) {
    return null;
  }
  return decisionLog.find((entry) => {
    const details = entry.details ?? {};
    return details.robotId === robotId;
  }) ?? null;
}

export function buildInfluenceTree({ robot, influences = [], decisionLog = [] } = {}) {
  const robotId = robot?.id ?? null;
  const mine = influencesForRobot(influences, robotId);
  const decision = latestDecision(decisionLog, robotId);
  const constraintChildren = constraintNodes(robot, mine);
  const shown = new Set(constraintChildren.map((node) => node.summary));
  const influenceChildren = mine.filter((entry) => !shown.has(entry.summary)).slice(0, 3).map((entry, index) => ({
    id: `inf-${index}-${entry.kind}`,
    label: entry.kind.replace(/_/g, ' '),
    // The assignment itself is already the Decision row, so say why it was picked.
    summary: entry.kind === 'assigned_because' && entry.factors?.length
      ? describeAssignment(entry.factors)
      : entry.summary,
    otherRobotId: entry.otherRobotId ?? null,
    kind: entry.kind,
    factors: entry.factors ?? [],
  }));

  const nodes = [
    {
      id: 'goal',
      label: 'Goal',
      summary: goalSummary(robot),
      otherRobotId: null,
    },
    {
      id: 'constraints',
      label: 'Constraints',
      summary: constraintChildren.length
        ? constraintChildren.map((node) => node.label).join(', ')
        : 'none',
      children: constraintChildren,
      otherRobotId: constraintChildren[0]?.otherRobotId ?? null,
    },
    {
      id: 'decision',
      label: 'Decision',
      summary: decision?.summary ?? 'No recent WCS decision',
      otherRobotId: null,
    },
    {
      id: 'influences',
      label: 'Influences',
      summary: influenceChildren.length ? `${influenceChildren.length} live` : constraintChildren.length ? 'nothing else' : 'none',
      children: influenceChildren,
      otherRobotId: influenceChildren[0]?.otherRobotId ?? null,
    },
  ];

  return {
    id: `robot-${robotId ?? 'none'}`,
    label: robotId == null ? 'No robot selected' : `R${robotId}`,
    summary: robot ? `${robot.state ?? 'IDLE'}` : 'Click a robot',
    children: nodes,
  };
}

export function flattenInfluenceTree(tree, limit = 6) {
  const out = [];
  function walk(node, depth) {
    if (out.length >= limit || !node) {
      return;
    }
    out.push({ ...node, depth });
    for (const child of node.children ?? []) {
      walk(child, depth + 1);
    }
  }
  walk(tree, 0);
  return out.slice(0, limit);
}

export function hoverRobotIdsForNode(selectedRobotId, node) {
  const ids = [];
  if (selectedRobotId != null) {
    ids.push(selectedRobotId);
  }
  if (node?.otherRobotId != null && node.otherRobotId !== selectedRobotId) {
    ids.push(node.otherRobotId);
  }
  return ids;
}
