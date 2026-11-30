/** Join pinned JSX and direct function calls with the typed REST inventory. */
import { readFileSync } from 'node:fs';

const dependencyReport = 'r5-frontend-rest-consumer-bindings.json';
export const restEntrypointReport = 'r5-tagged-ui-rest-entrypoints.json';
const inventory = new URL('../inventory/', import.meta.url);

function reachable(root, entrypoints, edges) {
  const reached = new Map([[root, null]]);
  for (const owner of reached.keys()) {
    for (const [target, call] of edges.get(owner) ?? []) {
      if (!entrypoints.has(target) && !reached.has(target)) reached.set(target, { owner, call });
    }
  }
  return reached;
}

export function restEntrypoints(renderers, sourceCalls, localFunctions) {
  const tagged = JSON.parse(readFileSync(new URL(dependencyReport, inventory), 'utf8')).editions.tagged;
  if (tagged.source_commit !== renderers.baseline_commit) {
    throw new Error('Tagged JSX and frontend REST baselines differ');
  }
  const directBindings = new Map(Object.entries(tagged.ui_route_dependencies));
  const roots = new Set(Object.keys(renderers.entrypoints));
  const renderEdges = new Map();
  function add(graph, owner, target, witness = null) {
    if (!graph.has(owner)) graph.set(owner, new Map());
    const targets = graph.get(owner);
    if (!targets.has(target)) targets.set(target, witness);
  }
  for (const [owner, item] of Object.entries(renderers.declarations)) {
    for (const child of item.children) add(renderEdges, owner, child);
  }
  for (const { owner, renderer } of [...renderers.react_flow_node_bindings, renderers.graph_help_registry,
    ...renderers.jsx_value_bindings]) {
    add(renderEdges, owner, renderer);
  }
  const edges = new Map([...renderEdges].map(([owner, targets]) => [owner, new Map(targets)]));
  for (const call of sourceCalls) add(edges, call.owner, call.target, call);

  const entrypoints = {};
  const callWitnesses = new Set();
  const allConsumers = new Set();
  const allOperations = new Set();
  let delegationBindings = 0;
  for (const root of roots) {
    const jsxPaths = reachable(root, roots, renderEdges);
    const paths = reachable(root, roots, edges);
    const consumers = [...paths.keys()].filter(identity => directBindings.has(identity)).sort();
    const direct = consumers.filter(identity => jsxPaths.has(identity));
    const delegated = consumers.filter(identity => !jsxPaths.has(identity));
    const operations = [...new Set(consumers.flatMap(identity => directBindings.get(identity).operations))].sort();
    entrypoints[root] = { jsx_consumers: direct, additional_call_consumers: delegated, operations };
    delegationBindings += delegated.length;
    for (const operation of operations) allOperations.add(operation);
    for (const consumer of consumers) {
      allConsumers.add(consumer);
      if (jsxPaths.has(consumer)) continue;
      for (let step = paths.get(consumer); step; step = paths.get(step.owner)) {
        if (step.call) callWitnesses.add(step.call);
      }
    }
  }
  const orderedCalls = sourceCalls.filter(call => callWitnesses.has(call));
  const referencedFunctions = new Set(orderedCalls.flatMap(call => [call.owner, call.target]));
  const witnesses = Object.fromEntries([...referencedFunctions].sort()
    .filter(identity => localFunctions.has(identity))
    .map(identity => [identity, localFunctions.get(identity)]));
  const unlinked = Object.fromEntries([...directBindings]
    .filter(([identity]) => !allConsumers.has(identity))
    .map(([identity, row]) => [identity, row.operations]));
  const operationsWithoutEntrypoints = [...new Set(Object.values(unlinked).flat())]
    .filter(operation => !allOperations.has(operation)).sort();
  return {
    baseline_commit: renderers.baseline_commit,
    typescript: renderers.typescript,
    scope: 'Tagged route, Board tab, overlay and application roots followed through JSX, registered render slots and resolved direct calls including namespace imports and private top-level function declarations. Traversal stops at other named entrypoints. The recorded unlinked consumers have no path in this source graph.',
    inputs: { renderers: 'r5-tagged-ui-renderers.json', direct_consumers: dependencyReport },
    counts: {
      entrypoints: roots.size,
      entrypoints_with_rest_dependencies: Object.values(entrypoints).filter(row => row.operations.length).length,
      connected_direct_consumers: allConsumers.size,
      distinct_rest_operations: allOperations.size,
      unlinked_direct_consumers: Object.keys(unlinked).length,
      operations_without_entrypoints: operationsWithoutEntrypoints.length,
      additional_call_consumer_bindings: delegationBindings,
      call_witnesses: orderedCalls.length,
    },
    local_function_declarations: witnesses,
    call_witnesses: orderedCalls,
    entrypoints,
    unlinked_consumers: unlinked,
    operations_without_entrypoints: operationsWithoutEntrypoints,
  };
}
