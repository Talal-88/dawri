import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { createMemoryRouter, RouterProvider } from 'react-router';
import { beforeAll, beforeEach, describe, expect, it, vi } from 'vitest';

import type {
  AuditEntry,
  BranchAdmin,
  CounterAdmin,
  ServiceAdmin,
  UserAdmin,
} from '../src/api/admin';
import { saveSession } from '../src/auth/session';
import { describeError } from '../src/lib/errors';
import { ApiError } from '../src/api/client';
import { routes } from '../src/router';

const ADMIN = {
  id: 1,
  email: 'admin@dawri.test',
  full_name: 'Admin User',
  role: 'admin',
  branch_id: null,
  is_active: true,
};

function conflict(code: string, message: string): [number, unknown] {
  return [409, { error: { code, message } }];
}

/** In-memory admin backend with just enough rules to drive the panel. */
class FakeAdminBackend {
  role = 'admin';
  branches: BranchAdmin[] = [
    {
      id: 1,
      name: 'Demo Branch',
      slug: 'demo',
      timezone: 'Asia/Muscat',
      status: 'open',
      no_show_hold_min: 5,
      join_url: 'http://localhost:8080/b/demo',
      created_at: '2026-12-01T08:00:00Z',
    },
  ];
  services: ServiceAdmin[] = [
    {
      id: 1,
      branch_id: 1,
      name_en: 'General',
      name_ar: 'عام',
      prefix: 'A',
      opens_at: null,
      closes_at: null,
      default_service_min: 5,
      is_active: true,
    },
    {
      id: 2,
      branch_id: 1,
      name_en: 'Accounts',
      name_ar: 'حسابات',
      prefix: 'B',
      opens_at: '08:00:00',
      closes_at: '14:00:00',
      default_service_min: 6,
      is_active: true,
    },
  ];
  counters: CounterAdmin[] = [
    {
      id: 1,
      branch_id: 1,
      name: 'Counter 1',
      is_active: true,
      services: [{ id: 1, name_en: 'General', prefix: 'A' }],
    },
  ];
  users: UserAdmin[] = [
    {
      id: 2,
      email: 'staff1@dawri.test',
      full_name: 'Staff One',
      role: 'staff',
      branch_id: 1,
      is_active: true,
      last_login_at: null,
      created_at: '2026-12-01T08:00:00Z',
    },
  ];
  audit: AuditEntry[] = Array.from({ length: 60 }, (_, i) => ({
    id: 100 - i,
    created_at: '2026-12-12T07:00:00Z',
    action: i % 2 ? 'serve' : 'call_next',
    actor_user_id: 2,
    actor_name: 'Staff One',
    branch_id: 1,
    ticket_id: 1,
    payload: { code: `A-${String(60 - i).padStart(3, '0')}`, counter: 'Counter 1' },
  }));
  requests: { method: string; path: string; body: Record<string, unknown> | null }[] = [];

