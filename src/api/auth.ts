import { ApiError } from './errors';
import { api } from './http';
import { setAccount } from './store';
import type { Session } from './types';

// The session is the server's HttpOnly cookie; nothing about it is kept in the browser.
const signedIn = (s: Session) => (setAccount(s), s);

export async function login(email: string, password: string): Promise<Session> {
  return signedIn(await api<Session>('POST', '/auth/login', { email, password }));
}

export async function register(name: string, email: string, password: string): Promise<Session> {
  return signedIn(await api<Session>('POST', '/auth/register', { name, email, password }));
}

export async function requestPasswordReset(email: string): Promise<void> {
  await api('POST', '/auth/password-reset', { email });
}

export async function getSession(): Promise<Session | null> {
  try {
    return signedIn(await api<Session>('GET', '/auth/session'));
  } catch (e) {
    if (e instanceof ApiError && e.status === 401) return null;
    throw e;
  }
}

export async function logout(): Promise<void> {
  await api('POST', '/auth/logout');
}
