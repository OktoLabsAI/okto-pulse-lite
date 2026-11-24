/** Board graph empty states and retry (AC-19, AC-20). */
import { expect, test } from '@playwright/test';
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
