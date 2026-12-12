import { useCallback, useEffect, useState } from 'react';

import type { RealtimeMessage } from '../realtime/socket';
import { type AlertKind, decideAlert, markFired } from './policy';
import { playChime, soundSupported, unlockSound, vibrate } from './sound';

const SOUND_KEY = 'dawri.sound';
const BASE_TITLE = 'Dawri';

function readSoundPreference(): boolean {
  try {
    return localStorage.getItem(SOUND_KEY) === 'on';
  } catch {
    return false;
  }
}

function writeSoundPreference(on: boolean): void {
  try {
    localStorage.setItem(SOUND_KEY, on ? 'on' : 'off');
  } catch {
    // Not remembered, but still works for this visit.
  }
}

export interface TicketAlerts {
  soundSupported: boolean;
  /** The user wants sound. It plays once the browser has been unlocked by a tap. */
  soundOn: boolean;
  toggleSound: () => Promise<void>;
  /** The last alert, for the visible banner. */
  lastAlert: AlertKind | null;
  handleMessage: (ticketId: number, message: RealtimeMessage, calledAt: string | null) => void;
}

export function useTicketAlerts(calledTitle: string | null): TicketAlerts {
  const [soundOn, setSoundOn] = useState(readSoundPreference);
  const [lastAlert, setLastAlert] = useState<AlertKind | null>(null);

  // A remembered "on" still needs a gesture after a reload: unlock on the first tap anywhere.
  useEffect(() => {
    if (!soundOn) return undefined;
    const unlock = () => void unlockSound();
    window.addEventListener('pointerdown', unlock, { once: true });
    return () => window.removeEventListener('pointerdown', unlock);
  }, [soundOn]);

  // Show the call in the tab title, so a background tab still tells the customer.
  useEffect(() => {
    if (calledTitle === null) return undefined;
    document.title = `${calledTitle} | ${BASE_TITLE}`;
    return () => {
      document.title = BASE_TITLE;
    };
  }, [calledTitle]);

  const toggleSound = useCallback(async () => {
    const next = !soundOn;
    if (next) await unlockSound();
    writeSoundPreference(next);
    setSoundOn(next);
  }, [soundOn]);

  const handleMessage = useCallback(
    (ticketId: number, message: RealtimeMessage, calledAt: string | null) => {
      const decision = decideAlert(ticketId, message, calledAt);
      if (decision === null || !markFired(decision.key)) return;
      setLastAlert(decision.kind);
      vibrate(decision.kind);
      if (soundOn) playChime(decision.kind);
    },
    [soundOn],
  );

  return { soundSupported: soundSupported(), soundOn, toggleSound, lastAlert, handleMessage };
}
