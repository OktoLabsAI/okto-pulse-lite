async page => {
  const fixture = {
  "origin": "http://127.0.0.1:61979",
  "board": "f24841cd-156f-4257-ba53-7f84645bb82d",
  "name": "Stage states verification",
  "edition": "baseline",
  "original_stores_used": false
};
  const assert = (condition, message) => { if (!condition) throw new Error(message); };
  assert(new URL(fixture.origin).hostname === '127.0.0.1' && !fixture.original_stores_used, 'Expected isolated loopback');
  page.setDefaultTimeout(17000);
  await page.addInitScript(() => {
    localStorage.setItem('omniflow-theme', 'light');
    localStorage.setItem('okto.onboarding.completed.v1', 'true');
    localStorage.setItem('okto-pulse:metrics-opt-in-prompt-dismissed:1.1.0', new Date().toISOString());
    localStorage.setItem('okto.guided-help.progress.v1', JSON.stringify({schemaVersion: 1, skippedAll: true, tours: {}}));
  });
  await page.emulateMedia({colorScheme: 'light', reducedMotion: 'reduce'});
  const stages = [
    {name: 'Stories', endpoint: 'stories', load: 'Loading stories...', error: 'Could not load stories.', empty: /^(No topics yet|No stories here)$/},
    {name: 'Ideations', endpoint: 'ideations', load: 'Loading ideations...', error: 'Could not load ideations.', empty: /^No ideations yet$/},
    {name: 'Refinements', endpoint: 'refinements', load: 'Loading refinements...', error: 'Could not load refinements.', empty: /^No refinements yet$/},
    {name: 'Specs', endpoint: 'specs', load: 'Loading specs...', error: 'Could not load specs.', empty: /^No specs yet$/},
    {name: 'Tasks', endpoint: 'columns', load: 'Loading cards…', empty: /^No cards$/},
  ];
  const button = (scope, name) => scope.getByRole('button', {name, exact: true});
  const main = page.getByRole('main');
  const views = main.getByRole('group', {name: 'Board views', exact: true});
  const select = stage => button(views, stage).click();
  const result = {};
  const writes = [];
  page.on('request', request => {
    const url = new URL(request.url());
    if (url.origin === fixture.origin && url.pathname.startsWith('/api/v1/') && !['GET','HEAD','OPTIONS'].includes(request.method())) {
      writes.push({method: request.method(), path: url.pathname});
    }
  });
  for (const [device, viewport] of Object.entries({
    desktop: {width: 1440, height: 960}, mobile: {width: 390, height: 844},
  })) {
    await page.setViewportSize(viewport);
    await page.goto(fixture.origin + '/?accept_terms=1');
    const show = button(page, 'Show sidebar');
    const board = button(page, fixture.name);
    await board.or(show).first().waitFor();
    if (await show.isVisible()) await show.click();
    await board.click();
    const hide = button(page, 'Hide sidebar');
    if (device === 'mobile' && await hide.isVisible()) await hide.click();
    await views.waitFor();
    await select('Ideations');
    await main.getByText('No ideations yet', {exact: true}).first().waitFor();
    result[device] = {viewport, stages: {}};

    for (const stage of stages) {
      const key = stage.name.toLowerCase();
      const endpoint = '/api/v1/boards/' + fixture.board + '/' + stage.endpoint;
      const matchesUrl = url => url.origin === fixture.origin && url.pathname === endpoint;
      const matchesRequest = request => request.method() === 'GET' && matchesUrl(new URL(request.url()));
      const matchesResponse = response => matchesRequest(response.request());
      const isTasks = stage.name === 'Tasks';
      const retry = main.getByRole('button', {name: /^(Retry|Try again)$/}).filter({visible: true}).first();
      let pending = true;
      let release;
      const held = new Promise(resolve => { release = resolve; });
      let injected = 0;
      const handle = async route => {
        if (!matchesRequest(route.request()) || !pending) {
          await route.continue();
          return;
        }
        await held;
        await route.fulfill({status: 503, json: {detail: 'Stage states fixture unavailable'}});
        injected += 1;
      };
      const visible_states = {};
      const resetDocumentScroll = () => page.evaluate(() => {
        window.scrollTo({left: 0, behavior: 'instant'});
        for (const node of [document.documentElement, document.body, document.getElementById('root')]) {
          if (node) node.scrollLeft = 0;
        }
      });
      const shot = async (name, witness) => {
        await resetDocumentScroll();
        await witness.scrollIntoViewIfNeeded();
        await resetDocumentScroll();
        const box = await witness.boundingBox();
        const inFrame = box && box.x + box.width / 2 >= 0 && box.x + box.width / 2 <= viewport.width &&
          box.y >= 0 && box.y + box.height <= viewport.height;
        assert(inFrame, device + ' ' + key + ' ' + name + ' was outside the capture: ' + JSON.stringify(box));
        visible_states[name] = true;
        await page.screenshot({path: device + '-' + key + '-' + name + '.png', animations: 'disabled'});
      };
      await page.route(matchesUrl, handle);
      try {
        const read = page.waitForRequest(matchesRequest);
        await select(stage.name);
        await read;
        const loading = main.getByText(stage.load, {exact: true}).filter({visible: true}).first();
        await loading.waitFor();
        await shot('loading', loading);

        const injectedResponse = page.waitForResponse(response => matchesResponse(response) && response.status() === 503);
        release();
        await injectedResponse;
        const error = main.getByRole('alert').filter(stage.error ? {hasText: stage.error} : {has: page.getByRole('button', {name: 'Retry', exact: true})}).filter({visible: true}).first();
        await error.waitFor();
        assert(await loading.isHidden(), stage.name + ' still shows loading after the failure');
        const errorText = (await error.innerText()).trim();
        await shot('error', isTasks ? error.getByRole('button', {name:'Retry', exact:true}) : error);
        const dismiss = page.getByRole('button', {name:'Dismiss notification', exact:true}).filter({visible:true});
        for (let attempt = 0; attempt < 6 && await dismiss.first().isVisible(); attempt += 1) {
          await dismiss.first().press('Enter', {timeout: 5000});
          await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))));
        }

        pending = false;
        const real = page.waitForResponse(response => matchesResponse(response) && response.status() === 200);
        const directRetry = await retry.isVisible();
        const retryLabel = directRetry ? (await retry.innerText()).trim() : null;
        if (directRetry) {
          await retry.click();
        } else {
          await select(stage.name === 'Stories' ? 'Ideations' : 'Stories');
          await button(views, stage.name).and(page.locator('button[aria-pressed=false]')).waitFor();
          await select(stage.name);
        }
        const native = await (await real).json();
        if (isTasks) {
          assert(native.board_id === fixture.board && Object.keys(native.columns).length > 0 &&
            Object.values(native.columns).every(items => Array.isArray(items) && !items.length),
            'Native Kanban response was expected to have empty columns');
        } else {
          assert(Array.isArray(native.items) && native.items.length === 0, 'Native list should be empty');
        }
        const empty = main.getByText(stage.empty).filter({visible: true}).first();
        await empty.waitFor();
        assert(await error.isHidden() && await loading.isHidden(), stage.name + ' retained an old loading or error state');
        await shot('empty', empty);
        const current = button(views, stage.name);
        assert(await current.getAttribute('aria-pressed') === 'true', stage.name + ' lost its selection');
        result[device].stages[key] = {
          path: endpoint, response_sequence: [503, 200], injected_requests: injected,
          loading_text: stage.load, error_text: errorText, empty_text: (await empty.innerText()).trim(),
          recovery: directRetry ? 'retry' : 'reopen_stage', retry_button: retryLabel,
          visible_states,
          empty_column_count: isTasks ? Object.keys(native.columns).length : null,
        };
      } finally {
        release();
        await page.unroute(matchesUrl, handle);
      }
    }
  }
  const writeAllowlist = /^(\/api\/v1\/boards\/[^/]+\/runtime\/activate|\/api\/v1\/metrics\/local\/events|\/api\/v1\/workspace-revisions\/query)$/;
  assert(writes.every(write => write.method === 'POST' && writeAllowlist.test(write.path)),
    'Unexpected POST while checking stage list reads: ' + JSON.stringify(writes));
  return {edition: fixture.edition, writes, views: result};
}





