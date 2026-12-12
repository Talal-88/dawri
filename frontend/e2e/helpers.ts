import { expect, type APIRequestContext, type Page } from '@playwright/test';

export const BRANCH = 'demo';
export const STAFF = { email: 'staff1@dawri.test', counter: 'Counter 1' };
export const ADMIN_EMAIL = 'admin@dawri.test';
export const STAFF_PASSWORD = process.env.SEED_STAFF_PASSWORD ?? 'DawriStaff-2026';
export const ADMIN_PASSWORD = process.env.SEED_ADMIN_PASSWORD ?? 'DawriAdmin-2026';

const API = '/api/v1';

async function staffHeaders(request: APIRequestContext): Promise<Record<string, string>> {
  const login = await request.post(`${API}/auth/login`, {
    data: { email: STAFF.email, password: STAFF_PASSWORD },
  });
  expect(login.ok()).toBeTruthy();
  const { access_token: token } = (await login.json()) as { access_token: string };
  return { Authorization: `Bearer ${token}` };
}

/**
 * Put staff1 at Counter 1 and serve everyone still in its queue, so a test starts with an
 * empty line no matter what ran before (or what a failed attempt left behind).
 */
export async function emptyCounterQueue(request: APIRequestContext): Promise<void> {
  const headers = await staffHeaders(request);
  const branch = (await (await request.get(`${API}/staff/branch`, { headers })).json()) as {
    counters: { id: number; name: string }[];
  };
  const counter = branch.counters.find((c) => c.name === STAFF.counter);
  if (!counter) throw new Error(`${STAFF.counter} is missing; run the seed script.`);
  await request.post(`${API}/staff/sessions`, { headers, data: { counter_id: counter.id } });

  for (let round = 0; round < 200; round += 1) {
    const queue = (await (await request.get(`${API}/staff/queue`, { headers })).json()) as {
      current: { id: number; status: string } | null;
    };
    const current = queue.current;
    if (current?.status === 'called') {
      await request.post(`${API}/staff/tickets/${current.id}/serve`, { headers });
      continue;
    }
    // Completes a ticket still being served, then calls the next one (null when nobody waits).
    const next = await request.post(`${API}/staff/call-next`, { headers });
    const body = (await next.json()) as { ticket: { id: number } | null };
    if (body.ticket === null) {
      return;
    }
  }
  throw new Error('The queue did not empty.');
}

/** Join the demo branch through the API as a new device (for background customers). */
export async function joinByApi(request: APIRequestContext, prefix: string): Promise<void> {
  const services = (await (await request.get(`${API}/branches/${BRANCH}/services`)).json()) as {
    id: number;
    prefix: string;
  }[];
  const service = services.find((s) => s.prefix === prefix);
  if (!service) throw new Error(`No service ${prefix}`);
  const response = await request.post(`${API}/branches/${BRANCH}/tickets`, {
    data: { service_id: service.id },
  });
  expect(response.status()).toBe(201);
}

export async function logIn(page: Page, email: string, password: string): Promise<void> {
  await page.goto('/login');
  await page.getByLabel('Email').fill(email);
  await page.getByLabel('Password').fill(password);
  await page.getByRole('button', { name: 'Log in' }).click();
  await expect(page).toHaveURL(/\/staff/);
}

/** Log in as staff1 and get to the dashboard of Counter 1. */
export async function openCounter(page: Page): Promise<void> {
  await logIn(page, STAFF.email, STAFF_PASSWORD);
  const pick = page.getByRole('button', { name: `Work at ${STAFF.counter}` });
  const callNext = page.getByRole('button', { name: 'Call next', exact: true });
  await expect(pick.or(callNext)).toBeVisible();
  if (await pick.isVisible()) await pick.click();
  await expect(callNext).toBeVisible();
}
