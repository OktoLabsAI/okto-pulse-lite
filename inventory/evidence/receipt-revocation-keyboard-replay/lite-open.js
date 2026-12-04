async (page) => {
  const dismiss = async (name) => {
    const button = page.getByRole('button', { name, exact: true });
    const shown = await button.waitFor({ state: 'visible', timeout: 1200 }).then(() => true, () => false);
    if (shown) await button.click();
  };
  await dismiss('Close onboarding');
  await dismiss('Not now');
  await dismiss('Skip all');
  await page.getByRole('button', { name: 'Installed overlap policy', exact: true }).click();
  await page.getByRole('button', { name: 'Tasks', exact: true }).click();
  await dismiss('Skip all');
  await page.getByRole('button', { name: 'Other Card', exact: true }).click();
  await dismiss('Skip all');
  const card = page.getByRole('dialog', { name: 'Other Card' });
  await card.getByRole('tab', { name: 'Implementation Targets' }).click();
  await card.locator('[data-readiness-ref="target:target-2"]').getByRole('button', { name: 'View resolution receipt' }).waitFor();
  return await card.ariaSnapshot();
}
