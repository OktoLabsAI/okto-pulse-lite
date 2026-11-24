/** Board graph empty states and retry (AC-19, AC-20). */
import { expect, test } from '@playwright/test';
import { writeFile } from 'node:fs/promises';
import { disposableGraphBoard, fixtureNodes, graphBody, openKnowledgeGraph, routeGraph } from '../fixtures/installed-kg-graph';

test('filtered-empty state shows when every node is filtered out (AC-19)', async ({ page }, info) => {
  const board = disposableGraphBoard();
  await routeGraph(page, board, route => route.fulfill({ json: graphBody(fixtureNodes) }));
  const graph = await openKnowledgeGraph(page, board);
  await expect(graph.getByRole('region', { name: 'Knowledge graph with 3 nodes' })).toBeVisible();
  await graph.getByRole('slider', { name: 'Minimum relevance filter' }).fill('1');
  const empty = graph.getByTestId('kg-canvas-empty');
  await expect(empty).toHaveAttribute('data-empty-state', 'filtered');
  await expect(empty).toContainText('No nodes match the relevance filter');
  await expect(graph.getByTestId('kg-empty-yet')).toHaveCount(0);
  await empty.screenshot({ path: info.outputPath('graph-filtered-empty.png') });

  await graph.getByRole('button', { name: 'Clear filters', exact: true }).click();
  await expect(graph.getByRole('region', { name: 'Knowledge graph with 3 nodes' })).toBeVisible();
});

test('empty-yet state renders when the board has no nodes (AC-19)', async ({ page }, info) => {
  const board = disposableGraphBoard();
  const path = '/api/v1/kg/boards/' + board + '/graph';
  const response = await page.request.get(path + '?limit=50');
  expect(response.status()).toBe(200);
  expect(await response.json()).toMatchObject({ nodes: [], edges: [], next_cursor: null });
  const graph = await openKnowledgeGraph(page, board);
  const empty = graph.getByTestId('kg-empty-yet');
  await expect(empty.getByRole('heading', { name: 'Knowledge Graph is empty' })).toBeVisible();
  await expect(graph.getByTestId('kg-canvas-empty')).toHaveCount(0);
  await empty.screenshot({ path: info.outputPath('graph-board-empty.png') });
});

test('error state exposes Retry and re-runs the fetch (AC-20)', async ({ page }) => {
  const board = disposableGraphBoard();
  let recovered = false;
  let calls = 0;
  await routeGraph(page, board, route => {
    calls += 1;
    return recovered
      ? route.fulfill({ json: graphBody(fixtureNodes) })
      : route.fulfill({ status: 500, json: { detail: 'Graph fixture unavailable' } });
  });
  const graph = await openKnowledgeGraph(page, board);
  await expect(graph.getByTestId('kg-error')).toBeVisible();
  const before = calls;
  recovered = true;
  await graph.getByTestId('kg-error-retry').click();
  await expect(graph.getByRole('region', { name: 'Knowledge graph with 3 nodes' })).toBeVisible();
  await expect(graph.getByTestId('kg-error')).toHaveCount(0);
  expect(calls).toBeGreaterThan(before);
});