  handle(url: string, init?: RequestInit): [number, unknown] {
    const method = init?.method ?? 'GET';
    const full = url.replace('/api/v1', '');
    const [path, query = ''] = full.split('?');
    const body = init?.body ? (JSON.parse(String(init.body)) as Record<string, unknown>) : null;
    this.requests.push({ method, path, body });

    if (path === '/auth/me') return [200, { ...ADMIN, role: this.role }];
    if (path === '/admin/branches' && method === 'GET') return [200, this.branches];
    if (path === '/admin/branches' && method === 'POST') {
      if (this.branches.some((b) => b.slug === body?.slug)) {
        return conflict('slug_taken', 'Another branch already uses this link name.');
      }
      const created = {
        ...(body as object),
        id: 2,
        status: 'closed',
        join_url: `http://localhost:8080/b/${String(body?.slug)}`,
        created_at: 'now',
      } as BranchAdmin;
      this.branches.push(created);
      return [201, created];
    }
    let m = /^\/admin\/branches\/(\d+)\/status$/.exec(path);
    if (m) {
      const branch = this.branches.find((b) => b.id === Number(m?.[1]));
      if (branch) branch.status = body?.status as BranchAdmin['status'];
      return [200, branch];
    }
    m = /^\/admin\/branches\/(\d+)$/.exec(path);
    if (m && method === 'PATCH') {
      const branch = this.branches.find((b) => b.id === Number(m?.[1]));
      Object.assign(branch ?? {}, body);
      return [200, branch];
    }
    if (/^\/admin\/branches\/\d+\/services$/.test(path)) {
      if (method === 'GET') return [200, this.services];
      if (this.services.some((s) => s.prefix === body?.prefix)) {
        return conflict('prefix_taken', 'This letter is already used in the branch.');
      }
      const created = { ...(body as object), id: 3, branch_id: 1, is_active: true } as ServiceAdmin;
      this.services.push(created);
      return [201, created];
    }
    m = /^\/admin\/services\/(\d+)$/.exec(path);
    if (m) {
      const service = this.services.find((s) => s.id === Number(m?.[1]));
      Object.assign(service ?? {}, body);
      return [200, service];
    }
    if (/^\/admin\/branches\/\d+\/counters$/.test(path)) {
      if (method === 'GET') return [200, this.counters];
      const ids = (body?.service_ids as number[]) ?? [];
      const created: CounterAdmin = {
        id: 2,
        branch_id: 1,
        name: String(body?.name),
        is_active: true,
        services: this.services
          .filter((s) => ids.includes(s.id))
          .map(({ id, name_en, prefix }) => ({ id, name_en, prefix })),
      };
      this.counters.push(created);
      return [201, created];
    }
    m = /^\/admin\/counters\/(\d+)$/.exec(path);
    if (m) {
      const counter = this.counters.find((c) => c.id === Number(m?.[1]));
      if (body?.is_active === false)
        return conflict(
          'counter_in_use',
          'Someone is working at this counter. Ask them to stop first.',
        );
      return [200, counter];
    }
    if (path === '/admin/users' && method === 'GET') return [200, this.users];
    if (path === '/admin/users' && method === 'POST') {
      if (String(body?.password).length < 10) {
        return [
          422,
          {
            error: {
              code: 'validation_error',
              message: 'The request is not valid.',
              details: [
                { loc: ['body', 'password'], msg: 'String should have at least 10 characters' },
              ],
            },
          },
        ];
      }
      const created = {
        ...(body as object),
        id: 3,
        is_active: true,
        last_login_at: null,
        created_at: 'now',
      } as UserAdmin;
      this.users.push(created);
      return [201, created];
    }
    m = /^\/admin\/users\/(\d+)$/.exec(path);
    if (m) {
      const user = this.users.find((u) => u.id === Number(m?.[1]));
      if (body && 'is_active' in body) Object.assign(user ?? {}, { is_active: body.is_active });
      return [200, user];
    }
    if (path === '/admin/audit-logs') {
      const params = new URLSearchParams(query);
      const before = Number(params.get('before_id') ?? Infinity);
      const action = params.get('action');
      const limit = Number(params.get('limit') ?? 50);
      const rows = this.audit.filter((e) => e.id < before && (!action || e.action === action));
      const page = rows.slice(0, limit);
      return [200, { items: page, next_before_id: rows.length > limit ? page.at(-1)?.id : null }];
    }
    return [404, { error: { code: 'not_found', message: path } }];
  }
}

let backend: FakeAdminBackend;

function renderAdmin(path = '/admin') {
  saveSession('jwt', 3600);
  vi.spyOn(globalThis, 'fetch').mockImplementation((input, init) => {
    const url = String(input);
    if (url.includes('/qr.')) {
      return Promise.resolve(
        new Response(new Blob(['png'], { type: 'image/png' }), { status: 200 }),
      );
    }
    const [status, body] = backend.handle(url, init);
    return Promise.resolve(new Response(JSON.stringify(body), { status }));
  });
  const router = createMemoryRouter(routes, { initialEntries: [path] });
  render(<RouterProvider router={router} />);
  return router;
}

