import { ApiError } from './errors';
import { commit, db, delay } from './store';
import type { User } from './types';

export async function getMe(): Promise<User> {
  await delay();
  return db.user;
}

export async function updateMe(patch: { name?: string; email?: string }): Promise<User> {
  await delay();
  const name = patch.name?.trim() ?? db.user.name;
  const email = patch.email?.trim() ?? db.user.email;
  if (!name) throw new ApiError(400, 'Enter your name', 'name');
  if (!email.includes('@')) throw new ApiError(400, 'Enter a valid e-mail', 'email');
  commit({ user: { ...db.user, name, email } });
  return db.user;
}
