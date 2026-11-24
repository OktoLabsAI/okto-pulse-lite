/** The shipped graph refetches in response to the live-event stream (AC-3). */
import { expect, test } from '@playwright/test';
import { disposableGraphBoard, fixtureNodes, graphBody, openKnowledgeGraph, routeGraph } from '../fixtures/installed-kg-graph';

test('canvas reacts to a kg.session.committed event within 2s', async ({ page }) => {
  const board = disposableGraphBoard();
  const eventPath = '/api/v1/kg/boards/' + board + '/events';
  await page.addInitScript(path => {
    const streams = new Set<ReadableStreamDefaultController<Uint8Array>>();
    const nativeFetch = window.fetch.bind(window);
    const encoder = new TextEncoder();
    window.fetch = async (input, init) => {
      const url = new URL(input instanceof Request ? input.url : String(input), location.href);
      if (url.origin !== location.origin || url.pathname !== path) return nativeFetch(input, init);

      let listener: ReadableStreamDefaultController<Uint8Array>;
      const stream = new ReadableStream<Uint8Array>({
        start(controller) {
          listener = controller;
          streams.add(listener);
          controller.enqueue(encoder.encode('event: hello\ndata: {}\n\n'));
          init?.signal?.addEventListener('abort', () => {
            if (streams.delete(listener)) controller.close();
          }, { once: true });
        },
        cancel() {
          streams.delete(listener);
        },
      });
      document.documentElement.dataset.graphFixtureStreams = String(streams.size);
      return new Response(stream, { headers: { 'Content-Type': 'text/event-stream' } });
    };
    document.addEventListener('graph-fixture-commit', () => {
      const event = { event_id: 'fixture-commit', session_id: 'fixture-session',
        event_type: 'kg.session.committed', created_at: new Date().toISOString(), payload: { node_count: 1 } };
      const frame = 'event: kg.session.committed\ndata: ' + JSON.stringify(event) + '\n\n';
      for (const stream of streams) stream.enqueue(encoder.encode(frame));
    });
  }, eventPath);
  let committed = false;
  let graphRequests = 0;
  await routeGraph(page, board, route => {
    graphRequests++;
    return route.fulfill({ json: graphBody(fixtureNodes.slice(0, committed ? 2 : 1)) });
  });

  const graph = await openKnowledgeGraph(page, board);
  await expect(graph.getByRole('region', { name: 'Knowledge graph with 1 nodes' })).toBeVisible();
  await expect.poll(async () => page.locator('html').getAttribute('data-graph-fixture-streams')).toMatch(/^[2-9]\d*$/);
  const indicator = graph.getByTestId('kg-sync-indicator');
  await expect(indicator).toHaveAttribute('data-state', 'live');
  const before = graphRequests;

  committed = true;
  await page.evaluate(() => document.dispatchEvent(new Event('graph-fixture-commit')));
  await expect(graph.getByRole('region', { name: 'Knowledge graph with 2 nodes' })).toBeVisible({ timeout: 2_000 });
  expect(graphRequests).toBeGreaterThan(before);
  await expect(indicator).toHaveAttribute('data-state', 'behind');
  await expect(indicator).toContainText('1 new commit');

  await indicator.click();
  await expect(indicator).toHaveAttribute('data-state', 'live');
  await expect(graph.getByRole('region', { name: 'Knowledge graph with 2 nodes' })).toBeVisible();
});
