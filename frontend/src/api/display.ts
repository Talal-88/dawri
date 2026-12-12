import { apiRequest } from './client';
import type { TicketStatus } from './customer';

export interface DisplayEntry {
  code: string;
  counter_name: string | null;
  status: TicketStatus;
  called_at: string | null;
}

export interface DisplaySnapshot {
  branch_name: string;
  called: DisplayEntry[];
}

export interface DisplayCalled {
  code: string;
  counter_name: string;
}

export function getDisplay(slug: string, signal?: AbortSignal): Promise<DisplaySnapshot> {
  return apiRequest<DisplaySnapshot>(`/branches/${encodeURIComponent(slug)}/display`, { signal });
}
