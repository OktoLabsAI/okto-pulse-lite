async page => {
  const fixture = {
  "origin": "http://127.0.0.1:63734",
  "board": "23aa976c-7aa8-435c-8f22-430ad0802f99",
  "name": "Graph help verification",
  "edition": "baseline",
  "original_stores_used": false
};
  const assert = (ok, message) => { if (!ok) throw new Error(message); };
  assert(new URL(fixture.origin).hostname === '127.0.0.1' && !fixture.original_stores_used, 'Expected isolated loopback');
  page.setDefaultTimeout(22000);
  await page.addInitScript(() => {
    localStorage.setItem('omniflow-theme','light');
    localStorage.setItem('okto.onboarding.completed.v1','true');
    localStorage.setItem('okto-pulse:metrics-opt-in-prompt-dismissed:1.1.0',new Date().toISOString());
    localStorage.setItem('okto.guided-help.progress.v1',JSON.stringify({schemaVersion:1,skippedAll:true,tours:{}}));
  });
  await page.emulateMedia({colorScheme:'light',reducedMotion:'reduce'});
  const topics = [
    ['overview','Overview'],
    ['node-types','Node Types'],
    ['connection-types','Connection Types'],
    ['consolidation-process','Consolidation Process'],
    ['how-to-explore','How to Explore'],
  ];
  const button = (scope, name) => scope.getByRole('button',{name,exact:true});
  const header = page.getByRole('banner');
  const modal = page.getByTestId('kg-help-modal');
  const graphHeading = page.getByRole('heading',{name:'Knowledge Graph',exact:true});
  const results = {};
  for (const [device, viewport] of Object.entries({desktop:{width:1440,height:960},mobile:{width:390,height:844}})) {
    await page.setViewportSize(viewport);
    await page.goto(fixture.origin + '/?accept_terms=1');
    const board = button(page,fixture.name);
    const show = button(page, 'Show sidebar');
    await board.or(show).first().waitFor();
    if (await show.isVisible()) await show.click();
    await board.click();
    const hide = button(page, 'Hide sidebar');
    if (device === 'mobile' && await hide.isVisible()) await hide.click();
    await header.getByText('/ '+fixture.name,{exact:true}).waitFor();
    await header.getByRole('button').filter({has:page.locator('svg.lucide-menu')}).first().click();
    await button(header,'Knowledge Graph').click();
    await graphHeading.waitFor();
    const helpIcon = button(page,'Open Knowledge Graph help');
    const helpEmpty = button(page,'Learn How It Works');
    const trigger = helpIcon.or(helpEmpty).filter({visible:true}).first();
    await trigger.waitFor();
    await trigger.focus();
    await trigger.click();
    await modal.waitFor();
    const schema = (await modal.getByText(/^Schema version:/).innerText()).trim();
    assert(/^Schema version: \d+\.\d+\.\d+$/.test(schema), 'Unexpected schema label: '+schema);
    const role = await modal.getAttribute('role');
    const focusEntered = await modal.evaluate(node => node.contains(document.activeElement));
    const select = modal.getByRole('combobox',{name:'Help topic',exact:true});
    const nativeSelect = await select.isVisible();
    const title = modal.getByRole('heading',{name:'Knowledge Graph Help',exact:true});
    await title.waitFor();
    const contentWidths = {};
    const topicBodies = {};
    const writes = [];
    const onRequest = request => {
      const url = new URL(request.url());
      if (url.origin === fixture.origin && url.pathname.startsWith('/api/v1/') &&
          !['GET','HEAD','OPTIONS'].includes(request.method())) writes.push([request.method(),url.pathname]);
    };
    page.on('request', onRequest);
    async function capture(state, witness) {
      await page.evaluate(() => {
        window.scrollTo({left:0,behavior:'instant'});
        for (const node of [document.body,document.documentElement,document.getElementById('root')]) {
          if (node) node.scrollLeft = 0;
        }
      });
      const box = await witness.boundingBox();
      assert(box && box.x + box.width / 2 >= 0 && box.x + box.width / 2 <= viewport.width &&
        box.y >= 0 && box.y + box.height <= viewport.height, state+' was outside the viewport');
      await page.screenshot({path:device+'-'+state+'.png',animations:'disabled'});
    }
    await capture('overview',title);
    for (const [id,label] of topics) {
      if (nativeSelect) await select.selectOption(id);
      else await modal.getByTestId('kg-help-nav-'+id).click();
      const body = modal.getByTestId('kg-help-content-'+id);
      await body.waitFor();
      await modal.getByRole('heading',{level:3,name:label,exact:true}).waitFor();
      contentWidths[id] = await body.evaluate(node => node.clientWidth);
      topicBodies[id] = (await body.innerText()).replace(/\s+/g,' ').trim();
      assert(contentWidths[id] > 0 && topicBodies[id].length > 0,id+' had no content');
      if (id === 'connection-types') await capture('connection-types',modal.getByRole('heading',{level:3,name:label,exact:true}));
    }
    await page.keyboard.press('Escape');
    await modal.waitFor({state:'hidden'});
    page.off('request',onRequest);
    assert(writes.every(([method,path]) => method === 'POST' && path === '/api/v1/workspace-revisions/query'),
      'Help triggered unexpected REST request: '+JSON.stringify(writes));
    const graphStayed = await graphHeading.isVisible();
    const focusReturned = graphStayed && await trigger.evaluate(el => document.activeElement === el);
    results[device] = {viewport,schema,role,focusEntered,nativeSelect,contentWidths,topicBodies,graphStayed,focusReturned,writes};
  }
  return {edition:fixture.edition,results};
}

