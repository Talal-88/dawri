import { useEffect, useState } from 'react';

import type { ServiceBrief, StaffQueue, StaffTicket, TicketAction } from '../../api/staff';
import { Button, Card, Notice } from '../../components/ui';
import type { ConnectionState } from '../../realtime/socket';
import { allowedActions } from './actions';

interface StaffDashboardProps {
  queue: StaffQueue;
  services: ServiceBrief[];
  connection: ConnectionState;
  busy: boolean;
  message: { tone: 'info' | 'error'; text: string } | null;
  now: number;
  onCallNext: () => void;
  onAction: (ticket: StaffTicket, action: TicketAction) => void;
  onTransfer: (ticket: StaffTicket, serviceId: number) => void;
  onChangeCounter: () => void;
}

const SHORTCUTS: Record<string, TicketAction | 'next'> = {
  n: 'next',
  s: 'serve',
  c: 'complete',
  r: 'recall',
  x: 'no-show',
};

function minutesSince(iso: string, now: number): number {
  return Math.max(0, Math.floor((now - Date.parse(iso)) / 60_000));
}

function holdLeft(ticket: StaffTicket, holdMin: number, now: number): string {
  if (!ticket.finished_at) return '';
  const left = Date.parse(ticket.finished_at) + holdMin * 60_000 - now;
  if (left <= 0) return 'expiring';
  const minutes = Math.floor(left / 60_000);
  const seconds = Math.floor((left % 60_000) / 1000);
  return `${minutes}:${String(seconds).padStart(2, '0')} left`;
}

const ACTION_LABELS: Record<TicketAction, string> = {
  serve: 'Start serving',
  recall: 'Recall',
  'no-show': 'No-show',
  complete: 'Complete',
};

