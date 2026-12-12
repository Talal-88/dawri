import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { createMemoryRouter, RouterProvider } from 'react-router';
import { beforeAll, beforeEach, describe, expect, it, vi } from 'vitest';

import { saveSession } from '../src/auth/session';
import { routes } from '../src/router';

const SUMMARY = {
  branch_id: 1,
  date_from: '2026-12-06',
  date_to: '2026-12-12',
  total: 42,
  served: 35,
  no_show: 4,
  left: 3,
  transferred: 0,
  avg_wait_min: 12.4,
  p90_wait_min: 25,
  avg_service_min: 6.1,
  by_service: [
    {
      service_id: 1,
      name_en: 'General',
      prefix: 'A',
      total: 30,
      served: 26,
      avg_wait_min: 10,
      avg_service_min: 5.5,
    },
  ],
  by_day: [
    { day: '2026-12-11', total: 20, served: 17 },
    { day: '2026-12-12', total: 22, served: 18 },
  ],
};

let requested: string[];

// The admin panel is lazy-loaded: import it once up front so tests do not wait for the bundle.
beforeAll(async () => {
  await import('../src/pages/admin/AdminPage');
});

beforeEach(() => {
  requested = [];
  sessionStorage.clear();
  vi.stubGlobal(
    'ResizeObserver',
    class {
      observe() {}
      unobserve() {}
      disconnect() {}
    },
  );
  vi.stubGlobal(
    'URL',
    Object.assign(URL, { createObjectURL: () => 'blob:csv', revokeObjectURL: () => undefined }),
  );
  saveSession('jwt', 3600);
  vi.spyOn(globalThis, 'fetch').mockImplementation((input) => {
    const url = String(input);
    requested.push(url);
    const json = (body: unknown) =>
      Promise.resolve(new Response(JSON.stringify(body), { status: 200 }));
    if (url.includes('/auth/me')) {
      return json({
        id: 1,
        email: 'a@x',
        full_name: 'Admin',
        role: 'admin',
        branch_id: null,
        is_active: true,
      });
    }
    if (url.endsWith('/admin/branches')) {
      return json([
        {
          id: 1,
          name: 'Demo',
          slug: 'demo',
          timezone: 'Asia/Muscat',
          status: 'open',
          no_show_hold_min: 5,
          join_url: 'x',
          created_at: 'x',
        },
      ]);
    }
    if (url.includes('/analytics/summary')) return json(SUMMARY);
    if (url.includes('/analytics/heatmap')) {
      return json({
        cells: [
          { weekday: 4, hour: 9, count: 6 },
          { weekday: 5, hour: 10, count: 2 },
        ],
      });
    }
    if (url.includes('/analytics/staff')) {
      return json([
        {
          user_id: 2,
          full_name: 'Staff One',
          called: 30,
          served: 26,
          no_show: 4,
          avg_service_min: 5.5,
        },
      ]);
    }
    if (url.includes('/reports/daily.csv')) {
      return Promise.resolve(new Response(new Blob(['code']), { status: 200 }));
    }
    return Promise.resolve(new Response('{}', { status: 404 }));
  });
});

describe('AnalyticsTab', () => {
  it('shows totals, busy hours, services and staff, and downloads the CSV', async () => {
    const router = createMemoryRouter(routes, { initialEntries: ['/admin?tab=analytics'] });
    render(<RouterProvider router={router} />);

    expect(await screen.findByText('12.4 min')).toBeInTheDocument();
    expect(screen.getByText('42')).toBeInTheDocument();
    expect(screen.getByText('3 left the queue')).toBeInTheDocument();
    expect(screen.getByLabelText('From')).toHaveValue('2026-12-06');
    expect(screen.getByLabelText('Daily report')).toHaveValue('2026-12-12');
    expect(screen.getByTitle('Thu 09:00 - 6 tickets')).toHaveTextContent('6');
    expect(screen.getByTitle('Fri 10:00 - 2 tickets')).toBeInTheDocument();
    const staff = screen.getByRole('table', { name: 'Staff performance' });
    expect(within(staff).getByText('Staff One')).toBeInTheDocument();

    await userEvent.clear(screen.getByLabelText('From'));
    await userEvent.type(screen.getByLabelText('From'), '2026-12-01');
    await userEvent.click(screen.getByRole('button', { name: 'Show' }));
    await vi.waitFor(() =>
      expect(requested.some((url) => url.includes('from=2026-12-01&to=2026-12-12'))).toBe(true),
    );

    const click = vi
      .spyOn(HTMLAnchorElement.prototype, 'click')
      .mockImplementation(() => undefined);
    await userEvent.click(screen.getByRole('button', { name: 'Download CSV' }));
    await vi.waitFor(() => expect(click).toHaveBeenCalled());
    expect(
      requested.some((url) => url.endsWith('/reports/daily.csv?branch_id=1&day=2026-12-12')),
    ).toBe(true);
  });
});
