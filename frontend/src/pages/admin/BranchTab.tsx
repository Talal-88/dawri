import { useState } from 'react';
import { Link } from 'react-router';

import type { BranchAdmin } from '../../api/admin';
import type { BranchStatus } from '../../api/customer';
import { Button, Card, Notice } from '../../components/ui';
import { describeError } from '../../lib/errors';
import { BranchForm } from './BranchForm';
import { useAdminApi } from './useAdminApi';
import { useQrUrl } from './useQrUrl';

const STATUS_ACTIONS: { status: BranchStatus; label: string; hint: string }[] = [
  { status: 'open', label: 'Open', hint: 'Customers can take tickets' },
  { status: 'paused', label: 'Pause', hint: 'No new tickets, staff keep serving' },
  { status: 'closed', label: 'Close', hint: 'No new tickets and no calls' },
];

const STATUS_STYLE: Record<BranchStatus, string> = {
  open: 'bg-emerald-100 text-emerald-800',
  paused: 'bg-amber-100 text-amber-800',
  closed: 'bg-slate-200 text-slate-700',
};

interface BranchTabProps {
  branch: BranchAdmin;
  onChange: (branch: BranchAdmin) => void;
}

export function BranchTab({ branch, onChange }: BranchTabProps) {
  const api = useAdminApi();
  const qrUrl = useQrUrl(api, branch.id, branch.slug);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function setStatus(status: BranchStatus) {
    setBusy(true);
    setError(null);
    try {
      onChange(await api.setStatus(branch.id, status));
    } catch (err) {
      setError(describeError(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="grid grid-cols-1 gap-4 lg:grid-cols-[2fr_1fr]">
      <div className="flex flex-col gap-4">
        <Card>
          <div className="flex items-center justify-between">
            <h2 className="text-lg font-semibold">Queue status</h2>
            <span
              className={`rounded-full px-3 py-1 text-sm font-medium ${STATUS_STYLE[branch.status]}`}
              data-testid="branch-status"
            >
              {branch.status}
            </span>
          </div>
          <div className="mt-4 grid gap-2 sm:grid-cols-3">
            {STATUS_ACTIONS.map((action) => (
              <Button
                key={action.status}
                variant={branch.status === action.status ? 'primary' : 'secondary'}
                aria-pressed={branch.status === action.status}
                disabled={busy || branch.status === action.status}
                onClick={() => void setStatus(action.status)}
                title={action.hint}
              >
                {action.label}
              </Button>
            ))}
          </div>
          {error && (
            <div className="mt-3">
              <Notice tone="error">{error}</Notice>
            </div>
          )}
        </Card>
        <Card>
          <h2 className="mb-4 text-lg font-semibold">Branch settings</h2>
          <BranchForm
            key={branch.id}
            initial={branch}
            submitLabel="Save changes"
            onSubmit={async (input) => onChange(await api.updateBranch(branch.id, input))}
          />
        </Card>
      </div>
      <Card className="flex flex-col items-center gap-3 text-center">
        <h2 className="text-lg font-semibold">QR code</h2>
        {qrUrl ? (
          <img src={qrUrl} alt={`QR code for ${branch.join_url}`} className="w-48" />
        ) : (
          <div className="size-48 animate-pulse rounded-xl bg-slate-100" />
        )}
        <a href={branch.join_url} className="text-sm break-all text-brand-700 underline">
          {branch.join_url}
        </a>
        <div className="flex flex-wrap justify-center gap-2">
          <Link
            to={`/admin/poster/${branch.id}`}
            className="rounded-xl bg-brand-600 px-4 py-2 font-medium text-white hover:bg-brand-700"
          >
            Print poster
          </Link>
          {qrUrl && (
            <a
              href={qrUrl}
              download={`dawri-${branch.slug}.png`}
              className="rounded-xl px-4 py-2 font-medium ring-1 ring-slate-300 hover:bg-slate-50"
            >
              Download PNG
            </a>
          )}
        </div>
      </Card>
    </div>
  );
}
