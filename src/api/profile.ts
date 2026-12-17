import { api } from './http';
import type { User } from './types';

export async function getMe(): Promise<User> {
  return api<User>('GET', '/me');
}

// Checks (empty name, e-mail format and uniqueness, currentPassword for a new e-mail) are the server's: errors come back with their field.
export async function updateMe(patch: { name?: string; email?: string; currentPassword?: string }): Promise<User> {
  return api<User>('PATCH', '/me', patch);
}

// 204: the account is gone and the session cookie is cleared. 400 on currentPassword, 409 and 429 carry the text to show.
export async function deleteAccount(currentPassword: string): Promise<void> {
  await api('POST', '/me/delete', { currentPassword });
}
