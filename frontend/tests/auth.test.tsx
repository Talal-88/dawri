import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { createMemoryRouter, RouterProvider } from 'react-router';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import { loadSession, saveSession } from '../src/auth/session';
import { routes } from '../src/router';

const STAFF = {
  id: 2,
  email: 'staff1@dawri.test',
  full_name: 'Staff One',
  role: 'staff',
  branch_id: 1,
  is_active: true,
};

type Route = (url: string, init?: RequestInit) => [number, unknown];

function mockApi(route: Route) {
  return vi.spyOn(globalThis, 'fetch').mockImplementation((input, init) => {
    const [status, body] = route(String(input), init);
    return Promise.resolve(new Response(JSON.stringify(body), { status }));
  });
}

function renderAt(path: string) {
  const router = createMemoryRouter(routes, { initialEntries: [path] });
  render(<RouterProvider router={router} />);
  return router;
}

const unauthorized: [number, unknown] = [
  401,
  { error: { code: 'invalid_token', message: 'Invalid token' } },
];

beforeEach(() => {
  sessionStorage.clear();
});

describe('session storage', () => {
  it('keeps the token until it expires', () => {
    saveSession('abc', 60, 1000);

    expect(loadSession(2000)).toEqual({ token: 'abc', expiresAt: 61_000 });
    expect(loadSession(61_000)).toBeNull();
  });
});

describe('staff login', () => {
  it('sends visitors of the staff page to the login page', async () => {
    const router = renderAt('/staff');

    expect(await screen.findByRole('heading', { name: 'Staff login' })).toBeInTheDocument();
    expect(router.state.location.search).toBe('?next=%2Fstaff');
  });

  it('logs in, keeps the token and returns to the page that was asked for', async () => {
    const fetchMock = mockApi((url) => {
      if (url.endsWith('/auth/login')) {
        return [200, { access_token: 'jwt', token_type: 'bearer', expires_in: 3600 }];
      }
      if (url.endsWith('/auth/me')) return [200, STAFF];
      return [404, { error: { code: 'not_found', message: 'x' } }];
    });
    const router = renderAt('/login?next=%2Fadmin');

    await userEvent.type(screen.getByLabelText('Email'), 'staff1@dawri.test');
    await userEvent.type(screen.getByLabelText('Password'), 'secret-password');
    await userEvent.click(screen.getByRole('button', { name: 'Log in' }));

    await vi.waitFor(() => expect(router.state.location.pathname).toBe('/admin'));
    expect(loadSession()?.token).toBe('jwt');
    expect(await screen.findByText('Staff One')).toBeInTheDocument();
    const meCall = fetchMock.mock.calls.find(([url]) => String(url).endsWith('/auth/me'));
    expect(new Headers(meCall?.[1]?.headers).get('Authorization')).toBe('Bearer jwt');
  });

  it('shows a clear message for a wrong password', async () => {
    mockApi(() => unauthorized);
    renderAt('/login');

    await userEvent.type(screen.getByLabelText('Email'), 'staff1@dawri.test');
    await userEvent.type(screen.getByLabelText('Password'), 'wrong');
    await userEvent.click(screen.getByRole('button', { name: 'Log in' }));

    expect(await screen.findByRole('alert')).toHaveTextContent('Wrong email or password.');
    expect(loadSession()).toBeNull();
  });

  it('never redirects to another site after login', async () => {
    saveSession('jwt', 3600);
    mockApi(() => [200, STAFF]);
    const router = renderAt('/login?next=%2F%2Fevil.example');

    await vi.waitFor(() => expect(router.state.location.pathname).toBe('/staff'));
  });

  it('drops an expired or revoked token', async () => {
    saveSession('old', 3600);
    mockApi(() => unauthorized);
    renderAt('/staff');

    expect(await screen.findByRole('heading', { name: 'Staff login' })).toBeInTheDocument();
    expect(loadSession()).toBeNull();
  });

  it('logs out', async () => {
    saveSession('jwt', 3600);
    mockApi((url) => (url.endsWith('/auth/me') ? [200, STAFF] : [200, {}]));
    renderAt('/');

    await userEvent.click(await screen.findByRole('button', { name: 'Log out' }));

    expect(loadSession()).toBeNull();
    expect(screen.queryByText('Staff One')).not.toBeInTheDocument();
  });
});
