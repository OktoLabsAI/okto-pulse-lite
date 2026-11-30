async (page) => {
  const here = new URL(page.url());
  const label = here.searchParams.get('validation-run');
  const screenshots = "C:/Users/jpamb/AppData/Local/Temp/p5target30/code-evidence-skip30/spec-validation/output/playwright";
  const ready = new URL(here.origin);
  const writes = [];
  page.on('request', request => {
    const path = new URL(request.url()).pathname;
    if (request.method() !== 'GET' && /^\/api\/v1\/(specs(?:\/|$)|boards\/[^/]+\/specs(?:\/|$))/.test(path)) {
      writes.push({method: request.method(), path});
    }
  });
  await page.addInitScript(() => {
    localStorage.setItem('okto.onboarding.completed.v1', 'true');
    localStorage.setItem('okto-pulse:metrics-opt-in-prompt-dismissed:1.1.0', 'true');
    localStorage.setItem('okto.guided-help.progress.v1', JSON.stringify({
      schemaVersion: 1, updatedAt: '2026-11-27T00:00:00.000Z',
      skippedAll: true, skippedAllAt: '2026-11-27T00:00:00.000Z', tours: {},
    }));
  });

  const steps = [];
  const focused = async locator => await locator.count() === 1 && await locator.evaluate(element => element === document.activeElement);
  const frames = () => page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))));
  const activate = async locator => {
    await locator.waitFor({state: 'visible', timeout: 15000});
    await locator.focus();
    if (!await focused(locator)) throw new Error('Could not focus an actionable control');
    await page.keyboard.press('Enter');
  };
  const parent = page.getByRole('dialog', {name: 'Keyboard planning fixture', exact: true});
  for (const [width,height] of [[1440,900], [390,844]]) {
    await page.setViewportSize({width,height});
    await page.goto(ready.href);
    const specs = page.getByRole('button', {name: 'Specs', exact: true});
    await specs.waitFor({state: 'visible'});
    if (width === 390) {
      const collapse = page.getByRole('button', {name: 'Hide sidebar', exact: true});
      if (await collapse.isVisible()) await activate(collapse);
    }
    await activate(specs);
    await activate(page.getByRole('button', {name: 'Keyboard planning fixture', exact: true}));
    await activate(parent.getByRole('tab', {name: 'Validation', exact: true}));
    const opener = parent.getByRole('button', {name:'Validate', exact: true});
    await activate(opener);
    const heading = page.getByRole('heading', {name:'Conclude planning validation', exact: true});
    await heading.waitFor({state:'visible'});
    await frames();
    const dialog = page.getByRole('dialog', {name:'Conclude planning validation', exact:true});
    const layer = heading.locator('xpath=ancestor::div[contains(@class,"overflow-y-auto")][1]');
    const close = layer.getByRole('button', {name:'Close validation form', exact:true});
    const cancel = layer.getByRole('button', {name:'Cancel', exact:true});
    const submit = layer.getByRole('button', {name:'Conclude planning validation', exact:true});
    const result = {
      width, height, named: await dialog.count() === 1, initialClose: await focused(close),
      initialVisible: await close.evaluate(element => element === document.activeElement && element.matches(':focus-visible')),
      explicitModal: await layer.getAttribute('aria-modal') === 'true',
      description: await layer.evaluate(element => {
        const id = element.getAttribute('aria-describedby');
        return id ? document.getElementById(id)?.textContent?.trim() || null : null;
      }),
      parentSuspended: await parent.getAttribute('aria-modal') === null,
      submitDisabled: await submit.isDisabled(),
    };
    await page.screenshot({path: screenshots + '/' + label + '-' + width + '.png'});
    await close.focus();
    await page.keyboard.press('Shift+Tab');
    result.backwardToCancel = await focused(cancel);
    await cancel.focus();
    await page.keyboard.press('Tab');
    result.forwardToClose = await focused(close);
    await page.keyboard.press('Escape');
    await heading.waitFor({state:'hidden'});
    result.escapeRestoredOpener = await focused(opener);
    result.escapeRestoredFallback = await focused(parent.getByRole('button', {name: 'Close spec'}));
    result.parentRestored = await parent.getAttribute('aria-modal') === 'true';
    await activate(opener);
    await heading.waitFor({state:'visible'});
    await frames();
    await activate(cancel);
    await heading.waitFor({state:'hidden'});
    result.cancelRestoredOpener = await focused(opener);
    steps.push(result);
  }
  return {steps, writes};
}
