import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { createMemoryRouter, RouterProvider } from 'react-router';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { saveTicket } from '../src/lib/ticketStore';
import { TicketPage } from '../src/pages/customer/TicketPage';
import { isPushOn, keyToBytes, pushSupported } from '../src/push/push';
import { setLanguage } from '../src/i18n';
import { FakeWebSocket } from './fakeWebSocket';

const FCM = 'https://fcm.googleapis.com/fcm/send/abc';
const TICKET = {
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

interface Call {
  method: string;
  url: string;
  body: Record<string, unknown> | null;
  token: string | null;
}

let calls: Call[];
let permission: NotificationPermission;
let pushEnabled: boolean;

function installBrowserPush() {
  const subscription = {
    toJSON: () => ({ endpoint: FCM, keys: { p256dh: 'p256', auth: 'auth' } }),
  };
  const registration = {
    pushManager: {
      getSubscription: vi.fn(() => Promise.resolve(null)),
      subscribe: vi.fn(() => Promise.resolve(subscription)),
    },
  };
  vi.stubGlobal('PushManager', class {});
  vi.stubGlobal('Notification', {
    get permission() {
      return permission;
    },
    requestPermission: vi.fn(() => Promise.resolve(permission === 'denied' ? 'denied' : 'granted')),
  });
  Object.defineProperty(navigator, 'serviceWorker', {
    configurable: true,
    value: { register: vi.fn(() => Promise.resolve(registration)), ready: Promise.resolve() },
  });
  return registration;
}

function mockApi() {
  vi.spyOn(globalThis, 'fetch').mockImplementation((input, init) => {
    const url = String(input);
    const method = init?.method ?? 'GET';
    const headers = new Headers(init?.headers);
    calls.push({
      method,
      url,
      body: init?.body ? (JSON.parse(String(init.body)) as Record<string, unknown>) : null,
      token: headers.get('X-Ticket-Token'),
    });
    if (url.endsWith('/push/config')) {
      const config = pushEnabled
        ? { enabled: true, public_key: 'BEl6-_Q' }
        : { enabled: false, public_key: null };
      return Promise.resolve(new Response(JSON.stringify(config), { status: 200 }));
    }
    if (url.endsWith('/tickets/5/push'))
      return Promise.resolve(new Response(null, { status: 204 }));
    return Promise.resolve(new Response(JSON.stringify(TICKET), { status: 200 }));
  });
}

function renderTicket() {
  const router = createMemoryRouter([{ path: '/t/:ticketId', element: <TicketPage /> }], {
    initialEntries: ['/t/5'],
  });
  render(<RouterProvider router={router} />);
}

beforeEach(() => {
  calls = [];
  permission = 'default';
  pushEnabled = true;
  localStorage.clear();
  saveTicket('demo', 5, 'tok');
  vi.stubGlobal('WebSocket', FakeWebSocket);
});

afterEach(() => {
  vi.unstubAllGlobals();
  Reflect.deleteProperty(navigator, 'serviceWorker');
});

describe('push helpers', () => {
  it('turns the base64url VAPID key into bytes', () => {
    expect(Array.from(keyToBytes('BEl6-_Q'))).toEqual([4, 73, 122, 251, 244]);
  });

  it('needs a service worker and the Push API', () => {
    expect(pushSupported()).toBe(false);
    installBrowserPush();
    expect(pushSupported()).toBe(true);
  });
});

describe('push on the ticket page', () => {
  it('subscribes in the chosen language and can be turned off', async () => {
    const registration = installBrowserPush();
    mockApi();
    setLanguage('ar');
    renderTicket();

    await userEvent.click(
      await screen.findByRole('button', { name: 'نبّهني حتى لو أغلقت هذه الصفحة' }),
    );

    expect(await screen.findByRole('button', { name: 'إشعارات الهاتف مفعّلة' })).toHaveAttribute(
      'aria-pressed',
      'true',
    );
    expect(registration.pushManager.subscribe).toHaveBeenCalledWith({
      userVisibleOnly: true,
      applicationServerKey: keyToBytes('BEl6-_Q'),
    });
    const put = calls.find((call) => call.method === 'PUT');
    expect(put).toMatchObject({
      url: '/api/v1/tickets/5/push',
      token: 'tok',
      body: { endpoint: FCM, keys: { p256dh: 'p256', auth: 'auth' }, lang: 'ar' },
    });
    expect(isPushOn(5)).toBe(true);

    await userEvent.click(screen.getByRole('button', { name: 'إشعارات الهاتف مفعّلة' }));

    expect(
      await screen.findByRole('button', { name: 'نبّهني حتى لو أغلقت هذه الصفحة' }),
    ).toBeInTheDocument();
    expect(calls.at(-1)).toMatchObject({ method: 'DELETE', url: '/api/v1/tickets/5/push' });
    expect(isPushOn(5)).toBe(false);
  });

  it('explains blocked notifications', async () => {
    installBrowserPush();
    permission = 'denied';
    mockApi();
    renderTicket();

    expect(await screen.findByText(/Notifications are blocked/)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Notify me/ })).toBeNull();
  });

  it('stays hidden when the server has no push keys', async () => {
    installBrowserPush();
    pushEnabled = false;
    mockApi();
    renderTicket();

    expect(await screen.findByLabelText('Ticket number')).toBeInTheDocument();
    await vi.waitFor(() => expect(calls.some((c) => c.url.endsWith('/push/config'))).toBe(true));
    expect(screen.queryByRole('button', { name: /Notify me/ })).toBeNull();
  });
});
