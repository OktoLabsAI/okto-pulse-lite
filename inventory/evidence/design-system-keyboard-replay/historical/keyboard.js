async (page) => {
  const location = new URL(page.url());
  const label = location.searchParams.get('focus-run');
  const origin = location.origin;
  const writeRequests = [];
  const sizes = [[1440, 900], [390, 844]];
  await page.addInitScript(() => {
    localStorage.setItem('okto.onboarding.completed.v1', 'true');
    localStorage.setItem('okto-pulse:metrics-opt-in-prompt-dismissed:1.1.0', 'true');
    localStorage.setItem('okto.guided-help.progress.v1', JSON.stringify({
      schemaVersion: 1, updatedAt: '2026-11-27T00:00:00.000Z',
      skippedAll: true, skippedAllAt: '2026-11-27T00:00:00.000Z', tours: {},
    }));
  });
  page.on('request', request => {
    const path = new URL(request.url()).pathname;
    if (request.method() !== 'GET' &&
        /\/api\/v1\/(design-systems(?:\/|$)|boards\/[^/]+\/design-system(?:\/|$)|default-board-config(?:\/|$))/.test(path)) {
      writeRequests.push({ method: request.method(), path });
    }
  });
  const menu = page.getByRole('button', { name: 'Board and application menu' });
  const panel = page.getByTestId('design-system-panel');
  const changed = label === 'candidate';
  const focused = locator => locator.evaluate(node => node === document.activeElement);
  const flush = () => page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))));
  const key = (name) => page.keyboard.press(name);
  const enter = async locator => {
    await locator.focus();
    await key('Enter');
  };
  const keyboardReach = async target => {
    for (let steps = 0; steps < 15; steps++) {
      if (await focused(target)) return true;
      await key('Tab');
    }
    return false;
  };
  const submit = panel.getByTestId('dsp-save-edit');
  const title = panel.getByTestId('dsp-new-title');
  const cancel = panel.getByRole('button', { name: 'Cancel', exact: true });
  const report = [];
  for (const [width, height] of sizes) {
    await page.setViewportSize({ width, height });
    await page.goto(origin);
    await menu.waitFor({ state: 'visible', timeout: 45000 });
    await enter(menu);
    const item = page.getByTestId('menu-design-system');
    if (!await keyboardReach(item)) throw new Error('Menu could not reach Design System by Tab');
    await key('Enter');
    await panel.getByText('Keyboard Global', { exact: true }).waitFor({ state: 'visible', timeout: 45000 });
    await flush();
    const close = panel.getByRole('button', { name: 'Close Design System', exact: true });
    const state = {
      width, height,
      namedDialog: await page.getByRole('dialog', { name: 'Design System', exact: true }).count() === 1,
      initialCloseFocus: await focused(close),
    };
    const tabStops = panel.locator('button:visible:not([disabled]), input:visible:not([disabled]), textarea:visible:not([disabled]), a[href]:visible');
    const first = tabStops.first(), last = tabStops.last();
    await first.focus();
    await key('Shift+Tab');
    state.reverseWrap = await focused(last);
    await last.focus();
    await key('Tab');
    state.forwardWrap = await focused(first);

    async function checkForm(opener, { editing = false } = {}) {
      await enter(opener);
      await title.waitFor({ state: 'visible' });
      await flush();
      const form = {
        titleFocused: await focused(title),
        namedFields: await panel.getByRole('textbox', { name: 'Design System title', exact: true }).count() === 1 &&
          await panel.getByRole('textbox', { name: 'Design System content', exact: true }).count() === 1,
        disabledEmptySave: editing ? false : await panel.locator('[data-testid^="dsp-create-"]').isDisabled(),
      };
      if (editing) form.originalTitle = await title.inputValue();
      if (changed && !await keyboardReach(cancel)) throw new Error('Cannot reach Cancel by keyboard');
      if (!changed) await cancel.focus();
      await key('Enter');
      await title.waitFor({ state: 'hidden' });
      form.returnedFocus = await focused(opener);
      return form;
    }
    const createGlobal = panel.getByRole('button', { name: 'New design system', exact: true });
    state.globalCreate = await checkForm(createGlobal);
    const editGlobal = panel.locator('[data-testid^="dsp-global-"]').filter({ hasText: 'Keyboard Global' })
      .getByRole('button', { name: 'Edit', exact: true });
    state.globalEdit = await checkForm(editGlobal, { editing: true });
    const boardButton = panel.getByTestId('dsp-tab-board');
    await enter(boardButton);
    await panel.getByText('Keyboard Inline', { exact: true }).waitFor({ state: 'visible' });
    state.boardActivated = await boardButton.getAttribute('aria-pressed') === 'true';
    const inlineCreate = panel.getByRole('button', { name: 'Create Inline', exact: true });
    state.inlineCreate = await checkForm(inlineCreate);
    const inlineEdit = panel.locator('[data-testid^="dsp-inline-"]').filter({ hasText: 'Keyboard Inline' })
      .getByRole('button', { name: 'Edit', exact: true });
    state.inlineEdit = await checkForm(inlineEdit, { editing: true });
    await key('Escape');
    await panel.waitFor({ state: 'hidden' });
    state.escapeReturnedToMenu = await focused(menu);
    if (changed) {
      if (![state.namedDialog, state.initialCloseFocus, state.reverseWrap, state.forwardWrap, state.boardActivated,
        state.escapeReturnedToMenu].every(Boolean)) throw new Error(JSON.stringify(state));
      for (const form of [state.globalCreate, state.inlineCreate, state.globalEdit, state.inlineEdit]) {
        if (!form.titleFocused || !form.returnedFocus || !form.namedFields) throw new Error(JSON.stringify(form));
      }
      if (!state.globalCreate.disabledEmptySave || !state.inlineCreate.disabledEmptySave) throw new Error('Empty save was enabled');
    }
    report.push(state);
  }
  if (writeRequests.length) throw new Error(JSON.stringify(writeRequests));
  return { label, report, writeRequests };
}

