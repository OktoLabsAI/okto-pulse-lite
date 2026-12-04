async (page) => {
  const fixture = {
  "edition": "tagged",
  "origin": "http://127.0.0.1:60317",
  "board": {
    "id": "0b315ec8-f0e7-46f1-a60f-0178151e3784",
    "title": "My Board"
  },
  "packages": [
    {
      "sha256": "44f658c99a8eb65a4b4bfc7e42825dede1512e45f628fe69d59c6f884d161f8f",
      "members": 948,
      "filename": "okto_pulse_core-0.4.3-py3-none-any.whl"
    },
    {
      "sha256": "0cf342a47892414ee2956aed86d0a9c778c04d2168e13e05f9512ee159a97df2",
      "members": 432,
      "filename": "okto_pulse-0.4.3-py3-none-any.whl"
    }
  ],
  "cases": {
    "desktop": {
      "id": "0c68c389-d382-5cf9-9870-267ae7dcef41",
      "title": "Execution report desktop Task",
      "card_path": "/cards/0c68c389-d382-5cf9-9870-267ae7dcef41"
    },
    "mobile": {
      "id": "c841e8e7-5f5e-5dab-849d-e79eb9038f58",
      "title": "Execution report mobile Task",
      "card_path": "/cards/c841e8e7-5f5e-5dab-849d-e79eb9038f58"
    },
    "linked": {
      "id": "905fa784-6dbe-5af7-9e52-ca32fde7bf0e",
      "title": "Execution report linked Task",
      "card_path": "/cards/905fa784-6dbe-5af7-9e52-ca32fde7bf0e"
    }
  },
  "synthetic_impact_path": "src/completion.py",
  "unlinked_creation_status": 400,
  "legacy_link_fixture": true,
  "original_stores_used": false
};
  const origin = new URL(fixture.origin);
  if (origin.hostname !== '127.0.0.1' || origin.protocol !== 'http:') throw new Error('Expected loopback');
  const observed = [], errors = [], writes = [];
  const check = (value, message) => { if (!value) throw new Error(message); };
  const button = (scope, name) => scope.getByRole('button', {name,exact: true});
  const knownMoves = new Set(Object.values(fixture.cases).map(item => '/api/v1' + item.card_path + '/move'));
  await page.addInitScript(() => {
    localStorage.setItem('omniflow-theme', 'light');
    localStorage.setItem('okto.onboarding.completed.v1', 'true');
    localStorage.setItem('okto-pulse:metrics-opt-in-prompt-dismissed:1.1.0', new Date().toISOString());
    localStorage.setItem('okto.guided-help.progress.v1', JSON.stringify({
      schemaVersion: 1, updatedAt: new Date().toISOString(),
      skippedAll: true, skippedAllAt: new Date().toISOString(), tours: {},
    }));
  });
  await page.emulateMedia({colorScheme:'light',reducedMotion:'reduce'});
  page.on('request', request => {
    const path = new URL(request.url()).pathname;
    if (new URL(request.url()).origin===fixture.origin && path.startsWith('/api/v1/') &&
        !['GET','HEAD','OPTIONS'].includes(request.method()) &&
        !['/api/v1/workspace-revisions/query','/api/v1/boards/'+fixture.board.id+'/runtime/activate'].includes(path)) {
      writes.push({path,method:request.method()});
    }
  });
  page.on('pageerror', error => errors.push(error.message));
  async function open(caseId, width, height) {
    const subject = fixture.cases[caseId];
    await page.setViewportSize({ width,height });
    await page.goto(fixture.origin+'/?accept_terms=1');
    const board = button(page,fixture.board.title), show = button(page,'Show sidebar');
    await board.or(show).first().waitFor();
    if (await show.isVisible()) await show.press('Enter');
    await board.press('Enter');
    const hide = button(page,'Hide sidebar');
    if (width===390 && await hide.isVisible()) await hide.press('Enter');
    await button(page,'Tasks').first().press('Enter');
    await page.getByText(subject.title,{exact:true}).first().click();
    const dialog = page.locator('.modal-content').filter({
      has: page.getByRole('heading', { level: 2, name: subject.title, exact: true }),
    });
    const status = dialog.getByRole('combobox',{name:'Card status',exact:true});
    await status.waitFor();
    await page.waitForFunction(node => !node.disabled && Array.from(node.options).some(option => option.value==='validation'),
      await status.elementHandle());
    await status.selectOption('validation');
    return {subject,dialog,status};
  }
  for (const [device,width,height] of [['desktop',1440,960],['mobile',390,844]]) {
    const {subject,dialog,status} = await open(device,width,height);
    const heading = dialog.getByRole('heading',{name:'Execution Report Required',exact:true});
    await heading.waitFor();
    const prompt = heading.locator('..');
    const text = 'Implemented the disposable fixture and reviewed the local completion record.';
    const commentary = prompt.getByPlaceholder(/## Implementation Summary/);
    const completeness = prompt.getByPlaceholder('Justify the completeness score...');
    const drift = prompt.getByPlaceholder('Justify the drift score...');
    await commentary.fill(text);
    await completeness.fill('All fixture checks were exercised.');
    await drift.fill('Changes stayed within disposable fixture scope.');
    const submit = prompt.getByRole('button',{name:/^Complete & Move to Validation$/});
    const move = item => new URL(item.url()).pathname === '/api/v1' + subject.card_path + '/move' &&
      item.request().method()==='POST';
    let response = page.waitForResponse(move,{timeout:30000});
    await submit.press('Enter');
    const refused = await response;
    const blocked = await refused.json();
    check(refused.status()===409 && blocked.detail.code==='impact_evidence_required','Impact refusal differs: '+JSON.stringify(blocked));
    await prompt.getByTestId('impact-evidence-gate-error').waitFor();
    const draftRetained = await commentary.inputValue() === text &&
      await completeness.inputValue() === 'All fixture checks were exercised.' &&
      await drift.inputValue() === 'Changes stayed within disposable fixture scope.';
    check(draftRetained && await status.inputValue()==='in_progress','Impact refusal discarded the report or moved the Card');
    const editor = prompt.getByTestId('impact-evidence-editor');
    await editor.locator('summary').press('Enter');
    const add = editor.getByTestId('impact-add-file');
    await add.press('Enter');
    const path = editor.getByRole('textbox',{name:'file 0 path',exact:true});
    await path.focus();
    await page.keyboard.insertText(fixture.synthetic_impact_path);
    check(await editor.getByTestId('impact-evidence-row-count').textContent()==='1','Wrong impact row count');
    const box = await path.boundingBox();
    const visible = box && box.x>=0 && box.x+box.width<=width+1;
    await page.evaluate(() => document.fonts.ready.then(() => true));
    await editor.screenshot({path:device+'-impact-editor.png',animations:'disabled',caret:'hide'});
    response = page.waitForResponse(move,{timeout:30000});
    await submit.press('Enter');
    const saved = await response;
    check(saved.ok(),'Report retry failed: '+await saved.text());
    const item = await saved.json();
    check(item.status==='validation' && item.conclusions.length===1 &&
      item.conclusions[0].impact_evidence.files[0].path===fixture.synthetic_impact_path,
      'The valid report was not stored exactly once');
    await heading.waitFor({state:'hidden'});
    observed.push({device,viewport:[width,height],refused:refused.status(),gate:blocked.detail.code,
      draftRetained,saved:saved.status(),state:item.status,impactVisible:visible,impactRows:1});
  }
  const {dialog} = await open('linked',1440,960);
  const delivery = dialog.getByRole('form',{name:'Delivery report',exact:true});
  await delivery.waitFor();
  const legacyControlsAbsent = await dialog.getByText('Execution Report Required',{exact:true}).count()===0 &&
    await dialog.getByText('Seal recorded evidence with this report',{exact:true}).count()===0;
  check(legacyControlsAbsent,'Linked Card exposed the legacy conclusion form');
  check(!errors.length,'Browser errors: '+errors.join(', '));
  const moves=writes.filter(item => knownMoves.has(item.path)&&item.method==='POST');
  const otherWrites=writes.filter(item => !moves.includes(item));
  check(moves.length===4 && !otherWrites.length,JSON.stringify({writes,otherWrites}));
  return {observed,linkedPrimaryAction:'Delivery report',legacyControlsAbsent,moveRequests:moves.length,otherWrites,errors};
}
