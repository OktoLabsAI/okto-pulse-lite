/** Browser coverage of Sigma selection and the native detail panel (AC-4). */
import { expect, test } from '@playwright/test';
import { disposableGraphBoard, fixtureEdges, fixtureNodes, graphBody, openKnowledgeGraph, routeGraph } from '../fixtures/installed-kg-graph';
import { locateNode, sigmaNodes, softwareWebGL, waitForSigma } from '../fixtures/sigma-canvas';

test.use({ ...softwareWebGL, viewport: { width: 1440, height: 900 }, colorScheme: 'light' });

test('click selection highlights neighbours and paneClick clears it (AC-4)', async ({ page }) => {
  const board = disposableGraphBoard();
  await routeGraph(page, board, route => route.fulfill({ json: graphBody(fixtureNodes, fixtureEdges) }));
  const graph = await openKnowledgeGraph(page, board);
  const canvas = await waitForSigma(graph, page);
  const node = await locateNode(canvas, 'bug');
  const [neighbor, unrelated] = await sigmaNodes(canvas, ['constraint', 'decision']);

  await page.mouse.click(node.x, node.y);
  await expect(canvas).toHaveAttribute('data-selected-id', 'bug');
  await expect(canvas.getByRole('dialog', { name: 'Preview of Retained Bug', exact: true })).toBeVisible();
  await page.mouse.move(2, 2);
  await expect.poll(async () => (await sigmaNodes(canvas, ['constraint', 'decision'])).map(node => node.color))
    .toEqual([neighbor.color, '#E5E7EB']);

  // Sigma groups consecutive clicks inside its 300 ms double-click interval.
  await page.waitForTimeout(350);
  const stage = canvas.locator('canvas.sigma-mouse');
  const bounds = (await stage.boundingBox())!;
  await stage.click({ position: { x: bounds.width * 0.8, y: bounds.height * 0.75 } });
  await expect(canvas).toHaveAttribute('data-selected-id', '');
  await expect(canvas.getByTestId('kg-preview-panel')).toHaveCount(0);
  await page.mouse.move(2, 2);
  await expect.poll(async () => (await sigmaNodes(canvas, ['decision']))[0].color).toBe(unrelated.color);
});

test('double-click opens the detail panel', async ({ page }, info) => {
  const board = disposableGraphBoard();
  await routeGraph(page, board, route => route.fulfill({ json: graphBody(fixtureNodes, fixtureEdges) }));
  const graph = await openKnowledgeGraph(page, board);
  const canvas = await waitForSigma(graph, page);
  const node = await locateNode(canvas, 'bug');
  await page.mouse.dblclick(node.x, node.y);
  const panel = graph.getByRole('complementary', { name: 'Node detail panel', exact: true });
  await expect(panel.getByRole('heading', { name: 'Retained Bug', exact: true })).toBeVisible();
  await panel.screenshot({ path: info.outputPath('sigma-node-detail.png') });
});
