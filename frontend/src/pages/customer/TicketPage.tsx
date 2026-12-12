import { useCallback, useEffect, useRef, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router';

import { useTicketAlerts } from '../../alerts/useTicketAlerts';
import { ApiError } from '../../api/client';
import {
  type Ticket,
  type TicketStatus,
  getTicket,
  isActive,
  leaveQueue,
  requestMoreTime,
} from '../../api/customer';
import { Button, Card, Notice, Spinner } from '../../components/ui';
import { formatWait } from '../../lib/format';
import { findByTicket, saveTicket } from '../../lib/ticketStore';
import type { ConnectionState, RealtimeMessage } from '../../realtime/socket';
import { useRealtime } from '../../realtime/useRealtime';

const STATUS_LABELS: Record<TicketStatus, string> = {
  waiting: 'Waiting',
  called: 'Your turn',
  serving: 'Being served',
  served: 'Done',
  no_show: 'Missed',
  expired: 'Expired',
  left: 'Left the queue',
  transferred: 'Transferred',
};

const FINAL_MESSAGES: Partial<Record<TicketStatus, string>> = {
  served: 'Thank you for your visit.',
  expired: 'This ticket expired because it was not answered in time. You can take a new one.',
  left: 'You left the queue. You can take a new ticket at any time.',
  transferred: 'Staff moved you to another service. You keep your place in line.',
};

function ConnectionBadge({ state }: { state: ConnectionState }) {
  const live = state === 'open';
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-medium ${
        live ? 'bg-emerald-50 text-emerald-800' : 'bg-amber-50 text-amber-800'
      }`}
    >
      <span className={`size-2 rounded-full ${live ? 'bg-emerald-500' : 'bg-amber-500'}`} />
      {live ? 'Live' : state === 'connecting' ? 'Connecting...' : 'Reconnecting...'}
    </span>
  );
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-xl bg-slate-50 p-3">
      <dt className="text-xs text-slate-500">{label}</dt>
      <dd className="mt-1 text-lg font-semibold">{value}</dd>
    </div>
  );
}

type Confirming = 'more_time' | 'leave' | null;

export function TicketPage() {
  const { ticketId: rawId = '' } = useParams();
  const ticketId = Number(rawId);
  const navigate = useNavigate();
  const stored = Number.isInteger(ticketId) ? findByTicket(ticketId) : null;
  const token = stored?.token ?? null;

  const [ticket, setTicket] = useState<Ticket | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [confirming, setConfirming] = useState<Confirming>(null);
  const [busy, setBusy] = useState(false);
  const latest = useRef<Ticket | null>(null);

  const calledTitle =
    ticket?.status === 'called' ? `Your turn: ${ticket.counter_name ?? 'counter'}` : null;
  const alerts = useTicketAlerts(calledTitle);
  const { handleMessage: alertOn } = alerts;

  useEffect(() => {
    latest.current = ticket;
  }, [ticket]);

  useEffect(() => {
    if (token === null) return undefined;
    const controller = new AbortController();
    getTicket(ticketId, token, controller.signal)
      .then(setTicket)
      .catch((error: unknown) => {
        if (controller.signal.aborted) return;
        setLoadError(
          error instanceof ApiError && error.status === 404
            ? 'This ticket does not exist.'
            : 'Could not load your ticket. Check your connection.',
        );
      });
    return () => controller.abort();
  }, [ticketId, token]);

  const handleMessage = useCallback(
    (message: RealtimeMessage) => {
      if (message.type === 'ticket.updated') {
        const updated = message.data as Ticket;
        // The ref is updated now: "ticket.called" arrives right after this message.
        latest.current = updated;
        setTicket(updated);
        return;
      }
      alertOn(ticketId, message, latest.current?.called_at ?? null);
    },
    [alertOn, ticketId],
  );

  const live = ticket !== null && isActive(ticket) && token !== null;
  const socketPath = live ? `/ws/tickets/${ticketId}?token=${encodeURIComponent(token)}` : null;
  const connection = useRealtime(socketPath, handleMessage);

  async function runAction(action: 'more_time' | 'leave') {
    if (token === null) return;
    setBusy(true);
    setActionError(null);
    try {
      const updated =
        action === 'more_time'
          ? await requestMoreTime(ticketId, token)
          : await leaveQueue(ticketId, token);
      setTicket(updated);
    } catch (error) {
      setActionError(error instanceof ApiError ? error.message : 'Could not reach the server.');
    } finally {
      setBusy(false);
      setConfirming(null);
    }
  }

  function openTransferred(next: number) {
    if (ticket !== null && token !== null) saveTicket(ticket.branch_slug, next, token);
    void navigate(`/t/${next}`);
  }

  if (token === null) {
    return (
      <Card className="mx-auto max-w-xl">
        <h1 className="text-xl font-semibold">This ticket is not on this device</h1>
        <p className="mt-2 text-slate-600">
          Tickets can only be followed on the phone that took them.
        </p>
        <Link to="/" className="mt-4 inline-block font-semibold text-brand-700 underline">
          Back to the start
        </Link>
      </Card>
    );
  }
  if (loadError) return <Notice tone="error">{loadError}</Notice>;
  if (ticket === null) return <Spinner label="Loading your ticket" />;

  const finalMessage = FINAL_MESSAGES[ticket.status];
  const canMoreTime = ticket.status === 'waiting' && !ticket.more_time_used;

  return (
    <div className="mx-auto flex max-w-xl flex-col gap-4">
      <Card className="text-center">
        <div className="flex items-center justify-between">
          <span className="text-sm text-slate-500">{ticket.service_name_en}</span>
          {live && <ConnectionBadge state={connection} />}
        </div>
        <p className="mt-4 text-sm text-slate-500">Your number</p>
        <h1 className="font-mono text-6xl font-bold tracking-tight" aria-label="Ticket number">
          {ticket.code}
        </h1>
        <p className="mt-3 text-lg font-semibold" data-testid="ticket-status">
          {STATUS_LABELS[ticket.status]}
        </p>
      </Card>

      {live && alerts.soundSupported && (
        <Button
          variant="secondary"
          aria-pressed={alerts.soundOn}
          onClick={() => void alerts.toggleSound()}
        >
          {alerts.soundOn ? 'Sound on' : 'Turn on sound alerts'}
        </Button>
      )}

      {ticket.status === 'waiting' && alerts.lastAlert === 'near' && (
        <Notice tone="warning">Almost your turn. Please stay close to the counters.</Notice>
      )}

      {ticket.status === 'called' && (
        <div
          role="alert"
          className="animate-pulse rounded-2xl bg-brand-600 p-6 text-center text-white"
        >
          <p className="text-lg">It is your turn</p>
          <p className="mt-1 text-3xl font-bold">Go to {ticket.counter_name ?? 'the counter'}</p>
        </div>
      )}
      {ticket.status === 'serving' && (
        <Notice tone="success">You are being served at {ticket.counter_name}.</Notice>
      )}
      {ticket.status === 'no_show' && (
        <Notice tone="warning">
          You missed your call. Go to {ticket.counter_name ?? 'the counter'} now: staff can call you
          again for a few minutes.
        </Notice>
      )}
      {finalMessage && (
        <Notice tone={ticket.status === 'served' ? 'success' : 'info'}>{finalMessage}</Notice>
      )}

      {ticket.status === 'waiting' && (
        <Card>
          <dl className="grid grid-cols-2 gap-3">
            <Stat label="Position" value={String(ticket.position ?? '-')} />
            <Stat label="People ahead" value={String(ticket.people_ahead ?? '-')} />
            <Stat label="Estimated wait" value={formatWait(ticket.estimated_wait_min)} />
            <Stat label="Now serving" value={ticket.now_serving ?? '-'} />
          </dl>
        </Card>
      )}

      {actionError && <Notice tone="error">{actionError}</Notice>}

      {ticket.status === 'transferred' && ticket.next_ticket_id !== null && (
        <Button onClick={() => openTransferred(ticket.next_ticket_id as number)}>
          Open my new ticket
        </Button>
      )}

      {!isActive(ticket) && ticket.status !== 'transferred' && (
        <Link
          to={`/b/${ticket.branch_slug}`}
          className="text-center font-semibold text-brand-700 underline"
        >
          Take a new ticket
        </Link>
      )}

      {ticket.status === 'waiting' && confirming === null && (
        <div className="grid grid-cols-2 gap-3">
          <Button
            variant="secondary"
            disabled={!canMoreTime}
            onClick={() => setConfirming('more_time')}
          >
            {ticket.more_time_used ? 'More time used' : 'I need more time'}
          </Button>
          <Button variant="danger" onClick={() => setConfirming('leave')}>
            Leave queue
          </Button>
        </div>
      )}

      {confirming !== null && (
        <Card>
          <p className="font-medium">
            {confirming === 'more_time'
              ? 'Move back 3 places? You can do this only once.'
              : 'Leave the queue? Your ticket will be cancelled.'}
          </p>
          <div className="mt-4 grid grid-cols-2 gap-3">
            <Button variant="secondary" disabled={busy} onClick={() => setConfirming(null)}>
              Cancel
            </Button>
            <Button
              variant={confirming === 'leave' ? 'danger' : 'primary'}
              disabled={busy}
              onClick={() => void runAction(confirming)}
            >
              {confirming === 'leave' ? 'Yes, leave' : 'Yes, move back'}
            </Button>
          </div>
        </Card>
      )}
    </div>
  );
}