export function StaffDashboard({
  queue,
  services,
  connection,
  busy,
  message,
  now,
  onCallNext,
  onAction,
  onTransfer,
  onChangeCounter,
}: StaffDashboardProps) {
  const { session, current, waiting, missed } = queue;
  const [transferTo, setTransferTo] = useState<number | ''>('');
  const actions = allowedActions(current);
  const callBlocked = current?.status === 'called';
  const serviceName = new Map(services.map((s) => [s.id, `${s.prefix} ${s.name_en}`]));
  const transferTargets = services.filter((s) => s.id !== current?.service_id);

  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      const target = event.target as HTMLElement | null;
      if (target && ['INPUT', 'SELECT', 'TEXTAREA'].includes(target.tagName)) return;
      if (event.ctrlKey || event.metaKey || event.altKey || busy) return;
      const shortcut = SHORTCUTS[event.key.toLowerCase()];
      if (shortcut === undefined) return;
      if (shortcut === 'next') {
        if (!callBlocked) onCallNext();
      } else if (current && actions.includes(shortcut)) {
        onAction(current, shortcut);
      }
    }
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [actions, busy, callBlocked, current, onAction, onCallNext]);

  return (
    <div className="grid gap-4 lg:grid-cols-[2fr_1fr]">
      <div className="flex flex-col gap-4">
        <header className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-2xl font-bold">{session.counter_name}</h1>
            <p className="text-sm text-slate-600">
              {session.services.map((s) => `${s.prefix} ${s.name_en}`).join(' · ')}
            </p>
          </div>
          <div className="flex items-center gap-3">
            <span
              className={`text-xs font-medium ${connection === 'open' ? 'text-emerald-700' : 'text-amber-700'}`}
            >
              {connection === 'open'
                ? 'Live'
                : connection === 'connecting'
                  ? 'Connecting...'
                  : 'Reconnecting...'}
            </span>
            <Button variant="secondary" onClick={onChangeCounter} disabled={busy}>
              Change counter
            </Button>
          </div>
        </header>

        {message && <Notice tone={message.tone}>{message.text}</Notice>}

        <Card>
          <p className="text-sm text-slate-500">Current customer</p>
          {current ? (
            <div className="mt-2 flex flex-wrap items-end justify-between gap-4">
              <div>
                <p className="font-mono text-5xl font-bold" aria-label="Current ticket">
                  {current.code}
                </p>
                <p className="mt-1 text-sm text-slate-600">
                  {current.status === 'called' ? 'Called, waiting to arrive' : 'Being served'}
                  {current.recall_count > 0 && ` · recalled ${current.recall_count}x`}
                  {' · '}
                  {serviceName.get(current.service_id)}
                </p>
              </div>
              <div className="flex flex-wrap gap-2">
                {actions.map((action) => (
                  <Button
                    key={action}
                    variant={
                      action === 'no-show'
                        ? 'danger'
                        : action === 'recall'
                          ? 'secondary'
                          : 'primary'
                    }
                    disabled={busy}
                    onClick={() => onAction(current, action)}
                  >
                    {ACTION_LABELS[action]}
                  </Button>
                ))}
              </div>
            </div>
          ) : (
            <p className="mt-2 text-slate-600">Nobody at the counter.</p>
          )}

          {current && transferTargets.length > 0 && (
            <div className="mt-4 flex flex-wrap items-center gap-2 border-t border-slate-100 pt-4">
              <label htmlFor="transfer" className="text-sm text-slate-600">
                Transfer to
              </label>
              <select
                id="transfer"
                value={transferTo}
                onChange={(e) => setTransferTo(e.target.value ? Number(e.target.value) : '')}
                className="min-h-11 rounded-xl bg-white px-3 ring-1 ring-slate-300"
              >
                <option value="">Choose a service</option>
                {transferTargets.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.prefix} {s.name_en}
                  </option>
                ))}
              </select>
              <Button
                variant="secondary"
                disabled={busy || transferTo === ''}
                onClick={() => {
                  if (transferTo !== '') onTransfer(current, transferTo);
                  setTransferTo('');
                }}
              >
                Transfer
              </Button>
            </div>
          )}
        </Card>

        <Button className="min-h-16 text-xl" disabled={busy || callBlocked} onClick={onCallNext}>
          {current?.status === 'serving' ? 'Complete and call next' : 'Call next'}
        </Button>
        {callBlocked && (
          <p className="text-center text-sm text-slate-500">
            Serve, recall or mark the current customer as no-show first.
          </p>
        )}
        <p className="hidden text-center text-xs text-slate-400 sm:block">
          Shortcuts: N call next · S serve · C complete · R recall · X no-show
        </p>
      </div>

      <aside className="flex flex-col gap-4">
        <Card>
          <h2 className="font-semibold">Waiting ({waiting.length})</h2>
          {waiting.length === 0 ? (
            <p className="mt-2 text-sm text-slate-500">Nobody is waiting.</p>
          ) : (
            <ol className="mt-2 divide-y divide-slate-100" aria-label="Waiting list">
              {waiting.map((ticket) => (
                <li key={ticket.id} className="flex items-center justify-between py-2">
                  <span className="font-mono font-semibold">{ticket.code}</span>
                  <span className="text-sm text-slate-500">
                    {minutesSince(ticket.created_at, now)} min
                  </span>
                </li>
              ))}
            </ol>
          )}
        </Card>

        {missed.length > 0 && (
          <Card>
            <h2 className="font-semibold">Missed</h2>
            <p className="text-xs text-slate-500">
              Can be recalled for {queue.no_show_hold_min} min
            </p>
            <ul className="mt-2 divide-y divide-slate-100" aria-label="Missed customers">
              {missed.map((ticket) => (
                <li key={ticket.id} className="flex items-center justify-between gap-2 py-2">
                  <span className="font-mono font-semibold">{ticket.code}</span>
                  <span className="text-xs text-slate-500">
                    {holdLeft(ticket, queue.no_show_hold_min, now)}
                  </span>
                  <Button
                    variant="secondary"
                    className="min-h-9 px-3 text-sm"
                    disabled={busy || callBlocked}
                    onClick={() => onAction(ticket, 'recall')}
                    aria-label={`Recall ${ticket.code}`}
                  >
                    Recall
                  </Button>
                </li>
              ))}
            </ul>
          </Card>
        )}
      </aside>
    </div>
  );
}
