import { useCallback, useEffect, useRef, useState } from 'react';
import { useParams } from 'react-router';

import { playChime, unlockSound } from '../../alerts/sound';
import { ApiError } from '../../api/client';
import { getBranch } from '../../api/customer';
import { type DisplayCalled, type DisplayEntry, getDisplay } from '../../api/display';
import { fixedT } from '../../i18n';
import type { RealtimeMessage } from '../../realtime/socket';
import { useRealtime } from '../../realtime/useRealtime';
import { addCall } from './board';

const HIGHLIGHT_MS = 10_000;
const en = fixedT('en');
const ar = fixedT('ar');

/** The hall serves everyone, so the board shows English and Arabic together. */
function Both({ k, className = '' }: { k: string; className?: string }) {
  return (
    <span className={`flex flex-wrap items-baseline justify-center gap-x-4 ${className}`}>
      <span lang="en">{en(k)}</span>
      <span lang="ar" dir="rtl">
        {ar(k)}
      </span>
    </span>
  );
}

function useClock(timezone: string | null): string {
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    const id = setInterval(() => setNow(new Date()), 1000);
    return () => clearInterval(id);
  }, []);
  return new Intl.DateTimeFormat('en-GB', {
    hour: '2-digit',
    minute: '2-digit',
    timeZone: timezone ?? undefined,
  }).format(now);
}

/**
 * Full-screen board for a TV in the waiting hall. One click starts it: browsers only allow
 * sound and full screen after a user gesture.
 */
export function DisplayPage() {
  const { slug = '' } = useParams();
  const [branchName, setBranchName] = useState('');
  const [timezone, setTimezone] = useState<string | null>(null);
  const [rows, setRows] = useState<DisplayEntry[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [started, setStarted] = useState(false);
  const [highlight, setHighlight] = useState<string | null>(null);
  const highlightTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const clock = useClock(timezone);

  useEffect(() => {
    const controller = new AbortController();
    Promise.all([getDisplay(slug, controller.signal), getBranch(slug, controller.signal)])
      .then(([snapshot, branch]) => {
        setBranchName(snapshot.branch_name);
        setRows(snapshot.called);
        setTimezone(branch.timezone);
      })
      .catch((err: unknown) => {
        if (controller.signal.aborted) return;
        setError(
          err instanceof ApiError && err.status === 404 ? 'display.notFound' : 'display.offline',
        );
      });
    return () => controller.abort();
  }, [slug]);

  useEffect(
    () => () => {
      if (highlightTimer.current !== null) clearTimeout(highlightTimer.current);
    },
    [],
  );

  const onMessage = useCallback((message: RealtimeMessage) => {
    if (message.type === 'display.snapshot') {
      const snapshot = message.data as { branch_name: string; called: DisplayEntry[] };
      setBranchName(snapshot.branch_name);
      setRows(snapshot.called);
      setError(null);
    } else if (message.type === 'display.called') {
      const call = message.data as DisplayCalled;
      setRows((current) => addCall(current, call, new Date().toISOString()));
      setHighlight(call.code);
      playChime('called');
      if (highlightTimer.current !== null) clearTimeout(highlightTimer.current);
      highlightTimer.current = setTimeout(() => setHighlight(null), HIGHLIGHT_MS);
    }
  }, []);

  const connection = useRealtime(`/ws/display/${encodeURIComponent(slug)}`, onMessage);

  function start() {
    // Close the overlay first: a browser that refuses or ignores full screen must not block it.
    setStarted(true);
    void unlockSound();
    document.documentElement.requestFullscreen?.().catch(() => undefined);
  }

  const [latest, ...recent] = rows;

  return (
    <div className="flex min-h-dvh flex-col bg-slate-950 text-white" dir="ltr" lang="en">
      <header className="flex items-center justify-between px-10 py-6">
        <div>
          <p className="text-xl text-brand-100/70">Dawri</p>
          <h1 className="text-4xl font-bold">{branchName || en('display.board')}</h1>
        </div>
        <div className="flex items-center gap-6">
          <span
            aria-label={en(connection === 'open' ? 'display.live' : 'display.reconnecting')}
            title={en(connection === 'open' ? 'display.live' : 'display.reconnecting')}
            className={`size-4 rounded-full ${connection === 'open' ? 'bg-emerald-400' : 'animate-pulse bg-amber-400'}`}
          />
          <time className="font-mono text-5xl tabular-nums">{clock}</time>
        </div>
      </header>

      {error && (
        <p className="mx-10 rounded-xl bg-red-900/60 p-4 text-2xl">
          <Both k={error} className="justify-start" />
        </p>
      )}

      <main className="grid flex-1 gap-8 px-10 pb-10 lg:grid-cols-[3fr_2fr]">
        <section
          aria-live="assertive"
          aria-label="Now calling"
          className={`flex flex-col items-center justify-center rounded-3xl p-10 transition-colors duration-700 ${
            latest && highlight === latest.code ? 'bg-brand-600' : 'bg-slate-900'
          }`}
        >
          {latest ? (
            <>
              <Both k="display.nowCalling" className="text-4xl text-white/80" />
              <p
                className="mt-4 font-mono text-[10rem] leading-none font-bold"
                data-testid="latest-code"
              >
                {latest.code}
              </p>
              <p className="mt-6 text-6xl font-semibold">{latest.counter_name}</p>
            </>
          ) : (
            <Both k="display.pleaseWait" className="text-4xl text-white/60" />
          )}
        </section>

        <section className="flex flex-col rounded-3xl bg-slate-900 p-8">
          <h2 className="text-3xl text-white/70">
            <Both k="display.recent" className="justify-start" />
          </h2>
          <ul className="mt-4 flex flex-col divide-y divide-white/10" aria-label="Recent calls">
            {recent.map((row) => (
              <li key={row.code} className="flex items-center justify-between py-4 text-4xl">
                <span className="font-mono font-bold">{row.code}</span>
                <span className="text-white/80">{row.counter_name}</span>
              </li>
            ))}
          </ul>
        </section>
      </main>

      {!started && (
        <div className="fixed inset-0 flex items-center justify-center bg-slate-950/90">
          <button
            type="button"
            onClick={start}
            className="rounded-3xl bg-brand-600 px-12 py-8 text-4xl font-semibold hover:bg-brand-700"
          >
            <Both k="display.start" />
          </button>
        </div>
      )}
    </div>
  );
}
