import { devices, expect, test } from '@playwright/test';

import { BRANCH, emptyCounterQueue, openCounter } from './helpers.ts';

test('a customer joins, staff calls them and the ticket page and display board follow live', async ({
  browser,
  request,
}) => {
  await emptyCounterQueue(request);

  // The customer, on a phone.
  const phone = await browser.newContext({ ...devices['Pixel 7'] });
  const customer = await phone.newPage();
  await customer.goto(`/b/${BRANCH}`);
  await customer.getByRole('button', { name: /Take a ticket for General Services/ }).click();
  await expect(customer).toHaveURL(/\/t\/\d+$/);
  const number = customer.getByLabel('Ticket number');
  await expect(number).toHaveText(/^A-\d{3}$/);
  const code = (await number.textContent())?.trim() ?? '';
  await expect(customer.getByText('Waiting', { exact: true }).first()).toBeVisible();

  // The hall TV.
  const display = await browser.newPage({ viewport: { width: 1280, height: 720 } });
  await display.goto(`/display/${BRANCH}`);
  await display.getByRole('button', { name: /Start display/ }).click();

  // The staff member calls the next customer.
  const staff = await browser.newPage();
  await openCounter(staff);
  await staff.getByRole('button', { name: 'Call next', exact: true }).click();
  await expect(staff.getByLabel('Current ticket')).toHaveText(code);

  // Both screens update over WebSockets, without a reload.
  await expect(customer.getByText('Your turn', { exact: true }).first()).toBeVisible();
  await expect(customer.getByText(/Counter 1/).first()).toBeVisible();
  await expect(display.getByLabel('Now calling')).toContainText(code);

  await staff.getByRole('button', { name: 'Start serving' }).click();
  await expect(customer.getByText('Being served', { exact: true }).first()).toBeVisible();
  await staff.getByRole('button', { name: 'Complete', exact: true }).click();
  await expect(customer.getByText('Done', { exact: true }).first()).toBeVisible();

  // A refresh keeps the ticket: the token is stored on the device.
  await customer.reload();
  await expect(customer.getByLabel('Ticket number')).toHaveText(code);
  await phone.close();
});

test('the customer pages switch to Arabic with a right-to-left layout', async ({ page }) => {
  await page.goto(`/b/${BRANCH}`);
  await expect(page.locator('html')).toHaveAttribute('dir', 'ltr');
  await page.getByRole('button', { name: 'Switch to Arabic' }).click();
  await expect(page.locator('html')).toHaveAttribute('dir', 'rtl');
  await expect(page.locator('html')).toHaveAttribute('lang', 'ar');
  await page.reload();
  await expect(page.locator('html')).toHaveAttribute('dir', 'rtl');
});