for (const theme of ['light', 'dark'] as const) {
  test(`installed mobile graph controls leave the empty state reachable in ${theme} mode`, async ({ page }, info) => {
    test.setTimeout(105_000);
    const board = disposableGraphBoard();
    await page.setViewportSize({ width: 1440, height: 1000 });
    await page.emulateMedia({ colorScheme: theme, reducedMotion: 'reduce' });
    page.setDefaultNavigationTimeout(45_000);
    const graph = await openKnowledgeGraph(page, board);
    const empty = graph.getByTestId('kg-empty-yet');
    const heading = empty.getByRole('heading', { name: 'Knowledge Graph is empty' });
    await expect(heading).toBeVisible({ timeout: 30_000 });
    const sidebar = graph.getByTestId('kg-sidebar');
    const hide = graph.getByTestId('kg-sidebar-collapse');
    const show = graph.getByTestId('kg-sidebar-expand');
    const navigation = graph.getByRole('navigation', { name: 'Knowledge graph controls' });
    const canvasControls = {
      heading,
      guidance: empty.getByText('This board has no consolidated knowledge yet.', { exact: false }),
      learn: empty.getByRole('button', { name: 'Learn How It Works' }),
      refresh: graph.getByTestId('kg-refresh'),
      help: graph.getByRole('button', { name: 'Open Knowledge Graph help' }),
    };
    const measurements = [];
    const capture = (name: string) => graph.screenshot({
      path: info.outputPath(name),
      animations: 'disabled',
      style: 'article:has(button[aria-label="Dismiss notification"]) { visibility: hidden; }',
    });
    async function measure(width: number, height: number, collapsed: boolean) {
      const controls = { ...canvasControls, toggle: collapsed ? show : hide };
      const entries = await Promise.all(Object.entries(controls).map(async ([name, locator]) => {
        const box = await locator.boundingBox();
        expect(box, name).not.toBeNull();
        const fits = box!.x >= 0 && box!.y >= 0 && box!.x + box!.width <= width + 1
          && box!.y + box!.height <= height + 1;
        expect.soft(fits, `${name} fits at ${width}px with controls ${collapsed ? 'hidden' : 'open'}`).toBe(true);
        return [name, { ...box, fits }];
      }));
      measurements.push({ width, height, collapsed, controls: Object.fromEntries(entries) });
      await capture(`graph-${width}-${collapsed ? 'hidden' : 'open'}.png`);
    }

    for (const [width, height] of [[1440, 1000], [768, 900], [390, 844], [320, 720]]) {
      await page.setViewportSize({ width, height });
      await expect(sidebar).toHaveAttribute('data-collapsed', 'false');
      await expect(navigation).toBeVisible();
      await measure(width, height, false);
    }
    await hide.press('Enter');
    await expect(sidebar).toHaveAttribute('data-collapsed', 'true');
    await expect.poll(async () => {
      const [panelBox, toggleBox] = await Promise.all([sidebar.boundingBox(), show.boundingBox()]);
      return Boolean(panelBox && toggleBox && Math.min(panelBox.width, panelBox.height) <= 1 && toggleBox.width >= 27);
    }).toBe(true);
    await measure(320, 720, true);
    await writeFile(info.outputPath('graph-geometry.json'), JSON.stringify(measurements, null, 2));
    expect(test.info().errors, 'Graph controls and guidance fit inside the viewport').toHaveLength(0);

    await expect(show).toBeFocused();
    await expect(sidebar).toHaveAttribute('inert', '');
    const accessibility = await page.context().newCDPSession(page);
    const controlsInAccessibilityTree = async () => {
      const { nodes } = await accessibility.send('Accessibility.getFullAXTree');
      return nodes.some(node => !node.ignored && node.role?.value === 'navigation'
        && node.name?.value === 'Knowledge graph controls');
    };
    try {
      expect(await controlsInAccessibilityTree()).toBe(false);
      expect(await page.evaluate(() => localStorage.getItem('kg-sidebar-collapsed'))).toBe('1');
      await page.keyboard.press('Space');
      await expect(hide).toBeFocused();
      await expect.poll(controlsInAccessibilityTree).toBe(true);
    } finally {
      await accessibility.detach();
    }
    await expect(navigation).toBeVisible();
    await expect(show).toHaveAttribute('aria-hidden', 'true');
    expect(await page.evaluate(() => localStorage.getItem('kg-sidebar-collapsed'))).toBe('0');
    const search = navigation.getByRole('textbox', { name: 'Search knowledge graph nodes' });
    await search.focus();
    await expect(search).toBeInViewport({ ratio: 1 });
    await expect(search).toBeFocused();
  });
}
