import { execFileSync } from 'node:child_process';

// Drop the demo database dronex_demo_<h> after the take (see tests/e2e/e2e_db.py).
export default function globalTeardown() {
  execFileSync('uv', ['run', '--quiet', '--directory', 'backend', 'python', '../tests/e2e/e2e_db.py', 'drop'], { stdio: 'inherit', env: { ...process.env, E2E_DB_PREFIX: 'dronex_demo' } });
}
