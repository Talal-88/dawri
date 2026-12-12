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
import { formatPeople, formatWait } from '../../lib/format';
import { findByBranch, findByTicket, forgetTicket, saveTicket } from '../../lib/ticketStore';

type LoadState =
  | { kind: 'loading' }
  | { kind: 'not_found' }
  | { kind: 'error'; message: string }
  | { kind: 'ready'; branch: Branch; services: Service[] };

const BRANCH_MESSAGES: Record<Branch['status'], string | null> = {
  open: null,
  paused: 'This branch has paused new tickets for a moment. Please try again shortly.',
  closed: 'This branch is closed right now.',
};

function joinErrorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.code === 'rate_limited') {
      return 'Too many attempts from this network. Please wait a minute and try again.';
    }
    return error.message;
  }
  return 'Could not reach the server. Check your connection and try again.';
}

function existingTicketId(error: unknown): number | null {
  if (!(error instanceof ApiError) || error.code !== 'active_ticket_exists') return null;
  const details = error.details as { ticket_id?: unknown } | undefined;
  return typeof details?.ticket_id === 'number' ? details.ticket_id : null;
}

export function JoinPage() {
  const { slug = '' } = useParams();
  const navigate = useNavigate();
  const [state, setState] = useState<LoadState>({ kind: 'loading' });
  const [current, setCurrent] = useState<Ticket | null>(null);
  const [joiningId, setJoiningId] = useState<number | null>(null);
  const [joinError, setJoinError] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    Promise.all([getBranch(slug, controller.signal), listServices(slug, controller.signal)])
      .then(([branch, services]) => setState({ kind: 'ready', branch, services }))
      .catch((error: unknown) => {
        if (controller.signal.aborted) return;
        if (error instanceof ApiError && error.status === 404) {
          setState({ kind: 'not_found' });
        } else {
          setState({ kind: 'error', message: joinErrorMessage(error) });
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
      setJoinError(joinErrorMessage(error));
      setJoiningId(null);
    }
  }

  if (state.kind === 'loading') return <Spinner />;
  if (state.kind === 'not_found') {
    return (
      <Card>
        <h1 className="text-xl font-semibold">Branch not found</h1>
        <p className="mt-2 text-slate-600">Check the link or scan the QR code again.</p>
      </Card>
    );
  }
  if (state.kind === 'error') return <Notice tone="error">{state.message}</Notice>;

  const { branch, services } = state;
  const branchMessage = BRANCH_MESSAGES[branch.status];
  const canJoin = branch.status === 'open' && current === null;

  return (
    <div className="mx-auto flex max-w-xl flex-col gap-4">
      <header>
        <p className="text-sm text-slate-500">Take a ticket</p>
        <h1 className="text-2xl font-bold">{branch.name}</h1>
      </header>

      {branchMessage && <Notice tone="warning">{branchMessage}</Notice>}

      {current && (
        <Notice tone="success">
          <p>
            You already have ticket <strong className="font-mono">{current.code}</strong> in this
            branch.
          </p>
          <Link to={`/t/${current.id}`} className="mt-2 inline-block font-semibold underline">
            View my ticket
          </Link>
        </Notice>
      )}

      {joinError && <Notice tone="error">{joinError}</Notice>}

      {services.length === 0 && <Notice>No services are available in this branch.</Notice>}

      <ul className="flex flex-col gap-3" aria-label="Services">
        {services.map((service) => (
          <li key={service.id}>
            <Card className="flex items-center justify-between gap-4">
              <div className="min-w-0">
                <h2 className="text-lg font-semibold">{service.name_en}</h2>
                <p lang="ar" dir="rtl" className="text-start text-sm text-slate-500">
                  {service.name_ar}
                </p>
                <p className="mt-1 text-sm text-slate-600">
                  {service.is_open
                    ? `${formatPeople(service.waiting_count)} waiting · ${formatWait(service.estimated_wait_min)}`
                    : 'Closed now'}
                </p>
              </div>
              <Button
                onClick={() => void join(service)}
                disabled={!canJoin || !service.is_open || joiningId !== null}
                aria-label={`Take a ticket for ${service.name_en}`}
                className="shrink-0"
              >
                {joiningId === service.id ? 'Joining...' : 'Take ticket'}
              </Button>
            </Card>
          </li>
        ))}
      </ul>
    </div>
  );
}
