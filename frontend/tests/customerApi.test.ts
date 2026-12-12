import { afterEach, describe, expect, it, vi } from 'vitest';

import { ApiError } from '../src/api/client';
import { getTicket, isActive, joinQueue, leaveQueue } from '../src/api/customer';

function mockFetch(status: number, body: unknown) {
  return vi
    .spyOn(globalThis, 'fetch')
    .mockImplementation(() => Promise.resolve(new Response(JSON.stringify(body), { status })));
}

afterEach(() => {
  vi.restoreAllMocks();
});

describe('customer api', () => {
  it('joins with the previous device token', async () => {
    const fetchMock = mockFetch(201, { ticket: { id: 1 }, token: 'new' });

    await joinQueue('demo', 3, 'old-token');

    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe('/api/v1/branches/demo/tickets');
    expect(init?.method).toBe('POST');
    expect(init?.body).toBe(JSON.stringify({ service_id: 3 }));
    expect(new Headers(init?.headers).get('X-Ticket-Token')).toBe('old-token');
  });

  it('joins without a token header on a new device', async () => {
    const fetchMock = mockFetch(201, { ticket: { id: 1 }, token: 'new' });

    await joinQueue('demo', 3, null);

    expect(new Headers(fetchMock.mock.calls[0][1]?.headers).has('X-Ticket-Token')).toBe(false);
  });

  it('sends the token when reading and leaving a ticket', async () => {
    const fetchMock = mockFetch(200, { id: 5 });

    await getTicket(5, 'tok');
    await leaveQueue(5, 'tok');

    expect(fetchMock.mock.calls[0][0]).toBe('/api/v1/tickets/5');
    expect(new Headers(fetchMock.mock.calls[0][1]?.headers).get('X-Ticket-Token')).toBe('tok');
    expect(fetchMock.mock.calls[1][1]?.method).toBe('DELETE');
  });

  it('exposes the existing ticket id when the device already has one', async () => {
    mockFetch(409, {
      error: { code: 'active_ticket_exists', message: 'exists', details: { ticket_id: 9 } },
    });

    const error = await joinQueue('demo', 3, 'tok').catch((e: unknown) => e);

    expect(error).toBeInstanceOf(ApiError);
    expect((error as ApiError).code).toBe('active_ticket_exists');
    expect((error as ApiError).details).toEqual({ ticket_id: 9 });
  });

  it('knows which statuses are still in the queue', () => {
    expect(isActive({ status: 'waiting' })).toBe(true);
    expect(isActive({ status: 'no_show' })).toBe(true);
    expect(isActive({ status: 'served' })).toBe(false);
    expect(isActive({ status: 'transferred' })).toBe(false);
  });
});
