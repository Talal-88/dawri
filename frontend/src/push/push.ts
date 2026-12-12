// Web Push for one ticket: the browser subscribes with the server's VAPID key, and the server
// sends "almost your turn" and "your turn" alerts that the service worker shows.
import { apiRequest } from '../api/client';
import type { Language } from '../i18n';

export interface PushConfig {
  enabled: boolean;
  public_key: string | null;
}

const KEY_PREFIX = 'dawri.push.';

export function pushSupported(): boolean {
  return (
    typeof window !== 'undefined' &&
    'serviceWorker' in navigator &&
    'PushManager' in window &&
    'Notification' in window
  );
}

export function getPushConfig(): Promise<PushConfig> {
  return apiRequest<PushConfig>('/push/config');
}

/** The VAPID key is base64url text; the browser wants its raw bytes. */
export function keyToBytes(key: string): Uint8Array<ArrayBuffer> {
  const padded = (key + '='.repeat((4 - (key.length % 4)) % 4))
    .replace(/-/g, '+')
    .replace(/_/g, '/');
  const raw = atob(padded);
  const bytes = new Uint8Array(new ArrayBuffer(raw.length));
  for (let i = 0; i < raw.length; i += 1) bytes[i] = raw.charCodeAt(i);
  return bytes;
}

export function isPushOn(ticketId: number): boolean {
  try {
    return localStorage.getItem(KEY_PREFIX + ticketId) === 'on';
  } catch {
    return false;
  }
}

function remember(ticketId: number, on: boolean): void {
  try {
    if (on) localStorage.setItem(KEY_PREFIX + ticketId, 'on');
    else localStorage.removeItem(KEY_PREFIX + ticketId);
  } catch {
    // The server still has the subscription; only the button state is lost.
  }
}

async function subscription(publicKey: string): Promise<PushSubscription> {
  const registration = await navigator.serviceWorker.register('/sw.js');
  await navigator.serviceWorker.ready;
  const existing = await registration.pushManager.getSubscription();
  return (
    existing ??
    registration.pushManager.subscribe({
      userVisibleOnly: true,
      applicationServerKey: keyToBytes(publicKey),
    })
  );
}

export type EnableResult = 'on' | 'denied';

/** Ask for permission (must run from a tap) and send the subscription to the server. */
export async function enablePush(
  ticketId: number,
  token: string,
  publicKey: string,
  lang: Language,
): Promise<EnableResult> {
  const permission = await Notification.requestPermission();
  if (permission !== 'granted') return 'denied';
  await sendSubscription(ticketId, token, publicKey, lang);
  remember(ticketId, true);
  return 'on';
}

/** Send (or update, for example after a language change) the subscription. */
export async function sendSubscription(
  ticketId: number,
  token: string,
  publicKey: string,
  lang: Language,
): Promise<void> {
  const sub = await subscription(publicKey);
  await apiRequest<void>(`/tickets/${ticketId}/push`, {
    method: 'PUT',
    headers: { 'X-Ticket-Token': token },
    body: JSON.stringify({ ...sub.toJSON(), lang }),
  });
}

export async function disablePush(ticketId: number, token: string): Promise<void> {
  await apiRequest<void>(`/tickets/${ticketId}/push`, {
    method: 'DELETE',
    headers: { 'X-Ticket-Token': token },
  });
  remember(ticketId, false);
}
