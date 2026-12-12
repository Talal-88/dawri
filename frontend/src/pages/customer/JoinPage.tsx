import { useEffect, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router';

import { ApiError } from '../../api/client';
import {
  type Branch,
  type Service,
  type Ticket,
  getBranch,
  getTicket,
  isActive,
  joinQueue,
  listServices,
} from '../../api/customer';
import { Button, Card, Notice, Spinner } from '../../components/ui';
import { errorMessage } from '../../i18n/errors';
import { useTranslation } from '../../i18n/useTranslation';
import { formatPeople, formatWait } from '../../lib/format';
import { findByBranch, findByTicket, forgetTicket, saveTicket } from '../../lib/ticketStore';

type LoadState =
  | { kind: 'loading' }
  | { kind: 'not_found' }
  | { kind: 'error'; error: unknown }
  | { kind: 'ready'; branch: Branch; services: Service[] };

const BRANCH_MESSAGES: Record<Branch['status'], string | null> = {
  open: null,
  paused: 'join.paused',
  closed: 'join.closed',
};

function existingTicketId(error: unknown): number | null {
  if (!(error instanceof ApiError) || error.code !== 'active_ticket_exists') return null;
  const details = error.details as { ticket_id?: unknown } | undefined;
  return typeof details?.ticket_id === 'number' ? details.ticket_id : null;
}

export function JoinPage() {
  const { slug = '' } = useParams();
  const navigate = useNavigate();
  const { t, lang } = useTranslation();
  const [state, setState] = useState<LoadState>({ kind: 'loading' });
  const [current, setCurrent] = useState<Ticket | null>(null);
  const [joiningId, setJoiningId] = useState<number | null>(null);
  const [joinError, setJoinError] = useState<unknown>(null);

  useEffect(() => {
    const controller = new AbortController();
    Promise.all([getBranch(slug, controller.signal), listServices(slug, controller.signal)])
      .then(([branch, services]) => setState({ kind: 'ready', branch, services }))
      .catch((error: unknown) => {
        if (controller.signal.aborted) return;
        if (error instanceof ApiError && error.status === 404) {
          setState({ kind: 'not_found' });
        } else {
          setState({ kind: 'error', error });
        }
      });
    return () => controller.abort();
  }, [slug]);

  // A ticket this device already holds in the branch.
  useEffect(() => {
    const stored = findByBranch(slug);
    if (stored === null) return undefined;
    const controller = new AbortController();
    getTicket(stored.ticketId, stored.token, controller.signal)
      .then((ticket) => {
        if (isActive(ticket)) setCurrent(ticket);
      })
      .catch((error: unknown) => {
        if (error instanceof ApiError && (error.status === 401 || error.status === 404)) {
          forgetTicket(stored.ticketId);
        }
      });
    return () => controller.abort();
  }, [slug]);

  async function join(service: Service) {
    setJoiningId(service.id);
    setJoinError(null);
    try {
      const previous = findByBranch(slug);
      const { ticket, token } = await joinQueue(slug, service.id, previous?.token);
      saveTicket(slug, ticket.id, token);
      void navigate(`/t/${ticket.id}`);
    } catch (error) {
      const existing = existingTicketId(error);
      if (existing !== null && findByTicket(existing) !== null) {
        void navigate(`/t/${existing}`);
        return;
      }
      setJoinError(error);
      setJoiningId(null);
    }
  }

  if (state.kind === 'loading') return <Spinner label={t('common.loading')} />;
  if (state.kind === 'not_found') {
    return (
      <Card>
        <h1 className="text-xl font-semibold">{t('join.branchNotFound')}</h1>
        <p className="mt-2 text-slate-600">{t('join.branchNotFoundText')}</p>
      </Card>
    );
  }
  if (state.kind === 'error') return <Notice tone="error">{errorMessage(state.error, t)}</Notice>;

  const { branch, services } = state;
  const branchMessage = BRANCH_MESSAGES[branch.status];
  const canJoin = branch.status === 'open' && current === null;

  return (
    <div className="mx-auto flex max-w-xl flex-col gap-4">
      <header>
        <p className="text-sm text-slate-500">{t('join.takeTicket')}</p>
        <h1 className="text-2xl font-bold">{branch.name}</h1>
      </header>

      {branchMessage && <Notice tone="warning">{t(branchMessage)}</Notice>}

      {current && (
        <Notice tone="success">
          <p>{t('join.already', { code: current.code })}</p>
          <Link to={`/t/${current.id}`} className="mt-2 inline-block font-semibold underline">
            {t('join.viewTicket')}
          </Link>
        </Notice>
      )}

      {joinError !== null && <Notice tone="error">{errorMessage(joinError, t)}</Notice>}

      {services.length === 0 && <Notice>{t('join.noServices')}</Notice>}

      <ul className="flex flex-col gap-3" aria-label={t('join.services')}>
        {services.map((service) => (
          <li key={service.id}>
            <Card className="flex items-center justify-between gap-4">
              <div className="min-w-0">
                <h2 className="text-lg font-semibold">
                  {lang === 'ar' ? service.name_ar : service.name_en}
                </h2>
                <p lang={lang === 'ar' ? 'en' : 'ar'} dir="auto" className="text-sm text-slate-500">
                  {lang === 'ar' ? service.name_en : service.name_ar}
                </p>
                <p className="mt-1 text-sm text-slate-600">
                  {service.is_open
                    ? t('join.waiting', {
                        people: formatPeople(service.waiting_count, t),
                        wait: formatWait(service.estimated_wait_min, t),
                      })
                    : t('join.closedNow')}
                </p>
              </div>
              <Button
                onClick={() => void join(service)}
                disabled={!canJoin || !service.is_open || joiningId !== null}
                aria-label={t('join.takeFor', {
                  service: lang === 'ar' ? service.name_ar : service.name_en,
                })}
                className="shrink-0"
              >
                {joiningId === service.id ? t('join.joining') : t('join.take')}
              </Button>
            </Card>
          </li>
        ))}
      </ul>
    </div>
  );
}
