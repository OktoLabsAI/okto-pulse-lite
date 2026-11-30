async page => {
  const fixture = {
  "edition": "tagged",
  "original_stores_used": false,
  "cases": {
    "desktop": {
      "board": "686e4ec9-bbbc-4b18-a063-a8c22f2be568",
      "board_name": "Guideline keyboard desktop",
      "title": "Recovery procedure for desktop",
      "guideline": "3902d09c-0304-4b15-b3dc-7547cc7e0c62",
      "revision": "b2bf0b91-3a07-4afd-b5fd-f1c5f0c5a13a"
    },
    "mobile": {
      "board": "03aa1f9a-38ed-4dbb-8107-446245e02205",
      "board_name": "Guideline keyboard mobile",
      "title": "Recovery procedure for mobile",
      "guideline": "2e75d069-f4e3-4875-aa47-0e764a6a19fd",
      "revision": "b58e77a4-dba0-4070-bd26-720d93374f15"
    }
  },
  "origin": "http://127.0.0.1:65089"
};
  const entry = new URL(fixture.origin);
  if (entry.protocol !== 'http:' || entry.hostname !== '127.0.0.1') throw Error('Expected a disposable loopback fixture');
  const ensure = (value, message) => { if (!value) throw Error(message); };
  const setUp = () => {
    localStorage.setItem('omniflow-theme', 'light');
    localStorage.setItem('okto.onboarding.completed.v1', 'true');
    localStorage.setItem('okto-pulse:metrics-opt-in-prompt-dismissed:1.1.0', '2026-11-30');
    localStorage.setItem('okto.guided-help.progress.v1', JSON.stringify({
      schemaVersion: 1, updatedAt: '2026-11-30', skippedAll: true, skippedAllAt: '2026-11-30', tours: {},
    }));
  };
  await page.addInitScript(setUp);
  await page.emulateMedia({ colorScheme: 'light' });
  const active = target => target.evaluate(node => node === document.activeElement);
  const focus = () => page.evaluate(() => {
    const node = document.activeElement;
    return {
      tag: node.tagName,
      label: node.getAttribute('aria-label'),
      testId: node.getAttribute('data-testid'),
      text: node.tagName === 'BUTTON' ? (node.textContent || '').trim() : '',
      owner: node.closest('[role="dialog"]')?.getAttribute('aria-labelledby') || null,
    };
  });
  const followTabs = async (lens, target, key = 'Tab') => {
    const walked = [];
    for (let i = 0; i < 65; i++) {
      if (await active(target)) return walked;
      await page.keyboard.press(key);
      walked.push(await focus());
      ensure(await lens.evaluate(el => el.contains(document.activeElement)), 'Keyboard focus left the active Guideline dialog');
    }
    throw Error('Could not reach target with keyboard: ' + JSON.stringify((await focus())));
  };
  const waitForPost = path => page.waitForResponse(r => r.request().method() === 'POST' && new URL(r.url()).pathname === path);
  const cases = [];
  for (const [device, subject] of Object.entries(fixture.cases)) {
    const width = device === 'desktop' ? 1440 : 390;
    const height = device === 'desktop' ? 960 : 844;
    await page.setViewportSize({ width, height });
    await page.goto(entry.href + '?accept_terms=1');
    const sidebar = page.getByRole('button', { name: 'Show sidebar', exact: true });
    const board = page.getByRole('button', { name: subject.board_name, exact: true });
    await board.or(sidebar).first().waitFor();
    if (await sidebar.isVisible()) await sidebar.press('Enter');
    await board.press('Enter');
    const header = page.getByRole('banner').filter({ has: page.getByRole('img', { name: 'Okto Pulse', exact: true }) });
    await header.getByText('/ ' + subject.board_name, { exact: true }).waitFor();
    const hide = header.getByRole('button', { name: 'Hide sidebar', exact: true });
    if (width === 390 && await hide.isVisible()) await hide.press('Enter');
    await header.getByRole('button').filter({ has: page.locator('svg.lucide-menu') }).press('Enter');
    await page.getByTestId('menu-guidelines').press('Enter');
    const panel = page.locator('[role="dialog"][aria-labelledby="guidelines-panel-title"]');
    await panel.waitFor();
    const catalog = panel.getByRole('button', { name: /^Global Catalog/ });
    const catalogPath = await followTabs(panel, catalog);
    await page.keyboard.press('Enter');
    const opener = panel.getByTestId('guideline-adopt-board-' + subject.guideline);
    await opener.waitFor();
    const launcherPath = await followTabs(panel, opener);
    const root = '/api/v1/boards/' + subject.board + '/guidelines/' + subject.guideline;
    const dialog = page.getByRole('dialog', { name: 'Add ' + subject.title + ' to this board', exact: true });
    const close = dialog.getByRole('button', { name: 'Close guideline configuration', exact: true });
    const adopt = dialog.getByTestId('guideline-impact-adopt');
    const current = dialog.getByTestId('guideline-impact-current-preview');
    const activeBinding = async () => {
      const response = await page.request.get(entry.origin + '/api/v1/boards/' + subject.board + '/guidelines');
      ensure(response.status() === 200, 'Board Guideline readback returned ' + response.status());
      return (await response.json()).map(item => ({
        id: item.id, binding: item.binding_revision, revision: item.guideline.revision_id, enforcement: item.enforcement,
      }));
    };
    const previewAndOpen = async () => {
      const pending = waitForPost(root + '/impact-previews');
      await page.keyboard.press('Enter');
      await dialog.waitFor();
      const response = await pending;
      ensure(response.status() === 201, 'Impact preview returned ' + response.status());
      const receipt = (await response.json()).receipt;
      ensure(receipt.board_id === subject.board && receipt.guideline_id === subject.guideline
        && receipt.to_revision_id === subject.revision && receipt.expected_binding_revision === null
        && receipt.requires_explicit_adoption, 'Preview was not bound to the selected draft adoption');
      await current.waitFor();
      await adopt.and(dialog.locator('button:enabled')).waitFor();
      return { id: receipt.impact_receipt_id, digest: receipt.impact_digest, status: response.status(),
        revision: receipt.to_revision_id, noBinding: receipt.expected_binding_revision === null };
    };
    await page.evaluate(() => {
      window.__guidelineFocusTrail = [];
      document.addEventListener('focusin', event => {
        const node = event.target;
        window.__guidelineFocusTrail.push({
          label: node.getAttribute('aria-label'),
          testId: node.getAttribute('data-testid'),
          owner: node.closest('[role="dialog"]')?.getAttribute('aria-labelledby') || null,
        });
      });
    });
    const first = await previewAndOpen();
    const initial = await focus();
    const openingTrail = await page.evaluate(() => window.__guidelineFocusTrail.slice());
    const firstBound = await activeBinding();
    const modal = { child: await dialog.getAttribute('aria-modal'), parent: await panel.getAttribute('aria-hidden') };
    const box = await dialog.boundingBox();
    ensure(box && box.x >= 0 && box.y >= 0 && box.x + box.width <= width + 1 && box.y + box.height <= height + 1,
      'Impact dialog extended beyond the viewport');
    await page.screenshot({ path: 'impact-' + device + '.png', animations: 'disabled' });
    const help = dialog.getByTestId('guideline-impact-help');
    const focusContained = initial.owner === 'guideline-impact-title';
    const recovery = [];
    if (!focusContained) {
      for (let step = 0; step < 45; step++) {
        await page.keyboard.press('Tab');
        const activeElement = await focus();
        recovery.push(activeElement);
        if (activeElement.owner === 'guideline-impact-title') break;
      }
    }
    const recoveredWithTab = (await focus()).owner === 'guideline-impact-title';
    if (!recoveredWithTab) await close.focus();
    const toHelp = await followTabs(dialog, help, 'Shift+Tab');
    await page.keyboard.press('Shift+Tab');
    const wrappedBack = await active(adopt);
    await page.keyboard.press('Tab');
    const wrappedForward = await active(help);
    await page.keyboard.press('Escape');
    await dialog.waitFor({ state: 'hidden' });
    const afterEscape = await focus();
    const escapeRestoredLauncher = await active(opener);
    const parentAfterEscape = await panel.getAttribute('aria-modal');
    const boundAfterEscape = await activeBinding();
    const escapeRecovery = [];
    if (!escapeRestoredLauncher) {
      for (let step = 0; step < 45 && !await active(opener); step++) {
        await page.keyboard.press('Tab');
        escapeRecovery.push(await focus());
      }
    }
    const reachedLauncherWithTab = await active(opener);
    if (!reachedLauncherWithTab) await opener.focus();
    const second = await previewAndOpen();
    for (let step = 0; step < 45 && (await focus()).owner !== 'guideline-impact-title'; step++) {
      await page.keyboard.press('Tab');
    }
    const keyboardReachedAdoptionDialog = (await focus()).owner === 'guideline-impact-title';
    if (!keyboardReachedAdoptionDialog) await close.focus();
    const toAdopt = await followTabs(dialog, adopt);
    const waiting = waitForPost(root + '/adoptions');
    await page.keyboard.press('Enter');
    const response = await waiting;
    ensure(response.status() === 200, 'Native adoption returned ' + response.status());
    const posted = response.request().postDataJSON();
    const saved = await response.json();
    await dialog.waitFor({ state: 'hidden' });
    const afterAdoption = await focus();
    const after = await activeBinding();
    ensure(firstBound.length === 0 && boundAfterEscape.length === 0
      && after.length === 1 && after[0].binding === 1 && after[0].id === subject.guideline
      && after[0].revision === subject.revision && after[0].enforcement === 'advisory',
      'Keyboard confirmation did not create exactly one pinned binding');
    ensure(posted.impact_receipt_id === second.id && posted.impact_digest === second.digest
      && saved.receipt.impact_receipt_id === second.id, 'Adoption did not consume the matching preview');
    cases.push({ device, width, height, title: subject.title, board: subject.board, guideline: subject.guideline,
      initial, openingTrail, focusContained, recovery, recoveredWithTab, modal, wrappedBack, wrappedForward,
      escapeRecovery, reachedLauncherWithTab, keyboardReachedAdoptionDialog, toHelp, toAdopt, catalogPath, launcherPath,
      box, first, firstBound, afterEscape, escapeRestoredLauncher, parentAfterEscape, boundAfterEscape,
      second, adopted: { status: response.status(), receipt: saved.receipt.impact_receipt_id },
      afterAdoption, after });
  }
  return { edition: fixture.edition, cases };
}
