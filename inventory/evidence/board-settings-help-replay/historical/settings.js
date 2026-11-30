async (page) => {
  const origin = new URL(page.url()).origin;
  const port = new URL(origin).port;
  const results = [];
  const writes = [];
  const boardName = 'Spec editor keyboard fixture';
  await page.addInitScript(() => {
    localStorage.setItem('okto.onboarding.completed.v1', 'true');
    localStorage.setItem('okto-pulse:metrics-opt-in-prompt-dismissed:1.1.0', 'true');
    localStorage.setItem('okto.guided-help.progress.v1', JSON.stringify({
      schemaVersion: 1, updatedAt: '2026-11-27T00:00:00.000Z', skippedAll: true,
      skippedAllAt: '2026-11-27T00:00:00.000Z', tours: {},
    }));
  });
  page.on('request', request => {
    const url = new URL(request.url());
    if (['POST', 'PUT', 'PATCH', 'DELETE'].includes(request.method()) && url.pathname.startsWith('/api/v1/')) {
      writes.push({method: request.method(), route: url.pathname.replace(/\/boards\/[^/]+/, '/boards/<board>')});
    }
  });
  const settle = () => page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))));
  const focusMatch = locator => locator.evaluate(el => el === document.activeElement && el.matches(':focus-visible'));
  const descendantFocus = locator => locator.evaluate(el =>
    el.contains(document.activeElement) && document.activeElement.matches(':focus-visible'));
  const byTab = async (locator, direction = 'Tab') => {
    for (let i = 0; i < 160; i++) {
      if (await focusMatch(locator)) return i;
      await page.keyboard.press(direction);
    }
    throw Error('Could not reach the expected control using ' + direction);
  };
  const active = () => page.evaluate(() => ({
    tag: document.activeElement.tagName,
    label: document.activeElement.getAttribute('aria-label'),
    testid: document.activeElement.getAttribute('data-testid'),
    focusVisible: document.activeElement.matches(':focus-visible'),
  }));
  const fallbackClose = async locator => {
    if (await locator.isVisible()) await locator.click();
  };
  for (const [width, height] of [[1440, 900], [390, 844]]) {
    await page.setViewportSize({width, height});
    await page.goto(origin);
    const board = page.getByRole('button', {name: boardName, exact: true});
    const boardText = page.getByText(boardName, {exact: true}).first();
    await boardText.waitFor({timeout: 12000});
    if (await board.count() === 1) {
      await board.focus();
      await page.keyboard.press('Enter');
    } else {
      await boardText.click();
    }
    const boardsResponse = await page.request.get(origin + '/api/v1/boards');
    if (!boardsResponse.ok()) throw Error('Board index read failed');
    const fixture = (await boardsResponse.json()).find(item => item.name === boardName);
    if (!fixture) throw Error('The active disposable Board is missing from its index');
    const boardRead = async () => {
      const response = await page.request.get(origin + '/api/v1/boards/' + fixture.id);
      if (!response.ok()) throw Error('Board readback failed');
      return (await response.json()).settings;
    };
    const settingsBefore = await boardRead();
    const sidebar = page.getByRole('button', {name: 'Hide sidebar', exact: true});
    if (width === 390 && await sidebar.isVisible()) {
      await sidebar.focus();
      await page.keyboard.press('Enter');
    }
    const header = page.locator('header').first();
    const namedMenu = header.getByRole('button', {name: 'Board and application menu', exact: true});
    const menu = await namedMenu.count() === 1 ? namedMenu : header.locator('button[title="Refresh board"] + div > button');
    await menu.waitFor({timeout: 10000});
    const openMenuItem = async title => {
      await menu.focus();
      await page.keyboard.press('Enter');
      const item = header.getByRole('button', {name: title, exact: true});
      await item.waitFor({timeout: 4000});
      const tabs = await byTab(item);
      await page.keyboard.press('Enter');
      await settle();
      return tabs;
    };
    const menuToBoardTabs = await openMenuItem('Board');
    const settings = page.getByTestId('board-settings-modal');
    await settings.waitFor({timeout: 8000});
    const close = settings.getByRole('button', {name:'Close board settings', exact: true});
    const local = settings.getByTestId('board-settings-tab-board-config');
    const global = settings.getByTestId('board-settings-tab-global-default');
    const settingsInitialFocus = await focusMatch(close);
    const settingsName = await settings.getByRole('heading', {name:'Board', exact:true}).count() === 1;
    if (!await descendantFocus(settings)) await close.focus();
    const footerClose = settings.getByRole('button', {name:'Close', exact:true});
    await page.keyboard.press('Shift+Tab');
    const settingsWrapBackward = await focusMatch(footerClose);
    await page.keyboard.press('Tab');
    const settingsWrapForward = await focusMatch(close);
    if (!await focusMatch(close)) await close.focus();
    const tabsToSelectedConfig = await byTab(local);
    await page.keyboard.press('ArrowRight');
    const arrowFocusGlobal = await focusMatch(global);
    const movementKeepsBoardSelected = await local.getAttribute('aria-selected') === 'true';
    let homeFocusBoard = false, endFocusGlobal = false, arrowWraps = false;
    if (arrowFocusGlobal) {
      await page.keyboard.press('ArrowRight');
      arrowWraps = await focusMatch(local);
      await page.keyboard.press('End');
      endFocusGlobal = await focusMatch(global);
      await page.keyboard.press('Home');
      homeFocusBoard = await focusMatch(local);
      await page.keyboard.press('ArrowRight');
      await page.keyboard.press('Enter');
    } else {
      await byTab(global);
      await page.keyboard.press('Space');
    }
    const globalSelected = await global.getAttribute('aria-selected') === 'true';
    const globalPanel = settings.getByTestId('settings-default-board-config');
    await globalPanel.waitFor({timeout: 10000});
    const relatedPanel = await global.evaluate(el => {
      const id = el.getAttribute('aria-controls');
      const panel = id && document.getElementById(id);
      return Boolean(panel && panel.getAttribute('role') === 'tabpanel' && !panel.hidden);
    });
    await page.screenshot({path: 'output/playwright/' + port + '-' + width + '-global.png'});
    const launchHelp = globalPanel.getByRole('button', {name: 'Learn about Curated Spec Checklist', exact: true});
    await launchHelp.waitFor({timeout: 8000});
    const tabsToContextHelp = await byTab(launchHelp);
    await page.keyboard.press('Enter');
    const help = page.locator('[aria-labelledby="help-panel-title"]');
    await help.waitFor({timeout: 8000});
    await settle();
    const helpInitialFocus = await descendantFocus(help);
    const contextHeading = await help.getByRole('heading', {name: /Curated Spec Checklist.*Traceable Spec quality governance/}).count() === 1;
    const oneModal = await page.locator('[role="dialog"][aria-modal="true"]:visible').count() === 1
      && await settings.isHidden();
    await page.keyboard.press('Tab');
    const contextualHelpTabStaysInside = await descendantFocus(help);
    await page.screenshot({path: 'output/playwright/' + port + '-' + width + '-help.png'});
    await page.keyboard.press('Escape');
    await settle();
    const helpEscape = await help.isHidden();
    const settingsRestoredAfterHelp = await settings.isVisible();
    const helpReturns = await focusMatch(launchHelp);
    const focusAfterHelp = await active();
    const globalTabRetained = await global.getAttribute('aria-selected') === 'true';
    if (!await descendantFocus(settings)) await close.focus();
    if (arrowFocusGlobal) {
      await byTab(global, 'Shift+Tab');
      await page.keyboard.press('Home');
    } else {
      await byTab(local, 'Shift+Tab');
    }
    await page.keyboard.press('Space');
    const boardPanelReturns = await local.getAttribute('aria-selected') === 'true';
    const boardHelpLink = settings.getByTestId('checklist-help-link');
    await boardHelpLink.waitFor({timeout: 8000});
    const tabsToBoardHelp = await byTab(boardHelpLink);
    await page.keyboard.press('Enter');
    await help.waitFor();
    await settle();
    const boardHelpContext = await help.getByRole('heading', {name: /Curated Spec Checklist.*Traceable Spec quality governance/}).count() === 1;
    const boardHelpInitialFocus = await descendantFocus(help);
    await page.keyboard.press('Escape');
    await settle();
    const boardHelpReturns = await help.isHidden() && await focusMatch(boardHelpLink);
    const settingsInsideViewport = await settings.evaluate(el => {
      const box = el.getBoundingClientRect();
      return box.top >= 0 && box.left >= 0 && box.bottom <= innerHeight && box.right <= innerWidth;
    });
    if (!await descendantFocus(settings)) await close.focus();
    await page.keyboard.press('Escape');
    await settle();
    const settingsEscape = await settings.isHidden();
    const settingsReturns = await focusMatch(menu);
    await fallbackClose(close);
    const menuToAboutTabs = await openMenuItem('About');
    const about = page.getByRole('dialog',{name:'About Okto Pulse',exact:true});
    const aboutText = page.getByText(/(?:Community Edition — v|Pulse Lite · Local edition · v)/).first();
    await aboutText.waitFor({timeout: 8000});
    const aboutNamed = await about.count() === 1;
    const closeAbout = about.getByRole('button', {name:'Close About', exact:true});
    const aboutInitialFocus = aboutNamed && await focusMatch(closeAbout);
    let aboutWraps = false;
    if (aboutNamed) {
      await page.keyboard.press('Shift+Tab');
      const backward = await descendantFocus(about);
      await page.keyboard.press('Tab');
      aboutWraps = backward && await focusMatch(closeAbout);
    }
    await page.keyboard.press('Escape');
    await settle();
    const aboutEscape = await aboutText.isHidden();
    const aboutReturns = await focusMatch(menu);
    const settingsUnchanged = JSON.stringify(await boardRead()) === JSON.stringify(settingsBefore);
    results.push({width, height, menuNamed: await namedMenu.count() === 1, menuToBoardTabs, settingsInitialFocus, settingsName,
      settingsWrapBackward, settingsWrapForward, tabsToSelectedConfig, arrowFocusGlobal, movementKeepsBoardSelected,
      homeFocusBoard, endFocusGlobal, arrowWraps,
      globalSelected, relatedPanel, tabsToContextHelp, helpInitialFocus, contextHeading, oneModal, contextualHelpTabStaysInside,
      helpEscape, settingsRestoredAfterHelp, helpReturns, focusAfterHelp, globalTabRetained, settingsEscape, settingsReturns,
      boardPanelReturns, tabsToBoardHelp, boardHelpContext, boardHelpInitialFocus, boardHelpReturns, settingsInsideViewport,
      menuToAboutTabs, aboutNamed, aboutInitialFocus, aboutWraps, aboutEscape, aboutReturns, settingsUnchanged});
  }
  return {results, writes};
}

