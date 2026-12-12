import { expect, test } from '@playwright/test';

import { ADMIN_EMAIL, ADMIN_PASSWORD, logIn } from './helpers.ts';

test('an admin opens the panel and its analytics', async ({ page }) => {
  await logIn(page, ADMIN_EMAIL, ADMIN_PASSWORD);
  await page.goto('/admin');
  await expect(page.getByRole('heading', { name: 'Admin', exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Analytics', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Tickets per day' })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Busy hours' })).toBeVisible();
});

test('staff pages need a login', async ({ page }) => {
  await page.goto('/staff');
  await expect(page).toHaveURL(/\/login/);
  await expect(page.getByRole('heading', { name: 'Staff login' })).toBeVisible();
});
