async (page) => {
  const fixture = {
  "edition": "lite",
  "origin": "http://127.0.0.1:60821",
  "board": "fb14a01f-fe86-4153-9428-7f3b71b9d6f3",
  "board_title": "My Board",
  "subjects": {
    "desktop": {
      "spec": "Boundary editor desktop Spec",
      "spec_id": "021201cb-e93c-4248-9e15-797022c49c6c",
      "design": "Boundary editor architecture",
      "design_id": "8406d25a-de50-44f0-ae72-5e1a0415e058",
      "initial_version": 1,
      "unacknowledged_create_status": 409,
      "authoring_warning": "entity_without_diagram"
    },
    "mobile": {
      "spec": "Boundary editor mobile Spec",
      "spec_id": "be074bca-718e-4990-bc8b-c1adeb7b758c",
      "design": "Boundary editor architecture",
      "design_id": "49a18c38-92c2-4047-9ff7-05fb25e819c5",
      "initial_version": 1,
      "unacknowledged_create_status": 409,
      "authoring_warning": "entity_without_diagram"
    }
  },
  "initial_boundaries": [
    "Inside module, read only",
    "Keep event: ready"
  ],
  "expected_boundaries": [
    "Inside module, read only",
    "Public: read; write, only by owner"
  ],
  "original_stores_used": false,
  "packages": [
    {
      "sha256": "5d62f2b2aff4573d689edd648571c0065ff510a5bd32da40081ca0b876db1a13",
      "members": 1485,
      "filename": "okto_pulse_lite-0.4.3-py3-none-any.whl"
    }
  ]
};
  const root = new URL(fixture.origin);
  if (root.hostname !== '127.0.0.1' || root.protocol !== 'http:') throw new Error('Expected loopback');
  const result = [];
  const acceptedPaths = new Set(Object.values(fixture.subjects).map(s => '/api/v1/architecture/' + s.design_id));
  const patches = [];
  const unexpectedWrites = [];
  const errors = [];
  const check = (ok, message) => { if (!ok) throw new Error(message); };
  const button = (scope, name) => scope.getByRole('button', { name, exact: true });
  const controls = editor => editor.getByRole('textbox').evaluateAll(nodes => nodes.map(node => node.value));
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
  page.on('request', request => {
    const method = request.method();
    const url = new URL(request.url());
    if (url.origin !== fixture.origin || !url.pathname.startsWith('/api/v1/') ||
        ['GET', 'HEAD', 'OPTIONS'].includes(method)) return;
    if (method === 'PATCH' && acceptedPaths.has(url.pathname)) {
      patches.push({ path: url.pathname, body: request.postDataJSON() });
      return;
    }
    if (method === 'POST' && ['/api/v1/architecture/validate',
        '/api/v1/workspace-revisions/query', '/api/v1/boards/' + fixture.board + '/runtime/activate'].includes(url.pathname)) return;
    unexpectedWrites.push(method + ' ' + url.pathname);
  });
  page.on('pageerror', error => errors.push(error.message));
  for (const [device, width, height] of [['desktop', 1440, 960], ['mobile', 390, 844]]) {
    const subject = fixture.subjects[device];
    const path = '/api/v1/architecture/' + subject.design_id;
    await page.setViewportSize({width,height});
    await page.goto(fixture.origin + '/?accept_terms=1');
    const board = button(page, fixture.board_title);
    const show = button(page, 'Show sidebar');
    await board.or(show).first().waitFor();
    if (await show.isVisible()) await show.press('Enter');
    await board.press('Enter');
    const hide = button(page, 'Hide sidebar');
    if (width === 390 && await hide.isVisible()) await hide.press('Enter');
    await button(page, 'Specs').first().press('Enter');
    await page.getByRole('heading', {name:subject.spec,exact:true}).click();
    const dialog = page.getByRole('dialog', {name:subject.spec,exact:true});
    await dialog.getByRole('tab', {name:/^Resources/}).press('Enter');
    const architecture = dialog.getByRole('tab', {name:/^Architecture(?: \d+)?$/});
    await architecture.press('Enter');
    await button(dialog,subject.design).press('Enter');
    const edit = dialog.getByTitle('Edit entity', {exact:true});
    const section = button(dialog,'Entities');
    await edit.or(section).first().waitFor();
    if (!await edit.isVisible()) await section.press('Enter');
    await edit.press('Enter');
    const group = dialog.getByRole('group', {name:'Boundaries',exact:true});
    const add = button(group, 'Add boundary');
    await group.waitFor();
    const before = await controls(group);
    check(JSON.stringify(before)===JSON.stringify(fixture.initial_boundaries), 'The saved boundaries before editing differ');
    await add.press('Enter');
    const third = group.getByRole('textbox', {name:/^Boundary 3\b/});
    await third.waitFor();
    const blank = await third.getAttribute('aria-invalid') === 'true' &&
      await group.getByText('Enter a boundary or remove this item.', {exact:true}).isVisible();
    check(blank, 'Missing blank boundary validation');
    await third.focus();
    await page.keyboard.insertText(fixture.expected_boundaries[1]);
    check(await third.getAttribute('aria-invalid')==='false', 'Valid punctuation is marked invalid');
    await button(group,'Remove boundary 2').press('Enter');
    check(JSON.stringify(await controls(group))===JSON.stringify(fixture.expected_boundaries), 'Boundary row order or punctuation changed');
    const field = group.getByRole('textbox', {name:/^Boundary 2\b/});
    await field.scrollIntoViewIfNeeded();
    await field.focus();
    await page.evaluate(() => document.fonts.ready.then(() => true));
    await group.screenshot({path:device+'-boundaries.png',animations:'disabled',caret:'hide'});
    const box = await field.boundingBox();
    const horizontallyVisible = box && box.x>=0 && box.x+box.width<=width+1;
    const save = button(dialog,'Save');
    const metadata = button(dialog,'Architecture metadata');
    if (!await save.isVisible()) await metadata.press('Enter');
    await save.waitFor();
    await page.waitForFunction(button => !button.disabled, await save.elementHandle());
    const acknowledgement = dialog.getByRole('checkbox', {name:/I reviewed these architecture warnings/});
    await acknowledgement.waitFor();
    check(!await acknowledgement.isChecked(), 'Warnings were acknowledged without operator input');
    const writesBeforeAcknowledgement = patches.length;
    await save.press('Enter');
    await page.getByText('Review and acknowledge architecture warnings before saving.', {exact:true}).waitFor();
    check(patches.length===writesBeforeAcknowledgement, 'Unacknowledged save sent a domain write');
    await acknowledgement.press('Space');
    check(await acknowledgement.isChecked(), 'Space did not acknowledge the current architecture warnings');
    const response = page.waitForResponse(item => new URL(item.url()).pathname===path &&
      item.request().method()==='PATCH', {timeout:30000});
    await save.press('Enter');
    const reply = await response;
    check(reply.ok(), 'Boundary design save failed with HTTP ' + reply.status());
    const saved = await reply.json();
    check(saved.version===subject.initial_version+1 && JSON.stringify(saved.entities[0].boundaries)===
      JSON.stringify(fixture.expected_boundaries), 'The native API did not save the expected rows');
    result.push({device, viewport:[width,height], before, blank, horizontallyVisible,
      savedBoundaries:saved.entities[0].boundaries, savedVersion:saved.version, status:reply.status(),
      keyboardAcknowledgement:true, unacknowledgedSaveNoWrite:true});
  }
  check(patches.length===2 && patches.every(item => JSON.stringify(item.body.entities[0].boundaries) ===
    JSON.stringify(fixture.expected_boundaries) && item.body.architecture_warning_acknowledgement?.accepted===true &&
    item.body.architecture_warning_acknowledgement.warning_keys.length>0), 'Expected exactly two acknowledged architecture writes');
  check(!unexpectedWrites.length && !errors.length, JSON.stringify({unexpectedWrites,errors}));
  return {results:result, patches:patches.length, unexpectedWrites, errors};
}
