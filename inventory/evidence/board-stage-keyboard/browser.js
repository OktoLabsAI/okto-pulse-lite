async page => {
  const fixture = __FIXTURE__;
  const assert = (condition, message) => { if (!condition) throw new Error(message); };
  assert(new URL(fixture.origin).hostname === '127.0.0.1' && !fixture.original_stores_used, 'Expected isolated loopback');
  const stages = [
    { name: 'Stories', endpoint: 'stories', empty: /^(No topics yet|No stories here)$/ },
    { name: 'Ideations', endpoint: 'ideations', empty: /^No ideations yet$/ },
    { name: 'Refinements', endpoint: 'refinements', empty: /^No refinements yet$/ },
    { name: 'Specs', endpoint: 'specs', empty: /^No specs yet$/ },
    { name: 'Tasks', endpoint: 'columns', empty: /^No cards$/ },
  ];
  const views = page.getByRole('main').getByRole('group', { name: 'Board views', exact: true });
  const button = name => views.getByRole('button', { name, exact: true });
  const main = page.getByRole('main');
  const focused = locator => locator.evaluate(element => element === document.activeElement);

  await page.addInitScript(() => {
    localStorage.setItem('omniflow-theme', 'light');
    localStorage.setItem('okto.onboarding.completed.v1', 'true');
    localStorage.setItem('okto-pulse:metrics-opt-in-prompt-dismissed:1.1.0', new Date().toISOString());
    localStorage.setItem('okto.guided-help.progress.v1', JSON.stringify({ schemaVersion: 1, skippedAll: true, tours: {} }));
  });
  page.setDefaultTimeout(16000);
  await page.emulateMedia({ colorScheme: 'light', reducedMotion: 'reduce' });

  const result = {};
  let reads, writes, revisionQueries, runtimeActivations, checkingKeyboard = false;
  const revisionQuery = '/api/v1/workspace-revisions/query';
  const boardPath = '/api/v1/boards/' + fixture.board + '/';
  page.on('response', response => {
    const url = new URL(response.url());
    if (checkingKeyboard && url.origin === fixture.origin && url.pathname === revisionQuery
      && response.request().method() === 'POST') revisionQueries.push(response.status());
    if (checkingKeyboard && url.origin === fixture.origin && url.pathname === boardPath + 'runtime/activate'
      && response.request().method() === 'POST') runtimeActivations.push(response.status());
    if (reads && url.origin === fixture.origin && url.pathname.startsWith(boardPath) && response.request().method() === 'GET') {
      const endpoint = url.pathname.slice(boardPath.length);
      if (stages.some(stage => stage.endpoint === endpoint)) {
        if (!reads[endpoint]) reads[endpoint] = [];
        reads[endpoint].push(response.status());
      }
    }
  });
  page.on('request', request => {
    const url = new URL(request.url());
    if (checkingKeyboard && url.origin === fixture.origin && url.pathname.startsWith('/api/v1/')
      && !['GET', 'HEAD', 'OPTIONS'].includes(request.method())
      && !(request.method() === 'POST' && [revisionQuery, boardPath + 'runtime/activate'].includes(url.pathname))) {
      writes.push({ method: request.method(), path: url.pathname.replace(fixture.board, '{board}') });
    }
  });

  for (const [device, viewport] of Object.entries({
    desktop: { width: 1440, height: 960 },
    mobile: { width: 390, height: 844 },
  })) {
    reads = {};
    writes = [];
    revisionQueries = [];
    runtimeActivations = [];
    await page.setViewportSize(viewport);
    await page.goto(fixture.origin + '/?accept_terms=1');
    const show = page.getByRole('button', { name: 'Show sidebar', exact: true });
    const hide = page.getByRole('button', { name: 'Hide sidebar', exact: true });
    const board = page.getByRole('button', { name: fixture.name, exact: true });
    await board.or(show).first().waitFor();
    const dismissOnboarding = page.getByRole('button', { name: 'Close onboarding', exact: true });
    if (await dismissOnboarding.isVisible()) await dismissOnboarding.click();
    if (await show.isVisible()) await show.click();
    await board.click();
    if (device === 'mobile' && await hide.isVisible()) await hide.click();
    await views.waitFor();
    assert(JSON.stringify(await views.getByRole('button').allTextContents()) === JSON.stringify(stages.map(stage => stage.name)),
      device + ' changed the board button order');

    checkingKeyboard = true;
    let tabsToStories = 0;
    while (!(await focused(button('Stories'))) && tabsToStories < 60) {
      await page.keyboard.press('Tab');
      tabsToStories += 1;
    }
    assert(await focused(button('Stories')), device + ' could not reach Stories with Tab');
    const actions = [];
    const activate = async (stage, key) => {
      const control = button(stage.name);
      assert(await focused(control), device + ' focused the wrong button before ' + stage.name);
      await page.keyboard.press(key);
      await main.getByText(stage.empty).first().waitFor();
      assert(await focused(control), device + ' lost focus after activating ' + stage.name);
      assert(await control.getAttribute('aria-pressed') === 'true' && await views.locator('[aria-pressed=true]').count() === 1,
        device + ' did not expose a single pressed view for ' + stage.name);
      const focus = await control.evaluate(async element => {
        const position = () => {
          const box = element.getBoundingClientRect();
          return [box.left, box.top, box.width, box.height].join(',');
        };
        let last = position(), stable = 0;
        for (let frame = 0; frame < 45 && stable < 4; frame += 1) {
          await new Promise(requestAnimationFrame);
          const next = position();
          stable = last === next ? stable + 1 : 0;
          last = next;
        }
        const rect = element.getBoundingClientRect();
        let start = 0, end = innerWidth;
        for (let parent = element.parentElement; parent; parent = parent.parentElement) {
          if (['auto', 'scroll', 'hidden', 'clip'].includes(getComputedStyle(parent).overflowX)) {
            const parentRect = parent.getBoundingClientRect();
            start = Math.max(start, parentRect.left);
            end = Math.min(end, parentRect.right);
          }
        }
        return {
          focus_visible: element.matches(':focus-visible'),
          center_in_frame: rect.left + rect.width / 2 >= start && rect.left + rect.width / 2 <= end
            && rect.top >= 0 && rect.bottom <= innerHeight,
          center_x: Math.round(rect.left + rect.width / 2),
          visible_x: [Math.round(start), Math.round(end)],
        };
      });
      actions.push({ view: stage.name, key, ...focus });
      if (device === 'mobile' && ((stage.name === 'Specs' && key === 'Enter') || (stage.name === 'Ideations' && key === 'Space'))) {
        await page.screenshot({ path: fixture.output + '/mobile-' + stage.name.toLowerCase() + '-' + key.toLowerCase() + '.png',
          animations: 'disabled' });
      }
    };

    for (let index = 0; index < stages.length; index += 1) {
      if (index) await page.keyboard.press('Tab');
      await activate(stages[index], 'Enter');
    }
    await page.screenshot({ path: fixture.output + '/' + device + '-tasks.png', animations: 'disabled' });
    for (const stage of stages.slice(0, -1).reverse()) {
      await page.keyboard.press('Shift+Tab');
      await activate(stage, 'Space');
    }
    for (const stage of stages) {
      assert(reads[stage.endpoint]?.includes(200), device + ' did not read ' + stage.endpoint + ' from the installed server');
    }
    assert(!writes.length, device + ' sent a write during keyboard navigation: ' + JSON.stringify(writes));
    assert(revisionQueries.length && revisionQueries.every(status => status === 200),
      device + ' did not complete the native workspace revision queries');
    assert(runtimeActivations.every(status => status === 200), device + ' could not activate the board runtime');
    result[device] = { viewport, tabsToStories, actions, reads, revisionQueries, runtimeActivations, writes };
    checkingKeyboard = false;
  }
  return result;
}
