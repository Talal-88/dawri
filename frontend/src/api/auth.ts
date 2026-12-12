import { apiRequest } from './client';

export type UserRole = 'staff' | 'admin';

export interface TokenResponse {
  access_token: string;
  token_type: 'bearer';
  expires_in: number;
}

export interface User {
  id: number;
  email: string;
  full_name: string;
  role: UserRole;
  branch_id: number | null;
  is_active: boolean;
}

export function bearer(token: string): HeadersInit {
  return { Authorization: `Bearer ${token}` };
}

export function login(email: string, password: string): Promise<TokenResponse> {
  return apiRequest<TokenResponse>('/auth/login', {
    method: 'POST',
    body: JSON.stringify({ email, password }),
  });
}

export function getMe(token: string, signal?: AbortSignal): Promise<User> {
  return apiRequest<User>('/auth/me', { headers: bearer(token), signal });
}
