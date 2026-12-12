import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { backoffDelay, type ConnectionState, RealtimeSocket } from '../src/realtime/socket';

class FakeSocket {
  static instances: FakeSocket[] = [];
  readyState = 0;
  sent: string[] = [];
  onopen: (() => void) | null = null;
  onmessage: ((event: { data: string }) => void) | null = null;
  onclose: ((event: { code: number }) => void) | null = null;

  readonly url: string;

  constructor(url: string) {
    this.url = url;
    FakeSocket.instances.push(this);
  }

  send(data: string): void {
    this.sent.push(data);
  }

  close(): void {
    this.readyState = 3;
  }

  open(): void {
    this.readyState = 1;
    this.onopen?.();
  }

  receive(message: object): void {
    this.onmessage?.({ data: JSON.stringify(message) });
  }

  drop(code = 1006): void {
    this.readyState = 3;
    this.onclose?.({ code });
  }
}

function makeSocket(onMessage = vi.fn(), states: ConnectionState[] = []) {
  const socket = new RealtimeSocket('ws://test/ws/tickets/1?token=t', {
    onMessage,
    onStateChange: (state) => states.push(state),
    createSocket: (url) => new FakeSocket(url) as unknown as WebSocket,
    random: () => 1,
  });
  socket.start();
  return socket;
}

beforeEach(() => {
  FakeSocket.instances = [];
  vi.useFakeTimers();
});

afterEach(() => {
  vi.useRealTimers();
});

describe('backoffDelay', () => {
  it('doubles each attempt and stops at 30 seconds', () => {
    const delays = [0, 1, 2, 3, 4, 5, 6].map((attempt) => backoffDelay(attempt, () => 1));
    expect(delays).toEqual([1000, 2000, 4000, 8000, 16000, 30000, 30000]);
  });

  it('adds jitter down to half the delay', () => {
    expect(backoffDelay(2, () => 0)).toBe(2000);
  });
});

describe('RealtimeSocket', () => {
  it('passes messages on and answers pings with pong', () => {
    const onMessage = vi.fn();
    makeSocket(onMessage);
    const ws = FakeSocket.instances[0];
    ws.open();

    ws.receive({ type: 'ping', data: null });
    ws.receive({ type: 'ticket.updated', data: { position: 2 } });

    expect(ws.sent).toEqual([JSON.stringify({ type: 'pong' })]);
    expect(onMessage).toHaveBeenCalledExactlyOnceWith({
      type: 'ticket.updated',
      data: { position: 2 },
    });
  });

  it('reconnects with backoff and asks for a resync', () => {
    const states: ConnectionState[] = [];
    makeSocket(vi.fn(), states);
    FakeSocket.instances[0].open();

    FakeSocket.instances[0].drop();
    vi.advanceTimersByTime(999);
    expect(FakeSocket.instances).toHaveLength(1);
    vi.advanceTimersByTime(1);
    expect(FakeSocket.instances).toHaveLength(2);

    FakeSocket.instances[1].open();
    expect(FakeSocket.instances[1].sent).toEqual([JSON.stringify({ type: 'resync' })]);
    expect(states).toEqual(['connecting', 'open', 'reconnecting', 'reconnecting', 'open']);
  });

  it('waits longer after each failed attempt', () => {
    makeSocket();
    FakeSocket.instances[0].drop();
    vi.advanceTimersByTime(1000);
    FakeSocket.instances[1].drop();
    vi.advanceTimersByTime(1999);
    expect(FakeSocket.instances).toHaveLength(2);
    vi.advanceTimersByTime(1);
    expect(FakeSocket.instances).toHaveLength(3);
  });

  it('does not reconnect after a fatal close code', () => {
    const states: ConnectionState[] = [];
    makeSocket(vi.fn(), states);
    FakeSocket.instances[0].drop(4401);
    vi.advanceTimersByTime(60_000);
    expect(FakeSocket.instances).toHaveLength(1);
    expect(states.at(-1)).toBe('closed');
  });

  it('stops reconnecting after stop()', () => {
    const socket = makeSocket();
    FakeSocket.instances[0].open();
    socket.stop();
    FakeSocket.instances[0].drop();
    vi.advanceTimersByTime(60_000);
    expect(FakeSocket.instances).toHaveLength(1);
  });
});
