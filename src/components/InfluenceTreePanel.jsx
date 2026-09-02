import { memo, useMemo, useSyncExternalStore } from 'react';
import {
  buildInfluenceTree,
  flattenInfluenceTree,
  hoverRobotIdsForNode,
} from './influenceTree.js';

export const InfluenceTreePanel = memo(function InfluenceTreePanel({ store }) {
  const dashboard = useSyncExternalStore(store.subscribeDashboard, store.getDashboard, store.getDashboard);
  const hud = useSyncExternalStore(store.subscribeHud, store.getHud, store.getHud);
  const diagnostics = useSyncExternalStore(store.subscribeDiagnostics, store.getDiagnostics, store.getDiagnostics);

  const selectedId = hud.selectedRobotId ?? hud.arcadeHeldRobotId ?? null;
  const robot = useMemo(
    () => (diagnostics.robots ?? []).find((entry) => entry.id === selectedId) ?? null,
    [diagnostics.robots, selectedId],
  );
  const tree = useMemo(
    () => buildInfluenceTree({
      robot,
      influences: dashboard.influences ?? [],
      decisionLog: dashboard.decisionLog ?? dashboard.controlSummary?.decisionLog ?? [],
    }),
    [robot, dashboard.influences, dashboard.decisionLog, dashboard.controlSummary],
  );
  const nodes = useMemo(() => flattenInfluenceTree(tree, 6), [tree]);

  return (
    <section className="panel influence-tree-panel">
      <div className="panel-header">
        <h2>Why this robot</h2>
        <span className="panel-caption">Goal / constraints / decision / influences</span>
      </div>
      <p className="small-note">
        {selectedId == null
          ? 'Select a robot on the canvas or diagnostics list. Updates with the dashboard poll.'
          : `R${selectedId} · hover a node to tint both robots`}
      </p>
      <ol className="influence-tree">
        {nodes.map((node) => (
          <li
            key={node.id}
            className={`influence-tree-node depth-${node.depth ?? 0}`}
            onMouseEnter={() => {
              store.setHoverRobots(hoverRobotIdsForNode(selectedId, node));
            }}
            onMouseLeave={() => {
              store.setHoverRobots([]);
            }}
          >
            <strong>{node.label}</strong>
            <span>{node.summary}</span>
          </li>
        ))}
      </ol>
    </section>
  );
});
