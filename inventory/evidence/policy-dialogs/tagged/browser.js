async page => {
  const fixture = {
  "edition": "tagged",
  "origin": "http://127.0.0.1:52144",
  "original_stores_used": false,
  "global_board": "bb269d88-df33-4425-a45b-f99e9f9313db",
  "global_board_name": "Guideline retirement audit",
  "guideline": "5be32aec-2c9e-4fbf-9f9c-a7df7a8422b3",
  "guideline_title": "Evidence retention guideline",
  "policy": {
    "skip": {
      "board_id": "32bd38af-11e4-458e-99c0-ba4423931d03",
      "subject_id": "b9fbcc9e-440b-4db1-bc2e-677941a02209",
      "guideline_id": "159f5a0f-3520-49e8-89cf-cded224db6b0",
      "guideline_revision_id": "cfc08b3e-ac1e-40a9-9723-34607d83d46c",
      "binding_id": "f91c1e1e-76f1-563c-a206-fd47d8e9f6b7"
    },
    "review": {
      "board_id": "65233f7f-3ca7-4b4e-860a-074f36960a15",
      "subject_id": "d0894ec4-ae5e-49f4-a32e-e7bd4994c1e9",
      "guideline_id": "4c91a0c1-b92f-49a3-b0ba-0881bc815141",
      "guideline_revision_id": "c4dfac76-cb3b-4176-a48f-3747b7483ac9",
      "binding_id": "1e373943-1b4c-5c01-b71e-7dcb1da72a9f",
      "waiver_id": "26d0173d-ec5a-588d-a381-0002e8cb1cbe",
      "evidence_refs": [
        {
          "source_type": "ideation",
          "source_id": "d0894ec4-ae5e-49f4-a32e-e7bd4994c1e9",
          "source_version": 1,
          "content_hash": "c4c878ca85b999a9fe53da619831e73c486740be3e363e1eba67f79962064074"
        }
      ],
      "misc_ids": {
        "f1c006a6f1dfaf9b92dac32c752dd68318dc480ce6bfa32548cfe3465f881b23": "review.finding",
        "8fc799f967948600b36398e8263670928ce7994e17a3e498e1f3a6cf34e6e2c4": "review.metric",
        "8ead5ed1e5bb3e037af3391af8f48c1e65bccf63bc7cee527b0b60f704d44834": "review.receipt",
        "07bf1955-1e50-5fcd-8bf7-7c9432b6f739": "review.requested"
      }
    },
    "request": {
      "board_id": "48ba1872-c345-405a-8b1e-1eeff4ac0104",
      "subject_id": "3b304793-2c1a-4817-8140-4aafc14cc319",
      "guideline_id": "6b9d2a70-7ae2-401f-b80e-0c0291148e57",
      "guideline_revision_id": "e6fa01ab-e60f-4a96-8f42-93885e72bd20",
      "binding_id": "977a1844-5288-50f0-b385-737737150b28",
      "finding_id": "46fee5d8fbe5c8668bcfaf671191aae0f6ce80315f8b2c30c250ab3994aa8719",
      "metric_result_id": "234e49674cf2967943acc97f2f0f1bd15986e442d61f2a21e8478ec960b4074b",
      "receipt_id": "8de34e73f0e12d3e181ea4f2a6b1bbdc09b25ee45b3f2b7bf4ca86f84e00b028"
    }
  }
};
  const assert = (condition,message) => { if (!condition) throw new Error(message); };
  const button = (scope,name) => scope.getByRole('button',{name,exact:typeof name === 'string'});
  const tab = (scope,name) => scope.getByRole('tab',{name,exact:typeof name === 'string'});
  const wait = element => element.waitFor({timeout:12000});
  const writes = [];
  assert(new URL(fixture.origin).hostname === '127.0.0.1' && !fixture.original_stores_used,'Expected isolated loopback');
  page.setDefaultTimeout(12000);
  page.on('request',request => {
    const url = new URL(request.url());
    if (url.origin === fixture.origin && url.pathname.startsWith('/api/v1/') && !['GET','HEAD','OPTIONS'].includes(request.method())) {
      writes.push({method:request.method(),path:url.pathname});
    }
  });
  await page.addInitScript(() => {
    localStorage.setItem('omniflow-theme','light');
    localStorage.setItem('okto.onboarding.completed.v1','true');
    localStorage.setItem('okto-pulse:metrics-opt-in-prompt-dismissed:1.1.0',new Date().toISOString());
    localStorage.setItem('okto.guided-help.progress.v1',JSON.stringify({schemaVersion:1,skippedAll:true,tours:{}}));
  });
  await page.emulateMedia({colorScheme:'light',reducedMotion:'reduce'});
  async function board(name,width) {
    await page.goto(fixture.origin+'/?accept_terms=1');
    const listItem = button(page,name);
    const show = button(page,'Show sidebar');
    await wait(listItem.or(show).first());
    if (await show.isVisible()) await show.click();
    await listItem.click();
    const header = page.getByRole('banner').filter({has:page.getByRole('img',{name:'Okto Pulse',exact:true})});
    await wait(header.getByText('/ '+name,{exact:true}));
    const hide = button(header,'Hide sidebar');
    if (width === 390 && await hide.isVisible()) await hide.click();
    return header;
  }
  async function guidelines(name,width) {
    const header = await board(name,width);
    await header.getByRole('button').filter({has:page.locator('svg.lucide-menu')}).click();
    await page.getByTestId('menu-guidelines').click();
    const panel = page.locator('[role="dialog"][aria-labelledby="guidelines-panel-title"]');
    await wait(panel);
    return panel;
  }
  async function compliance(name,width) {
    await board(name,width);
    await button(page,'Ideations').first().click();
    await page.getByText('Ports and adapters',{exact:true}).first().click();
    await tab(page,'Evaluation').first().click();
    await tab(page,'Policy Compliance').click();
    const audit = page.locator('summary').filter({hasText:'Technical audit'}).first();
    if (!await audit.locator('xpath=..').getAttribute('open').then(value=>value!==null)) await audit.click();
  }
  async function capture(dialog,device,label,width) {
    const box = await dialog.boundingBox();
    assert(box && box.x>=-1 && box.x+box.width<=width+1,'Dialog overflowed viewport');
    await page.screenshot({path:device+'-'+label+'.png',animations:'disabled'});
    return [Math.round(box.width),Math.round(box.height)];
  }
  async function cancel(dialog,control) {
    await control.click();
    await dialog.waitFor({state:'hidden'});
    return true;
  }
  async function reasonFlow(name,dialog,submit,cancelButton,device,width,field=/^Reason/) {
    await wait(dialog);
    const reason = dialog.getByRole('textbox',{name:field}).first();
    const apply = button(dialog,submit);
    assert(await apply.isDisabled(),'Empty reason unexpectedly permits a write in '+name);
    await reason.fill('Fixture reasoning for the controlled cancellation.');
    const controlsPermitReason = await apply.isEnabled();
    const size = await capture(dialog,device,name,width);
    return {cancelled:await cancel(dialog,button(dialog,cancelButton)),controlsPermitReason,size};
  }

  async function retirement(device,width) {
    const panel = await guidelines(fixture.global_board_name,width);
    await button(panel,/^Global Catalog/).click();
    await panel.getByPlaceholder('Search...', {exact:true}).fill(fixture.guideline_title);
    const heading = panel.getByRole('heading',{name:fixture.guideline_title,exact:true});
    await heading.waitFor({state:'attached'});
    const catalogTitleWidth = await heading.evaluate(element=>Math.round(element.getBoundingClientRect().width));
    const edit = button(panel,'Edit guideline').and(page.locator(':visible'));
    await edit.first().click();
    const trigger = button(page,'Retire guideline').and(page.locator('button:enabled'));
    await trigger.click();
    const dialog = page.getByRole('alertdialog',{name:'Retire guideline',exact:true});
    const result = await reasonFlow('guideline-retirement',dialog,'Confirm retirement','Keep active',device,width);
    assert(result.controlsPermitReason,'A valid retirement reason did not enable confirmation');
    return {...result,catalogTitleWidth};
  }

  async function review(device,width) {
    const panel = await guidelines('Policy audit review',width);
    await button(panel,/^Waivers/).click();
    await button(panel,'Approve').first().click();
    const dialog = page.getByRole('dialog',{name:'Approve semantic metric waiver',exact:true});
    return reasonFlow('waiver-review',dialog,'Approve waiver','Cancel',device,width,/(?:Reason|Review justification)/i);
  }

  async function request(device,width) {
    await compliance('Policy audit request',width);
    const launcher = button(page,'Request metric waiver');
    const findings = button(page,/^Pinpoint metric findings/).first();
    await wait(findings);
    if (await findings.getAttribute('aria-expanded') === 'false') await findings.click();
    await launcher.first().click();
    const dialog = page.getByRole('dialog',{name:'Request semantic metric waiver',exact:true});
    const result = await reasonFlow('waiver-request',dialog,'Request waiver','Cancel',device,width,/^Justification/);
    assert(result.controlsPermitReason,'A valid waiver justification did not enable requesting');
    return result;
  }

  async function skip(device,width) {
    await compliance('Policy audit request',width);
    for (const name of [/^Guideline bindings/,/^Effective bindings/,/^Human skips/,/^Applicable guidelines/]) {
      if (await button(page,'Skip this binding').first().isVisible()) break;
      const disclosure = button(page,name).first();
      if (await disclosure.isVisible() && await disclosure.getAttribute('aria-expanded') === 'false') await disclosure.click();
    }
    await button(page,'Skip this binding').first().click();
    const dialog = page.getByRole('dialog',{name:'Skip guideline binding',exact:true});
    const result = await reasonFlow('binding-skip',dialog,'Create skip','Cancel',device,width);
    assert(result.controlsPermitReason,'A valid skip reason did not enable the control');
    return result;
  }

  const results = {}, errors = [];
  for (const [device,width,height] of [['desktop',1440,960],['mobile',390,844]]) {
    await page.setViewportSize({width,height});
    results[device] = {viewport:[width,height]};
    for (const [name,run] of [['retirement',retirement],['review',review],['request',request],['skip',skip]]) {
      try { results[device][name] = await run(device,width); }
      catch (error) {
        const current = await page.getByRole('dialog').or(page.getByRole('alertdialog')).evaluateAll(nodes => nodes.map(node => ({
          label:node.getAttribute('aria-label'),heading:node.querySelector('h2,h3,h4')?.textContent?.trim(),
        })));
        errors.push({device,name,error:String(error),dialogs:current});
      }
    }
  }
  return {edition:fixture.edition,results,errors,writes};
}
