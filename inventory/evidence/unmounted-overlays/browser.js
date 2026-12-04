async page => {
  const origins = {
  "baseline": "http://127.0.0.1:61978",
  "lite": "http://127.0.0.1:61979"
};
  const assert = (condition,message) => { if (!condition) throw new Error(message); };
  const button = (scope,name) => scope.getByRole('button',{name,exact:true});
  const calls = [], unexpected = [], pageErrors = [];
  const board = 'fixture-board';
  const route = '/api/v1/boards/'+board+'/shares';
  for (const origin of Object.values(origins)) {
    assert(/^http:\/\/127\.0\.0\.1:\d+$/.test(origin),'Expected isolated loopback');
  }
  page.on('pageerror',error => pageErrors.push(error.message));
  await page.route('**/api/v1/**',async requestRoute => {
    const request = requestRoute.request();
    const url = new URL(request.url());
    const method = request.method();
    const validOrigin = Object.values(origins).includes(url.origin);
    if (validOrigin && method === 'GET' && url.pathname === '/api/v1/me/permissions' && url.searchParams.get('board_id') === board) {
      calls.push({origin:url.origin,path:url.pathname,method});
      await requestRoute.fulfill({json:{board_id:board,preset_name:'fixture',owner_review_required:false,review_reason:null,
        flags:{board:{share:{read:true,create:true,edit:true,revoke:true}},guidelines:{read:true,waiver:{request:true}}}}});
    } else if (validOrigin && method === 'GET' && url.pathname === route) {
      calls.push({origin:url.origin,path:url.pathname,method});
      await requestRoute.fulfill({json:[{id:'fixture-share',board_id:board,user_id:'fixture-reader',realm_id:'fixture',
        permission:'viewer',shared_by:'fixture-owner',created_at:'2026-11-30T00:00:00Z'}]});
    } else {
      unexpected.push({origin:url.origin,path:url.pathname,method});
      await requestRoute.abort();
    }
  });
  await page.emulateMedia({colorScheme:'light',reducedMotion:'reduce'});
  page.setDefaultTimeout(12000);
  const observations = {};
  for (const [edition,origin] of Object.entries(origins)) {
    observations[edition] = {};
    for (const [device,width,height] of [['desktop',1440,960],['mobile',390,844]]) {
      await page.setViewportSize({width,height});
      await page.goto(origin);
      const slot = await page.locator('main').getAttribute('data-standalone-share');
      assert(slot === 'false','Standalone unexpectedly supplied a Share Board implementation');
      await button(page,'Open Share Board').click();
      const title = page.getByRole('heading',{name:'Share "Fixture Board"',exact:true});
      await title.waitFor();
      const share = title.locator('xpath=../..');
      await share.getByText('fixture-reader',{exact:true}).waitFor();
      const user = share.getByPlaceholder('User ID',{exact:true});
      assert(await user.isEnabled(),'Share controls were not available with the synthetic permission');
      assert(await share.getByRole('combobox').last().inputValue() === 'viewer','Share row lost its Viewer permission');
      await user.fill('fixture-new-reader');
      const shareBox = await share.boundingBox();
      assert(shareBox && shareBox.x >= -1 && shareBox.x + shareBox.width <= width + 1,'Share dialog overflowed horizontally');
      await page.screenshot({path:edition+'/'+device+'-share-board.png',animations:'disabled'});
      await user.press('Escape');
      await title.waitFor({state:'hidden'});

      await button(page,'Open waiver request').click();
      const waiver = page.getByRole('dialog',{name:'Request semantic metric waiver',exact:true});
      await waiver.waitFor();
      const submit = button(waiver,'Request waiver');
      assert(await submit.isDisabled(),'Waiver request accepted an empty justification');
      const reason = waiver.getByRole('textbox',{name:'Justification',exact:true});
      await reason.fill('Explain the synthetic exception while preserving the original finding.');
      assert(await submit.isEnabled(),'A valid justification and seeded evidence did not enable the request');
      const waiverBox = await waiver.boundingBox();
      assert(waiverBox && waiverBox.x >= -1 && waiverBox.x+waiverBox.width <= width+1,'The waiver dialog overflowed horizontally');
      await page.screenshot({path:edition+'/'+device+'-waiver-request-export.png',animations:'disabled'});
      await button(waiver,'Cancel').click();
      await waiver.waitFor({state:'hidden'});
      observations[edition][device] = {
        viewport:[width,height], standaloneShareSlotPresent:false,
        share:{size:[Math.round(shareBox.width),Math.round(shareBox.height)],readerRole:'viewer',closedWithEscape:true},
        waiver:{size:[Math.round(waiverBox.width),Math.round(waiverBox.height)],emptyJustificationDisabled:true,
          completeFormEnabled:true,cancelled:true},
      };
    }
  }
  assert(!unexpected.length && !pageErrors.length,'Unexpected activity '+JSON.stringify({unexpected,pageErrors}));
  assert(calls.filter(call => call.path === '/api/v1/me/permissions').length === 4,'Expected one permission read per source and viewport');
  assert(calls.filter(call => call.path === route).length === 4,'Expected one share list read per source and viewport');
  return {scope:'source fixture',observations,calls,unexpected,pageErrors};
}
