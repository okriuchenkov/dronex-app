import { ApiError } from './errors';
import { commit, delay } from './store';
import type { Session } from './types';

// Mock auth: any non-empty e-mail and password. Only the e-mail is stored — never the password.
const KEY = 'dronex.session';

function start(email: string, password: string): Session {
  if (!email.trim()) throw new ApiError(400, 'Enter your e-mail', 'email');
  if (!password) throw new ApiError(400, 'Enter your password', 'password');
  const session = { email: email.trim() };
  localStorage.setItem(KEY, JSON.stringify(session));
  commit({});
  return session;
}

export async function login(email: string, password: string): Promise<Session> {
  await delay();
  return start(email, password);
}

export async function register(name: string, email: string, password: string): Promise<Session> {
  await delay();
  if (!name.trim()) throw new ApiError(400, 'Enter your name', 'name');
  return start(email, password);
}

export async function requestPasswordReset(email: string): Promise<void> {
  await delay();
  if (!email.includes('@')) throw new ApiError(400, 'Enter a valid e-mail', 'email');
}

export function getSession(): Session | null {
  if (typeof window === 'undefined') return null;
  try {
    const s = JSON.parse(localStorage.getItem(KEY) ?? 'null');
    return typeof s?.email === 'string' ? { email: s.email } : null;
  } catch {
    return null;
  }
}

export function logout(): void {
  localStorage.removeItem(KEY);
  commit({});
}
