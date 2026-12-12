import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { createMemoryRouter, RouterProvider } from 'react-router';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import { JoinPage } from '../src/pages/customer/JoinPage';
import { findByBranch, saveTicket } from '../src/lib/ticketStore';

const BRANCH = {
  id: 1,
  name: 'Demo Branch',
  slug: 'demo',
  status: 'open',
  timezone: 'Asia/Muscat',
};
const SERVICES = [
  {
    id: 1,
    name_en: 'General',
    name_ar: 'خدمات عامة',
    prefix: 'A',
    is_open: true,
    waiting_count: 4,
    estimated_wait_min: 12,
  },
  {
    id: 2,
    name_en: 'Accounts',
    name_ar: 'الحسابات',
    prefix: 'B',
    is_open: false,
    waiting_count: 0,
    estimated_wait_min: 0,
  },
];

type Route = (url: string, init?: RequestInit) => [number, unknown];

function mockApi(route: Route) {
  return vi.spyOn(globalThis, 'fetch').mockImplementation((input, init) => {
    const [status, body] = route(String(input), init);
    return Promise.resolve(new Response(JSON.stringify(body), { status }));
  });
}

const baseRoutes: Route = (url) => {
  if (url.endsWith('/branches/demo')) return [200, BRANCH];
  if (url.endsWith('/branches/demo/services')) return [200, SERVICES];
  return [404, { error: { code: 'not_found', message: 'Not found' } }];
};

function renderJoin() {
  const router = createMemoryRouter(
    [
      { path: '/b/:slug', element: <JoinPage /> },
      { path: '/t/:ticketId', element: <p>ticket page {window.location.pathname}</p> },
    ],
    { initialEntries: ['/b/demo'] },
  );
  render(<RouterProvider router={router} />);
  return router;
}

beforeEach(() => {
  localStorage.clear();
});

describe('JoinPage', () => {
  it('lists the services with waiting people and estimated wait', async () => {
    mockApi(baseRoutes);
    renderJoin();

    expect(await screen.findByRole('heading', { name: 'Demo Branch' })).toBeInTheDocument();
    expect(screen.getByText('4 people waiting · About 12 min')).toBeInTheDocument();
    expect(screen.getByText('خدمات عامة')).toHaveAttribute('lang', 'ar');
    expect(screen.getByRole('button', { name: /Accounts/ })).toBeDisabled();
  });

  it('joins, stores the token and opens the ticket page', async () => {
    mockApi((url, init) => {
      if (init?.method === 'POST') return [201, { ticket: { id: 42 }, token: 'secret' }];
      return baseRoutes(url, init);
    });
    const router = renderJoin();

    await userEvent.click(await screen.findByRole('button', { name: /General/ }));

    expect(router.state.location.pathname).toBe('/t/42');
    expect(findByBranch('demo')?.token).toBe('secret');
  });

  it('sends the device to its existing ticket', async () => {
    saveTicket('demo', 9, 'old');
    mockApi((url, init) => {
      if (init?.method === 'POST') {
        return [
          409,
          { error: { code: 'active_ticket_exists', message: 'exists', details: { ticket_id: 9 } } },
        ];
      }
      // Reading the stored ticket fails for a moment, so the page still offers to join.
      if (url.endsWith('/tickets/9')) return [503, { error: { code: 'x', message: 'x' } }];
      return baseRoutes(url, init);
    });
    const router = renderJoin();

    await userEvent.click(await screen.findByRole('button', { name: /General/ }));

    expect(router.state.location.pathname).toBe('/t/9');
  });

  it('shows the active ticket instead of letting the device join again', async () => {
    saveTicket('demo', 9, 'old');
    mockApi((url, init) => {
      if (url.endsWith('/tickets/9')) return [200, { id: 9, code: 'A-007', status: 'waiting' }];
      return baseRoutes(url, init);
    });
    renderJoin();

    expect(
      await screen.findByText('You already have ticket A-007 in this branch.'),
    ).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'View my ticket' })).toHaveAttribute('href', '/t/9');
    expect(screen.getByRole('button', { name: /General/ })).toBeDisabled();
  });

  it('explains a rate limit', async () => {
    mockApi((url, init) => {
      if (init?.method === 'POST') {
        return [429, { error: { code: 'rate_limited', message: 'Too many requests' } }];
      }
      return baseRoutes(url, init);
    });
    renderJoin();

    await userEvent.click(await screen.findByRole('button', { name: /General/ }));

    expect(await screen.findByRole('alert')).toHaveTextContent(/wait a minute/);
  });

  it('shows a closed branch and blocks joining', async () => {
    mockApi((url, init) => {
      if (url.endsWith('/branches/demo')) return [200, { ...BRANCH, status: 'closed' }];
      return baseRoutes(url, init);
    });
    renderJoin();

    expect(await screen.findByText('This branch is closed right now.')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /General/ })).toBeDisabled();
  });

  it('shows not found for an unknown branch', async () => {
    mockApi(() => [404, { error: { code: 'branch_not_found', message: 'Not found' } }]);
    renderJoin();

    expect(await screen.findByRole('heading', { name: 'Branch not found' })).toBeInTheDocument();
  });
});
