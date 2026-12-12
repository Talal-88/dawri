import { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router';

import type { BranchAdmin } from '../../api/admin';
import { Spinner } from '../../components/ui';
import { useAdminApi } from './useAdminApi';
import { useQrUrl } from './useQrUrl';

function Poster({ branch }: { branch: BranchAdmin }) {
  const api = useAdminApi();
  const qrUrl = useQrUrl(api, branch.id, branch.slug);
  return (
    <div className="mx-auto flex min-h-dvh max-w-2xl flex-col items-center justify-center gap-8 p-10 text-center">
      <div className="flex gap-3 print:hidden">
        <button
          type="button"
          onClick={() => window.print()}
          className="rounded-xl bg-brand-600 px-5 py-2 font-medium text-white"
        >
          Print
        </button>
        <Link
          to={`/admin?branch=${branch.id}`}
          className="rounded-xl px-5 py-2 ring-1 ring-slate-300"
        >
          Back
        </Link>
      </div>
      <h1 className="text-5xl font-bold">{branch.name}</h1>
      <p className="text-3xl">Scan to take a ticket</p>
      <p lang="ar" dir="rtl" className="text-3xl">
        امسح الرمز لأخذ رقم
      </p>
      {qrUrl ? (
        <img src={qrUrl} alt={`QR code for ${branch.join_url}`} className="w-[22rem]" />
      ) : (
        <div className="size-[22rem] animate-pulse bg-slate-100" />
      )}
      <p className="text-xl break-all">{branch.join_url}</p>
      <p className="text-lg text-slate-600">
        Wait anywhere nearby. Your phone tells you when it is your turn.
      </p>
    </div>
  );
}

/** A printable A4 poster with the branch's QR code, for the entrance. */
export function QrPosterPage() {
  const api = useAdminApi();
  const { branchId } = useParams();
  const [branch, setBranch] = useState<BranchAdmin | null | undefined>(undefined);

  useEffect(() => {
    api.branches().then(
      (list) => setBranch(list.find((b) => b.id === Number(branchId)) ?? null),
      () => setBranch(null),
    );
  }, [api, branchId]);

  if (branch === undefined) return <Spinner />;
  if (branch === null) return <p className="p-10">Branch not found.</p>;
  return <Poster branch={branch} />;
}
