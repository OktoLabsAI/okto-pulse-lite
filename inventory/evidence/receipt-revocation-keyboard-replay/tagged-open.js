async (page) => {
  const dismiss = async (name) => {
    const button = page.getByRole('button', { name, exact: true });
    const shown = await button.waitFor({ state: 'visible', timeout: 1200 }).then(() => true, () => false);
    if (shown) await button.click();
  };
  await dismiss('Close onboarding');
  await dismiss('Not now');
  await dismiss('Skip all');
  await page.getByRole('button', { name: 'Card receipt policy control', exact: true }).click();
  await page.getByRole('button', { name: 'Tasks', exact: true }).click();
  await dismiss('Skip all');
  await page.getByText('Receipt policy Task control', { exact: true }).click();
  await dismiss('Skip all');
  const card = page.getByRole('dialog', { name: 'Receipt policy Task control' });
  await page.getByRole('tab', { name: 'Implementation Targets' }).click();
  await page.getByRole('tabpanel', { name: 'Implementation Targets' }).locator('[data-readiness-ref="target:implementation_target_e9da51e9987a4866931cce1666703bd7"]').getByRole('button', { name: 'View resolution receipt' }).waitFor();
  return await page.getByRole('tabpanel', { name: 'Implementation Targets' }).ariaSnapshot();
}
