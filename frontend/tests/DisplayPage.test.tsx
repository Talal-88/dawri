import { act, render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { createMemoryRouter, RouterProvider } from 'react-router';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { addCall } from '../src/pages/display/board';
import { routes } from '../src/router';
import { FakeWebSocket } from './fakeWebSocket';

const SNAPSHOT = {
  branch_name: 'Demo Branch',
  called: [
    {
      code: 'A-004',
      counter_name: 'Counter 1',
      status: 'serving',
      called_at: '2026-12-12T07:04:00Z',
    },
    {
      code: 'B-002',
      counter_name: 'Counter 2',
      status: 'called',
      called_at: '2026-12-12T07:03:00Z',
    },
  ],
};

function renderDisplay(slug = 'demo') {
  vi.spyOn(globalThis, 'fetch').mockImplementation((input) => {
    const url = String(input);
    let status = 200;
    let body: unknown = SNAPSHOT;
    if (url.endsWith(`/branches/${slug}`)) {
      body = { id: 1, name: 'Demo Branch', slug, status: 'open', timezone: 'Asia/Muscat' };
    }
    if (slug === 'nowhere') {
      status = 404;
      body = { error: { code: 'branch_not_found', message: 'Not found' } };
    }
    return Promise.resolve(new Response(JSON.stringify(body), { status }));
  });
  const router = createMemoryRouter(routes, { initialEntries: [`/display/${slug}`] });
  render(<RouterProvider router={router} />);
}

beforeEach(() => {
  FakeWebSocket.instances = [];
  vi.stubGlobal('WebSocket', FakeWebSocket);
});

afterEach(() => {
  vi.unstubAllGlobals();
});

describe('addCall', () => {
  it('puts a new call on top and moves a recalled ticket up', () => {
    const rows = addCall(
      SNAPSHOT.called as never,
      { code: 'B-002', counter_name: 'Counter 3' },
      'now',
    );

    expect(rows.map((r) => `${r.code} ${r.counter_name}`)).toEqual([
      'B-002 Counter 3',
      'A-004 Counter 1',
    ]);
  });

  it('keeps at most 8 rows', () => {
    let rows: ReturnType<typeof addCall> = [];
    for (let i = 1; i <= 12; i += 1) {
      rows = addCall(rows, { code: `A-${i}`, counter_name: 'Counter 1' }, 'now');
    }
    expect(rows).toHaveLength(8);
    expect(rows[0].code).toBe('A-12');
  });
});

describe('DisplayPage', () => {
  it('shows the latest call large and the recent calls below', async () => {
    renderDisplay();

    expect(await screen.findByRole('heading', { name: 'Demo Branch' })).toBeInTheDocument();
    expect(screen.getByTestId('latest-code')).toHaveTextContent('A-004');
    const recent = screen.getByRole('list', { name: 'Recent calls' });
    expect(within(recent).getByText('B-002')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Start display/ })).toBeInTheDocument();
  });

  it('starts on click and shows new calls live', async () => {
    renderDisplay();
    await screen.findByRole('heading', { name: 'Demo Branch' });
    await userEvent.click(screen.getByRole('button', { name: /Start display/ }));
    expect(screen.queryByRole('button', { name: /Start display/ })).not.toBeInTheDocument();

    const socket = await vi.waitFor(() => FakeWebSocket.latest());
    expect(socket.url).toMatch(/\/ws\/display\/demo$/);
    act(() => socket.open());
    act(() => socket.emit('display.called', { code: 'A-005', counter_name: 'Counter 3' }));

    expect(screen.getByTestId('latest-code')).toHaveTextContent('A-005');
    expect(screen.getByRole('region', { name: 'Now calling' })).toHaveClass('bg-brand-600');
    expect(screen.getByText('Counter 3')).toBeInTheDocument();
  });

  it('replaces the board with a fresh snapshot after reconnecting', async () => {
    renderDisplay();
    await screen.findByRole('heading', { name: 'Demo Branch' });
    const socket = await vi.waitFor(() => FakeWebSocket.latest());

    act(() => socket.emit('display.snapshot', { branch_name: 'Demo Branch', called: [] }));

    expect(screen.getByText('Please wait for your number')).toBeInTheDocument();
  });

  it('explains an unknown branch', async () => {
    renderDisplay('nowhere');

    expect(await screen.findByText(/Branch not found/)).toBeInTheDocument();
  });
});
