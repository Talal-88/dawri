import { act, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { createMemoryRouter, RouterProvider } from 'react-router';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { decideAlert, markFired } from '../src/alerts/policy';
import type { Ticket } from '../src/api/customer';
import { saveTicket } from '../src/lib/ticketStore';
import { TicketPage } from '../src/pages/customer/TicketPage';
import { FakeWebSocket } from './fakeWebSocket';

const TICKET: Ticket = {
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
};

class FakeAudioContext {
  state: AudioContextState = 'suspended';
  currentTime = 0;
  destination = {};
  oscillators = 0;
  resume = vi.fn(() => {
    this.state = 'running';
    return Promise.resolve();
  });
  createOscillator() {
    this.oscillators += 1;
    const node = {
      type: 'sine',
      frequency: { value: 0 },
      connect: (target: unknown) => target,
      start: vi.fn(),
      stop: vi.fn(),
    };
    return node;
  }
  createGain() {
    return {
      gain: { setValueAtTime: vi.fn(), exponentialRampToValueAtTime: vi.fn() },
      connect: (target: unknown) => target,
    };
  }
}

async function openTicketPage() {
  saveTicket('demo', 5, 'tok');
  vi.spyOn(globalThis, 'fetch').mockImplementation(() =>
    Promise.resolve(new Response(JSON.stringify(TICKET), { status: 200 })),
  );
  const router = createMemoryRouter([{ path: '/t/:ticketId', element: <TicketPage /> }], {
    initialEntries: ['/t/5'],
  });
  const view = render(<RouterProvider router={router} />);
  await screen.findByLabelText('Ticket number');
  const socket = await vi.waitFor(() => FakeWebSocket.latest());
  act(() => socket.open());
  return { socket, view };
}

let vibrate: ReturnType<typeof vi.fn>;

beforeEach(() => {
  localStorage.clear();
  sessionStorage.clear();
  document.title = 'Dawri';
  FakeWebSocket.instances = [];
  vi.stubGlobal('WebSocket', FakeWebSocket);
  vibrate = vi.fn(() => true);
  Object.defineProperty(navigator, 'vibrate', { value: vibrate, configurable: true });
});

afterEach(() => {
  vi.unstubAllGlobals();
});

describe('alert policy', () => {
  it('alerts for near and called only', () => {
    expect(decideAlert(5, { type: 'ticket.near', data: { position: 3 } }, null)).toEqual({
      kind: 'near',
      key: '5:near',
    });
    expect(decideAlert(5, { type: 'ticket.called', data: {} }, '2026-12-12T07:10:00Z')).toEqual({
      kind: 'called',
      key: '5:called:2026-12-12T07:10:00Z',
    });
    expect(decideAlert(5, { type: 'ticket.updated', data: {} }, null)).toBeNull();
  });

  it('fires each key once per tab session', () => {
    expect(markFired('5:near')).toBe(true);
    expect(markFired('5:near')).toBe(false);
    expect(markFired('5:called:a')).toBe(true);
  });
});

describe('ticket page alerts', () => {
  it('vibrates and shows a banner once when almost called', async () => {
    const { socket } = await openTicketPage();

    act(() => socket.emit('ticket.near', { position: 3 }));
    expect(screen.getByText(/Almost your turn/)).toBeInTheDocument();
    expect(vibrate).toHaveBeenCalledExactlyOnceWith([200, 100, 200]);

    // A reconnect makes the server send "near" again; it must not alert twice.
    act(() => socket.emit('ticket.near', { position: 3 }));
    expect(vibrate).toHaveBeenCalledTimes(1);
  });

  it('alerts again on a recall, which has a new call time', async () => {
    const { socket } = await openTicketPage();
    const called = { ...TICKET, status: 'called' as const, counter_name: 'Counter 1' };

    act(() => socket.emit('ticket.updated', { ...called, called_at: '2026-12-12T07:10:00Z' }));
    act(() => socket.emit('ticket.called', { counter_name: 'Counter 1' }));
    act(() => socket.emit('ticket.called', { counter_name: 'Counter 1' }));
    expect(vibrate).toHaveBeenCalledTimes(1);

    act(() => socket.emit('ticket.updated', { ...called, called_at: '2026-12-12T07:12:00Z' }));
    act(() => socket.emit('ticket.called', { counter_name: 'Counter 1' }));
    expect(vibrate).toHaveBeenCalledTimes(2);
    expect(vibrate).toHaveBeenLastCalledWith([500, 200, 500, 200, 800]);
  });

  it('shows the call in the tab title and restores it', async () => {
    const { socket, view } = await openTicketPage();

    act(() =>
      socket.emit('ticket.updated', {
        ...TICKET,
        status: 'called',
        counter_name: 'Counter 2',
        called_at: '2026-12-12T07:10:00Z',
      }),
    );
    expect(document.title).toBe('Your turn: Counter 2 | Dawri');

    view.unmount();
    expect(document.title).toBe('Dawri');
  });

  it('plays a chime after the user turns sound on, and remembers it', async () => {
    const audio = new FakeAudioContext();
    vi.stubGlobal(
      'AudioContext',
      vi.fn(function AudioContextMock() {
        return audio;
      }),
    );
    const { socket } = await openTicketPage();

    await userEvent.click(screen.getByRole('button', { name: 'Turn on sound alerts' }));
    expect(audio.resume).toHaveBeenCalled();
    expect(localStorage.getItem('dawri.sound')).toBe('on');
    expect(screen.getByRole('button', { name: 'Sound on' })).toHaveAttribute(
      'aria-pressed',
      'true',
    );

    act(() => socket.emit('ticket.near', { position: 3 }));
    expect(audio.oscillators).toBe(2);
  });

  it('hides the sound button when the browser has no audio support', async () => {
    await openTicketPage();

    expect(screen.queryByRole('button', { name: /sound/i })).not.toBeInTheDocument();
  });
});
