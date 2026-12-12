import { useCallback, useEffect, useState } from 'react';

import type { AuditEntry } from '../../api/admin';
import { Button, Card, Notice, SelectField } from '../../components/ui';
import { describeError } from '../../lib/errors';
import { useAdminApi } from './useAdminApi';

const ACTIONS = [
  'call_next',
  'recall',
  'serve',
  'complete',
  'no_show',
  'expire',
  'transfer',
  'customer_left',
  'customer_more_time',
  'session_start',
  'session_end',
  'branch_status',
  'branch_updated',
  'service_created',
  'service_updated',
  'counter_created',
  'counter_updated',
  'user_created',
  'user_updated',
];

const PAGE_SIZE = 50;

function details(payload: Record<string, unknown>): string {
  return Object.entries(payload)
    .map(([key, value]) => `${key}=${String(value)}`)
    .join(' · ');
}

export function AuditTab({ branchId }: { branchId: number }) {
  const api = useAdminApi();
  const [action, setAction] = useState('');
  const [entries, setEntries] = useState<AuditEntry[] | null>(null);
  const [nextBefore, setNextBefore] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loadingMore, setLoadingMore] = useState(false);

  const firstPage = useCallback(
    () =>
      api.auditLogs({ branchId, action, limit: PAGE_SIZE }).then(
        (page) => {
          setEntries(page.items);
          setNextBefore(page.next_before_id);
        },
        (err: unknown) => setError(describeError(err)),
      ),
    [action, api, branchId],
  );

  useEffect(() => {
    void firstPage();
  }, [firstPage]);

  async function loadMore() {
    if (nextBefore === null) return;
    setLoadingMore(true);
    try {
      const page = await api.auditLogs({
        branchId,
        action,
        beforeId: nextBefore,
        limit: PAGE_SIZE,
      });
      setEntries((current) => [...(current ?? []), ...page.items]);
      setNextBefore(page.next_before_id);
    } catch (err) {
      setError(describeError(err));
    } finally {
      setLoadingMore(false);
    }
  }

  return (
    <Card>
      <div className="flex flex-wrap items-end justify-between gap-3">
        <h2 className="text-lg font-semibold">Audit log</h2>
        <SelectField
          label="Action"
          value={action}
          onChange={(e) => setAction(e.target.value)}
          className="w-56"
        >
          <option value="">All actions</option>
          {ACTIONS.map((name) => (
            <option key={name} value={name}>
              {name}
            </option>
          ))}
        </SelectField>
      </div>
      {error && (
        <div className="mt-3">
          <Notice tone="error">{error}</Notice>
        </div>
      )}
      {entries === null ? (
        <p className="mt-3 text-slate-500">Loading...</p>
      ) : entries.length === 0 ? (
        <p className="mt-3 text-slate-500">Nothing recorded yet.</p>
      ) : (
        <div className="mt-3 overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="text-slate-500">
              <tr>
                <th className="py-2 pr-4">When</th>
                <th className="pr-4">Action</th>
                <th className="pr-4">By</th>
                <th>Details</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {entries.map((entry) => (
                <tr key={entry.id}>
                  <td className="py-2 pr-4 whitespace-nowrap">
                    {new Date(entry.created_at).toLocaleString('en-GB')}
                  </td>
                  <td className="pr-4 font-mono text-xs">{entry.action}</td>
                  <td className="pr-4 whitespace-nowrap">{entry.actor_name ?? 'Customer'}</td>
                  <td className="text-slate-600">{details(entry.payload)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {nextBefore !== null && (
        <Button
          variant="secondary"
          className="mt-3"
          disabled={loadingMore}
          onClick={() => void loadMore()}
        >
          {loadingMore ? 'Loading...' : 'Load more'}
        </Button>
      )}
    </Card>
  );
}
