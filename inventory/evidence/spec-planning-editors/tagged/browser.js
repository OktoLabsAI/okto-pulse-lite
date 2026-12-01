async page => {
  const fixture = {
  "edition": "tagged",
  "origin": "http://127.0.0.1:59655",
  "board_name": "Spec planning authoring audit",
  "board": "dd0dd8db-0a03-4842-875f-7fe43d0dd7b4",
  "cases": {
    "desktop": {
      "title": "Spec planning editors desktop",
      "spec": "7ab98b3b-df63-4d5e-9eee-0adf93dfb277",
      "structure_path": "/boards/dd0dd8db-0a03-4842-875f-7fe43d0dd7b4/specs/7ab98b3b-df63-4d5e-9eee-0adf93dfb277/project-structure",
      "initial": {
        "spec_version": 1,
        "spec_status": "draft",
        "spec_edition": 1,
        "verification": null,
        "profile": null,
        "links": null,
        "structure_revision": 0,
        "authored": false,
        "nodes": []
      }
    },
    "mobile": {
      "title": "Spec planning editors mobile",
      "spec": "f0e35342-c668-44ff-b7f6-ed18ff3abe39",
      "structure_path": "/boards/dd0dd8db-0a03-4842-875f-7fe43d0dd7b4/specs/f0e35342-c668-44ff-b7f6-ed18ff3abe39/project-structure",
      "initial": {
        "spec_version": 1,
        "spec_status": "draft",
        "spec_edition": 1,
        "verification": null,
        "profile": null,
        "links": null,
        "structure_revision": 0,
        "authored": false,
        "nodes": []
      }
    }
  },
  "requirement_id": "fr_note_lookup",
  "criterion_id": "ac_note_match",
  "criterion": "The exact saved note is shown",
  "aspect": "Exact content after reopening",
  "node_name": "notes.py",
  "node_note": "Retrieve the note without changing its text.",
  "original_stores_used": false
};
  const assert = (confirmed, message) => { if (!confirmed) throw new Error(message); };
  const button = (scope, name) => scope.getByRole('button',{name,exact:true});
  const tab = (scope, name) => scope.getByRole('tab',{name,exact:typeof name === 'string'});
  const wait = locator => locator.waitFor({timeout:16000});
  const results = {};
  page.setDefaultTimeout(12000);
  assert(new URL(fixture.origin).hostname === '127.0.0.1' && !fixture.original_stores_used, 'Expected isolated loopback fixture');
  await page.addInitScript(() => {
    localStorage.setItem('omniflow-theme','light');
    localStorage.setItem('okto.onboarding.completed.v1','true');
    localStorage.setItem('okto-pulse:metrics-opt-in-prompt-dismissed:1.1.0',new Date().toISOString());
    localStorage.setItem('okto.guided-help.progress.v1',JSON.stringify({schemaVersion:1,skippedAll:true,tours:{}}));
  });
  await page.emulateMedia({colorScheme:'light', reducedMotion:'reduce'});
  async function reopen(subject, width) {
    await page.goto(fixture.origin+'/?accept_terms=1');
    const board = button(page,fixture.board_name);
    const show = button(page,'Show sidebar');
    await wait(board.or(show).first());
    if (await show.isVisible()) await show.press('Enter');
    await board.press('Enter');
    const hide = button(page,'Hide sidebar');
    if (width === 390 && await hide.isVisible()) await hide.press('Enter');
    await button(page,'Specs').first().press('Enter');
    await page.getByRole('heading',{name:subject.title,exact:true}).click({timeout:16000});
    const modal = page.getByRole('dialog',{name:subject.title,exact:true});
    await wait(modal);
    return modal;
  }
  async function spec(id) {
    const response = await page.request.get(fixture.origin+'/api/v1/specs/'+id);
    assert(response.ok(),'Spec readback failed with HTTP '+response.status());
    return response.json();
  }
  async function save(control, path) {
    const [response] = await Promise.all([
      page.waitForResponse(r => r.request().method() === 'PATCH' && new URL(r.url()).pathname === path,{timeout:16000}),
      control.and(page.locator('button:enabled')).press('Enter'),
    ]);
    const body = await response.json();
    assert(response.status() === 200 && body.success !== false, 'Save refused for '+path+' HTTP '+response.status()+' '+JSON.stringify(body));
    return {path,status:response.status(),request:response.request().postDataJSON()};
  }
  async function capture(anchor, device, field) {
    await anchor.scrollIntoViewIfNeeded();
    await page.screenshot({path:device+'-'+field+'.png',animations:'disabled'});
  }
  for (const [device,width,height] of [['desktop',1440,960],['mobile',390,844]]) {
    const subject = fixture.cases[device];
    const structured = '/api/v1/specs/'+subject.spec+'/structured-entities';
    const initial = subject.initial.spec_version;
    await page.setViewportSize({width,height});
    let modal = await reopen(subject,width);
    await tab(modal,/^Project Structure/).press('Enter');
    const project = modal.getByTestId('project-structure-tab');
    await wait(project);
    const beforeProject = await spec(subject.spec);
    let node;
    if (beforeProject.version >= initial + 1 && await project.getByRole('tree').getByText(fixture.node_name,{exact:true}).isVisible()) {
      node = {path:'/api/v1'+subject.structure_path,status:200,replayed_from_previous_browser_attempt:true};
    } else {
      assert(beforeProject.version === initial,'Wrong Spec revision before project node save');
      await button(project.getByRole('group',{name:'Project structure mode'}),'Edit').press('Enter');
      await button(project,'Add root').click({timeout:16000});
      const form = project.getByRole('form',{name:'Create project node'});
      await wait(form);
      const name = form.getByRole('textbox',{name:'Name',exact:true});
      assert(await name.evaluate(el => document.activeElement === el),'Project node Name did not receive focus');
      await name.fill(fixture.node_name);
      await form.getByRole('combobox',{name:'Type',exact:true}).selectOption('file');
      await form.getByRole('combobox',{name:'Classification',exact:true}).selectOption('as_is');
      await form.getByRole('combobox',{name:'Delivery state',exact:true}).selectOption('existing');
      await form.getByRole('textbox',{name:/^Note \/ Description/}).fill(fixture.node_note);
      const saveNode = button(form,'Save');
      await capture(saveNode,device,'project-node');
      node = await save(saveNode,'/api/v1'+subject.structure_path);
      await form.waitFor({state:'hidden',timeout:16000});
      await wait(project.getByRole('tree').getByText(fixture.node_name,{exact:true}));
    }
    const afterNode = node.replayed_from_previous_browser_attempt ? initial + 1 : (await spec(subject.spec)).version;

    const ac = async () => {
      const groups = tab(modal,'Tests & Verifications');
      if (await groups.count()) await groups.press('Enter');
      await tab(modal,/^AC(?: \d+)?$/).press('Enter');
    };
    modal = await reopen(subject,width);
    await ac();
    const beforeCriterion = await spec(subject.spec);
    const existingCriterion = beforeCriterion.acceptance_criteria.find(item => item.id === fixture.criterion_id);
    let criterion;
    if (beforeCriterion.version === initial + 2 && existingCriterion.verification_profile === 'functional' && existingCriterion.requirement_links.some(link => link.requirement_id === fixture.requirement_id && link.aspect === fixture.aspect)) {
      criterion = {path:structured+'/acceptance_criterion/'+fixture.criterion_id,status:200,replayed_from_previous_browser_attempt:true};
    } else {
      assert(beforeCriterion.version === initial + 1,'Wrong Spec revision before criterion save');
      const card = modal.locator('[data-readiness-ref="ac:'+fixture.criterion_id+'"]');
      await wait(card);
      await card.locator('[data-readiness-expand]').click({timeout:12000});
      const verification = card.getByRole('region',{name:'AC verification'});
      await button(verification,'Edit verification '+fixture.criterion_id).click({timeout:16000});
      const profile = verification.getByRole('combobox',{name:'Verification profile'});
      await wait(profile);
      await profile.selectOption('functional');
      await verification.getByRole('combobox',{name:'Requirement to link'}).selectOption(JSON.stringify(['functional_requirement',fixture.requirement_id]));
      await button(verification,'Add link').press('Enter');
      await verification.getByRole('textbox',{name:'Covered aspect 1'}).fill(fixture.aspect);
      const saveCriterion = button(verification,'Save verification plan');
      await capture(saveCriterion,device,'criterion');
      criterion = await save(saveCriterion,structured+'/acceptance_criterion/'+fixture.criterion_id);
    }
    const afterCriterion = await spec(subject.spec);

    modal = await reopen(subject,width);
    await ac();
    await button(modal,'Review requirement qualification').click({timeout:12000});
    await button(modal,'Edit qualification '+fixture.requirement_id).and(modal.locator('button:enabled')).click({timeout:16000});
    const qualification = modal.getByRole('combobox',{name:'Qualification mode'});
    await wait(qualification);
    assert(await qualification.inputValue() === 'explicit','Expected the explicit qualification mode');
    const fields = qualification.locator('xpath=ancestor::fieldset[1]');
    const functional = fields.getByRole('checkbox',{name:'functional',exact:true});
    await functional.focus();
    if (!await functional.isChecked()) await page.keyboard.press('Space');
    const profileSelectedWithSpace = await functional.isChecked();
    if (!profileSelectedWithSpace) await functional.check({timeout:10000});
    assert(await functional.isChecked(),'Functional profile was not selected');
    const saveQualification = button(fields,'Save qualification');
    await capture(saveQualification,device,'qualification');
    const qualified = await save(saveQualification,structured+'/functional_requirement/'+fixture.requirement_id);
    const afterQualification = await spec(subject.spec);
    const versions = [initial,afterNode,afterCriterion.version,afterQualification.version];
    assert(versions.join() === [initial,initial+1,initial+2,initial+3].join(),'Unexpected Spec versions '+versions.join());
    results[device] = {viewport:[width,height], versions, node, criterion, qualification:qualified, node_name_received_focus:true, profile_selected_with_space:profileSelectedWithSpace};
  }
  return {edition:fixture.edition, results};
}
