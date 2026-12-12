import { type FormEvent, useCallback, useEffect, useState } from 'react';

import type { CounterAdmin, ServiceAdmin } from '../../api/admin';
import { Button, Card, Notice, TextField } from '../../components/ui';
import { describeError } from '../../lib/errors';
import { useAdminApi } from './useAdminApi';

export function CountersTab({ branchId }: { branchId: number }) {
  const api = useAdminApi();
  const [counters, setCounters] = useState<CounterAdmin[] | null>(null);
  const [services, setServices] = useState<ServiceAdmin[]>([]);
  const [name, setName] = useState('');
  const [selected, setSelected] = useState<number[]>([]);
  const [editing, setEditing] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(
    () =>
      Promise.all([api.counters(branchId), api.services(branchId)]).then(
        ([counterList, serviceList]) => {
          setCounters(counterList);
          setServices(serviceList.filter((s) => s.is_active));
        },
        (err: unknown) => setError(describeError(err)),
      ),
    [api, branchId],
  );

  useEffect(() => {
    void load();
  }, [load]);

  function toggle(serviceId: number) {
    setSelected((current) =>
      current.includes(serviceId)
        ? current.filter((id) => id !== serviceId)
        : [...current, serviceId],
    );
  }

  function reset() {
    setEditing(null);
    setName('');
    setSelected([]);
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
    const input = { name, service_ids: selected };
    void save(
      () =>
        editing === null ? api.createCounter(branchId, input) : api.updateCounter(editing, input),
      reset,
    );
  }

  return (
    <div className="grid grid-cols-1 gap-4 lg:grid-cols-[3fr_2fr]">
      <Card>
        <h2 className="text-lg font-semibold">Counters</h2>
        {counters === null ? (
          <p className="mt-2 text-slate-500">Loading...</p>
        ) : counters.length === 0 ? (
          <p className="mt-2 text-slate-500">No counters yet.</p>
        ) : (
          <ul className="mt-3 divide-y divide-slate-100" aria-label="Counters">
            {counters.map((counter) => (
              <li
                key={counter.id}
                className={`flex items-center justify-between gap-3 py-3 ${counter.is_active ? '' : 'text-slate-400'}`}
              >
                <div>
                  <p className="font-medium">{counter.name}</p>
                  <p className="text-sm text-slate-500">
                    {counter.services.map((s) => s.prefix).join(', ') || 'No services'}
                  </p>
                </div>
                <div className="space-x-3 text-sm whitespace-nowrap">
                  <button
                    type="button"
                    className="text-brand-700 underline"
                    aria-label={`Edit ${counter.name}`}
                    onClick={() => {
                      setEditing(counter.id);
                      setName(counter.name);
                      setSelected(counter.services.map((s) => s.id));
                    }}
                  >
                    Edit
                  </button>
                  <button
                    type="button"
                    className="text-slate-600 underline"
                    disabled={busy}
                    onClick={() =>
                      void save(() =>
                        api.updateCounter(counter.id, { is_active: !counter.is_active }),
                      )
                    }
                  >
                    {counter.is_active ? 'Deactivate' : 'Activate'}
                  </button>
                </div>
              </li>
            ))}
          </ul>
        )}
      </Card>

      <Card>
        <h2 className="mb-3 text-lg font-semibold">
          {editing === null ? 'Add a counter' : 'Edit counter'}
        </h2>
        <form className="flex flex-col gap-3" onSubmit={submit}>
          <TextField
            label="Counter name"
            required
            value={name}
            onChange={(e) => setName(e.target.value)}
          />
          <fieldset className="flex flex-col gap-2">
            <legend className="text-sm font-medium">Services served here</legend>
            {services.map((service) => (
              <label key={service.id} className="flex items-center gap-2 text-sm">
                <input
                  type="checkbox"
                  className="size-4 accent-brand-600"
                  checked={selected.includes(service.id)}
                  onChange={() => toggle(service.id)}
                />
                {service.prefix} {service.name_en}
              </label>
            ))}
          </fieldset>
          {error && <Notice tone="error">{error}</Notice>}
          <div className="flex gap-2">
            <Button type="submit" disabled={busy}>
              {editing === null ? 'Add counter' : 'Save counter'}
            </Button>
            {editing !== null && (
              <Button variant="secondary" onClick={reset}>
                Cancel
              </Button>
            )}
          </div>
        </form>
      </Card>
    </div>
  );
}
