async (page) => {
  await page.emulateMedia({ colorScheme: 'light' });
  await page.addInitScript(() => {
    localStorage.setItem('omniflow-theme', 'light');
    localStorage.setItem('okto.onboarding.completed.v1', 'true');
    localStorage.setItem('okto-pulse:metrics-opt-in-prompt-dismissed:1.1.0', 'true');
    localStorage.setItem('okto.guided-help.progress.v1', JSON.stringify({
      schemaVersion: 1, updatedAt: '2026-11-28T00:00:00.000Z', skippedAll: true,
      skippedAllAt: '2026-11-28T00:00:00.000Z', tours: {},
    }));
  });
  const active = locator => locator.evaluate(element => element === document.activeElement);
  const runs = [];
  let subjectWrites = 0;
  page.on('request', request => {
    if (['POST', 'PUT', 'PATCH', 'DELETE'].includes(request.method())
        && /^\/api\/v1\/(?:boards\/[^/]+\/)?(?:stories|specs|cards)(?:\/|$)/.test(new URL(request.url()).pathname)) {
      subjectWrites += 1;
    }
  });
  for (const [width, height] of [[1440, 960], [390, 844]]) {
    await page.setViewportSize({ width, height });
    await page.reload();
    const board = page.getByRole('button', { name: 'Entity export audit Board', exact: true });
    const sidebar = page.getByRole('button', { name: 'Show sidebar', exact: true });
    await board.or(sidebar).first().waitFor();
    if (await sidebar.isVisible()) await sidebar.click();
    await board.click();
    const hide = page.getByRole('button', { name: 'Hide sidebar', exact: true });
    if (width === 390 && await hide.isVisible()) await hide.press('Enter');

    await page.getByRole('button', { name: 'Tasks', exact: true }).first().click();
    const filter = page.getByRole('button', { name: 'Filter specs...', exact: true });
    await filter.press('Enter');
    const search = page.getByPlaceholder('Search specs...', { exact: true });
    await search.waitFor();
    await page.waitForFunction(node => node === document.activeElement, await search.elementHandle());
    await search.fill('Export audit Spec');
    const option = page.getByRole('button', { name: /^Export audit Spec(?: draft)?$/, exact: true });
    await option.waitFor();
    const filterBox = await search.locator('xpath=../..').boundingBox();
    if (!filterBox) throw new Error('Missing Spec filter popup geometry');
    await page.screenshot({ path: `kanban-filter-${width}.png`, animations: 'disabled' });
    await search.press('Escape');
    const filterEscapeClosed = !await search.isVisible();
    if (filterEscapeClosed) {
      await filter.press('Enter');
      await search.fill('Export audit Spec');
    }
    await option.press('Enter');
    await page.getByText('1 spec selected', { exact: true }).waitFor();
    await page.getByRole('button', { name: 'Clear all filters', exact: true }).press('Enter');
    await search.waitFor({ state: 'hidden' });
    await page.getByText('1 spec selected', { exact: true }).waitFor({ state: 'hidden' });

    await page.getByRole('button', { name: 'Specs', exact: true }).first().click();
    await page.getByText('Export audit Spec', { exact: true }).first().click();
    const modal = page.getByRole('dialog').last();
    await modal.getByRole('tab', { name: /^Q&A/ }).press('Enter');
    const question = modal.getByPlaceholder('Ask a question... (type @ to mention)', { exact: true });
    await question.pressSequentially('@Own');
    const owner = modal.getByRole('button', { name: /Owner user/ });
    await owner.waitFor();
    const mentionBox = await owner.locator('xpath=..').boundingBox();
    if (!mentionBox) throw new Error('Missing mention suggestions popup geometry');
    await page.screenshot({ path: `mention-suggestions-${width}.png`, animations: 'disabled' });
    await question.press('Escape');
    await owner.waitFor({ state: 'hidden' });
    if (!await active(question)) throw new Error('Mention dismissal lost focus');
    await question.fill('');
    await question.pressSequentially('@Own');
    await owner.waitFor();
    await question.press('ArrowDown');
    await question.press('Enter');
    await page.waitForFunction(node => node.value === '@Owner ' && node === document.activeElement,
      await question.elementHandle());
    await owner.waitFor({ state: 'hidden' });

    runs.push({
      width, height,
      specFilter: {
        searchFocused: true, matchingSpec: true, filterSelected: true, cleared: true,
        escapeClosed: filterEscapeClosed,
        withinHorizontalViewport: filterBox.x >= 0 && filterBox.x + filterBox.width <= width + 1,
      },
      mentionSuggestions: {
        ownerListed: true, escapeDismissed: true, restoredInput: true, insertedOnEnter: true,
        withinHorizontalViewport: mentionBox.x >= 0 && mentionBox.x + mentionBox.width <= width + 1,
      },
    });
  }
  if (subjectWrites) throw new Error('The browser modified a fixture subject');
  return { browserVersion: page.context().browser()?.version() ?? null, runs, subjectWrites };
}
