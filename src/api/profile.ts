import { api } from './http';
import type { User } from './types';

export async function getMe(): Promise<User> {
  return api<User>('GET', '/me');
}

// Checks (empty name, e-mail format and uniqueness, currentPassword for a new e-mail) are the server's: errors come back with their field.
export async function updateMe(patch: { name?: string; email?: string; currentPassword?: string }): Promise<User> {
  return api<User>('PATCH', '/me', patch);
}
