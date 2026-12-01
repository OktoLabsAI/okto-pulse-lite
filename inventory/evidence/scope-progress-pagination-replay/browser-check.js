async (page) => {
  const exact = { exact: true };
  await page.addInitScript(() => {
    localStorage.setItem('okto.onboarding.completed.v1', 'true');
    localStorage.setItem('okto-pulse:metrics-opt-in-prompt-dismissed:1.1.0', new Date().toISOString());
    localStorage.setItem('okto.guided-help.progress.v1', JSON.stringify({
      schemaVersion: 1, updatedAt: new Date().toISOString(), skippedAll: true,
      skippedAllAt: new Date().toISOString(), tours: {},
    }));
  });
  const origin = new URL(page.url()).origin;
  const response = await page.request.get(origin + '/api/v1/boards');
  if (!response.ok()) throw Error('Board read failed');
  const [board] = await response.json();
  await page.goto(origin + '/analytics/boards/' + encodeURIComponent(board.id) + '?accept_terms=1');
  const intelligence = page.getByRole('region', { name: 'Delivery Intelligence', ...exact });
  const panel = intelligence.getByRole('region', { name: 'Board progress', ...exact });
  const button = name => panel.getByRole('button', { name, ...exact });
  const next = button('Next Specs');
  const first = button('First Specs');
  const heading = panel.getByRole('heading', { name: 'Board progress', ...exact });
  const list = panel.getByRole('list', { name: 'Spec progress' });
  const check = async (items, nextButton) => {
    await nextButton.waitFor();
    const count = await list.getByRole('listitem').count();
    if (count !== items) throw Error('Expected ' + items + ' Specs, got ' + count);
    if (!(await heading.evaluate(element => element === document.activeElement))) {
      throw Error('Pagination lost keyboard focus');
    }
    await page.keyboard.press('Tab');
    if (!(await button('Refresh progress').evaluate(element => element === document.activeElement))) {
      throw Error('Tab did not continue within Board progress');
    }
  };
  await intelligence.getByText('Recorded scope progress', exact).press('Enter');
  await next.waitFor();
  await next.press('Enter');
  await check(1, first);
  await first.press('Enter');
  await check(25, next);
  return { forward: 'focused heading, then Refresh progress', backward: 'focused heading, then Refresh progress', page_sizes: [25, 1, 25] };
}
