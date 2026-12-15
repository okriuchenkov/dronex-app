import { execFileSync } from 'node:child_process';

import { DEMO_PASSWORD } from '../helpers';

// Fresh e2e database for every run: dronex_e2e_<h>, migrations, demo seed (see e2e_db.py).
// The API (webServer) is already up by now; it opens connections per request, so recreating the base under it is safe.
export default function globalSetup() {
  execFileSync('uv', ['run', '--quiet', '--directory', 'backend', 'python', '../tests/e2e/e2e_db.py', 'setup'], {
    stdio: 'inherit',
    env: { ...process.env, DEMO_PASSWORD },
  });
}
