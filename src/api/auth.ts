import { ApiError } from './errors';
import { api, GIVE_UP } from './http';
import type { Session } from './types';

export async function login(email: string, password: string): Promise<Session> {
  return api<Session>('POST', '/auth/login', { email, password });
}

export async function register(name: string, email: string, password: string): Promise<Session> {
  return api<Session>('POST', '/auth/register', { name, email, password });
}

export const DEMO_TIMEOUT = 'The server is not responding.';

// One POST, never repeated. If it hangs longer than GIVE_UP the screen shows an error, but the request is not aborted
// (it may still create the account; then the guest guard opens /home).
export async function startDemo(): Promise<Session> {
  let timer: ReturnType<typeof setTimeout>;
  const timeout = new Promise<never>((_, reject) => {
    timer = setTimeout(() => reject(new ApiError(504, DEMO_TIMEOUT)), GIVE_UP);
  });
  try {
    return await Promise.race([api<Session>('POST', '/auth/demo'), timeout]);
  } finally {
    clearTimeout(timer!);
  }
}

export async function requestPasswordReset(email: string): Promise<void> {
  await api('POST', '/auth/password-reset', { email });
}

// 400 "invalid or expired" has no field; a short password is 422 on `password`. On success the user is signed in.
export async function confirmPasswordReset(token: string, password: string): Promise<Session> {
  return api<Session>('POST', '/auth/password-reset/confirm', { token, password });
}

export async function getSession(): Promise<Session | null> {
  try {
    return await api<Session>('GET', '/auth/session');
  } catch (e) {
    if (e instanceof ApiError && e.status === 401) return null;
    throw e;
  }
}

export async function logout(): Promise<void> {
  await api('POST', '/auth/logout');
}
