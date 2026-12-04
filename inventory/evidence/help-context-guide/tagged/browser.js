async page => {
  const fixture = {
  "origin": "http://127.0.0.1:62855",
  "edition": "tagged",
  "board": "4c53d524-a57e-45f5-aa9e-cc4840372dab",
  "board_name": "Retained help and context audit",
  "ideation_title": "Context evidence source",
  "refinement_title": "Submission guide evidence",
  "original_stores_used": false,
  "context_id": "2383093f-29c5-4eb5-afd2-d9b51ba1c1b8",
  "context_description": "Only synthetic context belongs in the refinement draft."
};
  const progressKey = 'okto.guided-help.progress.v1';
  const assert = (value, message) => { if (!value) throw new Error(message); };
  const button = (root,name) => root.getByRole('button',{name,exact:true});
  const wait = locator => locator.waitFor({timeout:12000});
  const writes = [];
  assert(new URL(fixture.origin).hostname === '127.0.0.1' && !fixture.original_stores_used, 'Isolated loopback required');
  page.setDefaultTimeout(12000);
  page.on('request',request => {
    const path = new URL(request.url());
    if (path.origin === fixture.origin && path.pathname.startsWith('/api/v1/') && !['GET','HEAD','OPTIONS'].includes(request.method())) {
      writes.push({method:request.method(),path:path.pathname});
    }
  });
  await page.addInitScript(({origin,progressKey}) => {
    if (location.origin !== origin) return;
    localStorage.setItem('omniflow-theme','light');
    localStorage.setItem('okto.onboarding.completed.v1','true');
    localStorage.setItem('okto-pulse:metrics-opt-in-prompt-dismissed:1.1.0',new Date().toISOString());
    if (sessionStorage.getItem('r5-guided-tour-replay') !== 'yes') {
      localStorage.setItem(progressKey, JSON.stringify({schemaVersion:1,skippedAll:true,tours:{}}));
    }
    window.auditClipboard = [];
    Object.defineProperty(navigator,'clipboard',{configurable:true,value:{
      writeText(text) { window.auditClipboard.push(text); return Promise.resolve(); }
    }});
  },{origin:fixture.origin,progressKey});
  await page.emulateMedia({colorScheme:'light',reducedMotion:'reduce'});
  await page.goto(fixture.origin+'/?accept_terms=1');

  async function load(guided, width) {
    await page.evaluate(({guided,progressKey}) => {
      sessionStorage.setItem('r5-guided-tour-replay',guided ? 'yes' : 'no');
      if (guided) localStorage.removeItem(progressKey);
    },{guided,progressKey});
    await page.goto(fixture.origin+'/?accept_terms=1');
    if (guided) return;
    const board = button(page,fixture.board_name);
    const show = button(page,'Show sidebar');
    await wait(board.or(show).first());
    if (await show.isVisible()) await show.click();
    await board.click();
    const hide = button(page,'Hide sidebar');
    if (width === 390 && await hide.isVisible()) await hide.click();
  }

  async function focusIs(locator) {
    return page.waitForFunction(el => document.activeElement === el,await locator.elementHandle(),{timeout:2500})
      .then(() => true, () => false);
  }

  async function openItem(stage, title, width) {
    await load(false,width);
    await button(page,stage).first().click();
    await page.getByText(title,{exact:true}).first().click();
  }

  async function capture(locator, device, state, width) {
    await wait(locator);
    const box = await locator.boundingBox();
    assert(box && box.x >= -1 && box.x+box.width <= width+1,'Dialog overflowed the viewport');
    await page.screenshot({path:device+'-'+state+'.png',animations:'disabled'});
    return [Math.round(box.width),Math.round(box.height)];
  }

  async function context(device,width) {
    await openItem('Ideations',fixture.ideation_title,width);
    const launcher = button(page,'Create Refinement');
    await launcher.click();
    const dialog = page.getByRole('dialog',{name:'Create Refinement',exact:true});
    const title = dialog.getByPlaceholder('What will this refinement focus on?',{exact:true});
    await wait(title);
    const initialFocus = await focusIs(title);
    const associatedLabel = await title.evaluate(element => Boolean(element.labels?.length));
    const submit = dialog.getByRole('button',{name:/^Create Refinement(?: \(\d+ items\))?$/});
    assert(await submit.isDisabled(),'Context selection accepted a missing title');
    await title.fill('Draft name for the cancellation test');
    const exclude = button(dialog,'Exclude Description');
    await exclude.click();
    await wait(button(dialog,'Include Description'));
    await button(dialog,'Include Description').click();
    await wait(exclude);
    await button(dialog,'Expand Description').click();
    await wait(dialog.getByText(fixture.context_description,{exact:true}));
    assert(await submit.isEnabled(),'Valid draft title did not enable creation');
    const size = await capture(dialog,device,'context-selector',width);
    await submit.focus();
    await page.keyboard.press('Tab');
    const tabStayedInside = await dialog.evaluate(element => element.contains(document.activeElement));
    await title.press('Escape');
    await dialog.waitFor({state:'hidden'});
    await wait(launcher);
    return {initialFocus,associatedLabel,tabStayedInside,focusReturned:await focusIs(launcher),cancelledWithEscape:true,descriptionRestored:true,size};
  }

  async function guide(device,width) {
    await openItem('Refinements',fixture.refinement_title,width);
    const section = button(page,'Code Evidence').or(page.getByRole('tab',{name:'Code Evidence',exact:true}));
    await section.first().click();
    const launcher = button(page,'Submission guide');
    await launcher.click();
    const dialog = page.getByRole('dialog',{name:'Submission guide',exact:true});
    await wait(dialog);
    const close = button(dialog,'Close submission guide');
    const initialFocus = await focusIs(close);
    const text = await dialog.innerText();
    const contract = fixture.edition === 'tagged' ? 'okto_pulse_submit_code_evidence' : 'POST /specs/{spec_id}/code-evidence-links';
    const reference = fixture.edition === 'tagged' ? 'okto-pulse://reference/code-traceability' : 'pulse-lite://guides/discovery';
    assert(text.includes(contract),'The native submission guide contract was absent');
    const size = await capture(dialog,device,'submission-guide',width);
    await button(dialog,'Copy agent workflow').click();
    const copied = await page.evaluate(() => window.auditClipboard);
    assert(copied.length === 1 && copied[0].includes(reference) && copied[0].includes(contract),'The copied guide did not match its installed contract');
    await close.press('Escape');
    await dialog.waitFor({state:'hidden'});
    await wait(launcher);
    return {initialFocus,focusReturned:await focusIs(launcher),cancelledWithEscape:true,copyMatched:true,size};
  }

  async function guided(device,width) {
    await load(true,width);
    const popover = page.getByTestId('guided-help-popover');
    const first = popover.getByRole('heading',{name:'Move across work areas',exact:true});
    await wait(first);
    const size = await capture(popover,device,'guided-help',width);
    await button(popover,'Next').click();
    await wait(popover.getByRole('heading',{name:'Refresh shared work',exact:true}));
    await button(popover,'Done').click();
    await first.waitFor({state:'hidden'});
    const storage = await page.evaluate(key => JSON.parse(localStorage.getItem(key)),progressKey);
    const steps = storage.tours['board.overview'].steps;
    assert(steps['board.navigation.tabs'].status === 'completed' && steps['board.refresh'].status === 'completed',
      'Both Board tour steps should be complete in browser storage');
    return {first:'Move across work areas',second:'Refresh shared work',persistedCompletion:true,size};
  }

  const results = {}, errors = [];
  for (const [device,width,height] of [['desktop',1440,960],['mobile',390,844]]) {
    await page.setViewportSize({width,height});
    results[device] = {viewport:[width,height]};
    for (const [name,run] of [['context',context],['guide',guide],['guided_help',guided]]) {
      try {
        results[device][name] = await run(device,width);
      } catch (error) {
        const current = await page.getByRole('dialog').evaluateAll(nodes => nodes.map(node => ({
          label:node.getAttribute('aria-label'), title:node.querySelector('h2')?.textContent?.trim(),
        })));
        errors.push({device,name,error:String(error),dialogs:current});
      }
    }
  }
  return {edition:fixture.edition,results,errors,writes};
}
