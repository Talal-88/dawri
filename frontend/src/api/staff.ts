// Staff endpoints. Every call needs the staff member's JWT.

import { bearer } from './auth';
import { apiRequest } from './client';
import type { Branch, TicketStatus } from './customer';

export interface ServiceBrief {
  id: number;
  name_en: string;
  prefix: string;
}

export interface CounterOption {
  id: number;
  name: string;
  services: ServiceBrief[];
  busy: boolean;
  occupied_by: string | null;
  mine: boolean;
}

export interface StaffBranch {
  branch: Branch;
  services: ServiceBrief[];
  counters: CounterOption[];
}

export interface StaffSession {
  id: number;
  counter_id: number;
  counter_name: string;
  services: ServiceBrief[];
  started_at: string;
}

export interface StaffTicket {
  id: number;
  code: string;
  status: TicketStatus;
  service_id: number;
  counter_id: number | null;
  recall_count: number;
  created_at: string;
  called_at: string | null;
  finished_at: string | null;
}

export interface StaffQueue {
  session: StaffSession;
  current: StaffTicket | null;
  waiting: StaffTicket[];
  missed: StaffTicket[];
  no_show_hold_min: number;
}

export type TicketAction = 'recall' | 'serve' | 'complete' | 'no-show';

export function createStaffApi(token: string) {
  const headers = bearer(token);
  const post = <T>(path: string, body?: unknown) =>
    apiRequest<T>(path, {
      method: 'POST',
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
    });

  return {
    branch: (signal?: AbortSignal) => apiRequest<StaffBranch>('/staff/branch', { headers, signal }),
    currentSession: (signal?: AbortSignal) =>
      apiRequest<StaffSession>('/staff/sessions/current', { headers, signal }),
    startSession: (counterId: number) =>
      post<StaffSession>('/staff/sessions', { counter_id: counterId }),
    endSession: () =>
      apiRequest<undefined>('/staff/sessions/current', { method: 'DELETE', headers }),
    queue: (signal?: AbortSignal) => apiRequest<StaffQueue>('/staff/queue', { headers, signal }),
    callNext: () => post<{ ticket: StaffTicket | null }>('/staff/call-next'),
    act: (ticketId: number, action: TicketAction) =>
      post<StaffTicket>(`/staff/tickets/${ticketId}/${action}`),
    transfer: (ticketId: number, serviceId: number) =>
      post<StaffTicket>(`/staff/tickets/${ticketId}/transfer`, { service_id: serviceId }),
  };
}

export type StaffApi = ReturnType<typeof createStaffApi>;
