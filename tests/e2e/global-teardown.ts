import { execFileSync } from 'node:child_process';

// Drop this checkout's dronex_e2e_<h> after the run, so bases of removed worktrees do not pile up (see e2e_db.py).
export default function globalTeardown() {
  execFileSync('uv', ['run', '--quiet', '--directory', 'backend', 'python', '../tests/e2e/e2e_db.py', 'drop'], { stdio: 'inherit' });
}
