import { expect, type Locator, type Page } from '@playwright/test';
import type { KGEdge, KGNode, KGNodeType } from '../../src/types/knowledge-graph';

const nodeTypes: KGNodeType[] = ['Decision', 'Criterion', 'Constraint', 'Assumption', 'Requirement', 'Entity',
  'APIContract', 'TestScenario', 'Bug', 'Learning', 'Alternative'];
export const sigmaFixtureNodes: KGNode[] = nodeTypes.map((type, i) => ({
  id: 'fixture-' + i, title: type, node_type: type, source_confidence: 0.8, relevance_score: 0.8,
}));
const edgeTypes: KGEdge['edge_type'][] = ['relates_to', 'precedes', 'supports', 'derives_from'];
export const sigmaFixtureEdges: KGEdge[] = sigmaFixtureNodes.slice(1).map((node, i) => ({
  id: 'edge-' + i, source: sigmaFixtureNodes[i].id, target: node.id,
  edge_type: edgeTypes[i % edgeTypes.length], confidence: 0.9,
}));

export const softwareWebGL = {
  launchOptions: { args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader'] },
};

export async function waitForSigma(graph: Locator, page: Page) {
  const canvas = graph.getByTestId('kg-canvas');
  await expect(canvas).toHaveAttribute('data-renderer', 'sigma');
  await expect(canvas.locator('canvas.sigma-nodes')).toBeVisible();
  await page.mouse.move(2, 2);
  await expect(canvas.getByTestId('kg-layout-settling')).toHaveCount(0, { timeout: 12_000 });
  return canvas;
}

type Point = { x: number; y: number };
type Hook = { memoizedState?: { current?: unknown }; next?: Hook };
type Fiber = { return?: Fiber; memoizedState?: Hook };
type SigmaRenderer = {
  getGraph(): { hasNode(id: string): boolean; getNodeAttributes(id: string): Point };
  graphToViewport(point: Point): Point;
  getNodeDisplayData(id: string): { color: string } | undefined;
};

/** Read the mounted renderer's hit positions without changing the canvas or its data. */
export async function sigmaNodes(canvas: Locator, ids: string[]) {
  return canvas.getByTestId('kg-sigma-container').evaluate((container, ids) => {
    const key = Object.keys(container).find(name => name.startsWith('__reactFiber$'));
    if (!key) throw new Error('React ownership of the Sigma container is unavailable');
    const rect = container.getBoundingClientRect();
    for (let fiber: Fiber | undefined = Reflect.get(container, key); fiber; fiber = fiber.return) {
      for (let hook = fiber.memoizedState; hook; hook = hook.next) {
        const renderer = hook.memoizedState?.current as Partial<SigmaRenderer> | undefined;
        if (typeof renderer?.getGraph !== 'function' || typeof renderer.graphToViewport !== 'function'
            || typeof renderer.getNodeDisplayData !== 'function') continue;
        const graph = renderer.getGraph();
        return ids.map(id => {
          if (!graph.hasNode(id)) throw new Error('Sigma node not found: ' + id);
          const point = renderer.graphToViewport!(graph.getNodeAttributes(id));
          return { x: point.x + rect.x, y: point.y + rect.y, color: renderer.getNodeDisplayData!(id)?.color };
        });
      }
    }
    throw new Error('Mounted Sigma renderer is unavailable');
  }, ids);
}

export async function locateNode(canvas: Locator, id: string) {
  await canvas.getByRole('button', { name: 'Zoom out', exact: true }).click();
  let point: Point | undefined;
  await expect.poll(async () => {
    const [next] = await sigmaNodes(canvas, [id]);
    const stable = point && Math.hypot(next.x - point.x, next.y - point.y) < 2;
    point = next;
    const canReceivePointer = await canvas.evaluate((_canvas, point) =>
      document.elementFromPoint(point.x, point.y)?.classList.contains('sigma-mouse') === true, next);
    return stable === true && canReceivePointer;
  }, { timeout: 10_000 }).toBe(true);
  return point!;
}
