// Customer endpoints. Ownership of a ticket is proven by the token in X-Ticket-Token.

import { apiRequest } from './client';

export type BranchStatus = 'open' | 'paused' | 'closed';

export type TicketStatus =
  'waiting' | 'called' | 'serving' | 'served' | 'no_show' | 'expired' | 'left' | 'transferred';

export interface Branch {
  id: number;
  name: string;
  slug: string;
  status: BranchStatus;
  timezone: string;
}

export interface Service {
  id: number;
  name_en: string;
  name_ar: string;
  prefix: string;
  is_open: boolean;
  waiting_count: number;
  estimated_wait_min: number;
}

export interface Ticket {
  id: number;
  code: string;
  status: TicketStatus;
  branch_slug: string;
  service_id: number;
  service_name_en: string;
  service_name_ar: string;
  position: number | null;
  people_ahead: number | null;
  estimated_wait_min: number | null;
  now_serving: string | null;
  counter_name: string | null;
  more_time_used: boolean;
  next_ticket_id: number | null;
  created_at: string;
  called_at: string | null;
}

export interface JoinResponse {
  ticket: Ticket;
  token: string;
}

/** Statuses in which the ticket is still in the queue. */
export const ACTIVE_STATUSES: readonly TicketStatus[] = ['waiting', 'called', 'serving', 'no_show'];

export function isActive(ticket: Pick<Ticket, 'status'>): boolean {
  return ACTIVE_STATUSES.includes(ticket.status);
}

function tokenHeader(token: string | null | undefined): HeadersInit {
  return token ? { 'X-Ticket-Token': token } : {};
}

export function getBranch(slug: string, signal?: AbortSignal): Promise<Branch> {
  return apiRequest<Branch>(`/branches/${encodeURIComponent(slug)}`, { signal });
}

export function listServices(slug: string, signal?: AbortSignal): Promise<Service[]> {
  return apiRequest<Service[]>(`/branches/${encodeURIComponent(slug)}/services`, { signal });
}

/** Join a queue. Pass the device's previous token so the backend can enforce one ticket each. */
export function joinQueue(
  slug: string,
  serviceId: number,
  previousToken?: string | null,
): Promise<JoinResponse> {
  return apiRequest<JoinResponse>(`/branches/${encodeURIComponent(slug)}/tickets`, {
    method: 'POST',
    headers: tokenHeader(previousToken),
    body: JSON.stringify({ service_id: serviceId }),
  });
}

export function getTicket(id: number, token: string, signal?: AbortSignal): Promise<Ticket> {
  return apiRequest<Ticket>(`/tickets/${id}`, { headers: tokenHeader(token), signal });
}

export function requestMoreTime(id: number, token: string): Promise<Ticket> {
  return apiRequest<Ticket>(`/tickets/${id}/more-time`, {
    method: 'POST',
    headers: tokenHeader(token),
  });
}

export function leaveQueue(id: number, token: string): Promise<Ticket> {
  return apiRequest<Ticket>(`/tickets/${id}`, { method: 'DELETE', headers: tokenHeader(token) });
}
