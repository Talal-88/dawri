// Keeps the customer's tickets on this device, so a refresh, a new tab or reopening the
// browser still shows the ticket. Only the ticket id and its token are stored.

export interface StoredTicket {
  ticketId: number;
  token: string;
  branchSlug: string;
  savedAt: number;
}

const STORAGE_KEY = 'dawri.tickets';
/** Tickets are numbered per day, so older entries are useless. */
const MAX_AGE_MS = 24 * 60 * 60 * 1000;

function isStoredTicket(value: unknown): value is StoredTicket {
  if (typeof value !== 'object' || value === null) return false;
  const entry = value as Record<string, unknown>;
  return (
    typeof entry.ticketId === 'number' &&
    typeof entry.token === 'string' &&
    typeof entry.branchSlug === 'string' &&
    typeof entry.savedAt === 'number'
  );
}

function readAll(now: number): StoredTicket[] {
  try {
    const parsed: unknown = JSON.parse(localStorage.getItem(STORAGE_KEY) ?? '[]');
    if (!Array.isArray(parsed)) return [];
    return parsed.filter(isStoredTicket).filter((entry) => now - entry.savedAt < MAX_AGE_MS);
  } catch {
    // Storage disabled (private mode) or corrupted: behave as if empty.
    return [];
  }
}

function writeAll(entries: StoredTicket[]): void {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(entries));
  } catch {
    // Storage full or disabled: the ticket still works until the page is closed.
  }
}

export function saveTicket(
  branchSlug: string,
  ticketId: number,
  token: string,
  now: number = Date.now(),
): void {
  const others = readAll(now).filter(
    (entry) => entry.branchSlug !== branchSlug && entry.ticketId !== ticketId,
  );
  writeAll([...others, { ticketId, token, branchSlug, savedAt: now }]);
}

export function findByTicket(ticketId: number, now: number = Date.now()): StoredTicket | null {
  return readAll(now).find((entry) => entry.ticketId === ticketId) ?? null;
}

export function findByBranch(branchSlug: string, now: number = Date.now()): StoredTicket | null {
  return readAll(now).find((entry) => entry.branchSlug === branchSlug) ?? null;
}

export function forgetTicket(ticketId: number, now: number = Date.now()): void {
  writeAll(readAll(now).filter((entry) => entry.ticketId !== ticketId));
}