// The admin panel is lazy-loaded: import it once up front so tests do not wait for the bundle.
beforeAll(async () => {
  await import('../src/pages/admin/AdminPage');
});

beforeEach(() => {
  sessionStorage.clear();
  backend = new FakeAdminBackend();
  vi.stubGlobal(
    'URL',
    Object.assign(URL, { createObjectURL: () => 'blob:qr', revokeObjectURL: () => undefined }),
  );
});

describe('describeError', () => {
  it('lists the fields of a validation error', () => {
    const error = new ApiError(422, {
      code: 'validation_error',
      message: 'The request is not valid.',
      details: [
        { loc: ['body', 'password'], msg: 'String should have at least 10 characters' },
        { loc: ['body'], msg: 'Value error, Staff accounts need a branch' },
      ],
    });
    expect(describeError(error)).toBe(
      'password: String should have at least 10 characters; Staff accounts need a branch',
    );
    expect(describeError(new TypeError('x'))).toMatch(/Could not reach/);
  });
});

describe('AdminPage', () => {
  it('is only for admins', async () => {
    backend.role = 'staff';
    renderAdmin();

    expect(await screen.findByRole('heading', { name: 'Admins only' })).toBeInTheDocument();
  });

  it('changes the queue status and shows the QR code', async () => {
    renderAdmin();

    expect(await screen.findByTestId('branch-status')).toHaveTextContent('open');
    expect(await screen.findByAltText('QR code for http://localhost:8080/b/demo')).toHaveAttribute(
      'src',
      'blob:qr',
    );
    expect(screen.getByRole('link', { name: 'Print poster' })).toHaveAttribute(
      'href',
      '/admin/poster/1',
    );

    await userEvent.click(screen.getByRole('button', { name: 'Pause' }));

    expect(await screen.findByTestId('branch-status')).toHaveTextContent('paused');
    expect(screen.getByRole('button', { name: 'Pause' })).toHaveAttribute('aria-pressed', 'true');
    expect(backend.requests.at(-1)).toEqual({
      method: 'POST',
      path: '/admin/branches/1/status',
      body: { status: 'paused' },
    });
  });

  it('creates a branch and opens its services', async () => {
    const router = renderAdmin();
    await userEvent.click(await screen.findByRole('button', { name: 'New branch' }));
    const heading = screen.getByRole('heading', { name: 'New branch', level: 2 });
    const form = within(heading.closest('section') as HTMLElement);

    await userEvent.type(form.getByLabelText('Branch name'), 'Sohar Branch');
    await userEvent.type(form.getByLabelText(/^Link name/), 'demo');
    await userEvent.click(form.getByRole('button', { name: 'Create branch' }));
    expect(await form.findByRole('alert')).toHaveTextContent(
      'Another branch already uses this link name.',
    );

    await userEvent.clear(form.getByLabelText(/^Link name/));
    await userEvent.type(form.getByLabelText(/^Link name/), 'sohar');
    await userEvent.click(form.getByRole('button', { name: 'Create branch' }));

    await vi.waitFor(() => expect(router.state.location.search).toBe('?branch=2&tab=services'));
    expect(screen.getByRole('option', { name: 'Sohar Branch' })).toBeInTheDocument();
  });

  it('adds and edits services', async () => {
    renderAdmin('/admin?tab=services');

    expect(await screen.findByText('08:00 - 14:00')).toBeInTheDocument();
    await userEvent.type(screen.getByLabelText('Name (English)'), 'Care');
    await userEvent.type(screen.getByLabelText('Name (Arabic)'), 'رعاية');
    await userEvent.type(screen.getByLabelText(/^Ticket letter/), 'a');
    await userEvent.click(screen.getByRole('button', { name: 'Add service' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('already used');

    await userEvent.clear(screen.getByLabelText(/^Ticket letter/));
    await userEvent.type(screen.getByLabelText(/^Ticket letter/), 'c');
    await userEvent.click(screen.getByRole('button', { name: 'Add service' }));
    expect(await screen.findByText('Care')).toBeInTheDocument();
    expect(
      backend.requests.find(
        (r) => r.method === 'POST' && r.path.endsWith('/services') && r.body?.prefix === 'C',
      ),
    ).toBeTruthy();

    await userEvent.click(screen.getByRole('button', { name: 'Edit Accounts' }));
    expect(screen.getByLabelText('Opens at')).toHaveValue('08:00');
    await userEvent.clear(screen.getByLabelText('Opens at'));
    await userEvent.click(screen.getByRole('button', { name: 'Save service' }));

    expect(backend.requests.find((r) => r.method === 'PATCH')?.body).toMatchObject({
      prefix: 'B',
      opens_at: null,
    });
  });

  it('adds a counter with its services and explains a refused deactivation', async () => {
    renderAdmin('/admin?tab=counters');

    await userEvent.type(await screen.findByLabelText('Counter name'), 'Counter 2');
    await userEvent.click(screen.getByRole('checkbox', { name: 'B Accounts' }));
    await userEvent.click(screen.getByRole('button', { name: 'Add counter' }));

    const list = screen.getByRole('list', { name: 'Counters' });
    expect(await within(list).findByText('Counter 2')).toBeInTheDocument();
    expect(backend.requests.find((r) => r.method === 'POST')?.body).toEqual({
      name: 'Counter 2',
      service_ids: [2],
    });

    await userEvent.click(within(list).getAllByRole('button', { name: 'Deactivate' })[0]);
    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Someone is working at this counter',
    );
  });

  it('creates staff accounts and shows field errors', async () => {
    renderAdmin('/admin?tab=staff');

    await userEvent.type(await screen.findByLabelText('Full name'), 'New Person');
    await userEvent.type(screen.getByLabelText('Email'), 'new@dawri.test');
    const password = screen.getByLabelText(/^Temporary password/);
    password.removeAttribute('minlength');
    await userEvent.type(password, 'short');
    await userEvent.click(screen.getByRole('button', { name: 'Create account' }));
    expect(await screen.findByRole('alert')).toHaveTextContent(
      'password: String should have at least 10 characters',
    );

    await userEvent.clear(password);
    await userEvent.type(password, 'long-enough-password');
    await userEvent.click(screen.getByRole('button', { name: 'Create account' }));

    expect(await screen.findByText('Account created for new@dawri.test.')).toBeInTheDocument();
    expect(screen.getByText('New Person')).toBeInTheDocument();

    await userEvent.click(screen.getByRole('button', { name: 'Deactivate Staff One' }));
    expect(await screen.findByRole('button', { name: 'Activate Staff One' })).toBeInTheDocument();
  });

  it('pages and filters the audit log', async () => {
    renderAdmin('/admin?tab=audit');

    expect(await screen.findAllByRole('row')).toHaveLength(51);
    await userEvent.click(screen.getByRole('button', { name: 'Load more' }));
    expect(await screen.findAllByRole('row')).toHaveLength(61);
    expect(screen.queryByRole('button', { name: 'Load more' })).not.toBeInTheDocument();

    await userEvent.selectOptions(screen.getByLabelText('Action'), 'serve');
    await vi.waitFor(() => expect(screen.getAllByRole('row')).toHaveLength(31));
    expect(screen.getAllByText('code=A-059 · counter=Counter 1')).toHaveLength(1);
  });

  it('prints a poster with the QR code', async () => {
    renderAdmin('/admin/poster/1');

    expect(await screen.findByRole('heading', { name: 'Demo Branch' })).toBeInTheDocument();
    expect(await screen.findByAltText(/QR code for/)).toBeInTheDocument();
    const print = vi.spyOn(window, 'print').mockImplementation(() => undefined);
    await userEvent.click(screen.getByRole('button', { name: 'Print' }));
    expect(print).toHaveBeenCalled();
  });
});
