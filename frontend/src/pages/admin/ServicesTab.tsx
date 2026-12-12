import { type FormEvent, useCallback, useEffect, useState } from 'react';

import type { ServiceAdmin, ServiceInput } from '../../api/admin';
import { Button, Card, Notice, TextField } from '../../components/ui';
import { describeError } from '../../lib/errors';
import { useAdminApi } from './useAdminApi';

const EMPTY: ServiceInput = {
  name_en: '',
  name_ar: '',
  prefix: '',
  opens_at: null,
  closes_at: null,
  default_service_min: 5,
};

function hours(service: ServiceAdmin): string {
  if (!service.opens_at && !service.closes_at) return 'All day';
  return `${service.opens_at?.slice(0, 5) ?? '...'} - ${service.closes_at?.slice(0, 5) ?? '...'}`;
}

export function ServicesTab({ branchId }: { branchId: number }) {
  const api = useAdminApi();
  const [services, setServices] = useState<ServiceAdmin[] | null>(null);
  const [form, setForm] = useState<ServiceInput>(EMPTY);
  const [editing, setEditing] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(
    () => api.services(branchId).then(setServices, (err: unknown) => setError(describeError(err))),
    [api, branchId],
  );

  useEffect(() => {
    void load();
  }, [load]);

  function edit(service: ServiceAdmin) {
    setEditing(service.id);
    setError(null);
    setForm({
      name_en: service.name_en,
      name_ar: service.name_ar,
      prefix: service.prefix,
      opens_at: service.opens_at?.slice(0, 5) ?? null,
      closes_at: service.closes_at?.slice(0, 5) ?? null,
      default_service_min: service.default_service_min,
    });
  }

  function reset() {
    setEditing(null);
    setForm(EMPTY);
  }

  async function save(action: () => Promise<unknown>, after?: () => void) {
    setBusy(true);
    setError(null);
    try {
      await action();
      after?.();
      await load();
    } catch (err) {
      setError(describeError(err));
    } finally {
      setBusy(false);
    }
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    void save(
      () =>
        editing === null ? api.createService(branchId, form) : api.updateService(editing, form),
      reset,
    );
  }

  return (
    <div className="grid grid-cols-1 gap-4 lg:grid-cols-[3fr_2fr]">
      <Card>
        <h2 className="text-lg font-semibold">Services</h2>
        {services === null ? (
          <p className="mt-2 text-slate-500">Loading...</p>
        ) : services.length === 0 ? (
          <p className="mt-2 text-slate-500">No services yet. Add the first one.</p>
        ) : (
          <div className="mt-3 overflow-x-auto">
            <table className="w-full min-w-[32rem] text-left text-sm [&_td]:pr-3 [&_th]:pr-3">
              <thead className="text-slate-500">
                <tr>
                  <th className="py-2">Letter</th>
                  <th>Name</th>
                  <th>Hours</th>
                  <th>Min/customer</th>
                  <th>
                    <span className="sr-only">Actions</span>
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {services.map((service) => (
                  <tr key={service.id} className={service.is_active ? '' : 'text-slate-400'}>
                    <td className="py-2 font-mono font-bold">{service.prefix}</td>
                    <td>
                      {service.name_en}
                      <span lang="ar" dir="rtl" className="block text-xs text-slate-500">
                        {service.name_ar}
                      </span>
                    </td>
                    <td className="whitespace-nowrap">{hours(service)}</td>
                    <td>{service.default_service_min}</td>
                    <td className="space-x-2 text-right whitespace-nowrap">
                      <button
                        type="button"
                        className="text-brand-700 underline"
                        onClick={() => edit(service)}
                        aria-label={`Edit ${service.name_en}`}
                      >
                        Edit
                      </button>
                      <button
                        type="button"
                        className="text-slate-600 underline"
                        disabled={busy}
                        onClick={() =>
                          void save(() =>
                            api.updateService(service.id, { is_active: !service.is_active }),
                          )
                        }
                      >
                        {service.is_active ? 'Deactivate' : 'Activate'}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      <Card>
        <h2 className="mb-3 text-lg font-semibold">
          {editing === null ? 'Add a service' : 'Edit service'}
        </h2>
        <form className="grid gap-3 sm:grid-cols-2" onSubmit={submit}>
          <TextField
            label="Name (English)"
            required
            value={form.name_en}
            onChange={(e) => setForm({ ...form, name_en: e.target.value })}
          />
          <TextField
            label="Name (Arabic)"
            required
            dir="rtl"
            lang="ar"
            value={form.name_ar}
            onChange={(e) => setForm({ ...form, name_ar: e.target.value })}
          />
          <TextField
            label="Ticket letter"
            hint="1 to 3 capital letters, e.g. A"
            required
            maxLength={3}
            value={form.prefix}
            onChange={(e) => setForm({ ...form, prefix: e.target.value.toUpperCase() })}
          />
          <TextField
            label="Minutes per customer"
            type="number"
            min={0.5}
            step={0.5}
            required
            value={form.default_service_min}
            onChange={(e) => setForm({ ...form, default_service_min: Number(e.target.value) })}
          />
          <TextField
            label="Opens at"
            type="time"
            value={form.opens_at ?? ''}
            onChange={(e) => setForm({ ...form, opens_at: e.target.value || null })}
          />
          <TextField
            label="Closes at"
            type="time"
            value={form.closes_at ?? ''}
            onChange={(e) => setForm({ ...form, closes_at: e.target.value || null })}
          />
          <div className="flex flex-col gap-3 sm:col-span-2">
            {error && <Notice tone="error">{error}</Notice>}
            <div className="flex gap-2">
              <Button type="submit" disabled={busy}>
                {editing === null ? 'Add service' : 'Save service'}
              </Button>
              {editing !== null && (
                <Button variant="secondary" onClick={reset}>
                  Cancel
                </Button>
              )}
            </div>
          </div>
        </form>
      </Card>
    </div>
  );
}
