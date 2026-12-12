import type { DisplayCalled, DisplayEntry } from '../../api/display';

export const MAX_ROWS = 8;

/** A new call goes to the top; a recall of the same ticket moves it up instead of repeating it. */
export function addCall(rows: DisplayEntry[], call: DisplayCalled, now: string): DisplayEntry[] {
  const entry: DisplayEntry = {
    code: call.code,
    counter_name: call.counter_name,
    status: 'called',
    called_at: now,
  };
  return [entry, ...rows.filter((row) => row.code !== call.code)].slice(0, MAX_ROWS);
}
