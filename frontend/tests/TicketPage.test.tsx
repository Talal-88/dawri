import { act, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { createMemoryRouter, RouterProvider } from 'react-router';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import type { Ticket } from '../src/api/customer';
import { findByTicket, saveTicket } from '../src/lib/ticketStore';
import { TicketPage } from '../src/pages/customer/TicketPage';
import { FakeWebSocket } from './fakeWebSocket';

function makeTicket(overrides: Partial<Ticket> = {}): Ticket {
  return {
    id: 5,
    code: 'A-005',
    status: 'waiting',
    branch_slug: 'demo',
    service_id: 1,
    service_name_en: 'General',
    service_name_ar: 'خدمات عامة',
    position: 4,
    people_ahead: 3,
    estimated_wait_min: 15,
    now_serving: 'A-001',
    counter_name: null,
    more_time_used: false,
    next_ticket_id: null,
    created_at: '2026-12-12T07:00:00Z',
    called_at: null,
    ...overrides,
  };
}

function mockApi(handler: (url: string, init?: RequestInit) => [number, unknown]) {
  return vi.spyOn(globalThis, 'fetch').mockImplementation((input, init) => {
    const [status, body] = handler(String(input), init);
    return Promise.resolve(new Response(JSON.stringify(body), { status }));
  });
}

function renderTicket(path = '/t/5') {
  const router = createMemoryRouter(
    [
      { path: '/t/:ticketId', element: <TicketPage /> },
      { path: '/b/:slug', element: <p>join page</p> },
    ],
    { initialEntries: [path] },
  );
  render(<RouterProvider router={router} />);
  return router;
}

beforeEach(() => {
  localStorage.clear();
  FakeWebSocket.instances = [];
  vi.stubGlobal('WebSocket', FakeWebSocket);
});

afterEach(() => {
  vi.unstubAllGlobals();
});

describe('TicketPage', () => {
  it('asks for the ticket on its own device', () => {
    renderTicket();

    expect(
      screen.getByRole('heading', { name: 'This ticket is not on this device' }),
    ).toBeInTheDocument();
  });

  it('shows position, wait and now serving, then follows live updates', async () => {
    saveTicket('demo', 5, 'tok');
    mockApi(() => [200, makeTicket()]);
    renderTicket();

    expect(await screen.findByLabelText('Ticket number')).toHaveTextContent('A-005');
    expect(screen.getByText('About 15 min')).toBeInTheDocument();
    expect(screen.getByText('A-001')).toBeInTheDocument();

    // The socket opens in an effect right after the ticket is shown.
    const socket = await vi.waitFor(() => FakeWebSocket.latest());
    expect(socket.url).toMatch(/\/ws\/tickets\/5\?token=tok$/);
    act(() => socket.open());
    expect(screen.getByText('Live')).toBeInTheDocument();

    act(() => socket.emit('ticket.updated', makeTicket({ position: 2, now_serving: 'A-003' })));
    expect(screen.getByText('A-003')).toBeInTheDocument();

    act(() =>
      socket.emit(
        'ticket.updated',
        makeTicket({ status: 'called', position: null, counter_name: 'Counter 2' }),
      ),
    );
    expect(screen.getByRole('alert')).toHaveTextContent('Go to Counter 2');
  });

  it('asks for confirmation before taking more time', async () => {
    saveTicket('demo', 5, 'tok');
    const fetchMock = mockApi((_url, init) =>
      init?.method === 'POST'
        ? [200, makeTicket({ position: 7, more_time_used: true })]
        : [200, makeTicket()],
    );
    renderTicket();

    await userEvent.click(await screen.findByRole('button', { name: 'I need more time' }));
    expect(screen.getByText(/Move back 3 places/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Yes, move back' }));

    expect(fetchMock).toHaveBeenLastCalledWith('/api/v1/tickets/5/more-time', expect.anything());
    expect(await screen.findByRole('button', { name: 'More time used' })).toBeDisabled();
    expect(screen.getByText('7')).toBeInTheDocument();
  });

  it('leaves the queue and offers a new ticket', async () => {
    saveTicket('demo', 5, 'tok');
    mockApi((_url, init) =>
      init?.method === 'DELETE' ? [200, makeTicket({ status: 'left' })] : [200, makeTicket()],
    );
    renderTicket();

    await userEvent.click(await screen.findByRole('button', { name: 'Leave queue' }));
    await userEvent.click(screen.getByRole('button', { name: 'Yes, leave' }));

    expect(await screen.findByText(/You left the queue/)).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Take a new ticket' })).toHaveAttribute(
      'href',
      '/b/demo',
    );
  });

  it('shows the error when more time is not possible', async () => {
    saveTicket('demo', 5, 'tok');
    mockApi((_url, init) =>
      init?.method === 'POST'
        ? [409, { error: { code: 'already_last', message: 'You are already last in line.' } }]
        : [200, makeTicket()],
    );
    renderTicket();

    await userEvent.click(await screen.findByRole('button', { name: 'I need more time' }));
    await userEvent.click(screen.getByRole('button', { name: 'Yes, move back' }));

    expect(await screen.findByRole('alert')).toHaveTextContent('You are already last in line.');
  });

  it('follows a transfer to the new ticket with the same token', async () => {
    saveTicket('demo', 5, 'tok');
    mockApi((url) =>
      url.endsWith('/tickets/5')
        ? [200, makeTicket({ status: 'transferred', next_ticket_id: 6 })]
        : [200, makeTicket({ id: 6, code: 'B-001' })],
    );
    const router = renderTicket();

    await userEvent.click(await screen.findByRole('button', { name: 'Open my new ticket' }));

    expect(router.state.location.pathname).toBe('/t/6');
    expect(findByTicket(6)?.token).toBe('tok');
    expect(await screen.findByLabelText('Ticket number')).toHaveTextContent('B-001');
  });

  it('does not open a socket for a finished ticket', async () => {
    saveTicket('demo', 5, 'tok');
    mockApi(() => [200, makeTicket({ status: 'served' })]);
    renderTicket();

    expect(await screen.findByText('Thank you for your visit.')).toBeInTheDocument();
    expect(FakeWebSocket.instances).toHaveLength(0);
  });
});
