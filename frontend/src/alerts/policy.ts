// Decides which live events deserve an alert, and makes sure each one fires only once,
// even after a refresh (the server sends "near" again to every new connection).

import type { RealtimeMessage } from '../realtime/socket';

export type AlertKind = 'near' | 'called';

export interface AlertDecision {
  kind: AlertKind;
  /** Unique per ticket and event; a recall gets a new key from its new call time. */
  key: string;
}

const FIRED_KEY = 'dawri.alerts.fired';

export function decideAlert(
  ticketId: number,
  message: RealtimeMessage,
  calledAt: string | null,
): AlertDecision | null {
  if (message.type === 'ticket.near') return { kind: 'near', key: `${ticketId}:near` };
  if (message.type === 'ticket.called') {
    return { kind: 'called', key: `${ticketId}:called:${calledAt ?? 'now'}` };
  }
  return null;
}

function readFired(): string[] {
  try {
    const parsed: unknown = JSON.parse(sessionStorage.getItem(FIRED_KEY) ?? '[]');
    return Array.isArray(parsed) ? parsed.filter((k): k is string => typeof k === 'string') : [];
  } catch {
    return [];
  }
}

/** Returns true the first time a key is seen in this browser tab session. */
export function markFired(key: string): boolean {
  const fired = readFired();
  if (fired.includes(key)) return false;
  try {
    sessionStorage.setItem(FIRED_KEY, JSON.stringify([...fired.slice(-50), key]));
  } catch {
    // Storage unavailable: the alert still fires, it just might fire again after a refresh.
  }
  return true;
}
