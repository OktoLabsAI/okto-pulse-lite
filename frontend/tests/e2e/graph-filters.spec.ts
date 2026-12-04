/** Board graph filters for edge type and minimum relevance (AC-5, AC-6). */
import { expect, test } from '@playwright/test';
import { disposableGraphBoard, fixtureEdges, fixtureNodes, graphBody, openKnowledgeGraph, routeGraph } from '../fixtures/installed-kg-graph';

test.beforeEach(async ({ page }) => {
  const board = disposableGraphBoard();
  await routeGraph(page, board, route => route.fulfill({ json: graphBody(fixtureNodes, fixtureEdges) }));
});

test('edge chip toggle hides only the targeted edge type (AC-5)', async ({ page }) => {
  const graph = await openKnowledgeGraph(page, disposableGraphBoard());
  const canvas = graph.getByRole('region', { name: 'Knowledge graph with 3 nodes' });
  const note = canvas.getByTestId('kg-origin-proxy-note');
  await expect(note).toBeVisible();
  const violates = graph.getByTestId('kg-edge-chip-violates');
  const supports = graph.getByTestId('kg-edge-chip-supports');

  await violates.click();
  await expect(violates).toHaveAttribute('aria-checked', 'false');
  await expect(supports).toHaveAttribute('aria-checked', 'true');
  await expect(note).toHaveCount(0);
  await expect(canvas).toBeVisible();

  await violates.click();
  await expect(violates).toHaveAttribute('aria-checked', 'true');
  await expect(note).toBeVisible();
});

test('minimum relevance filters nodes in real time (AC-6)', async ({ page }) => {
  const graph = await openKnowledgeGraph(page, disposableGraphBoard());
  await expect(graph.getByRole('region', { name: 'Knowledge graph with 3 nodes' })).toBeVisible();
  const slider = graph.getByRole('slider', { name: 'Minimum relevance filter' });
  await slider.fill('0.75');
  await expect(graph.getByRole('region', { name: 'Knowledge graph with 2 nodes' })).toBeVisible();
  await slider.fill('0');
  await expect(graph.getByRole('region', { name: 'Knowledge graph with 3 nodes' })).toBeVisible();
});
