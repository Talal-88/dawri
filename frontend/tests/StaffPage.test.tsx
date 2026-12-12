import { act, render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { createMemoryRouter, RouterProvider } from 'react-router';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import type { StaffTicket } from '../src/api/staff';
import { saveSession } from '../src/auth/session';
import { routes } from '../src/router';
import { FakeWebSocket } from './fakeWebSocket';

const GENERAL = { id: 1, name_en: 'General', prefix: 'A' };
const ACCOUNTS = { id: 2, name_en: 'Accounts', prefix: 'B' };

function ticket(id: number, code: string, overrides: Partial<StaffTicket> = {}): StaffTicket {
  return {
    id,
    code,
    status: 'waiting',
    service_id: 1,
    counter_id: null,
    recall_count: 0,
    created_at: new Date(Date.now() - 5 * 60_000).toISOString(),
    called_at: null,
    finished_at: null,
    ...overrides,
  };
}

/** A tiny in-memory staff backend, enough to drive the dashboard. */
class FakeStaffBackend {
  session: { id: number; counter_id: number; counter_name: string } | null = null;
  current: StaffTicket | null = null;
  waiting: StaffTicket[] = [ticket(11, 'A-001'), ticket(12, 'A-002')];
  missed: StaffTicket[] = [];
  queueLoads = 0;
  requests: { method: string; url: string; body: unknown }[] = [];
  unauthorized = false;

  handle(url: string, init?: RequestInit): [number, unknown] {
    const method = init?.method ?? 'GET';
    const path = url.replace('/api/v1', '');
    this.requests.push({
      method,
      url: path,
      body: init?.body ? JSON.parse(String(init.body)) : null,
    });
    if (this.unauthorized) return [401, { error: { code: 'invalid_token', message: 'x' } }];

    if (path === '/auth/me') {
      return [
        200,
        {
          id: 2,
          email: 's@d.test',
          full_name: 'Staff One',
          role: 'staff',
          branch_id: 1,
          is_active: true,
        },
      ];
    }
    if (path === '/staff/branch') {
      return [
        200,
        {
          branch: {
            id: 1,
            name: 'Demo Branch',
            slug: 'demo',
            status: 'open',
            timezone: 'Asia/Muscat',
          },
          services: [GENERAL, ACCOUNTS],
          counters: [
            {
              id: 1,
              name: 'Counter 1',
              services: [GENERAL, ACCOUNTS],
              busy: this.session !== null,
              occupied_by: null,
              mine: this.session !== null,
            },
            {
              id: 2,
              name: 'Counter 2',
              services: [GENERAL],
              busy: true,
              occupied_by: 'Sara',
              mine: false,
            },
          ],
        },
      ];
    }
    if (path === '/staff/sessions' && method === 'POST') {
      this.session = { id: 1, counter_id: 1, counter_name: 'Counter 1' };
      return [
        201,
        { ...this.session, services: [GENERAL, ACCOUNTS], started_at: '2026-12-12T07:00:00Z' },
      ];
    }
    if (path === '/staff/sessions/current' && method === 'DELETE') {
      this.session = null;
      return [204, null];
    }
    if (path === '/staff/queue') {
      this.queueLoads += 1;
      if (this.session === null) {
        return [409, { error: { code: 'no_active_session', message: 'Choose a counter first.' } }];
      }
      return [
        200,
        {
          session: {
            ...this.session,
            services: [GENERAL, ACCOUNTS],
            started_at: '2026-12-12T07:00:00Z',
          },
          current: this.current,
          waiting: this.waiting,
          missed: this.missed,
          no_show_hold_min: 5,
        },
      ];
    }
    if (path === '/staff/call-next') {
      if (this.current?.status === 'called') {
        return [409, { error: { code: 'ticket_still_called', message: 'Still called.' } }];
      }
      const next = this.waiting.shift() ?? null;
      this.current = next && {
        ...next,
        status: 'called',
        counter_id: 1,
        called_at: new Date().toISOString(),
      };
      return [200, { ticket: this.current }];
    }
    const action = /^\/staff\/tickets\/(\d+)\/([a-z-]+)$/.exec(path);
    if (action) {
      const id = Number(action[1]);
      const name = action[2];
      if (name === 'serve' && this.current) this.current = { ...this.current, status: 'serving' };
      if (name === 'complete') this.current = null;
      if (name === 'no-show' && this.current) {
        this.missed = [
          { ...this.current, status: 'no_show', finished_at: new Date().toISOString() },
        ];
        this.current = null;
      }
      if (name === 'recall') {
        const missed = this.missed.find((t) => t.id === id);
        if (missed) {
          this.current = { ...missed, status: 'called', recall_count: 1 };
          this.missed = [];
        }
      }
      if (name === 'transfer') {
        this.current = null;
        return [200, ticket(20, 'B-001', { service_id: 2 })];
      }
      return [200, this.current];
    }
    return [404, { error: { code: 'not_found', message: path } }];
  }
}

let backend: FakeStaffBackend;

function renderStaff() {
  saveSession('jwt', 3600);
  vi.spyOn(globalThis, 'fetch').mockImplementation((input, init) => {
    const [status, body] = backend.handle(String(input), init);
    return Promise.resolve(new Response(status === 204 ? null : JSON.stringify(body), { status }));
  });
  const router = createMemoryRouter(routes, { initialEntries: ['/staff'] });
  render(<RouterProvider router={router} />);
  return router;
}

async function startAtCounter1() {
  renderStaff();
  await userEvent.click(await screen.findByRole('button', { name: 'Work at Counter 1' }));
  await screen.findByRole('heading', { name: 'Counter 1' });
}

beforeEach(() => {
  sessionStorage.clear();
  backend = new FakeStaffBackend();
  FakeWebSocket.instances = [];
  vi.stubGlobal('WebSocket', FakeWebSocket);
});

afterEach(() => {
  vi.unstubAllGlobals();
});

describe('StaffPage', () => {
  it('lets staff pick a free counter', async () => {
    renderStaff();

    expect(await screen.findByText('In use by Sara')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Work at Counter 2' })).toBeDisabled();

    await userEvent.click(screen.getByRole('button', { name: 'Work at Counter 1' }));

    expect(await screen.findByRole('heading', { name: 'Counter 1' })).toBeInTheDocument();
    const list = screen.getByRole('list', { name: 'Waiting list' });
    expect(
      within(list)
        .getAllByRole('listitem')
        .map((li) => li.textContent),
    ).toEqual(['A-0015 min', 'A-0025 min']);
  });

  it('calls next, blocks a second call, then serves and completes with shortcuts', async () => {
    await startAtCounter1();

    await userEvent.click(screen.getByRole('button', { name: 'Call next' }));
    expect(await screen.findByLabelText('Current ticket')).toHaveTextContent('A-001');
    expect(screen.getByRole('button', { name: 'Call next' })).toBeDisabled();

    await userEvent.keyboard('s');
    expect(await screen.findByText(/Being served/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Complete and call next' })).toBeEnabled();

    await userEvent.keyboard('c');
    expect(await screen.findByText('Nobody at the counter.')).toBeInTheDocument();
    expect(backend.requests.map((r) => r.url)).toContain('/staff/tickets/11/complete');
  });

  it('marks a no-show and recalls it from the missed list', async () => {
    await startAtCounter1();
    await userEvent.click(screen.getByRole('button', { name: 'Call next' }));
    await userEvent.click(await screen.findByRole('button', { name: 'No-show' }));

    const missed = await screen.findByRole('list', { name: 'Missed customers' });
    expect(within(missed).getByText(/left$/)).toBeInTheDocument();

    await userEvent.click(within(missed).getByRole('button', { name: 'Recall A-001' }));

    expect(await screen.findByText(/recalled 1x/)).toBeInTheDocument();
  });

  it('transfers the current customer to another service', async () => {
    await startAtCounter1();
    await userEvent.click(screen.getByRole('button', { name: 'Call next' }));
    await screen.findByLabelText('Current ticket');

    await userEvent.selectOptions(screen.getByLabelText('Transfer to'), '2');
    await userEvent.click(screen.getByRole('button', { name: 'Transfer' }));

    expect(await screen.findByText('A-001 moved to B-001.')).toBeInTheDocument();
    expect(backend.requests.at(-2)).toEqual({
      method: 'POST',
      url: '/staff/tickets/11/transfer',
      body: { service_id: 2 },
    });
  });

  it('says so when nobody is waiting', async () => {
    backend.waiting = [];
    await startAtCounter1();

    await userEvent.click(screen.getByRole('button', { name: 'Call next' }));

    expect(await screen.findByText('Nobody is waiting.', { selector: 'div' })).toBeInTheDocument();
  });

  it('reloads the queue on live events, once per burst', async () => {
    await startAtCounter1();
    const socket = await vi.waitFor(() => FakeWebSocket.latest());
    expect(socket.url).toMatch(/\/ws\/staff\?token=jwt$/);
    act(() => socket.open());
    const before = backend.queueLoads;
    backend.waiting.push(ticket(13, 'A-003'));

    act(() => {
      socket.emit('queue.changed', { service_ids: [1], reason: 'join' });
      socket.emit('queue.changed', { service_ids: [1], reason: 'join' });
    });

    expect(await screen.findByText('A-003')).toBeInTheDocument();
    expect(backend.queueLoads).toBe(before + 1);
  });

  it('goes back to the counter list after changing counter', async () => {
    await startAtCounter1();

    await userEvent.click(screen.getByRole('button', { name: 'Change counter' }));

    expect(await screen.findByRole('heading', { name: 'Choose your counter' })).toBeInTheDocument();
  });

  it('returns to login when the token is rejected', async () => {
    await startAtCounter1();
    backend.unauthorized = true;

    await userEvent.click(screen.getByRole('button', { name: 'Call next' }));

    expect(await screen.findByRole('heading', { name: 'Staff login' })).toBeInTheDocument();
  });
});
