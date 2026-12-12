import { useCallback, useEffect, useState } from 'react';
import { useSearchParams } from 'react-router';

import type { BranchAdmin } from '../../api/admin';
import { Button, Card, Notice, SelectField, Spinner } from '../../components/ui';
import { describeError } from '../../lib/errors';
import { AnalyticsTab } from './AnalyticsTab';
import { AuditTab } from './AuditTab';
import { BranchForm } from './BranchForm';
import { BranchTab } from './BranchTab';
import { CountersTab } from './CountersTab';
import { ServicesTab } from './ServicesTab';
import { StaffTab } from './StaffTab';
import { useAdminApi } from './useAdminApi';

const TABS = [
  { id: 'branch', label: 'Branch' },
  { id: 'services', label: 'Services' },
  { id: 'counters', label: 'Counters' },
  { id: 'staff', label: 'Staff' },
  { id: 'analytics', label: 'Analytics' },
  { id: 'audit', label: 'Audit log' },
] as const;

type TabId = (typeof TABS)[number]['id'];

export function AdminPage() {
  const api = useAdminApi();
  const [params, setParams] = useSearchParams();
  const [branches, setBranches] = useState<BranchAdmin[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [creating, setCreating] = useState(false);

  const tab: TabId = TABS.some((t) => t.id === params.get('tab'))
    ? (params.get('tab') as TabId)
    : 'branch';
  const selectedId = Number(params.get('branch')) || branches?.[0]?.id || null;
  const branch = branches?.find((b) => b.id === selectedId) ?? null;

  const select = useCallback(
    (next: { branch?: number; tab?: TabId }) => {
      const updated = new URLSearchParams(params);
      if (next.branch !== undefined) updated.set('branch', String(next.branch));
      if (next.tab !== undefined) updated.set('tab', next.tab);
      setParams(updated, { replace: true });
    },
    [params, setParams],
  );

  useEffect(() => {
    api.branches().then(setBranches, (err: unknown) => setError(describeError(err)));
  }, [api]);

  function replaceBranch(updated: BranchAdmin) {
    setBranches((current) => current?.map((b) => (b.id === updated.id ? updated : b)) ?? null);
  }

  if (error) return <Notice tone="error">{error}</Notice>;
  if (branches === null) return <Spinner />;

  return (
    <div className="flex flex-col gap-4">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <h1 className="text-2xl font-bold">Admin</h1>
        <div className="flex items-end gap-2">
          {branches.length > 0 && (
            <SelectField
              label="Branch"
              value={selectedId ?? ''}
              onChange={(e) => select({ branch: Number(e.target.value) })}
              className="w-56"
            >
              {branches.map((b) => (
                <option key={b.id} value={b.id}>
                  {b.name}
                </option>
              ))}
            </SelectField>
          )}
          <Button variant="secondary" onClick={() => setCreating(true)}>
            New branch
          </Button>
        </div>
      </header>

      {creating && (
        <Card>
          <h2 className="mb-3 text-lg font-semibold">New branch</h2>
          <BranchForm
            submitLabel="Create branch"
            onCancel={() => setCreating(false)}
            onSubmit={async (input) => {
              const created = await api.createBranch(input);
              setBranches((current) => [...(current ?? []), created]);
              setCreating(false);
              select({ branch: created.id, tab: 'services' });
            }}
          />
        </Card>
      )}

      {branch === null ? (
        !creating && <Notice>No branches yet. Create the first one.</Notice>
      ) : (
        <>
          <nav
            aria-label="Admin sections"
            className="flex gap-1 overflow-x-auto overflow-y-hidden border-b border-slate-200"
          >
            {TABS.map((t) => (
              <button
                key={t.id}
                type="button"
                aria-current={tab === t.id ? 'page' : undefined}
                onClick={() => select({ tab: t.id })}
                className={`-mb-px border-b-2 px-4 py-2 text-sm font-medium whitespace-nowrap ${
                  tab === t.id
                    ? 'border-brand-600 text-brand-700'
                    : 'border-transparent text-slate-600 hover:text-slate-900'
                }`}
              >
                {t.label}
              </button>
            ))}
          </nav>
          {tab === 'branch' && <BranchTab branch={branch} onChange={replaceBranch} />}
          {tab === 'services' && <ServicesTab key={branch.id} branchId={branch.id} />}
          {tab === 'counters' && <CountersTab key={branch.id} branchId={branch.id} />}
          {tab === 'staff' && <StaffTab key={branch.id} branchId={branch.id} />}
          {tab === 'analytics' && <AnalyticsTab key={branch.id} branchId={branch.id} />}
          {tab === 'audit' && <AuditTab key={branch.id} branchId={branch.id} />}
        </>
      )}
    </div>
  );
}
