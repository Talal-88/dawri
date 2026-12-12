import { type FormEvent, useCallback, useEffect, useState } from 'react';

import type { UserAdmin, UserInput } from '../../api/admin';
import { useAuth } from '../../auth/useAuth';
import { Button, Card, Notice, SelectField, TextField } from '../../components/ui';
import { describeError } from '../../lib/errors';
import { useAdminApi } from './useAdminApi';

const MIN_PASSWORD = 10;

export function StaffTab({ branchId }: { branchId: number }) {
  const api = useAdminApi();
  const { user: me } = useAuth();
  const [users, setUsers] = useState<UserAdmin[] | null>(null);
  const empty: UserInput = {
    email: '',
    full_name: '',
    role: 'staff',
    branch_id: branchId,
    password: '',
  };
  const [form, setForm] = useState<UserInput>(empty);
  const [resetFor, setResetFor] = useState<number | null>(null);
  const [newPassword, setNewPassword] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(
    () => api.users(branchId).then(setUsers, (err: unknown) => setError(describeError(err))),
    [api, branchId],
  );

  useEffect(() => {
    void load();
  }, [load]);

  async function save(action: () => Promise<unknown>, done?: string) {
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      await action();
      if (done) setNotice(done);
      await load();
      return true;
    } catch (err) {
      setError(describeError(err));
      return false;
    } finally {
      setBusy(false);
    }
  }

  async function create(event: FormEvent) {
    event.preventDefault();
    if (await save(() => api.createUser(form), `Account created for ${form.email}.`)) {
      setForm(empty);
    }
  }

  async function resetPassword(event: FormEvent, user: UserAdmin) {
    event.preventDefault();
    if (await save(() => api.updateUser(user.id, { password: newPassword }), 'Password changed.')) {
      setResetFor(null);
      setNewPassword('');
    }
  }

  return (
    <div className="grid grid-cols-1 gap-4 lg:grid-cols-[3fr_2fr]">
      <Card>
        <h2 className="text-lg font-semibold">Staff of this branch</h2>
        {notice && (
          <div className="mt-3">
            <Notice tone="success">{notice}</Notice>
          </div>
        )}
        {users === null ? (
          <p className="mt-2 text-slate-500">Loading...</p>
        ) : users.length === 0 ? (
          <p className="mt-2 text-slate-500">No accounts in this branch yet.</p>
        ) : (
          <ul className="mt-3 divide-y divide-slate-100" aria-label="Staff accounts">
            {users.map((user) => (
              <li key={user.id} className={`py-3 ${user.is_active ? '' : 'text-slate-400'}`}>
                <div className="flex items-center justify-between gap-3">
                  <div className="min-w-0">
                    <p className="font-medium">
                      {user.full_name}
                      <span className="ml-2 rounded bg-slate-100 px-1.5 text-xs text-slate-600">
                        {user.role}
                      </span>
                      {!user.is_active && <span className="ml-2 text-xs">inactive</span>}
                    </p>
                    <p className="truncate text-sm text-slate-500">{user.email}</p>
                  </div>
                  <div className="space-x-3 text-sm whitespace-nowrap">
                    <button
                      type="button"
                      className="text-brand-700 underline"
                      onClick={() => setResetFor(resetFor === user.id ? null : user.id)}
                    >
                      Reset password
                    </button>
                    {user.id !== me?.id && (
                      <button
                        type="button"
                        className="text-slate-600 underline"
                        disabled={busy}
                        onClick={() =>
                          void save(() => api.updateUser(user.id, { is_active: !user.is_active }))
                        }
                        aria-label={`${user.is_active ? 'Deactivate' : 'Activate'} ${user.full_name}`}
                      >
                        {user.is_active ? 'Deactivate' : 'Activate'}
                      </button>
                    )}
                  </div>
                </div>
                {resetFor === user.id && (
                  <form
                    className="mt-2 flex items-end gap-2"
                    onSubmit={(e) => void resetPassword(e, user)}
                  >
                    <TextField
                      label="New password"
                      type="password"
                      autoComplete="new-password"
                      minLength={MIN_PASSWORD}
                      required
                      value={newPassword}
                      onChange={(e) => setNewPassword(e.target.value)}
                      className="flex-1"
                    />
                    <Button type="submit" disabled={busy}>
                      Save
                    </Button>
                  </form>
                )}
              </li>
            ))}
          </ul>
        )}
      </Card>

      <Card>
        <h2 className="mb-3 text-lg font-semibold">Add an account</h2>
        <form className="flex flex-col gap-3" onSubmit={(e) => void create(e)}>
          <TextField
            label="Full name"
            required
            value={form.full_name}
            onChange={(e) => setForm({ ...form, full_name: e.target.value })}
          />
          <TextField
            label="Email"
            type="email"
            required
            autoComplete="off"
            value={form.email}
            onChange={(e) => setForm({ ...form, email: e.target.value })}
          />
          <SelectField
            label="Role"
            value={form.role}
            onChange={(e) => setForm({ ...form, role: e.target.value as UserInput['role'] })}
          >
            <option value="staff">Staff</option>
            <option value="admin">Admin</option>
          </SelectField>
          <TextField
            label="Temporary password"
            type="password"
            autoComplete="new-password"
            hint={`At least ${MIN_PASSWORD} characters. Share it with the person privately.`}
            minLength={MIN_PASSWORD}
            required
            value={form.password}
            onChange={(e) => setForm({ ...form, password: e.target.value })}
          />
          {error && <Notice tone="error">{error}</Notice>}
          <Button type="submit" disabled={busy}>
            Create account
          </Button>
        </form>
      </Card>
    </div>
  );
}
