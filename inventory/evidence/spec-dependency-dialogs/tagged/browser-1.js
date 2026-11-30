async page => {
  const fixture = {
  "edition": "tagged",
  "original_stores_used": false,
  "board_name": "Dependency audit Board",
  "cases": {
    "desktop": {
      "title": "Dependency audit source desktop",
      "spec": "d02821a3-283e-421b-b646-fee17708a150",
      "target_title": "Dependency audit prerequisite desktop",
      "target": "53bef26f-7f95-4e84-876c-cc981057c761",
      "initial": {
        "id": "d02821a3-283e-421b-b646-fee17708a150",
        "title": "Dependency audit source desktop",
        "status": "draft",
        "version": 1,
        "edition": 1
      },
      "target_initial": {
        "id": "53bef26f-7f95-4e84-876c-cc981057c761",
        "title": "Dependency audit prerequisite desktop",
        "status": "draft",
        "version": 1,
        "edition": 1
      }
    },
    "mobile": {
      "title": "Dependency audit source mobile",
      "spec": "5ae9c300-a726-4319-a4b9-81891ca25cc7",
      "target_title": "Dependency audit prerequisite mobile",
      "target": "b242cc06-0f19-4988-b438-d3e25f53b2d5",
      "initial": {
        "id": "5ae9c300-a726-4319-a4b9-81891ca25cc7",
        "title": "Dependency audit source mobile",
        "status": "draft",
        "version": 1,
        "edition": 1
      },
      "target_initial": {
        "id": "b242cc06-0f19-4988-b438-d3e25f53b2d5",
        "title": "Dependency audit prerequisite mobile",
        "status": "draft",
        "version": 1,
        "edition": 1
      }
    }
  },
  "board": "ef46b6a2-5c4a-4270-bbf6-15659590353e",
  "origin": "http://127.0.0.1:50508"
};
  const phase = 1;
  const only = 'mobile';
  const assert = (condition, message) => { if (!condition) throw new Error(message); };
  const button = (scope, name) => scope.getByRole('button', { name, exact: true });
  const wait = locator => locator.waitFor({ timeout: 20000 });
  const focus = async locator => {
    await wait(locator);
    await locator.evaluate(element => new Promise((resolve, reject) => {
      const end = Date.now() + 3000;
      function check() {
        if (document.activeElement === element) resolve();
        else if (Date.now() > end) reject(new Error('Focus did not reach ' + (element.getAttribute('aria-label') || element.textContent)));
        else requestAnimationFrame(check);
      }
      check();
    }));
  };
  const keys = async (...values) => { for (const key of values) await page.keyboard.press(key); };
  const tabTo = async locator => {
    const active = () => locator.evaluate(el => document.activeElement === el);
    for (let i = 0; i < 10; i++) {
      if (await active()) return true;
      await keys('Tab');
    }
    await locator.focus();
    await focus(locator);
    return false;
  };
  const capture = async (device, state) => page.screenshot({path: device + '-' + state + '.png', animations:'disabled'});
  const matches = (method, path) => r => new URL(r.url()).pathname === path && r.request().method() === method;
  assert(new URL(fixture.origin).hostname === '127.0.0.1' && !fixture.original_stores_used, 'Expected isolated loopback');
  await page.addInitScript(() => {
    localStorage.setItem('omniflow-theme', 'light');
    localStorage.setItem('okto.onboarding.completed.v1', 'true');
    localStorage.setItem('okto-pulse:metrics-opt-in-prompt-dismissed:1.1.0', new Date().toISOString());
    localStorage.setItem('okto.guided-help.progress.v1', JSON.stringify({
      schemaVersion:1, updatedAt:new Date().toISOString(), skippedAll:true,
      skippedAllAt:new Date().toISOString(), tours:{}
    }));
  });
  await page.emulateMedia({colorScheme:'light',reducedMotion:'reduce'});
  const results = {};
  for (const [device,width,height] of [['desktop',1440,960],['mobile',390,844]]) {
    if (only && only !== device) continue;
    const subject = fixture.cases[device];
    const path = '/api/v1/boards/'+fixture.board+'/specs/'+subject.spec+'/dependencies';
    await page.setViewportSize({width,height});
    await page.goto(fixture.origin+'/?accept_terms=1');
    const board = button(page,fixture.board_name);
    const show = button(page,'Show sidebar');
    await wait(board.or(show).first());
    if (await show.isVisible()) await show.press('Enter');
    await board.press('Enter');
    const hide = button(page,'Hide sidebar');
    if (device === 'mobile' && await hide.isVisible()) await hide.press('Enter');
    await button(page,'Specs').first().press('Enter');
    await page.getByRole('heading',{name:subject.title,exact:true}).click();
    const workspace = page.getByRole('dialog',{name:subject.title,exact:true});
    await workspace.getByRole('tab',{name:/^Dependencies/}).press('Enter');
    const panel = page.getByTestId('spec-dependencies-panel');
    await wait(panel);
    const add = button(panel,'Add dependency');
    const remove = button(panel,'Remove');
    const removing = page.getByRole('alertdialog',{name:'Remove dependency',exact:true});
    const openRemove = async () => {
      await wait(remove);
      await remove.click();
      await wait(removing);
      await focus(button(removing,'Close remove dependency dialog'));
      assert(await button(removing,'Remove dependency').isDisabled(),'Removal reason was optional');
      assert((await removing.textContent()).includes(subject.target_title),'Wrong removal target');
    };
    if (phase === 1) {
      const adding = page.getByRole('dialog',{name:'Add dependency',exact:true});
      await add.click();
      await focus(button(adding,'Close add dependency dialog'));
      await keys('Escape');
      await adding.waitFor({state:'hidden'});
      await focus(add);
      await add.click();
      await focus(button(adding,'Close add dependency dialog'));
      const search = adding.getByRole('searchbox',{name:'Search Specs'});
      await keys('Tab');
      await focus(search);
      await search.fill(subject.target_title);
      const radio = adding.getByRole('radio',{name:new RegExp(subject.target_title)});
      await wait(radio);
      const radio_reached_by_tab = await tabTo(radio);
      await keys('Space');
      assert(await radio.isChecked(),'Keyboard did not select the prerequisite');
      const save = button(adding,'Add dependency');
      const submit_reached_by_tab = await tabTo(save);
      await capture(device,'add');
      const [response] = await Promise.all([page.waitForResponse(matches('POST',path)),keys('Enter')]);
      assert(response.status() === 201,'Unexpected add status '+response.status());
      const request = response.request().postDataJSON();
      assert(request.prerequisite_spec_id === subject.target && request.expected_spec_version === subject.initial.version,'Wrong add authoring payload');
      await adding.waitFor({state:'hidden'});
      await wait(remove);
      await capture(device,'panel');
      await openRemove();
      await capture(device,'remove');
      await keys('Escape');
      await removing.waitFor({state:'hidden'});
      await focus(remove);
      results[device] = {add_status:response.status(),request,add_dialog_keyboard_focus:true,remove_dialog_keyboard_focus:true,cancel_restored_focus:true,radio_reached_by_tab,submit_reached_by_tab};
    } else {
      const item = fixture.after_restart[device].outgoing;
      await openRemove();
      const reason = removing.getByRole('textbox',{name:/^Removal reason/});
      const reason_reached_by_tab = await tabTo(reason);
      await reason.fill(fixture.reason);
      const confirm = button(removing,'Remove dependency');
      const confirm_reached_by_tab = await tabTo(confirm);
      const [response] = await Promise.all([page.waitForResponse(matches('DELETE',path+'/'+item.id)),keys('Enter')]);
      assert(response.status() === 200,'Unexpected remove status '+response.status());
      const request = response.request().postDataJSON();
      assert(request.expected_spec_version === fixture.after_restart[device].spec.version && request.reason === fixture.reason,'Wrong removal payload');
      await removing.waitFor({state:'hidden'});
      const heading = panel.getByRole('heading',{name:'Spec dependencies',exact:true});
      await focus(heading);
      await panel.getByLabel('Lifecycle').selectOption('removed');
      await wait(panel.getByText(fixture.reason,{exact:false}));
      await capture(device,'removed');
      results[device] = {remove_status:response.status(),request,dependency_id:item.id,remove_confirm_keyboard_focus:true,restored_panel_focus:true,removed_reason_visible:true,reason_reached_by_tab,confirm_reached_by_tab};
    }
  }
  return {edition:fixture.edition,phase,results};
}
