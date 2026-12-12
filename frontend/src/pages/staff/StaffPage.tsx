import { useCallback, useEffect, useMemo, useRef, useState } from 'react';

import { ApiError } from '../../api/client';
import {
  type StaffBranch,
  type StaffQueue,
  type StaffTicket,
  type TicketAction,
  createStaffApi,
} from '../../api/staff';
import { useAuth } from '../../auth/useAuth';
import { Notice, Spinner } from '../../components/ui';
import { useRealtime } from '../../realtime/useRealtime';
import { CounterPicker } from './CounterPicker';
import { StaffDashboard } from './StaffDashboard';

type Message = { tone: 'info' | 'error'; text: string } | null;

function errorText(error: unknown): string {
  return error instanceof ApiError ? error.message : 'Could not reach the server.';
}

export function StaffPage() {
  const { token, handleUnauthorized } = useAuth();
  const api = useMemo(() => createStaffApi(token ?? ''), [token]);
  const [branch, setBranch] = useState<StaffBranch | null>(null);
  const [queue, setQueue] = useState<StaffQueue | null>(null);
  const [hasSession, setHasSession] = useState<boolean | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [message, setMessage] = useState<Message>(null);
  const [busy, setBusy] = useState(false);
  const [now, setNow] = useState(() => Date.now());
  const reloadTimer = useRef<ReturnType<typeof setTimeout> | null>(null);

  /** Runs an API call; a 401 means the login expired, so go back to the login page. */
  const guard = useCallback(
    async <T,>(call: () => Promise<T>): Promise<T | undefined> => {
      try {
        return await call();
      } catch (error) {
        if (error instanceof ApiError && error.status === 401) {
          handleUnauthorized();
          return undefined;
        }
        throw error;
      }
    },
    [handleUnauthorized],
  );

  /** Reloads the counter's queue. "no_active_session" means no counter is chosen yet. */
  const loadQueue = useCallback(
    () =>
      guard(() => api.queue()).then(
        (result) => {
          if (result) {
            setQueue(result);
            setHasSession(true);
          }
        },
        (error: unknown) => {
          if (error instanceof ApiError && error.code === 'no_active_session') {
            setQueue(null);
            setHasSession(false);
          } else {
            setMessage({ tone: 'error', text: errorText(error) });
          }
        },
      ),
    [api, guard],
  );

  useEffect(() => {
    guard(() => api.branch()).then(
      (result) => {
        if (result) setBranch(result);
      },
      (error: unknown) => setLoadError(errorText(error)),
    );
    loadQueue().catch(() => undefined);
  }, [api, guard, loadQueue]);

  // Clock for "waiting for N min" and the hold countdown.
  useEffect(() => {
    const id = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(id);
  }, []);

  // Many events can arrive together (for example a burst of joins): reload once.
  const onLiveEvent = useCallback(() => {
    if (reloadTimer.current !== null) clearTimeout(reloadTimer.current);
    reloadTimer.current = setTimeout(() => {
      reloadTimer.current = null;
      void loadQueue();
    }, 150);
  }, [loadQueue]);

  useEffect(
    () => () => {
      if (reloadTimer.current !== null) clearTimeout(reloadTimer.current);
    },
    [],
  );

  const socketPath = hasSession && token ? `/ws/staff?token=${encodeURIComponent(token)}` : null;
  const connection = useRealtime(socketPath, onLiveEvent);

  async function run(call: () => Promise<unknown>, success?: (result: unknown) => Message) {
    setBusy(true);
    setMessage(null);
    try {
      const result = await guard(call);
      setMessage(success ? success(result) : null);
    } catch (error) {
      setMessage({ tone: 'error', text: errorText(error) });
    } finally {
      await loadQueue();
      setBusy(false);
    }
  }

  const callNext = () =>
    void run(
      () => api.callNext(),
      (result) => {
        const ticket = (result as { ticket: StaffTicket | null } | undefined)?.ticket;
        return ticket === null ? { tone: 'info', text: 'Nobody is waiting.' } : null;
      },
    );

  const act = (ticket: StaffTicket, action: TicketAction) =>
    void run(() => api.act(ticket.id, action));

  const transfer = (ticket: StaffTicket, serviceId: number) =>
    void run(
      () => api.transfer(ticket.id, serviceId),
      (result) => ({
        tone: 'info',
        text: `${ticket.code} moved to ${(result as StaffTicket | undefined)?.code ?? 'the new service'}.`,
      }),
    );

  async function pickCounter(counterId: number) {
    setBusy(true);
    setMessage(null);
    try {
      await guard(() => api.startSession(counterId));
      await loadQueue();
    } catch (error) {
      setMessage({ tone: 'error', text: errorText(error) });
    } finally {
      setBusy(false);
    }
    const refreshed = await guard(() => api.branch()).catch(() => undefined);
    if (refreshed) setBranch(refreshed);
  }

  async function changeCounter() {
    setBusy(true);
    try {
      await guard(() => api.endSession());
      setQueue(null);
      setHasSession(false);
      const refreshed = await guard(() => api.branch());
      if (refreshed) setBranch(refreshed);
    } catch (error) {
      setMessage({ tone: 'error', text: errorText(error) });
    } finally {
      setBusy(false);
    }
  }

  if (loadError) return <Notice tone="error">{loadError}</Notice>;
  if (branch === null || hasSession === null) return <Spinner />;

  if (!hasSession || queue === null) {
    return (
      <div className="flex flex-col gap-4">
        {message && <Notice tone={message.tone}>{message.text}</Notice>}
        <CounterPicker
          branchName={branch.branch.name}
          counters={branch.counters}
          busy={busy}
          onPick={(id) => void pickCounter(id)}
        />
      </div>
    );
  }

  return (
    <StaffDashboard
      queue={queue}
      services={branch.services}
      connection={connection}
      busy={busy}
      message={message}
      now={now}
      onCallNext={callNext}
      onAction={act}
      onTransfer={transfer}
      onChangeCounter={() => void changeCounter()}
    />
  );
}
