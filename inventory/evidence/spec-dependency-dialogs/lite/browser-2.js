async page => {
  const fixture = {
  "edition": "lite",
  "original_stores_used": false,
  "board_name": "Dependency audit Board",
  "cases": {
    "desktop": {
      "title": "Dependency audit source desktop",
      "spec": "5ecc25a9-6593-4b06-a9f3-d2c94444d986",
      "target_title": "Dependency audit prerequisite desktop",
      "target": "055e807d-d583-40c8-9503-ff0e61ea709e",
      "initial": {
        "id": "5ecc25a9-6593-4b06-a9f3-d2c94444d986",
        "title": "Dependency audit source desktop",
        "status": "draft",
        "version": 1,
        "edition": 1
      },
      "target_initial": {
        "id": "055e807d-d583-40c8-9503-ff0e61ea709e",
        "title": "Dependency audit prerequisite desktop",
        "status": "draft",
        "version": 1,
        "edition": 1
      }
    },
    "mobile": {
      "title": "Dependency audit source mobile",
      "spec": "34dc6f8b-4bc6-4ada-9103-3d6d479c3ab5",
      "target_title": "Dependency audit prerequisite mobile",
      "target": "59787451-badf-452f-b36a-fd624e311ff8",
      "initial": {
        "id": "34dc6f8b-4bc6-4ada-9103-3d6d479c3ab5",
        "title": "Dependency audit source mobile",
        "status": "draft",
        "version": 1,
        "edition": 1
      },
      "target_initial": {
        "id": "59787451-badf-452f-b36a-fd624e311ff8",
        "title": "Dependency audit prerequisite mobile",
        "status": "draft",
        "version": 1,
        "edition": 1
      }
    }
  },
  "board": "ff30698f-18c3-4634-8415-6418197f556e",
  "after_add": {
    "desktop": {
      "outgoing": {
        "id": "e7e0c248-b30d-4e47-8e92-dbe3e80b1d02",
        "dependent_spec_id": "5ecc25a9-6593-4b06-a9f3-d2c94444d986",
        "prerequisite_spec_id": "055e807d-d583-40c8-9503-ff0e61ea709e",
        "active": true,
        "created_at": "2026-11-30T18:07:42.753795Z",
        "created_by": "local-user",
        "created_by_type": "user",
        "created_by_name": "Owner",
        "satisfied": false,
        "resolved_on_create": false,
        "retrospective": false,
        "introduced_at_spec_version": 2,
        "source_status_on_create": "draft",
        "target_status_on_create": "draft",
        "target_version_on_create": 1,
        "removed_at_spec_version": null,
        "removed_at": null,
        "removed_by": null,
        "removed_by_type": null,
        "removed_by_name": null,
        "removal_reason": null,
        "source_title_on_create": "Dependency audit source desktop",
        "source_edition_on_create": 1,
        "direction": "depends_on",
        "related_spec": {
          "id": "055e807d-d583-40c8-9503-ff0e61ea709e",
          "title": "Dependency audit prerequisite desktop",
          "status": "draft",
          "edition": 1,
          "version": 1,
          "archived": false
        },
        "lineage": "cross_ideation",
        "capabilities": {
          "can_remove": true,
          "remove_reason_code": null,
          "can_navigate": true
        }
      },
      "incoming": {
        "id": "e7e0c248-b30d-4e47-8e92-dbe3e80b1d02",
        "dependent_spec_id": "5ecc25a9-6593-4b06-a9f3-d2c94444d986",
        "prerequisite_spec_id": "055e807d-d583-40c8-9503-ff0e61ea709e",
        "active": true,
        "created_at": "2026-11-30T18:07:42.753795Z",
        "created_by": "local-user",
        "created_by_type": "user",
        "created_by_name": "Owner",
        "satisfied": false,
        "resolved_on_create": false,
        "retrospective": false,
        "introduced_at_spec_version": 2,
        "source_status_on_create": "draft",
        "target_status_on_create": "draft",
        "target_version_on_create": 1,
        "removed_at_spec_version": null,
        "removed_at": null,
        "removed_by": null,
        "removed_by_type": null,
        "removed_by_name": null,
        "removal_reason": null,
        "source_title_on_create": "Dependency audit source desktop",
        "source_edition_on_create": 1,
        "direction": "required_by",
        "related_spec": {
          "id": "5ecc25a9-6593-4b06-a9f3-d2c94444d986",
          "title": "Dependency audit source desktop",
          "status": "draft",
          "edition": 1,
          "version": 2,
          "archived": false
        },
        "lineage": "cross_ideation",
        "capabilities": {
          "can_remove": false,
          "remove_reason_code": "incoming_dependency_read_only",
          "can_navigate": true
        }
      },
      "spec": {
        "id": "5ecc25a9-6593-4b06-a9f3-d2c94444d986",
        "title": "Dependency audit source desktop",
        "status": "draft",
        "version": 2,
        "edition": 1
      }
    },
    "mobile": {
      "outgoing": {
        "id": "1769ef0b-dafa-4ffa-9375-3c312b07e838",
        "dependent_spec_id": "34dc6f8b-4bc6-4ada-9103-3d6d479c3ab5",
        "prerequisite_spec_id": "59787451-badf-452f-b36a-fd624e311ff8",
        "active": true,
        "created_at": "2026-11-30T18:08:35.925743Z",
        "created_by": "local-user",
        "created_by_type": "user",
        "created_by_name": "Owner",
        "satisfied": false,
        "resolved_on_create": false,
        "retrospective": false,
        "introduced_at_spec_version": 2,
        "source_status_on_create": "draft",
        "target_status_on_create": "draft",
        "target_version_on_create": 1,
        "removed_at_spec_version": null,
        "removed_at": null,
        "removed_by": null,
        "removed_by_type": null,
        "removed_by_name": null,
        "removal_reason": null,
        "source_title_on_create": "Dependency audit source mobile",
        "source_edition_on_create": 1,
        "direction": "depends_on",
        "related_spec": {
          "id": "59787451-badf-452f-b36a-fd624e311ff8",
          "title": "Dependency audit prerequisite mobile",
          "status": "draft",
          "edition": 1,
          "version": 1,
          "archived": false
        },
        "lineage": "cross_ideation",
        "capabilities": {
          "can_remove": true,
          "remove_reason_code": null,
          "can_navigate": true
        }
      },
      "incoming": {
        "id": "1769ef0b-dafa-4ffa-9375-3c312b07e838",
        "dependent_spec_id": "34dc6f8b-4bc6-4ada-9103-3d6d479c3ab5",
        "prerequisite_spec_id": "59787451-badf-452f-b36a-fd624e311ff8",
        "active": true,
        "created_at": "2026-11-30T18:08:35.925743Z",
        "created_by": "local-user",
        "created_by_type": "user",
        "created_by_name": "Owner",
        "satisfied": false,
        "resolved_on_create": false,
        "retrospective": false,
        "introduced_at_spec_version": 2,
        "source_status_on_create": "draft",
        "target_status_on_create": "draft",
        "target_version_on_create": 1,
        "removed_at_spec_version": null,
        "removed_at": null,
        "removed_by": null,
        "removed_by_type": null,
        "removed_by_name": null,
        "removal_reason": null,
        "source_title_on_create": "Dependency audit source mobile",
        "source_edition_on_create": 1,
        "direction": "required_by",
        "related_spec": {
          "id": "34dc6f8b-4bc6-4ada-9103-3d6d479c3ab5",
          "title": "Dependency audit source mobile",
          "status": "draft",
          "edition": 1,
          "version": 2,
          "archived": false
        },
        "lineage": "cross_ideation",
        "capabilities": {
          "can_remove": false,
          "remove_reason_code": "incoming_dependency_read_only",
          "can_navigate": true
        }
      },
      "spec": {
        "id": "34dc6f8b-4bc6-4ada-9103-3d6d479c3ab5",
        "title": "Dependency audit source mobile",
        "status": "draft",
        "version": 2,
        "edition": 1
      }
    }
  },
  "after_restart": {
    "desktop": {
      "outgoing": {
        "id": "e7e0c248-b30d-4e47-8e92-dbe3e80b1d02",
        "dependent_spec_id": "5ecc25a9-6593-4b06-a9f3-d2c94444d986",
        "prerequisite_spec_id": "055e807d-d583-40c8-9503-ff0e61ea709e",
        "active": true,
        "created_at": "2026-11-30T18:07:42.753795Z",
        "created_by": "local-user",
        "created_by_type": "user",
        "created_by_name": "Owner",
        "satisfied": false,
        "resolved_on_create": false,
        "retrospective": false,
        "introduced_at_spec_version": 2,
        "source_status_on_create": "draft",
        "target_status_on_create": "draft",
        "target_version_on_create": 1,
        "removed_at_spec_version": null,
        "removed_at": null,
        "removed_by": null,
        "removed_by_type": null,
        "removed_by_name": null,
        "removal_reason": null,
        "source_title_on_create": "Dependency audit source desktop",
        "source_edition_on_create": 1,
        "direction": "depends_on",
        "related_spec": {
          "id": "055e807d-d583-40c8-9503-ff0e61ea709e",
          "title": "Dependency audit prerequisite desktop",
          "status": "draft",
          "edition": 1,
          "version": 1,
          "archived": false
        },
        "lineage": "cross_ideation",
        "capabilities": {
          "can_remove": true,
          "remove_reason_code": null,
          "can_navigate": true
        }
      },
      "incoming": {
        "id": "e7e0c248-b30d-4e47-8e92-dbe3e80b1d02",
        "dependent_spec_id": "5ecc25a9-6593-4b06-a9f3-d2c94444d986",
        "prerequisite_spec_id": "055e807d-d583-40c8-9503-ff0e61ea709e",
        "active": true,
        "created_at": "2026-11-30T18:07:42.753795Z",
        "created_by": "local-user",
        "created_by_type": "user",
        "created_by_name": "Owner",
        "satisfied": false,
        "resolved_on_create": false,
        "retrospective": false,
        "introduced_at_spec_version": 2,
        "source_status_on_create": "draft",
        "target_status_on_create": "draft",
        "target_version_on_create": 1,
        "removed_at_spec_version": null,
        "removed_at": null,
        "removed_by": null,
        "removed_by_type": null,
        "removed_by_name": null,
        "removal_reason": null,
        "source_title_on_create": "Dependency audit source desktop",
        "source_edition_on_create": 1,
        "direction": "required_by",
        "related_spec": {
          "id": "5ecc25a9-6593-4b06-a9f3-d2c94444d986",
          "title": "Dependency audit source desktop",
          "status": "draft",
          "edition": 1,
          "version": 2,
          "archived": false
        },
        "lineage": "cross_ideation",
        "capabilities": {
          "can_remove": false,
          "remove_reason_code": "incoming_dependency_read_only",
          "can_navigate": true
        }
      },
      "spec": {
        "id": "5ecc25a9-6593-4b06-a9f3-d2c94444d986",
        "title": "Dependency audit source desktop",
        "status": "draft",
        "version": 2,
        "edition": 1
      }
    },
    "mobile": {
      "outgoing": {
        "id": "1769ef0b-dafa-4ffa-9375-3c312b07e838",
        "dependent_spec_id": "34dc6f8b-4bc6-4ada-9103-3d6d479c3ab5",
        "prerequisite_spec_id": "59787451-badf-452f-b36a-fd624e311ff8",
        "active": true,
        "created_at": "2026-11-30T18:08:35.925743Z",
        "created_by": "local-user",
        "created_by_type": "user",
        "created_by_name": "Owner",
        "satisfied": false,
        "resolved_on_create": false,
        "retrospective": false,
        "introduced_at_spec_version": 2,
        "source_status_on_create": "draft",
        "target_status_on_create": "draft",
        "target_version_on_create": 1,
        "removed_at_spec_version": null,
        "removed_at": null,
        "removed_by": null,
        "removed_by_type": null,
        "removed_by_name": null,
        "removal_reason": null,
        "source_title_on_create": "Dependency audit source mobile",
        "source_edition_on_create": 1,
        "direction": "depends_on",
        "related_spec": {
          "id": "59787451-badf-452f-b36a-fd624e311ff8",
          "title": "Dependency audit prerequisite mobile",
          "status": "draft",
          "edition": 1,
          "version": 1,
          "archived": false
        },
        "lineage": "cross_ideation",
        "capabilities": {
          "can_remove": true,
          "remove_reason_code": null,
          "can_navigate": true
        }
      },
      "incoming": {
        "id": "1769ef0b-dafa-4ffa-9375-3c312b07e838",
        "dependent_spec_id": "34dc6f8b-4bc6-4ada-9103-3d6d479c3ab5",
        "prerequisite_spec_id": "59787451-badf-452f-b36a-fd624e311ff8",
        "active": true,
        "created_at": "2026-11-30T18:08:35.925743Z",
        "created_by": "local-user",
        "created_by_type": "user",
        "created_by_name": "Owner",
        "satisfied": false,
        "resolved_on_create": false,
        "retrospective": false,
        "introduced_at_spec_version": 2,
        "source_status_on_create": "draft",
        "target_status_on_create": "draft",
        "target_version_on_create": 1,
        "removed_at_spec_version": null,
        "removed_at": null,
        "removed_by": null,
        "removed_by_type": null,
        "removed_by_name": null,
        "removal_reason": null,
        "source_title_on_create": "Dependency audit source mobile",
        "source_edition_on_create": 1,
        "direction": "required_by",
        "related_spec": {
          "id": "34dc6f8b-4bc6-4ada-9103-3d6d479c3ab5",
          "title": "Dependency audit source mobile",
          "status": "draft",
          "edition": 1,
          "version": 2,
          "archived": false
        },
        "lineage": "cross_ideation",
        "capabilities": {
          "can_remove": false,
          "remove_reason_code": "incoming_dependency_read_only",
          "can_navigate": true
        }
      },
      "spec": {
        "id": "34dc6f8b-4bc6-4ada-9103-3d6d479c3ab5",
        "title": "Dependency audit source mobile",
        "status": "draft",
        "version": 2,
        "edition": 1
      }
    }
  },
  "origin": "http://127.0.0.1:51063",
  "reason": "The first draft no longer depends on this prerequisite."
};
  const phase = 2;
  const only = '';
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
