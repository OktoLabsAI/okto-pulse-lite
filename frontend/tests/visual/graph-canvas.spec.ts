/** A pinned, deterministic light/dark reference for the actual Sigma canvas. */
import { expect, test } from '@playwright/test';
import { disposableGraphBoard, graphBody, openKnowledgeGraph, routeGraph } from '../fixtures/installed-kg-graph';
import { sigmaFixtureEdges, sigmaFixtureNodes, sigmaNodes, softwareWebGL, waitForSigma } from '../fixtures/sigma-canvas';

test.use(softwareWebGL);

for (const theme of ['light', 'dark']) {
  test('baseline snapshot in ' + theme + ' mode', async ({ page }) => {
    test.setTimeout(60_000);
    const board = disposableGraphBoard();
    await routeGraph(page, board, route => route.fulfill({ json: graphBody(sigmaFixtureNodes, sigmaFixtureEdges) }));
    await page.addInitScript(selectedTheme => {
      localStorage.setItem('omniflow-theme', selectedTheme);

      // Preserve the real worker result while fixing the iteration count.
      const steps = 24;
      const iterationRequests = new WeakMap<Worker, number>();
      const nativePost = Worker.prototype.postMessage;
      Worker.prototype.postMessage = function (payload, options) {
        if (payload?.settings?.slowDown === 10 && payload.nodes instanceof ArrayBuffer) {
          const count = iterationRequests.get(this) ?? 0;
          if (count === steps) {
            document.documentElement.dataset.graphFixtureLayoutSteps = String(steps);
            return;
          }
          iterationRequests.set(this, count + 1);
        }
        Reflect.apply(nativePost, this, [payload, options]);
      };
    }, theme);

    const graph = await openKnowledgeGraph(page, board);
    const canvas = await waitForSigma(graph, page);
    await expect(page.locator('html')).toHaveAttribute('data-graph-fixture-layout-steps', '24');
    await expect(canvas).toHaveAttribute('aria-label', 'Knowledge graph with 11 nodes');
    let previous: { x: number; y: number } | undefined;
    await expect.poll(async () => {
      const [point] = await sigmaNodes(canvas, [sigmaFixtureNodes[0].id]);
      const settled = previous && Math.hypot(point.x - previous.x, point.y - previous.y) < 0.1;
      previous = point;
      return settled === true;
    }, { intervals: [400], timeout: 10_000 }).toBe(true);
    const capture = await canvas.screenshot({ animations: 'disabled', timeout: 20_000 });
    expect(capture).toMatchSnapshot('kg-canvas-' + theme + '.png', { maxDiffPixelRatio: 0.01 });
  });
}
