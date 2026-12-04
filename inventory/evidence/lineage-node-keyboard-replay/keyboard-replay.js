async (page) => {
  const ensure = (ok, message) => { if (!ok) throw new Error(message); };
  const active = (target) => target.evaluate((element) => document.activeElement === element);
  const button = (scope, name) => scope.getByRole('button', { name, exact: true });
  const graphResponse = (mode) => page.waitForResponse((response) => {
    const url = new URL(response.url());
    return url.pathname.endsWith('/lineage-graph') && (url.searchParams.get('view') || 'lineage') === mode;
  }, { timeout: 25000 });
  const tabTo = async (target, dialog) => {
    await target.waitFor({ state: 'visible', timeout: 15000 });
    for (let count = 0; count < 65; count++) {
      if (await active(target)) return count;
      await page.keyboard.press('Tab');
      if (dialog) ensure(await dialog.evaluate((element) => element.contains(document.activeElement)), 'Tab left Lineage');
    }
    throw new Error('Tab did not reach ' + await target.ariaSnapshot());
  };
  const press = async (target, dialog, key = 'Enter') => {
    const tabs = await tabTo(target, dialog);
    await page.keyboard.press(key);
    return tabs;
  };
  const selectedName = (details, title) => details.locator('..').getByText(title, { exact: true });

  await page.addInitScript(() => {
    localStorage.setItem('okto.onboarding.completed.v1', 'true');
    localStorage.setItem('okto-pulse:metrics-opt-in-prompt-dismissed:1.1.0', new Date().toISOString());
    localStorage.setItem('okto.guided-help.progress.v1', JSON.stringify({
      schemaVersion: 1, updatedAt: new Date().toISOString(), skippedAll: true, skippedAllAt: new Date().toISOString(), tours: {},
    }));
  });
  const activeBoard = page.waitForResponse((response) => response.request().method() === 'POST' &&
    response.url().includes('/runtime/activate') && response.ok(), { timeout: 35000 });
  const ready = page.getByRole('alert').filter({
    hasText: 'You can still use this board. Refresh the board to try again.',
  }).waitFor({ state: 'visible', timeout: 35000 });
  const settled = Promise.race([activeBoard, ready]);
  await page.goto('http://127.0.0.1:51629/?accept_terms=1');
  await settled;
  await button(page, 'Specs').click();
  const spec = page.getByRole('heading', { name: 'Lineage Spec A', exact: true });
  await spec.waitFor();

  const writes = [];
  const errors = [];
  const cases = [];
  page.on('request', (request) => {
    const route = new URL(request.url()).pathname;
    if (route.startsWith('/api/v1/') && !['GET', 'HEAD', 'OPTIONS'].includes(request.method()) &&
        !(route === '/api/v1/workspace-revisions/query' && request.method() === 'POST')) {
      writes.push(request.method() + ' ' + route);
    }
  });
  page.on('pageerror', (error) => errors.push(error.message));
  for (const viewport of [{ width: 1440, height: 900 }, { width: 430, height: 932 }]) {
    await page.setViewportSize(viewport);
    const scope = spec.locator('xpath=ancestor::*[.//button[@title="Open lineage graph"]][1]');
    const launcher = button(scope, 'Open lineage graph');
    const lineage = graphResponse('lineage');
    await press(launcher);
    ensure((await lineage).ok(), 'Origin graph did not load');
    const dialog = page.getByRole('dialog', { name: 'SDLC Lineage' });
    ensure(await active(button(dialog, 'Close')), 'Lineage did not focus Close on open');
    const details = button(dialog, 'Show details');

    await press(button(dialog, 'Source paths'), dialog);
    const paths = dialog.getByRole('region', { name: 'Source lineage paths' });
    const disclosure = paths.locator('summary').filter({ hasText: 'Show lineage path' }).first();
    await press(disclosure, dialog);
    await paths.getByText(/Declared source:/).first().waitFor();
    await press(button(dialog, 'Back to graph'), dialog);

    const dependencies = graphResponse('dependency');
    await press(button(dialog, 'Dependencies'), dialog, 'Space');
    const response = await dependencies;
    ensure(response.ok(), 'Dependency graph did not load');
    const edges = (await response.json()).edges;
    ensure(edges.length === 7 && edges.every((edge) => edge.relationship === 'precedes'), 'Dependency edges changed');
    const relations = dialog.getByRole('list', { name: 'Dependency relationships' });
    await relations.getByText('Lineage Task precedes Lineage Test', { exact: true }).waitFor({ state: 'attached' });
    ensure(await relations.getByRole('listitem').count() === edges.length, 'Accessible dependency list differs from REST');
    const test = dialog.getByRole('group', { name: 'Lineage Test', exact: true });
    const spaceTabs = await press(test, dialog, 'Space');
    await selectedName(details, 'Lineage Test').waitFor();
    ensure(await active(test), 'Dependency node lost focus on Space');

    await press(button(dialog, 'Origin / derivation'), dialog, 'Space');
    const bug = dialog.getByRole('group', { name: 'Lineage Bug', exact: true });
    const enterTabs = await press(bug, dialog);
    await selectedName(details, 'Lineage Bug').waitFor();
    ensure(await active(bug), 'Lineage node lost focus on Enter');
    const description = await bug.evaluate((element) => {
      const label = element.getAttribute('aria-describedby');
      return document.getElementById(label)?.textContent?.trim();
    });
    ensure(description === 'Press Enter or Space to select this node. Use Show details to open the selected entity.',
      'Lineage keyboard instructions differ from the supported actions');
    await page.screenshot({ path: 'C:/Users/jpamb/AppData/Local/Temp/p5target30/code-evidence-skip30/guide-focused-replay/lineage-node/lineage-node-' + viewport.width + '.png', animations: 'disabled' });
    const detailRead = page.waitForResponse((item) => new URL(item.url()).pathname === '/api/v1/cards/lineage-bug' &&
      item.request().method() === 'GET', { timeout: 15000 });
    await press(details, dialog);
    ensure((await detailRead).ok(), 'Show details could not read the selected Bug');
    await page.getByRole('heading', { name: 'Lineage Bug', exact: true }).waitFor();
    await page.keyboard.press('Escape');
    await button(page, 'Close card dialog').waitFor({ state: 'hidden' });
    ensure(await dialog.isVisible(), 'Escape closed the background graph with the entity details');
    await page.keyboard.press('Escape');
    await dialog.waitFor({ state: 'hidden' });
    ensure(await active(launcher), 'Closing Lineage did not restore focus');
    cases.push({ viewport, enterTabs, spaceTabs, selectedByEnter: 'Lineage Bug', selectedBySpace: 'Lineage Test',
      keyboardOpenedDetails: true, sourcePathExpanded: true, focusRestored: true, exposedPrecedes: edges.length, description });
  }
  ensure(writes.length === 0, 'Graph requested a domain write: ' + writes.join(', '));
  ensure(errors.length === 0, 'Page errors: ' + errors.join(', '));
  return { cases, writes, errors };
}
