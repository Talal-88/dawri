// Screenshots and the demo video for the README, taken from the real running stack.
// Skipped unless MEDIA=1 (the Media workflow sets it):
//   $env:MEDIA = "1"; npx playwright test e2e/media.spec.ts
// Output goes to e2e-media/; the workflow turns the two videos into docs/images/demo.gif.

import { mkdirSync, renameSync } from 'node:fs';

import { devices, expect, test, type Page } from '@playwright/test';

import {
  ADMIN_EMAIL,
  ADMIN_PASSWORD,
  BRANCH,
  emptyCounterQueue,
  joinByApi,
  logIn,
  openCounter,
} from './helpers.ts';

const OUT = 'e2e-media';
const PHONE = { ...devices['Pixel 7'], viewport: { width: 390, height: 844 } };
const DESKTOP = { width: 1280, height: 800 };

test.skip(!process.env.MEDIA, 'Set MEDIA=1 to capture the README media.');
test.describe.configure({ mode: 'serial' });

const pause = (page: Page, ms: number) => page.waitForTimeout(ms);

test.beforeAll(() => {
  mkdirSync(OUT, { recursive: true });
});

test('screenshots', async ({ browser, request }) => {
  test.setTimeout(180_000);
  await emptyCounterQueue(request);
  // A believable morning: a few customers in each service, two already called.
  for (const prefix of ['A', 'A', 'B', 'A', 'C', 'B']) await joinByApi(request, prefix);

  const staff = await browser.newPage({ viewport: DESKTOP });
  await openCounter(staff);
  const callNext = staff.getByRole('button', { name: /call next/i });
  await callNext.click();
  await staff.getByRole('button', { name: 'Start serving' }).click();
  await callNext.click();

  const phone = await browser.newContext(PHONE);
  const customer = await phone.newPage();
  await customer.goto(`/b/${BRANCH}`);
  await expect(customer.getByRole('button', { name: /Take a ticket for/ }).first()).toBeVisible();
  await customer.screenshot({ path: `${OUT}/join.png` });

  await customer.getByRole('button', { name: /Take a ticket for General Services/ }).click();
  await expect(customer.getByLabel('Ticket number')).toBeVisible();
  await expect(customer.getByText('Live', { exact: true })).toBeVisible(); // socket connected
  await pause(customer, 1000);
  await customer.screenshot({ path: `${OUT}/ticket.png` });

  await customer.getByRole('button', { name: 'Switch to Arabic' }).click();
  await expect(customer.locator('html')).toHaveAttribute('dir', 'rtl');
  await expect(customer.getByText('مباشر', { exact: true })).toBeVisible();
  await pause(customer, 500);
  await customer.screenshot({ path: `${OUT}/ticket-ar.png` });

  await staff.reload();
  await expect(staff.getByLabel('Current ticket')).toBeVisible();
  await staff.screenshot({ path: `${OUT}/staff.png` });

  const tv = await browser.newPage({ viewport: { width: 1280, height: 720 } });
  await tv.goto(`/display/${BRANCH}`);
  await tv.getByRole('button', { name: /Start display/ }).click();
  await expect(tv.getByLabel('Now calling')).toBeVisible();
  await pause(tv, 1000);
  await tv.screenshot({ path: `${OUT}/display.png` });

  const admin = await browser.newPage({ viewport: { width: 1280, height: 1000 } });
  await logIn(admin, ADMIN_EMAIL, ADMIN_PASSWORD);
  await admin.goto('/admin?tab=analytics');
  await expect(admin.getByRole('heading', { name: 'Busy hours' })).toBeVisible();
  await pause(admin, 1500); // let the chart animation finish
  await admin.screenshot({ path: `${OUT}/analytics.png`, fullPage: true });
});

test('demo video', async ({ browser, request }) => {
  test.setTimeout(180_000);
  await emptyCounterQueue(request);
  for (const prefix of ['A', 'A']) await joinByApi(request, prefix);

  // Two recordings started together: the staff screen and the customer's phone.
  const staffContext = await browser.newContext({
    viewport: DESKTOP,
    recordVideo: { dir: `${OUT}/video-staff`, size: DESKTOP },
  });
  const phoneContext = await browser.newContext({
    ...PHONE,
    recordVideo: { dir: `${OUT}/video-phone`, size: { width: 390, height: 844 } },
  });
  const [staff, customer] = await Promise.all([staffContext.newPage(), phoneContext.newPage()]);

  await openCounter(staff);
  await customer.goto(`/b/${BRANCH}`);
  await pause(customer, 1500);
  await customer.getByRole('button', { name: /Take a ticket for General Services/ }).click();
  await expect(customer.getByLabel('Ticket number')).toBeVisible();
  await pause(customer, 2000);

  // Staff work through the line; the phone updates its position live.
  const callNext = staff.getByRole('button', { name: /call next/i });
  for (let n = 0; n < 2; n += 1) {
    await callNext.click();
    await pause(staff, 1200);
    await staff.getByRole('button', { name: 'Start serving' }).click();
    await pause(staff, 1500);
  }
  await callNext.click();
  await expect(customer.getByText('Your turn', { exact: true }).first()).toBeVisible();
  await pause(customer, 3000);
  await staff.getByRole('button', { name: 'Start serving' }).click();
  await pause(customer, 2000);

  const staffVideo = await staff.video()?.path();
  const phoneVideo = await customer.video()?.path();
  await staffContext.close();
  await phoneContext.close();
  if (!staffVideo || !phoneVideo) throw new Error('Videos were not recorded.');
  renameSync(staffVideo, `${OUT}/demo-staff.webm`);
  renameSync(phoneVideo, `${OUT}/demo-phone.webm`);
});
