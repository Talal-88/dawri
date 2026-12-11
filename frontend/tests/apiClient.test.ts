import { describe, expect, it, vi } from 'vitest';
import { ApiError, apiRequest } from '../src/api/client';

function mockFetch(status: number, body: unknown) {
  return vi
    .spyOn(globalThis, 'fetch')
    .mockResolvedValue(new Response(body === undefined ? null : JSON.stringify(body), { status }));
}

describe('apiRequest', () => {
  it('returns parsed json on success', async () => {
    const fetchSpy = mockFetch(200, { status: 'ok', version: '0.1.0' });

    const data = await apiRequest<{ status: string }>('/health');

    expect(data).toEqual({ status: 'ok', version: '0.1.0' });
    expect(fetchSpy).toHaveBeenCalledWith('/api/v1/health', expect.any(Object));
  });

  it('sets the json content type when a body is sent', async () => {
    const fetchSpy = mockFetch(201, { id: 1 });

    await apiRequest('/things', { method: 'POST', body: JSON.stringify({ a: 1 }) });

    const init = fetchSpy.mock.calls[0][1] as RequestInit;
    expect(new Headers(init.headers).get('Content-Type')).toBe('application/json');
  });

  it('throws ApiError with the backend error code', async () => {
    mockFetch(404, { error: { code: 'ticket_not_found', message: 'Ticket 42 does not exist.' } });

    const error = await apiRequest('/tickets/42').catch((e: unknown) => e);

    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({ status: 404, code: 'ticket_not_found' });
  });

  it('throws a generic ApiError when the body is not in the error format', async () => {
    mockFetch(502, undefined);

    const error = await apiRequest('/health').catch((e: unknown) => e);

    expect(error).toMatchObject({ status: 502, code: 'http_error' });
  });
});
