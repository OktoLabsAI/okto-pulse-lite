/** Browser coverage of the pinned Sigma hover delay and inline preview (AC-7, AC-8). */
import { expect, test, type Page } from '@playwright/test';
import { disposableGraphBoard, fixtureEdges, fixtureNodes, graphBody, openKnowledgeGraph, routeGraph } from '../fixtures/installed-kg-graph';
import { locateNode, softwareWebGL, waitForSigma } from '../fixtures/sigma-canvas';

test.use({ ...softwareWebGL, viewport: { width: 1440, height: 900 }, colorScheme: 'light' });

async function openFixture(page: Page) {
  const board = disposableGraphBoard();
  await routeGraph(page, board, route => route.fulfill({ json: graphBody(fixtureNodes, fixtureEdges) }));
  const graph = await openKnowledgeGraph(page, board);
  const canvas = await waitForSigma(graph, page);
  return { canvas, node: await locateNode(canvas, 'bug') };
}

test('hover on a node shows a delayed tooltip with title and confidence (AC-7)', async ({ page }, info) => {
  const { canvas, node } = await openFixture(page);
  const tooltip = canvas.getByRole('tooltip', { name: 'Tooltip for Retained Bug', exact: true });
  await page.mouse.move(node.x, node.y);
  await expect(tooltip).toHaveCount(0);
  await expect(tooltip).toBeVisible({ timeout: 1_500 });
  await expect(tooltip).toContainText('conf 80%');
  await tooltip.screenshot({ path: info.outputPath('sigma-tooltip.png') });
});

test('tooltip disappears when the mouse leaves the node', async ({ page }) => {
  const { canvas, node } = await openFixture(page);
  const tooltip = canvas.getByRole('tooltip', { name: 'Tooltip for Retained Bug', exact: true });
  await page.mouse.move(node.x, node.y);
  await expect(tooltip).toBeVisible();
  await page.mouse.move(2, 2);
  await expect(tooltip).toHaveCount(0);
});

test('single-click opens the preview panel, close button clears it (AC-8)', async ({ page }, info) => {
  const { canvas, node } = await openFixture(page);
  await page.mouse.click(node.x, node.y);
  const preview = canvas.getByRole('dialog', { name: 'Preview of Retained Bug', exact: true });
  await expect(preview.getByRole('heading', { name: 'Retained Bug', exact: true })).toBeVisible();
  await expect(preview).toContainText('80%');
  await preview.screenshot({ path: info.outputPath('sigma-node-preview.png') });
  await preview.getByRole('button', { name: 'Close preview', exact: true }).click();
  await expect(preview).toHaveCount(0);
  await expect(canvas).toHaveAttribute('data-selected-id', '');
});
