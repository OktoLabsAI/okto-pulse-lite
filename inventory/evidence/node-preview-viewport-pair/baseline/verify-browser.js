async page => {
  const fixture = {
  "origin": "http://127.0.0.1:49234",
  "board": "86c94215-922c-461c-92e3-45f6dcbc61b7",
  "name": "Node preview verification",
  "edition": "baseline",
  "original_stores_used": false
};
  const assert = (ok, message) => { if (!ok) throw new Error(message); };
  assert(new URL(fixture.origin).hostname === '127.0.0.1' && !fixture.original_stores_used, 'Expected isolated loopback');
  page.setDefaultTimeout(18000);
  await page.addInitScript(() => {
    localStorage.setItem('omniflow-theme', 'light');
    localStorage.setItem('okto.onboarding.completed.v1', 'true');
    localStorage.setItem('okto-pulse:metrics-opt-in-prompt-dismissed:1.1.0', new Date().toISOString());
    localStorage.setItem('okto.guided-help.progress.v1', JSON.stringify({schemaVersion: 1, skippedAll: true, tours: {}}));
  });
  await page.emulateMedia({colorScheme: 'light', reducedMotion: 'reduce'});
  const graphPath = '/api/v1/kg/boards/' + fixture.board + '/graph';
  let graphReads = 0;
  const nodes = [
    {id: 'bug', title: 'Retained Bug', node_type: 'Bug', relevance_score: 0.9, source_confidence: 0.8},
    {id: 'constraint', title: 'Retained constraint', node_type: 'Constraint', relevance_score: 0.75, source_confidence: 0.7},
    {id: 'decision', title: 'Retained decision', node_type: 'Decision', relevance_score: 0.4, source_confidence: 0.8},
  ];
  const edges = [
    {id: 'inferred', source: 'bug', target: 'constraint', edge_type: 'violates', confidence: 0.8, assertion_basis: 'origin_proxy', causal_conclusion: 'not_established'},
    {id: 'support', source: 'constraint', target: 'decision', edge_type: 'supports', confidence: 0.9},
  ];
  await page.route(url => url.origin === fixture.origin && url.pathname === graphPath, async route => {
    if (route.request().method() !== 'GET') return route.continue();
    graphReads++;
    await route.fulfill({json: {nodes, edges, next_cursor: null, metadata: {edge_read_status: 'ok'}}});
  });
  const button = (scope, name) => scope.getByRole('button', {name, exact: true});
  const header = page.getByRole('banner');
  const canvas = page.getByTestId('kg-canvas');
  const results = {};
  for (const [device, viewport] of Object.entries({desktop: {width: 1440, height: 900}, mobile: {width: 390, height: 844}})) {
    await page.setViewportSize(viewport);
    await page.goto(fixture.origin + '/?accept_terms=1');
    const board = button(page, fixture.name);
    const show = button(page, 'Show sidebar');
    await board.or(show).first().waitFor();
    if (await show.isVisible()) await show.click();
    await board.click();
    const hide = button(page, 'Hide sidebar');
    if (device === 'mobile' && await hide.isVisible()) await hide.click();
    await header.getByText('/ ' + fixture.name, {exact: true}).waitFor();
    const startingReads = graphReads;
    await header.getByRole('button').filter({has: page.locator('svg.lucide-menu')}).first().click();
    await button(header, 'Knowledge Graph').click();
    await page.getByRole('heading', {name: 'Knowledge Graph', exact: true}).waitFor();
    await canvas.locator('canvas.sigma-nodes').waitFor();
    assert(await canvas.getAttribute('data-renderer') === 'sigma' && graphReads > startingReads, 'Missing Sigma or graph fixture');
    await page.mouse.move(2, 2);
    await canvas.getByTestId('kg-layout-settling').waitFor({state: 'hidden'});
    const zoomOut = button(canvas, 'Zoom out');
    const zoomPointerTarget = await zoomOut.evaluate(element => {
      const box = element.getBoundingClientRect();
      const hit = document.elementFromPoint(box.x + box.width / 2, box.y + box.height / 2);
      return element.contains(hit) ? 'zoom-out' : hit?.getAttribute('data-testid') ?? hit?.tagName ?? null;
    });
    await zoomOut.press('Enter');
    let previous;
    let point;
    for (let attempt = 0; attempt < 60; attempt++) {
      const hit = await canvas.getByTestId('kg-sigma-container').evaluate(async container => {
        await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
        const key = Object.keys(container).find(name => name.startsWith('__reactFiber$'));
        const rect = container.getBoundingClientRect();
        for (let fiber = Reflect.get(container, key); fiber; fiber = fiber.return) {
          for (let hook = fiber.memoizedState; hook; hook = hook.next) {
            const renderer = hook.memoizedState?.current;
            if (typeof renderer?.getGraph !== 'function' || typeof renderer.graphToViewport !== 'function') continue;
            const graph = renderer.getGraph();
            if (!graph.hasNode('bug')) continue;
            const {x, y} = renderer.graphToViewport(graph.getNodeAttributes('bug'));
            const position = {x: x + rect.x, y: y + rect.y};
            return {...position, hit: document.elementFromPoint(position.x, position.y)?.classList.contains('sigma-mouse') === true};
          }
        }
        throw new Error('Mounted Sigma node unavailable');
      });
      if (hit.hit && previous && Math.hypot(hit.x - previous.x, hit.y - previous.y) < 2) {
        point = hit;
        break;
      }
      previous = hit;
    }
    assert(point, device + ' Sigma hit target unavailable: ' + JSON.stringify(previous));
    const writes = [];
    const onRequest = request => {
      const url = new URL(request.url());
      if (url.origin === fixture.origin && url.pathname.startsWith('/api/v1/') &&
        !['GET', 'HEAD', 'OPTIONS'].includes(request.method())) writes.push([request.method(), url.pathname]);
    };
    page.on('request', onRequest);
    await page.mouse.click(point.x, point.y);
    const preview = canvas.getByRole('dialog', {name: 'Preview of Retained Bug', exact: true});
    const title = preview.getByRole('heading', {name: 'Retained Bug', exact: true});
    await title.waitFor();
    await preview.getByText(/Resolving source/).waitFor({state: 'hidden'});
    const content = (await preview.innerText()).replace(/\s+/g, ' ').trim();
    assert(content.includes('80%'), 'Wrong preview confidence: ' + content);
    const close = button(preview, 'Close preview');
    await button(preview, 'Show more').waitFor();
    await close.waitFor();
    const bounds = {};
    for (const [name, witness] of Object.entries({title, close, showMore: button(preview, 'Show more')})) {
      const box = await witness.boundingBox();
      assert(box && box.x + box.width / 2 >= 0 && box.x + box.width / 2 <= viewport.width &&
        box.y >= 0 && box.y + box.height <= viewport.height, device + ' control outside viewport: ' + name + ' ' + JSON.stringify(box));
      bounds[name] = box;
    }
    await page.screenshot({path: device + '-preview.png', animations: 'disabled'});
    await close.press('Enter');
    await preview.waitFor({state: 'hidden'});
    assert(await canvas.getAttribute('data-selected-id') === '', 'Closing did not clear selection');
    page.off('request', onRequest);
    assert(writes.every(([method, path]) => method === 'POST' && path === '/api/v1/workspace-revisions/query'),
      'Preview triggered unexpected REST writes: ' + JSON.stringify(writes));
    results[device] = {viewport, bounds, content, zoomPointerTarget, keyboardCloseClearedSelection: true, writes};
  }
  return {edition: fixture.edition, graphReads, results};
}

