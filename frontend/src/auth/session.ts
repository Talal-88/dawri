// The staff login lives in sessionStorage: it ends when the browser tab is closed, which suits
// shared counter computers, and it is not sent to other tabs or sites.

export interface AuthSession {
  token: string;
  expiresAt: number;
}

const STORAGE_KEY = 'dawri.auth';

export function loadSession(now: number = Date.now()): AuthSession | null {
  try {
    const parsed: unknown = JSON.parse(sessionStorage.getItem(STORAGE_KEY) ?? 'null');
    if (
      typeof parsed === 'object' &&
      parsed !== null &&
      typeof (parsed as AuthSession).token === 'string' &&
      typeof (parsed as AuthSession).expiresAt === 'number' &&
      (parsed as AuthSession).expiresAt > now
    ) {
      return parsed as AuthSession;
    }
  } catch {
    // Corrupted or unavailable storage: treat as logged out.
  }
  return null;
}

export function saveSession(token: string, expiresInSeconds: number, now: number = Date.now()) {
  const session: AuthSession = { token, expiresAt: now + expiresInSeconds * 1000 };
  try {
    sessionStorage.setItem(STORAGE_KEY, JSON.stringify(session));
  } catch {
    // Works until the page is reloaded.
  }
  return session;
}

export function clearSession(): void {
  try {
    sessionStorage.removeItem(STORAGE_KEY);
  } catch {
    // Nothing to clear.
  }
}
