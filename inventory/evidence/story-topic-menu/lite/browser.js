async page => {
  const fixture = {
  "origin": "http://127.0.0.1:63193",
  "board": "299ae315-7d26-4ebb-805d-1a024e6669e9",
  "edition": "lite",
  "name": "Topic actions audit Board",
  "original_stores_used": false
};
  if (new URL(fixture.origin).hostname !== '127.0.0.1' || fixture.original_stores_used) throw new Error('Unsafe fixture');
  await page.addInitScript(() => {
    localStorage.setItem('omniflow-theme', 'light');
    localStorage.setItem('okto.onboarding.completed.v1', 'true');
    localStorage.setItem('okto-pulse:metrics-opt-in-prompt-dismissed:1.1.0', 'true');
    localStorage.setItem('okto.guided-help.progress.v1', JSON.stringify({schemaVersion: 1, skippedAll: true, tours: {}}));
  });
  await page.emulateMedia({colorScheme: 'light', reducedMotion: 'reduce'});
  page.setDefaultTimeout(14000);
  const button = name => page.getByRole('button', {name, exact: true});
  const heading = name => page.getByRole('heading', {name, exact: true});
  const source = page.getByTitle('Topic actions: Source topic for audit', {exact: true});
  const target = page.getByTitle('Topic actions: Target topic for audit', {exact: true});
  const edit = button('Edit details');
  const merge = button('Merge into...');
  const retire = button('Archive / delete');
  const results = {};
  for (const [device, viewport] of Object.entries({desktop: {width: 1440, height: 900}, mobile: {width: 390, height: 844}})) {
    await page.setViewportSize(viewport);
    await page.goto(fixture.origin + '/?accept_terms=1');
    const board = button(fixture.name);
    const show = button('Show sidebar');
    await board.or(show).first().waitFor();
    if (await show.isVisible()) await show.click();
    await board.click();
    const hide = button('Hide sidebar');
    if (device === 'mobile' && await hide.isVisible()) await hide.click();
    await button('Stories').first().waitFor();
    if (await button('Stories').first().getAttribute('aria-pressed') === 'false') await button('Stories').first().click();
    await source.waitFor();
    await target.waitFor();
    const domainWrites = [];
    const track = req => {
      const url = new URL(req.url());
      if (url.origin === fixture.origin && url.pathname.startsWith('/api/v1/') &&
          !['GET', 'HEAD', 'OPTIONS'].includes(req.method())) {
        domainWrites.push({method: req.method(), path: url.pathname});
      }
    };
    page.on('request', track);
    const open = async trigger => {
      await trigger.press('Enter');
      await edit.waitFor();
    };
    async function capture(state, witnesses) {
      for (const witness of witnesses) {
        const box = await witness.boundingBox();
        if (!box || box.x + box.width * 0.5 < 0 || box.x + box.width * 0.5 > viewport.width ||
            box.y < 0 || box.y + box.height > viewport.height + 1) throw new Error(device + ' ' + state + ' is outside viewport');
      }
      await page.screenshot({path: device + '-' + state + '.png', animations: 'disabled'});
    }
    await open(source);
    const actions = await Promise.all([edit, merge, retire].map(async control => {
      await control.waitFor();
      if (!await control.isEnabled()) throw new Error('Missing action ' + await control.innerText());
      return (await control.innerText()).trim();
    }));
    await capture('topic-menu', [edit, merge, retire]);
    await page.keyboard.press('Escape');
    const closesOnEscape = !await edit.isVisible();
    if (closesOnEscape) await open(source);
    await edit.press('Enter');
    await heading('Edit Topic').waitFor();
    if (await page.getByLabel('Name', {exact: true}).inputValue() !== 'Source topic for audit') throw new Error('Wrong edit scope');
    await heading('Impact summary').waitFor();
    await capture('topic-edit', [heading('Edit Topic'), heading('Impact summary')]);
    await heading('Edit Topic').locator('xpath=../..').getByTitle('Close',{exact:true}).press('Enter');
    await heading('Edit Topic').waitFor({state: 'hidden'});
    await open(source);
    await target.press('Enter');
    await edit.waitFor();
    if (await edit.count() !== 1) throw new Error('Both topic menus were open');
    await edit.press('Enter');
    await heading('Edit Topic').waitFor();
    if (await page.getByLabel('Name', {exact: true}).inputValue() !== 'Target topic for audit') throw new Error('Wrong switched menu scope');
    await heading('Edit Topic').locator('xpath=../..').getByTitle('Close',{exact:true}).press('Enter');
    await heading('Edit Topic').waitFor({state: 'hidden'});
    await open(source);
    await merge.press('Enter');
    await heading('Merge Topics').waitFor();
    const submit = button('Merge topics');
    if (await submit.isEnabled()) throw new Error('Merge confirmation is already enabled');
    await capture('topic-merge', [heading('Merge Topics'), submit]);
    await button('Cancel').press('Enter');
    await heading('Merge Topics').waitFor({state: 'hidden'});
    await open(source);
    await retire.press('Enter');
    await heading('Edit Topic').waitFor();
    await heading('Impact summary').waitFor();
    await heading('Edit Topic').locator('xpath=../..').getByTitle('Close',{exact:true}).press('Enter');
    await heading('Edit Topic').waitFor({state: 'hidden'});
    await open(source);
    await source.press('Enter');
    await edit.waitFor({state: 'hidden'});
    page.off('request', track);
    if (domainWrites.some(req => req.method !== 'POST' || req.path !== '/api/v1/workspace-revisions/query' && req.path !== '/api/v1/boards/' + fixture.board + '/runtime/activate')) {
      throw new Error('Topic menu navigation sent an unexpected write: ' + JSON.stringify(domainWrites));
    }
    results[device] = {viewport, actions, closesOnEscape, editScoped: true, targetSwitched: true,
                       mergeRequiresConfirmation: true, archiveOpensEditor: true, triggerToggles: true, domainWrites};
  }
  return {edition: fixture.edition, results};
}


