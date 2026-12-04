async (page) => {
  const origin = new URL(page.url()).origin;
  if (!origin.startsWith('http://127.0.0.1:')) throw new Error('Use a disposable loopback fixture');
  const sizes = [['desktop', 1440, 900], ['mobile', 390, 844]];
  const visible = { state: 'visible', timeout: 40000 };
  const button = (name, scope = page) => scope.getByRole('button', { name, exact: typeof name === 'string' });
  const activation = 'POST /api/v1/boards/{id}/runtime/activate';
  const cases = [], actions = new Set(), errors = new Set();
  async function call(method, path, data, expect = 200) {
    const response = await page.request.fetch(origin + '/api/v1' + path, { method, data, timeout: 40000 });
    const body = await response.text();
    if (response.status() !== expect) throw new Error(method + ' ' + path + ': ' + response.status() + ' ' + body.slice(0, 360));
    return body ? JSON.parse(body) : null;
  }
  const flags = async () => (await call('GET', '/me/system-flags')).terms_acceptance;
  const before = await flags();
  const group = before.pre_accepted ? 'guideline' : 'terms';
  const normalized = url => new URL(url).pathname.replace(/\/boards\/[^/]+/, '/boards/{id}');
  page.on('request', request => {
    if (request.url().startsWith(origin + '/api/v1/') && !['GET', 'HEAD', 'OPTIONS'].includes(request.method())) {
      actions.add(request.method() + ' ' + normalized(request.url()));
    }
  });
  page.on('response', response => {
    if (response.url().startsWith(origin + '/api/v1/') && response.status() >= 500) {
      errors.add(response.status() + ' ' + normalized(response.url()));
    }
  });
  await page.addInitScript(() => {
    localStorage.setItem('omniflow-theme', 'light');
    localStorage.setItem('okto.onboarding.completed.v1', 'true');
    localStorage.setItem('okto-pulse:metrics-opt-in-prompt-dismissed:1.1.0', new Date().toISOString());
    localStorage.setItem('okto.guided-help.progress.v1', JSON.stringify({
      schemaVersion: 1, updatedAt: new Date().toISOString(), skippedAll: true,
      skippedAllAt: new Date().toISOString(), tours: {},
    }));
  });
  await page.emulateMedia({ colorScheme: 'light', reducedMotion: 'reduce' });
  async function open() {
    const response = await page.goto(origin + '/', { waitUntil: 'domcontentloaded' });
    if (response?.status() !== 200) throw new Error('Installed frontend did not load');
  }
  async function capture(label, target = page) {
    await page.mouse.move(0, 0);
    await page.evaluate(() => document.fonts.ready.then(() => true));
    await target.screenshot({ path: label + '.png', animations: 'disabled', caret: 'hide', scale: 'css' });
  }

  if (group === 'terms') {
    for (const [size, width, height] of sizes) {
      await page.setViewportSize({ width, height });
      await open();
      const modal = page.getByRole('dialog', { name: 'Terms of Use & License', exact: true });
      const text = modal.getByTestId('terms-modal-scroll'), accept = modal.getByTestId('terms-modal-accept');
      await text.waitFor(visible);
      await modal.getByText('Version ' + before.current_version + ' — read to the end to enable acceptance', { exact: true }).waitFor(visible);
      const role = await text.getAttribute('role');
      const initialFocus = await text.evaluate(node => node === document.activeElement);
      const disabledInitially = await accept.isDisabled();
      await capture(size + '-terms-initial');
      if (role === 'region') {
        await page.keyboard.press('End');
      } else {
        await text.hover();
        await page.mouse.wheel(0, 20000);
      }
      await modal.getByText('Ready to accept.', { exact: true }).waitFor(visible);
      const enabledAfterScroll = await accept.isEnabled();
      const atEnd = await text.evaluate(node => node.scrollHeight - node.scrollTop - node.clientHeight <= 24);
      await capture(size + '-terms-end');
      await page.keyboard.press('Escape');
      const escapeDismissed = !await modal.isVisible();
      const savedAcceptance = await page.evaluate(() => localStorage.getItem('okto.terms.acceptance'));
      cases.push({ viewport: [width, height], size, role, initialFocus, disabledInitially, enabledAfterScroll,
        version: before.current_version, atEnd, escapeDismissed, savedAcceptance });
    }
    if ([...actions].some(action => action !== activation)) throw new Error(JSON.stringify([...actions]));
    return { group, before, after: await flags(), cases, writes: [...actions].sort(), serverErrors: [...errors].sort() };
  }

  const boardName = 'Guideline configuration fixture';
  const guideline = 'Delivery records';
  const board = (await call('GET', '/boards')).find(row => row.name === boardName)
    ?? await call('POST', '/boards', { name: boardName }, 201);
  const guidelines = '/boards/' + board.id + '/guidelines';
  if (!(await call('GET', guidelines)).some(item => item.guideline.title === guideline)) {
    await call('POST', guidelines, { title: guideline, content: 'Keep the delivery records with the board.' }, 201);
  }
  const adoptedBefore = await call('GET', guidelines);
  for (const [size, width, height] of sizes) {
    await page.setViewportSize({ width, height });
    await open();
    const selected = button(boardName), show = button('Show sidebar');
    await selected.or(show).first().waitFor(visible);
    if (await show.isVisible() && !await selected.isVisible()) await show.press('Enter');
    await selected.press('Enter');
    await page.getByRole('banner').getByText('/ ' + boardName, { exact: true }).waitFor(visible);
    const hide = button('Hide sidebar');
    if (width === 390 && await hide.isVisible()) await hide.press('Enter');
    const named = button('Board and application menu');
    const tagged = page.getByRole('banner').locator('button').filter({ has: page.locator('svg.lucide-menu') });
    await (await named.isVisible() ? named : tagged).press('Enter');
    await button('Guidelines').press('Enter');
    await button(/^Board Guidelines/).press('Enter');
    await button(new RegExp(guideline)).press('Enter');
    await button('Configure for this board').press('Enter');
    const dialog = page.getByRole('dialog', { name: 'Configure ' + guideline, exact: true });
    const unchanged = dialog.getByTestId('guideline-impact-no-changes');
    await unchanged.waitFor(visible);
    await dialog.getByText(/^Context-only revisions do not evaluate metrics/).waitFor(visible);
    await page.getByText(/^Graph information is being updated/).waitFor({ state: 'hidden', timeout: 20000 });
    const row = { viewport: [width, height], size, passed: true,
      modal: await dialog.getAttribute('aria-modal') === 'true',
      adopted: await dialog.getByTestId('guideline-impact-adopted-version').innerText(),
      latest: await dialog.getByTestId('guideline-impact-latest-version').innerText(),
      noChanges: await unchanged.innerText(),
      previewVisible: await dialog.getByText('Impact receipt ID', { exact: true }).isVisible(),
      previewAction: await dialog.getByTestId('guideline-impact-preview').innerText(),
      applyDisabled: await dialog.getByTestId('guideline-impact-adopt').isDisabled(),
      advisoryDisabled: await button(/^Advisory/, dialog).isDisabled(),
    };
    await capture(size + '-guideline-configuration', dialog);
    await button('Cancel', dialog).press('Enter');
    await dialog.waitFor({ state: 'hidden' });
    cases.push({ ...row, closedByKeyboard: true });
  }
  const adoptedAfter = await call('GET', guidelines);
  if ([...actions].some(action => action !== activation)) throw new Error(JSON.stringify([...actions]));
  return { group, cases, adoptedRowsUnchanged: JSON.stringify(adoptedBefore) === JSON.stringify(adoptedAfter),
    adoptedBefore, adoptedAfter, actions: [...actions].sort(), serverErrors: [...errors].sort() };
}
