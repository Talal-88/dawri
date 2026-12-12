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
import type { TFunction } from '../../i18n';
import { errorMessage } from '../../i18n/errors';
import { useTranslation } from '../../i18n/useTranslation';
import { formatWait } from '../../lib/format';
import { usePush } from '../../push/usePush';
import { findByTicket, saveTicket } from '../../lib/ticketStore';
import type { ConnectionState, RealtimeMessage } from '../../realtime/socket';
import { useRealtime } from '../../realtime/useRealtime';

const FINAL_STATUSES: readonly TicketStatus[] = ['served', 'expired', 'left', 'transferred'];

function ConnectionBadge({ state, t }: { state: ConnectionState; t: TFunction }) {
  const live = state === 'open';
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-medium ${
        live ? 'bg-emerald-50 text-emerald-800' : 'bg-amber-50 text-amber-800'
      }`}
    >
      <span className={`size-2 rounded-full ${live ? 'bg-emerald-500' : 'bg-amber-500'}`} />
      {live
        ? t('ticket.live')
        : state === 'connecting'
          ? t('ticket.connecting')
          : t('ticket.reconnecting')}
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
  const { t, lang } = useTranslation();
  const stored = Number.isInteger(ticketId) ? findByTicket(ticketId) : null;
  const token = stored?.token ?? null;

  const [ticket, setTicket] = useState<Ticket | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [actionError, setActionError] = useState<unknown>(null);
  const [confirming, setConfirming] = useState<Confirming>(null);
  const [busy, setBusy] = useState(false);
  const latest = useRef<Ticket | null>(null);

  const calledTitle =
    ticket?.status === 'called'
      ? t('ticket.calledTitle', { counter: ticket.counter_name ?? t('ticket.theCounter') })
      : null;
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
            ? 'errors.ticket_not_found'
            : 'errors.load_ticket',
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
  const pushable = live && (ticket.status === 'waiting' || ticket.status === 'called');
  const push = usePush(ticketId, token, pushable, lang);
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
      setActionError(error);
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
        <h1 className="text-xl font-semibold">{t('ticket.notHere')}</h1>
        <p className="mt-2 text-slate-600">{t('ticket.notHereText')}</p>
        <Link to="/" className="mt-4 inline-block font-semibold text-brand-700 underline">
          {t('ticket.backToStart')}
        </Link>
      </Card>
    );
  }
  if (loadError) return <Notice tone="error">{t(loadError)}</Notice>;
  if (ticket === null) return <Spinner label={t('ticket.loading')} />;

  const finalMessage = FINAL_STATUSES.includes(ticket.status)
    ? t(`ticket.final.${ticket.status}`)
    : null;
  const counter = ticket.counter_name ?? t('ticket.theCounter');
  const canMoreTime = ticket.status === 'waiting' && !ticket.more_time_used;

  return (
    <div className="mx-auto flex max-w-xl flex-col gap-4">
      <Card className="text-center">
        <div className="flex items-center justify-between">
          <span className="text-sm text-slate-500">
            {lang === 'ar' ? ticket.service_name_ar : ticket.service_name_en}
          </span>
          {live && <ConnectionBadge state={connection} t={t} />}
        </div>
        <p className="mt-4 text-sm text-slate-500">{t('ticket.yourNumber')}</p>
        <h1
          className="font-mono text-6xl font-bold tracking-tight"
          dir="ltr"
          aria-label={t('ticket.numberLabel')}
        >
          {ticket.code}
        </h1>
        <p className="mt-3 text-lg font-semibold" data-testid="ticket-status">
          {t(`ticket.status.${ticket.status}`)}
        </p>
      </Card>

      {live && alerts.soundSupported && (
        <Button
          variant="secondary"
          aria-pressed={alerts.soundOn}
          onClick={() => void alerts.toggleSound()}
        >
          {alerts.soundOn ? t('ticket.soundOn') : t('ticket.soundOff')}
        </Button>
      )}

      {push.state !== 'hidden' && push.state !== 'denied' && (
        <Button
          variant="secondary"
          aria-pressed={push.state === 'on'}
          disabled={push.state === 'busy'}
          onClick={() => void push.toggle()}
        >
          {push.state === 'on'
            ? t('ticket.pushOn')
            : push.state === 'busy'
              ? t('ticket.pushBusy')
              : t('ticket.pushOff')}
        </Button>
      )}
      {push.state === 'denied' && <Notice>{t('ticket.pushDenied')}</Notice>}
      {push.state === 'error' && <Notice tone="error">{t('ticket.pushError')}</Notice>}

      {ticket.status === 'waiting' && alerts.lastAlert === 'near' && (
        <Notice tone="warning">{t('ticket.near')}</Notice>
      )}

      {ticket.status === 'called' && (
        <div
          role="alert"
          className="animate-pulse rounded-2xl bg-brand-600 p-6 text-center text-white"
        >
          <p className="text-lg">{t('ticket.yourTurn')}</p>
          <p className="mt-1 text-3xl font-bold">{t('ticket.goTo', { counter })}</p>
        </div>
      )}
      {ticket.status === 'serving' && (
        <Notice tone="success">{t('ticket.serving', { counter })}</Notice>
      )}
      {ticket.status === 'no_show' && (
        <Notice tone="warning">{t('ticket.missed', { counter })}</Notice>
      )}
      {finalMessage && (
        <Notice tone={ticket.status === 'served' ? 'success' : 'info'}>{finalMessage}</Notice>
      )}

      {ticket.status === 'waiting' && (
        <Card>
          <dl className="grid grid-cols-2 gap-3">
            <Stat label={t('ticket.position')} value={String(ticket.position ?? '-')} />
            <Stat label={t('ticket.ahead')} value={String(ticket.people_ahead ?? '-')} />
            <Stat label={t('ticket.estimated')} value={formatWait(ticket.estimated_wait_min, t)} />
            <Stat label={t('ticket.nowServing')} value={ticket.now_serving ?? '-'} />
          </dl>
        </Card>
      )}

      {actionError !== null && <Notice tone="error">{errorMessage(actionError, t)}</Notice>}

      {ticket.status === 'transferred' && ticket.next_ticket_id !== null && (
        <Button onClick={() => openTransferred(ticket.next_ticket_id as number)}>
          {t('ticket.openNew')}
        </Button>
      )}

      {!isActive(ticket) && ticket.status !== 'transferred' && (
        <Link
          to={`/b/${ticket.branch_slug}`}
          className="text-center font-semibold text-brand-700 underline"
        >
          {t('ticket.takeNew')}
        </Link>
      )}

      {ticket.status === 'waiting' && confirming === null && (
        <div className="grid grid-cols-2 gap-3">
          <Button
            variant="secondary"
            disabled={!canMoreTime}
            onClick={() => setConfirming('more_time')}
          >
            {ticket.more_time_used ? t('ticket.moreTimeUsed') : t('ticket.moreTime')}
          </Button>
          <Button variant="danger" onClick={() => setConfirming('leave')}>
            {t('ticket.leave')}
          </Button>
        </div>
      )}

      {confirming !== null && (
        <Card>
          <p className="font-medium">
            {confirming === 'more_time' ? t('ticket.confirmMoreTime') : t('ticket.confirmLeave')}
          </p>
          <div className="mt-4 grid grid-cols-2 gap-3">
            <Button variant="secondary" disabled={busy} onClick={() => setConfirming(null)}>
              {t('ticket.cancel')}
            </Button>
            <Button
              variant={confirming === 'leave' ? 'danger' : 'primary'}
              disabled={busy}
              onClick={() => void runAction(confirming)}
            >
              {confirming === 'leave' ? t('ticket.yesLeave') : t('ticket.yesMoveBack')}
            </Button>
          </div>
        </Card>
      )}
    </div>
  );
}
