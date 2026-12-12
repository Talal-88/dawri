import { type FormEvent, useState } from 'react';

import type { BranchAdmin, BranchInput } from '../../api/admin';
import { Button, Notice, TextField } from '../../components/ui';
import { describeError } from '../../lib/errors';

interface BranchFormProps {
  initial?: BranchAdmin;
  submitLabel: string;
  onSubmit: (input: BranchInput) => Promise<unknown>;
  onCancel?: () => void;
}

export function BranchForm({ initial, submitLabel, onSubmit, onCancel }: BranchFormProps) {
  const [input, setInput] = useState<BranchInput>({
    name: initial?.name ?? '',
    slug: initial?.slug ?? '',
    timezone: initial?.timezone ?? 'Asia/Muscat',
    no_show_hold_min: initial?.no_show_hold_min ?? 5,
  });
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    setSaved(false);
    try {
      await onSubmit(input);
      setSaved(true);
    } catch (err) {
      setError(describeError(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="grid gap-3 sm:grid-cols-2" onSubmit={(e) => void submit(e)}>
      <TextField
        label="Branch name"
        required
        value={input.name}
        onChange={(e) => setInput({ ...input, name: e.target.value })}
      />
      <TextField
        label="Link name"
        hint="Lowercase letters, numbers and dashes. Used in /b/link-name and the QR code."
        required
        pattern="[a-z0-9]+(-[a-z0-9]+)*"
        value={input.slug}
        onChange={(e) => setInput({ ...input, slug: e.target.value })}
      />
      <TextField
        label="Time zone"
        hint="For example Asia/Muscat. Tickets restart at midnight in this zone."
        required
        value={input.timezone}
        onChange={(e) => setInput({ ...input, timezone: e.target.value })}
      />
      <TextField
        label="No-show hold (minutes)"
        type="number"
        min={0}
        max={120}
        required
        value={input.no_show_hold_min}
        onChange={(e) => setInput({ ...input, no_show_hold_min: Number(e.target.value) })}
      />
      <div className="flex flex-col gap-3 sm:col-span-2">
        {error && <Notice tone="error">{error}</Notice>}
        {saved && !error && initial && <Notice tone="success">Saved.</Notice>}
        <div className="flex gap-2">
          <Button type="submit" disabled={busy}>
            {submitLabel}
          </Button>
          {onCancel && (
            <Button variant="secondary" onClick={onCancel}>
              Cancel
            </Button>
          )}
        </div>
      </div>
    </form>
  );
}
