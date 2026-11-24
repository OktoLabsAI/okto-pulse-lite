/** Browser coverage of the retained Sigma / ForceAtlas2 non-grid layout (AC-1). */
import { expect, test } from '@playwright/test';
import { disposableGraphBoard, fixtureEdges, fixtureNodes, graphBody, openKnowledgeGraph, routeGraph } from '../fixtures/installed-kg-graph';
import { locateNode, sigmaFixtureEdges, sigmaFixtureNodes, sigmaNodes, softwareWebGL, waitForSigma } from '../fixtures/sigma-canvas';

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

test('installed narrow Sigma canvas stays usable with controls and node details', async ({ page }, info) => {
  test.setTimeout(105_000);
  page.setDefaultNavigationTimeout(45_000);
  const board = disposableGraphBoard();
  await routeGraph(page, board, route => route.fulfill({ json: graphBody(fixtureNodes, fixtureEdges) }));
  const graph = await openKnowledgeGraph(page, board);
  const canvas = await waitForSigma(graph, page);
  const node = await locateNode(canvas, 'bug');
  await page.mouse.dblclick(node.x, node.y);
  const panel = graph.getByRole('complementary', { name: 'Node detail panel', exact: true });
  const heading = panel.getByRole('heading', { name: 'Retained Bug', exact: true });
  await expect(heading).toBeVisible();
  await page.setViewportSize({ width: 390, height: 844 });
  await expect(graph.getByRole('navigation', { name: 'Knowledge graph controls' })).toBeVisible();
  await expect(canvas).toBeInViewport({ ratio: 1 });
  expect((await canvas.boundingBox())!.width).toBeGreaterThanOrEqual(389);
  await expect(heading).toBeInViewport({ ratio: 1 });
  await expect(canvas).toHaveAttribute('data-renderer', 'sigma');
  await graph.screenshot({
    path: info.outputPath('sigma-narrow-node-detail.png'),
    animations: 'disabled',
    style: 'article:has(button[aria-label="Dismiss notification"]) { visibility: hidden; }',
  });
  await panel.getByRole('button', { name: 'Close panel' }).press('Enter');
  await expect(panel).toHaveCount(0);
  const preview = canvas.getByRole('dialog', { name: 'Preview of Retained Bug', exact: true });
  if (await preview.isVisible()) {
    await preview.getByRole('button', { name: 'Close preview' }).press('Enter');
  }
  const narrowNode = await locateNode(canvas, 'bug');
  await page.mouse.click(narrowNode.x, narrowNode.y);
  await expect(preview).toBeInViewport({ ratio: 1 });
  await preview.getByRole('button', { name: 'Show more' }).press('Enter');
  await expect(page.getByRole('dialog', { name: 'Node detail', exact: true })).toBeInViewport();
});
