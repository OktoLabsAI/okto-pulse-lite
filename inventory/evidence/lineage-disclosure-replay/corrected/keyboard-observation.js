async (page) => { await (async (page) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.addInitScript(() => {
    localStorage.setItem('okto.onboarding.completed.v1', 'true');
    localStorage.setItem('okto-pulse:metrics-opt-in-prompt-dismissed:1.1.0', new Date().toISOString());
    localStorage.setItem('okto.guided-help.progress.v1', JSON.stringify({
      schemaVersion: 1, updatedAt: new Date().toISOString(), skippedAll: true,
      skippedAllAt: new Date().toISOString(), tours: {},
    }));
  });
  const activated = page.waitForResponse(response => response.request().method() === 'POST'
    && response.url().includes('/runtime/activate') && response.ok(), { timeout: 35000 });
  const usable = page.getByRole('alert').filter({
    hasText: 'You can still use this board. Refresh the board to try again.',
  }).waitFor({ state: 'visible', timeout: 35000 });
  const settled = Promise.race([activated, usable]);
  await page.goto('http://127.0.0.1:65233/?accept_terms=1');
  await settled;
  await page.getByRole('button', { name: 'Specs', exact: true }).click();
  await page.getByRole('heading', { name: 'Lineage Spec A', exact: true }).waitFor();
  return await page.locator('body').ariaSnapshot();
})(page); return (async (page) => {
  const check = (condition, message) => { if (!condition) throw new Error(message); };
  const button = (range, name) => range.getByRole('button', { name, exact: true });
  const active = loc => loc.evaluate(element => document.activeElement === element);
  const tabTo = async (target, name, dialog) => {
    await target.waitFor({ state: 'visible', timeout: 12000 });
    for (let count = 0; count < 55; count++) {
      if (await active(target)) return count;
      await page.keyboard.press('Tab');
      if (dialog) {
        check(await dialog.evaluate(node => node.contains(document.activeElement)), 'Focus left the open Lineage dialog while reaching ' + name);
      }
    }
    throw new Error('Tab could not reach ' + name);
  };
  const press = async (target, name, dialog, key = 'Enter') => {
    const tabs = await tabTo(target, name, dialog);
    await page.keyboard.press(key);
    return tabs;
  };
  const readGraph = mode => page.waitForResponse(response => {
    const url = new URL(response.url());
    return url.pathname.endsWith('/lineage-graph') && (url.searchParams.get('view') || 'lineage') === mode;
  }, { timeout: 16000 });
  const focusName = () => page.evaluate(() => {
    const focused = document.activeElement;
    return focused?.getAttribute('aria-label') || focused?.getAttribute('title') || focused?.textContent?.trim();
  });
  const results = [];
  let writes = [];
  let errors = [];
  page.on('request', request => {
    const route = new URL(request.url()).pathname;
    if (route.startsWith('/api/v1/') && !['GET', 'HEAD', 'OPTIONS'].includes(request.method())
        && !(route === '/api/v1/workspace-revisions/query' && request.method() === 'POST')) {
      writes.push(request.method() + ' ' + route);
    }
  });
  page.on('pageerror', error => errors.push(error.message));
  for (const viewport of [{ width: 1440, height: 900 }, { width: 430, height: 932 }]) {
    await page.setViewportSize(viewport);
    const title = page.getByRole('heading', { name: 'Lineage Spec A', exact: true });
    const scope = title.locator('xpath=ancestor::*[.//button[@title="Open lineage graph"]][1]');
    const launcher = button(scope, 'Open lineage graph');
    const originRead = readGraph('lineage');
    const openTabs = await press(launcher, 'Open lineage graph');
    const origin = await originRead;
    check(origin.ok(), 'Origin graph did not load');
    const dialog = page.getByRole('dialog', { name: 'SDLC Lineage' });
    const originButton = button(dialog, 'Origin / derivation');
    const dependencies = button(dialog, 'Dependencies');
    const bug = dialog.locator('.react-flow__node[data-id="bug:lineage-bug"]');
    const details = button(dialog, 'Show details');
    await bug.waitFor();
    check(await active(button(dialog, 'Close')), 'Graph did not focus Close when opened');
    const pathsButton = button(dialog, 'Source paths');
    await press(pathsButton, 'Source paths', dialog);
    const paths = dialog.getByRole('region', { name: 'Source lineage paths' });
    await paths.getByText(/Source scope:/).waitFor();
    const summary = paths.locator('summary').filter({ hasText: 'Show lineage path' }).first();
    let pathKeyboardFailure = null;
    try {
      await press(summary, 'Show lineage path', dialog);
    } catch (error) {
      pathKeyboardFailure = error.message;
      await summary.click();
    }
    await paths.getByText(/Declared source:/).first().waitFor();
    await page.screenshot({ path: 'C:/Users/jpamb/AppData/Local/Temp/p5target30/code-evidence-skip30/guide-focused-replay/lineage-disclosure/corrected/source-path-' + viewport.width + '.png', animations: 'disabled' });
    const back = button(dialog, 'Back to graph');
    let backKeyboardFailure = null;
    try {
      await press(back, 'Back to graph', dialog);
    } catch (error) {
      backKeyboardFailure = error.message;
      await back.click();
    }
    const dependencyRead = readGraph('dependency');
    await press(dependencies, 'Dependencies', dialog, 'Space');
    const dependency = await dependencyRead;
    check(dependency.ok(), 'Dependency graph did not load');
    const edges = (await dependency.json()).edges;
    check(edges.length === 7 && edges.every(edge => edge.relationship === 'precedes'), 'Dependency edges changed');
    const relations = dialog.getByRole('list', { name: 'Dependency relationships' });
    await relations.getByText('Lineage Task precedes Lineage Test', { exact: true }).waitFor({ state: 'attached' });
    check(await relations.getByRole('listitem').count() === edges.length, 'Screen-reader dependency list is incomplete');
    check(await dependencies.getAttribute('aria-pressed') === 'true', 'Dependencies did not report its pressed state');
    await page.screenshot({ path: 'C:/Users/jpamb/AppData/Local/Temp/p5target30/code-evidence-skip30/guide-focused-replay/lineage-disclosure/corrected/dependencies-' + viewport.width + '.png', animations: 'disabled' });
    const graphTransform = await dialog.locator('.react-flow__viewport').evaluate(element => element.style.transform);
    await press(button(dialog, 'Zoom In'), 'Zoom In', dialog);
    await page.waitForFunction(before => document.querySelector('.react-flow__viewport')?.style.transform !== before, graphTransform);
    await press(button(dialog, 'Fit View'), 'Fit View', dialog);
    await press(originButton, 'Origin / derivation', dialog, 'Space');
    check(await originButton.getAttribute('aria-pressed') === 'true', 'Origin view did not restore its pressed state');
    const keyboardNodeTabs = await tabTo(bug, 'Lineage Bug node', dialog);
    await page.keyboard.press('Enter');
    const chosen = await details.locator('..').getByText('Lineage Bug', { exact: true }).isVisible();
    const librarySelected = await bug.evaluate(element => element.classList.contains('selected'));
    const nodeRole = await bug.getAttribute('role');
    const nodeAccessibleName = await bug.getAttribute('aria-label');
    check(await active(bug), 'Node lost focus after Enter');
    await page.screenshot({ path: 'C:/Users/jpamb/AppData/Local/Temp/p5target30/code-evidence-skip30/guide-focused-replay/lineage-disclosure/corrected/node-enter-' + viewport.width + '.png', animations: 'disabled' });
    if (!chosen) await bug.click();
    await details.locator('..').getByText('Lineage Bug', { exact: true }).waitFor();
    const detailRead = page.waitForResponse(response => new URL(response.url()).pathname === '/api/v1/cards/lineage-bug'
      && response.request().method() === 'GET', { timeout: 12000 });
    await press(details, 'Show details', dialog);
    check((await detailRead).ok(), 'Show details did not read the Bug');
    const cardClose = button(page, 'Close card dialog');
    await cardClose.waitFor();
    check(await page.getByRole('heading', { name: 'Lineage Bug', exact: true }).isVisible(), 'Bug detail heading missing');
    await page.keyboard.press('Escape');
    await page.evaluate(() => new Promise(resolve => requestAnimationFrame(resolve)));
    const firstEscape = { cardVisible: await cardClose.isVisible(), graphVisible: await dialog.isVisible() };
    if (firstEscape.cardVisible) await page.keyboard.press('Escape');
    await cardClose.waitFor({ state: 'hidden', timeout: 12000 });
    const graphRemainedAfterEscape = await dialog.isVisible();
    const focusAfterDetail = await focusName();
    if (graphRemainedAfterEscape) {
      await page.keyboard.press('Escape');
      await dialog.waitFor({ state: 'hidden', timeout: 12000 });
    }
    const launcherFocused = await active(launcher);
    results.push({ viewport, openTabs, exposedPrecedes: edges.length, sourcePathExpanded: true, pathKeyboardFailure, backKeyboardFailure,
      keyboardZoom: true, keyboardNodeTabs, keyboardNodeSelectsDetail: chosen, librarySelected,
      nodeRole, nodeAccessibleName, showDetailsKeyboard: true, graphRemainedAfterEscape,
      firstEscape, focusAfterDetail, launcherFocused });
    if (!launcherFocused) await page.keyboard.press('Tab');
  }
  check(writes.length === 0, 'Lineage requested a domain write: ' + writes.join(', '));
  check(errors.length === 0, 'Page errors: ' + errors.join(', '));
  return { results, writes, errors };
})(page); }
