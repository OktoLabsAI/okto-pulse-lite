/** Browser coverage of the retained Sigma / ForceAtlas2 non-grid layout (AC-1). */
import { expect, test } from '@playwright/test';
import { disposableGraphBoard, graphBody, openKnowledgeGraph, routeGraph } from '../fixtures/installed-kg-graph';
import { sigmaFixtureEdges, sigmaFixtureNodes, sigmaNodes, softwareWebGL, waitForSigma } from '../fixtures/sigma-canvas';

test.use({ ...softwareWebGL, viewport: { width: 1440, height: 900 }, colorScheme: 'light' });

test('KG canvas renders a non-grid, force-directed layout (AC-1)', async ({ page }, info) => {
  test.setTimeout(60_000);
  const board = disposableGraphBoard();
  await routeGraph(page, board, route => route.fulfill({ json: graphBody(sigmaFixtureNodes, sigmaFixtureEdges) }));
  const graph = await openKnowledgeGraph(page, board);
  const canvas = await waitForSigma(graph, page);

  const positions = await sigmaNodes(canvas, sigmaFixtureNodes.map(node => node.id));
  expect(positions).toHaveLength(sigmaFixtureNodes.length);
  expect(positions.every(point => Number.isFinite(point.x) && Number.isFinite(point.y))).toBe(true);
  const irregular = positions.flatMap((point, i) => positions.slice(i + 1).filter(other => {
    const dx = Math.abs(point.x - other.x);
    const dy = Math.abs(point.y - other.y);
    return dx + dy > 50 && Math.abs(dx - dy) > 5;
  }));
  expect(irregular.length).toBeGreaterThanOrEqual(5);
  await canvas.screenshot({ path: info.outputPath('sigma-force-layout.png'), timeout: 20_000 });

  await canvas.getByRole('button', { name: 'Re-run layout', exact: true }).click();
  await expect(canvas.getByTestId('kg-layout-settling')).toBeVisible();
  await expect(canvas.getByTestId('kg-layout-settling')).toHaveCount(0, { timeout: 12_000 });
  await expect(canvas).toHaveAttribute('aria-label', 'Knowledge graph with 11 nodes');
});
