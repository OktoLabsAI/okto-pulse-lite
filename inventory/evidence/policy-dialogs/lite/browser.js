async page => {
  const fixture = {
  "edition": "lite",
  "origin": "http://127.0.0.1:52071",
  "original_stores_used": false,
  "global_board": "99c0909b-72a8-4ca6-bc4d-e33b02e615c7",
  "global_board_name": "Guideline retirement audit",
  "guideline": "5e934707-962d-4b6f-94a7-cd20636bd05b",
  "guideline_title": "Evidence retention guideline",
  "policy": {
    "skip": {
      "board_id": "4350e987-6a39-494a-98cf-bdfe0a8b1fc6",
      "subject_id": "63ab85b6-cc1d-42ea-8686-6d2ed19825d3",
      "guideline_id": "76119124-ede9-482a-92ff-1ab05a9cba36",
      "guideline_revision_id": "42833029-1132-4370-8d88-97295e90d1ec",
      "binding_id": "18538717-a32f-5da0-b534-b1da6bb69aa7"
    },
    "review": {
      "board_id": "dba19408-e59c-4af7-9df4-b0507969d1b9",
      "subject_id": "af307eaa-d54b-428b-ba81-34682ff33550",
      "guideline_id": "84f3e089-e2da-4a9b-b5b9-ae91fde2696d",
      "guideline_revision_id": "3c20a587-9aba-419c-91f2-56a819ab52a0",
      "binding_id": "c9c460f3-63a8-508c-ab35-114b40e7b42d",
      "waiver_id": "6895ea12-f90d-5afc-8411-945c8737c129",
      "evidence_refs": [
        {
          "source_type": "ideation",
          "source_id": "af307eaa-d54b-428b-ba81-34682ff33550",
          "source_version": 1,
          "content_hash": "52d677202aaf13b38db74366019028c62b30a6a01af04cfb9c7a3071ece3f7e6"
        }
      ],
      "misc_ids": {
        "07b66b82783b091513f9a17e34b648de8f1521fb516405310c3bacfead1eb5dc": "review.finding",
        "82629a4cc7a9497c3f5fd434e3ee3190b4a742e87672b599bb977f694c7eb2f9": "review.metric",
        "881ad36ab67dc467fb57df6119d7faaab87344722dc6e09e65c1e19a3fc7e445": "review.receipt",
        "d8e674ed-57b7-560b-9d9e-e0f150a5c329": "review.requested"
      }
    },
    "request": {
      "board_id": "ba33e2ac-635f-40a1-a15f-4931c77c8cd6",
      "subject_id": "7481c3bf-f1bb-4002-bb8e-931449f26890",
      "guideline_id": "b2416827-0ed3-48d2-a1bc-23e922b13d68",
      "guideline_revision_id": "b9eb0f78-b99c-4c1a-8188-1bea0f3f8fc8",
      "binding_id": "b2369db2-fb23-52d9-a241-bcc38b8ad9a2",
      "finding_id": "d2dbbffba65317930ff1be7c540308a31dbbd8ebb76d53fa96e04ad0481b3c53",
      "metric_result_id": "9940f08975dbff4c66678b775f27e409fdf4e6bde99231a24c52fc12e87166aa",
      "receipt_id": "ad2d49a39b2c745d783e70d256d8307eec875713b54898b37f005a4a8dac0332"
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
    await panel.getByRole('textbox',{name:'Search global guidelines',exact:true}).fill(fixture.guideline_title);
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
