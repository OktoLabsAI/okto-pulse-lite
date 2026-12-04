/** Board graph node limit and cursor pagination (AC-9, AC-17). */
import { expect, test, type Page } from '@playwright/test';
import type { KGNode } from '../../src/types/knowledge-graph';
import { disposableGraphBoard, graphBody, openKnowledgeGraph, routeGraph } from '../fixtures/installed-kg-graph';

const nodes: KGNode[] = Array.from({ length: 55 }, (_, index) => ({
  id: 'decision-' + index, title: 'Decision ' + index, node_type: 'Decision',
  relevance_score: 0.8, source_confidence: 0.9,
}));

async function prepareGraph(page: Page) {
  const board = disposableGraphBoard();
  const requests: { limit: string | null; cursor: string | null }[] = [];
  await routeGraph(page, board, (route, query) => {
    const limit = query.get('limit');
    const cursor = query.get('cursor');
    requests.push({ limit, cursor });
    if (cursor) {
      expect(cursor).toBe('after-50');
      return route.fulfill({ json: graphBody([nodes[49], ...nodes.slice(50)]) });
    }
    if (limit === '50') {
      return route.fulfill({ json: graphBody(nodes.slice(0, 50), [], 'after-50') });
    }
    expect(limit).toBe('500');
    return route.fulfill({ json: graphBody(nodes) });
  });
  const graph = await openKnowledgeGraph(page, board);
  await expect(graph.getByRole('region', { name: 'Knowledge graph with 55 nodes' })).toBeVisible();
  return { graph, requests };
}

test('changing node-limit dropdown refetches and updates node count (AC-9)', async ({ page }) => {
  const { graph, requests } = await prepareGraph(page);
  await graph.getByRole('combobox', { name: 'Nodes per page' }).selectOption('50');
  await expect(graph.getByRole('region', { name: 'Knowledge graph with 50 nodes' })).toBeVisible();
  expect(requests.at(-1)).toEqual({ limit: '50', cursor: null });
});

test('Load More appends a page once and hides when the cursor is exhausted (AC-17)', async ({ page }, info) => {
  const { graph, requests } = await prepareGraph(page);
  await graph.getByRole('combobox', { name: 'Nodes per page' }).selectOption('50');
  await expect(graph.getByRole('region', { name: 'Knowledge graph with 50 nodes' })).toBeVisible();
  const loadMore = graph.getByTestId('kg-load-more');
  await loadMore.screenshot({ path: info.outputPath('graph-load-more.png') });
  await loadMore.click();
  await expect(graph.getByRole('region', { name: 'Knowledge graph with 55 nodes' })).toBeVisible();
  await expect(loadMore).toHaveCount(0);
  expect(requests.filter(request => request.cursor)).toEqual([{ limit: '50', cursor: 'after-50' }]);
});
