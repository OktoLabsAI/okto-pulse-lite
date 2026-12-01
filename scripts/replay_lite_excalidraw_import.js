async (page) => {
  const origin = new URL(page.url()).origin;
  if (!origin.startsWith('http://127.0.0.1:')) throw new Error('Open a disposable Excalidraw server on loopback');
  const boardName = 'Excalidraw keyboard fixture';
  const visible = { state: 'visible', timeout: 25000 };
  const button = (name, root = page) => root.getByRole('button', { name, exact: typeof name === 'string' });
  const focused = target => target.evaluate(element => document.activeElement === element);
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
  async function read(path) {
    const response = await page.request.get(origin + '/api/v1' + path, { timeout: 30000 });
    if (!response.ok()) throw new Error(path + ' returned HTTP ' + response.status());
    return response.json();
  }
  const board = (await read('/boards')).find(row => row.name === boardName);
  if (!board) throw new Error('Disposable Board missing');
  const payload = await read('/boards/' + board.id + '/specs');
  const specs = Array.isArray(payload) ? payload : payload.items;
  const settle = () => page.evaluate(async () => {
    await document.fonts.ready;
    await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
  });
  const fits = (box, width, height) => box && box.x >= -1 && box.y >= -1
    && box.x + box.width <= width + 1 && box.y + box.height <= height + 1;
  const runs = [];
  for(const [width,height] of [[1440,960],[390,844]]) {
    await page.setViewportSize({width,height});
    const navigation = await page.goto(origin + '/', { waitUntil: 'domcontentloaded' });
    if (navigation.status() !== 200) throw new Error('Historical frontend did not load');
    const selected = button(boardName), show = button('Show sidebar');
    await selected.or(show).first().waitFor(visible);
    if (await show.isVisible() && !await selected.isVisible()) await show.press('Enter');
    await selected.press('Enter');
    await page.getByRole('banner').getByText('/ ' + boardName, { exact: true }).waitFor(visible);
    const hide = button('Hide sidebar');
    if (width === 390 && await hide.isVisible()) await hide.press('Enter');
    await button('Specs', page.getByRole('group', { name: 'Board views' })).press('Enter');
    const specTitle = 'Import keyboard at ' + width;
    const fixture = specs.find(row => row.title === specTitle);
    if (!fixture || fixture.status !== 'draft') throw new Error('Disposable Spec missing or not a Draft');
    const item = button(specTitle);
    if (await item.waitFor({state:'visible',timeout:3000}).then(() => true, () => false)) await item.press('Enter');
    else await page.getByRole('heading', {name:specTitle,exact:true}).click();
    const spec = page.getByRole('dialog', { name: specTitle, exact: true });
    await spec.waitFor(visible);
    await spec.getByRole('tab', { name: /^Resources/ }).press('Enter');
    await spec.getByRole('tab', { name: /^Architecture/ }).press('Enter');
    const opener = button('Import Excalidraw', spec);
    await opener.and(spec.locator('button:enabled')).waitFor(visible);
    await opener.press('Enter');
    const heading = page.getByRole('heading', { name: 'Import Excalidraw', exact: true });
    await heading.waitFor(visible);
    const namedDialog = page.getByRole('dialog', { name: 'Import Excalidraw', exact: true });
    const named = await namedDialog.isVisible();
    const dialog = named ? namedDialog : heading.locator('xpath=ancestor::div[contains(@class, "rounded-lg")][1]');
    await settle();
    const row = {
      width, named,
      modal: (await dialog.getAttribute('aria-modal')) === 'true',
      focusEntered: await dialog.evaluate(body => body.contains(document.activeElement)),
    };
    const editor = named ? dialog.getByRole('textbox', { name: 'Excalidraw JSON', exact: true }) : dialog.locator('textarea').last();
    const submit = button('Import', dialog);
    const rectangle = await editor.boundingBox();
    row.layout = {modalFits: fits(await dialog.boundingBox(),width,height), editorWidth: rectangle.width,
      submitFits: fits(await submit.boundingBox(),width,height)};
    if (named) {
      const close = button('Close', dialog);
      await submit.focus();
      await page.keyboard.press('Tab');
      row.wrapsForward = await focused(close);
      await close.focus();
      await page.keyboard.press('Shift+Tab');
      row.wrapsBack = await focused(submit);
      await page.keyboard.press('Escape');
    } else {
      await button('Cancel', dialog).press('Enter');
    }
    await heading.waitFor({state:'hidden',timeout:10000});
    await settle();
    row.restored = await focused(opener);
    if (named) {
      if (!row.wrapsForward || !row.wrapsBack || !row.restored) throw new Error(JSON.stringify(row));
      await opener.press('Enter');
      await namedDialog.waitFor(visible);
      const title = 'Imported by keyboard at ' + width;
      await dialog.getByRole('textbox', { name: 'Title', exact: true }).focus();
      await page.keyboard.press('ControlOrMeta+A');
      await page.keyboard.insertText(title);
      await editor.focus();
      await page.keyboard.press('ControlOrMeta+A');
      await page.keyboard.insertText(JSON.stringify({type:'excalidraw', version:2, appState:{}, files:{},
        elements:[{id:'keyboard-shape',type:'rectangle',x:10,y:20,width:140,height:60,angle:0,
          strokeColor:'#1e1e1e',backgroundColor:'transparent',strokeWidth:1,isDeleted:false}]}));
      await page.mouse.move(0,0);
      await page.screenshot({path:'import-'+width+'.png',animations:'disabled',caret:'hide',scale:'css'});
      const endpoint = '/specs/' + fixture.id + '/architecture';
      const saved = page.waitForResponse(response => response.url() === origin + '/api/v1' + endpoint
        && response.request().method() === 'POST', {timeout:45000});
      await submit.press('Enter');
      const response = await saved;
      if (!response.ok()) throw new Error('Excalidraw import returned HTTP ' + response.status());
      const created = await response.json();
      const design = await read('/architecture/' + created.id);
      const diagram = design.diagrams.find(item => item.title === title);
      if (!diagram || diagram.format !== 'excalidraw_json' || diagram.diagram_type !== 'container') {
        throw new Error('Native import metadata differs');
      }
      const stored = await read('/architecture/' + design.id + '/diagrams/' + diagram.id + '/payload');
      const shape = stored.payload.elements[0]?.id;
      if (shape !== 'keyboard-shape') throw new Error('Native import payload differs');
      await heading.waitFor({state:'hidden',timeout:10000});
      await settle();
      row.restoredAfterImport = await focused(button('Refresh', spec.getByTestId('spec-resources-panel')));
      row.postImportFocus = row.restoredAfterImport ? 'refresh' : 'other';
      row.title = title;
      row.read_back = {format:diagram.format,type:diagram.diagram_type,shape};
      if (!row.restoredAfterImport) throw new Error('Import did not move focus to Refresh');
    }
    runs.push(row);
  }
  return {runs};
}
