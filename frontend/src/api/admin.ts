// Admin endpoints. Every call needs an admin JWT; a 401 calls onUnauthorized (login expired).

import { bearer, type User, type UserRole } from './auth';
import { ApiError, apiRequest } from './client';
import type { BranchStatus } from './customer';
import type { ServiceBrief } from './staff';

export interface BranchAdmin {
  id: number;
  name: string;
  slug: string;
  timezone: string;
  status: BranchStatus;
  no_show_hold_min: number;
  join_url: string;
  created_at: string;
}

export interface BranchInput {
  name: string;
  slug: string;
  timezone: string;
  no_show_hold_min: number;
}

export interface ServiceAdmin {
  id: number;
  branch_id: number;
  name_en: string;
  name_ar: string;
  prefix: string;
  opens_at: string | null;
  closes_at: string | null;
  default_service_min: number;
  is_active: boolean;
}

export interface ServiceInput {
  name_en: string;
  name_ar: string;
  prefix: string;
  opens_at: string | null;
  closes_at: string | null;
  default_service_min: number;
}

export interface CounterAdmin {
  id: number;
  branch_id: number;
  name: string;
  is_active: boolean;
  services: ServiceBrief[];
}

export interface UserAdmin extends User {
  last_login_at: string | null;
  created_at: string;
}

export interface UserInput {
  email: string;
  full_name: string;
  role: UserRole;
  branch_id: number | null;
  password: string;
}

export interface AuditEntry {
  id: number;
  created_at: string;
  action: string;
  actor_user_id: number | null;
  actor_name: string | null;
  branch_id: number | null;
  ticket_id: number | null;
  payload: Record<string, unknown>;
}

export interface AuditPage {
  items: AuditEntry[];
  next_before_id: number | null;
}

export interface AuditQuery {
  branchId?: number;
  action?: string;
  beforeId?: number | null;
  limit?: number;
}

export interface ServiceStats {
  service_id: number;
  name_en: string;
  prefix: string;
  total: number;
  served: number;
  avg_wait_min: number | null;
  avg_service_min: number | null;
}

export interface AnalyticsSummary {
  branch_id: number;
  date_from: string;
  date_to: string;
  total: number;
  served: number;
  no_show: number;
  left: number;
  transferred: number;
  avg_wait_min: number | null;
  p90_wait_min: number | null;
  avg_service_min: number | null;
  by_service: ServiceStats[];
  by_day: { day: string; total: number; served: number }[];
}

export interface Heatmap {
  cells: { weekday: number; hour: number; count: number }[];
}

export interface StaffStats {
  user_id: number;
  full_name: string;
  called: number;
  served: number;
  no_show: number;
  avg_service_min: number | null;
}

export interface DateRange {
  from?: string;
  to?: string;
}

const API_BASE = import.meta.env.VITE_API_BASE ?? '/api/v1';

function rangeQuery(branchId: number, range: DateRange): string {
  const params = new URLSearchParams({ branch_id: String(branchId) });
  if (range.from) params.set('from', range.from);
  if (range.to) params.set('to', range.to);
  return params.toString();
}

export function createAdminApi(token: string, onUnauthorized: () => void) {
  const headers = bearer(token);

  async function call<T>(path: string, init: RequestInit = {}): Promise<T> {
    try {
      return await apiRequest<T>(path, { ...init, headers: { ...headers, ...init.headers } });
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) onUnauthorized();
      throw error;
    }
  }
  const send = <T>(method: string, path: string, body: unknown) =>
    call<T>(path, { method, body: JSON.stringify(body) });

  /** Files (QR codes, CSV) need the auth header, so they are fetched as blobs. */
  async function download(path: string): Promise<Blob> {
    const response = await fetch(`${API_BASE}${path}`, { headers });
    if (response.status === 401) onUnauthorized();
    if (!response.ok) {
      throw new ApiError(response.status, {
        code: 'download_failed',
        message: 'Could not download the file.',
      });
    }
    return response.blob();
  }

  return {
    branches: () => call<BranchAdmin[]>('/admin/branches'),
    createBranch: (input: BranchInput) => send<BranchAdmin>('POST', '/admin/branches', input),
    updateBranch: (id: number, input: Partial<BranchInput>) =>
      send<BranchAdmin>('PATCH', `/admin/branches/${id}`, input),
    setStatus: (id: number, status: BranchStatus) =>
      send<BranchAdmin>('POST', `/admin/branches/${id}/status`, { status }),

    services: (branchId: number) => call<ServiceAdmin[]>(`/admin/branches/${branchId}/services`),
    createService: (branchId: number, input: ServiceInput) =>
      send<ServiceAdmin>('POST', `/admin/branches/${branchId}/services`, input),
    updateService: (id: number, input: Partial<ServiceInput> & { is_active?: boolean }) =>
      send<ServiceAdmin>('PATCH', `/admin/services/${id}`, input),

    counters: (branchId: number) => call<CounterAdmin[]>(`/admin/branches/${branchId}/counters`),
    createCounter: (branchId: number, input: { name: string; service_ids: number[] }) =>
      send<CounterAdmin>('POST', `/admin/branches/${branchId}/counters`, input),
    updateCounter: (
      id: number,
      input: { name?: string; service_ids?: number[]; is_active?: boolean },
    ) => send<CounterAdmin>('PATCH', `/admin/counters/${id}`, input),

    users: (branchId?: number) =>
      call<UserAdmin[]>(`/admin/users${branchId ? `?branch_id=${branchId}` : ''}`),
    createUser: (input: UserInput) => send<UserAdmin>('POST', '/admin/users', input),
    updateUser: (id: number, input: Partial<Omit<UserInput, 'email'>> & { is_active?: boolean }) =>
      send<UserAdmin>('PATCH', `/admin/users/${id}`, input),

    auditLogs: ({ branchId, action, beforeId, limit = 50 }: AuditQuery) => {
      const params = new URLSearchParams({ limit: String(limit) });
      if (branchId) params.set('branch_id', String(branchId));
      if (action) params.set('action', action);
      if (beforeId) params.set('before_id', String(beforeId));
      return call<AuditPage>(`/admin/audit-logs?${params.toString()}`);
    },

    analytics: (branchId: number, range: DateRange) =>
      call<AnalyticsSummary>(`/admin/analytics/summary?${rangeQuery(branchId, range)}`),
    heatmap: (branchId: number, range: DateRange) =>
      call<Heatmap>(`/admin/analytics/heatmap?${rangeQuery(branchId, range)}`),
    staffStats: (branchId: number, range: DateRange) =>
      call<StaffStats[]>(`/admin/analytics/staff?${rangeQuery(branchId, range)}`),
    dailyCsv: (branchId: number, day: string) =>
      download(`/admin/reports/daily.csv?branch_id=${branchId}&day=${day}`),

    /** The QR image needs the auth header, so it is fetched as a blob for an object URL. */
    qrBlob: (branchId: number, format: 'png' | 'svg' = 'png') =>
      download(`/admin/branches/${branchId}/qr.${format}`),
  };
}

export type AdminApi = ReturnType<typeof createAdminApi>;
