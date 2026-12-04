async (page) => {
  const origin = new URL(page.url()).origin;
  if (!origin.startsWith('http://127.0.0.1:')) throw new Error('Use a disposable loopback fixture');
  const boardName = 'Spec dialog fixture';
  const draftTitle = 'Draft for dialog comparison';
  const reviewTitle = 'Planning validation fixture';
  const visible = { state: 'visible', timeout: 40000 };
  const button = (name, scope = page) => scope.getByRole('button', { name, exact: true });
  async function focusOn(locator) {
    await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))));
    return locator.evaluate(node => node === document.activeElement, undefined, { timeout: 1500 }).catch(() => false);
  }

  async function call(method, path, data, expected = 200) {
    const response = await page.request.fetch(origin + '/api/v1' + path, { method, data, timeout: 45000 });
    if (response.status() !== expected) throw new Error(method + ' ' + path + ': ' + response.status() + ' ' + (await response.text()).slice(0, 650));
    return response.json();
  }

  const board = (await call('GET', '/boards')).find(item => item.name === boardName)
    ?? await call('POST', '/boards', { name: boardName }, 201);
  const boardPath = '/boards/' + board.id;
  const settings = (await call('GET', boardPath)).settings;
  if (!settings.require_spec_validation) {
    await call('PATCH', boardPath, { settings: { require_spec_validation: true } });
  }
  const found = await call('GET', boardPath + '/specs');
  const specs = Array.isArray(found) ? found : found.items;
  async function spec(title, status) {
    return specs.find(item => item.title === title) ?? await call('POST', boardPath + '/specs', {
      title, status, delivery_context: 'greenfield', description: 'Disposable dialog comparison.',
    }, 201);
  }
  const draft = await spec(draftTitle, 'draft');
  let review = await spec(reviewTitle, 'review');
  const actions = await call('GET', boardPath + '/allowed-transitions?entity_type=spec&entity_id=' + review.id);
  if (review.status === 'review' && !actions.allowed_transitions.some(item => item.to_status === 'validated')) {
    review = await call('POST', '/specs/' + review.id + '/move', { status: 'approved' });
  }
  if (draft.status !== 'draft' || !['approved', 'review'].includes(review.status)) throw new Error('Unexpected fixture statuses');
  const validationPath = '/specs/' + review.id + '/validations';

  async function specState() {
    const current = await Promise.all([draft, review].map(item => call('GET', '/specs/' + item.id)));
    return current.map(({ id, title, status, version, edition }) => ({ id, title, status, version, edition }));
  }

  const before = await specState();
  const validationsBefore = await call('GET', validationPath);
  const writes = new Set(), serverErrors = new Set();
  const normalizedPath = url => new URL(url).pathname.replace(/\/boards\/[^/]+/, '/boards/{id}');
  page.on('request', request => {
    if (request.url().startsWith(origin + '/api/v1/') && !['GET', 'HEAD', 'OPTIONS'].includes(request.method())) {
      writes.add(request.method() + ' ' + normalizedPath(request.url()));
    }
  });
  page.on('response', response => {
    if (response.url().startsWith(origin + '/api/v1/') && response.status() >= 500) {
      serverErrors.add(response.status() + ' ' + normalizedPath(response.url()));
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

  async function openSpec(title, width) {
    const navigation = await page.goto(origin + '/', { waitUntil: 'domcontentloaded' });
    if (navigation?.status() !== 200) throw new Error('The installed frontend did not load');
    const selected = button(boardName), show = button('Show sidebar');
    await selected.or(show).first().waitFor(visible);
    if (await show.isVisible() && !await selected.isVisible()) await show.press('Enter');
    await selected.press('Enter');
    await page.getByRole('banner').getByText('/ ' + boardName, { exact: true }).waitFor(visible);
    const hide = button('Hide sidebar');
    if (width === 390 && await hide.isVisible()) await hide.press('Enter');
    await button('Specs').press('Enter');
    const item = button(title);
    if (await item.waitFor({ state: 'visible', timeout: 4000 }).then(() => true, () => false)) await item.press('Enter');
    else await page.getByRole('heading', { name: title, exact: true }).click();
    const modal = page.getByRole('dialog', { name: title, exact: true });
    await modal.waitFor(visible);
    return modal;
  }

  const cases = [];
  async function capture(label, title, dialog, properties) {
    const { width, height } = page.viewportSize();
    await page.mouse.move(0, 0);
    await page.evaluate(() => document.fonts.ready.then(() => true));
    const box = await dialog.boundingBox();
    if (!box) throw new Error(label + ' has no layout');
    const contained = box.x >= -1 && box.y >= -1 && box.x + box.width <= width + 1 && box.y + box.height <= height + 1;
    const childModal = (await dialog.getAttribute('aria-modal')) === 'true';
    await page.screenshot({ path: label + '.png', animations: 'disabled', caret: 'hide', scale: 'css' });
    return { label, title, viewport: [width, height], light: true, childModal,
      shape: { width: box.width, height: box.height, contained }, passed: contained, ...properties };
  }

  for (const [size, width, height] of [['desktop', 1440, 900], ['mobile', 390, 844]]) {
    await page.setViewportSize({ width, height });

    const draftModal = await openSpec(draftTitle, width);
    const cancelOpener = button('Cancelled', draftModal);
    await cancelOpener.press('Enter');
    const cancel = page.getByRole('dialog', { name: 'Cancellation reason required', exact: true });
    await cancel.waitFor(visible);
    const cancellation = await capture(size + '-cancel-spec', 'Cancellation reason required', cancel, {
      namedReason: await cancel.getByRole('textbox', { name: 'Cancellation reason', exact: true }).isVisible(),
      confirmDisabled: await button('Confirm Cancellation', cancel).isDisabled(),
    });
    await button('Keep spec', cancel).press('Enter');
    await cancel.waitFor({ state: 'hidden' });
    cancellation.restoredFocus = await focusOn(cancelOpener);
    cases.push(cancellation);

    await draftModal.getByRole('tab', { name: /^Resources/ }).press('Enter');
    await draftModal.getByRole('tab', { name: /^Architecture/ }).press('Enter');
    const importOpener = button('Import Excalidraw', draftModal);
    await importOpener.and(draftModal.locator('button:enabled')).waitFor(visible);
    await importOpener.press('Enter');
    const title = page.getByRole('heading', { name: 'Import Excalidraw', exact: true });
    await title.waitFor(visible);
    const namedImport = page.getByRole('dialog', { name: 'Import Excalidraw', exact: true });
    const importDialog = await namedImport.isVisible() ? namedImport : title.locator('xpath=ancestor::div[contains(@class, "rounded-lg")][1]');
    const editor = importDialog.getByRole('textbox', { name: 'Excalidraw JSON', exact: true });
    await editor.waitFor(visible);
    const imported = await capture(size + '-excalidraw-import', 'Import Excalidraw', importDialog, {
      jsonEditor: true, editorWidth: (await editor.boundingBox()).width,
    });
    await button('Cancel', importDialog).press('Enter');
    await title.waitFor({ state: 'hidden' });
    imported.restoredFocus = await focusOn(importOpener);
    cases.push(imported);

    const reviewModal = await openSpec(reviewTitle, width);
    const validateOpener = button('Validate', reviewModal);
    await validateOpener.press('Enter');
    const validationTitle = page.getByRole('heading', { name: 'Conclude planning validation', exact: true });
    await validationTitle.waitFor(visible);
    const namedValidation = page.getByRole('dialog', { name: 'Conclude planning validation', exact: true });
    const named = await namedValidation.isVisible();
    const validation = named ? namedValidation : validationTitle.locator('xpath=ancestor::div[contains(@class, "max-w-3xl")][1]');
    const readiness = 'Current edition is ready';
    const panel = validation.getByTestId('spec-validation-checklist-readiness');
    const ready = panel.getByText(readiness, { exact: true });
    let planning;
    for (let attempt = 0; attempt < 4; attempt++) {
      await ready.waitFor(visible);
      const stable = await panel.evaluate(async (node, title) => {
        const currentTitle = () => node.querySelector('p')?.textContent?.trim();
        if (currentTitle() !== title) return false;
        let changed = false;
        const observer = new MutationObserver(() => { changed ||= currentTitle() !== title; });
        observer.observe(node, { subtree: true, childList: true, characterData: true });
        try {
          await new Promise(resolve => setTimeout(resolve, 400));
          return !changed && currentTitle() === title;
        } finally { observer.disconnect(); }
      }, readiness);
      if (!stable) continue;
      const observation = await capture(size + '-spec-validation', 'Conclude planning validation', validation,
        { named, readiness, submitDisabled: await button('Conclude planning validation', validation).isDisabled() });
      if (await ready.isVisible()) {
        planning = observation;
        break;
      }
    }
    if (!planning) throw new Error('The planning readiness display did not settle');
    await button('Cancel', validation).press('Enter');
    await validationTitle.waitFor({ state: 'hidden' });
    planning.restoredFocus = await focusOn(validateOpener);
    planning.restoredParentClose = await focusOn(button('Close spec', reviewModal));
    cases.push(planning);
  }

  const after = await specState();
  const validationsAfter = await call('GET', validationPath);
  const fixture = { statuses: { draft: draft.status, review: review.status },
    validationSetup: { status: review.status }, specStateUnchanged: JSON.stringify(before) === JSON.stringify(after),
    validationsUnchanged: JSON.stringify(validationsBefore) === JSON.stringify(validationsAfter) };
  const allowedPosts = new Set(['POST /api/v1/boards/{id}/runtime/activate', 'POST /api/v1/workspace-revisions/query']);
  if (!fixture.specStateUnchanged || !fixture.validationsUnchanged || [...writes].some(write => !allowedPosts.has(write))) {
    throw new Error(JSON.stringify({ fixture, writes: [...writes] }));
  }
  return { cases, fixture, spec_readback: { before, after }, validation_readback: { before: validationsBefore, after: validationsAfter },
    writes: [...writes].sort(), serverErrors: [...serverErrors].sort() };
}
