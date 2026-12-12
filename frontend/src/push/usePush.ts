import { useCallback, useEffect, useState } from 'react';

import type { Language } from '../i18n';
import {
  disablePush,
  enablePush,
  getPushConfig,
  isPushOn,
  pushSupported,
  sendSubscription,
} from './push';

export type PushState = 'hidden' | 'off' | 'on' | 'denied' | 'busy' | 'error';

/** Push alerts for one ticket. Hidden when the browser or the server cannot do push. */
export function usePush(ticketId: number, token: string | null, active: boolean, lang: Language) {
  const [publicKey, setPublicKey] = useState<string | null>(null);
  const [state, setState] = useState<PushState>('hidden');

  useEffect(() => {
    if (!active || token === null || !pushSupported()) return undefined;
    let cancelled = false;
    getPushConfig()
      .then((config) => {
        if (cancelled || !config.enabled || config.public_key === null) return;
        setPublicKey(config.public_key);
        if (Notification.permission === 'denied') setState('denied');
        else setState(isPushOn(ticketId) ? 'on' : 'off');
      })
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, [active, ticketId, token]);

  // Alerts are written in the customer's language: tell the server after a switch.
  useEffect(() => {
    if (state !== 'on' || token === null || publicKey === null) return;
    void sendSubscription(ticketId, token, publicKey, lang).catch(() => undefined);
    // Only a language change should resend, not every state change.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [lang]);

  const toggle = useCallback(async () => {
    if (token === null || publicKey === null) return;
    const wasOn = state === 'on';
    setState('busy');
    try {
      if (wasOn) {
        await disablePush(ticketId, token);
        setState('off');
      } else {
        setState(await enablePush(ticketId, token, publicKey, lang));
      }
    } catch {
      setState('error');
    }
  }, [lang, publicKey, state, ticketId, token]);

  return { state: active ? state : 'hidden', toggle };
}
