import { expect, test } from '@playwright/test';

import { loginAs, shot, signUp } from '../helpers';

test('slow API shows the waking screen once, the demo request is sent once', async ({ page }) => {
  let calls = 0;
  await page.route('**/api/auth/demo', async (r) => {
    calls++;
    await new Promise((done) => setTimeout(done, 6000));
    await r.continue();
  });
  await page.goto('/sign');
  await page.getByRole('button', { name: 'Try demo' }).click();
  const waking = page.getByText('Waking up the server…');
  await expect(waking).toBeVisible();
  await expect(page.getByText('up to a minute')).toBeVisible();
  await expect(page.getByRole('status').filter({ hasText: 'Waking up the server…' })).toHaveAttribute('aria-live', 'polite');
  await shot(page, 'waking-up');
  await expect(page).toHaveURL('/home');
  await expect(waking).toBeHidden();
  expect(calls).toBe(1);
});

test('GET 503 is retried, POST is not', async ({ page }) => {
  await loginAs(page);
  let gets = 0;
  await page.route('**/api/orders', async (r) => {
    if (r.request().method() === 'GET') {
      gets++;
      return gets < 3 ? r.fulfill({ status: 503, json: { message: 'Unavailable' } }) : r.continue();
    }
    await r.fulfill({ status: 503, json: { message: 'Unavailable' } });
  });
  await page.goto('/home');
  await expect(page.getByRole('article').first()).toBeVisible();
  expect(gets).toBeGreaterThanOrEqual(3); // 503, 503, 200 (dev strict mode may ask twice)

  let posts = 0;
  await page.route('**/api/auth/demo', (r) => {
    posts++;
    return r.fulfill({ status: 503, json: { message: 'Demo is not available' } });
  });
  await page.context().clearCookies();
  await page.goto('/sign');
  await page.getByRole('button', { name: 'Try demo' }).click();
  await expect(page.locator('form').getByRole('alert')).toHaveText('Demo is not available');
  await page.waitForTimeout(2500); // longer than any retry delay
  expect(posts).toBe(1);
});

test('a request hanging for 90 s ends in "Try again", not in an endless spinner', async ({ page }) => {
  await signUp(page);
  await page.route('**/api/me', () => {}); // never answers
  await page.clock.install();
  await page.goto('/profile');
  await expect(page.getByText('Waking up the server…')).toBeVisible({ timeout: 10_000 }); // the request is under way and its 90 s timer is set
  await page.clock.fastForward(91_000);
  await expect(page.getByText('Waking up the server…')).toBeHidden();
  await expect(page.getByRole('alert').filter({ hasText: 'Couldn’t load your profile.' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Try again' })).toBeVisible();
});

test('focus returns to Try demo after the waking screen and an error', async ({ page }) => {
  await page.route('**/api/auth/demo', async (r) => {
    await new Promise((done) => setTimeout(done, 4000));
    await r.fulfill({ status: 429, json: { message: 'Too many attempts. Try again in 10 minutes.' } });
  });
  await page.goto('/sign');
  await page.getByRole('button', { name: 'Try demo' }).focus();
  await page.keyboard.press('Enter');
  await expect(page.getByText('Waking up the server…')).toBeVisible();
  await expect(page.getByText('Waking up the server…')).toBeHidden({ timeout: 10_000 });
  await page.waitForTimeout(1500);
  console.log('DEBUGFOCUS', JSON.stringify(await page.evaluate(() => ({
    active: document.activeElement?.outerHTML.slice(0, 80), hasFocus: document.hasFocus(), vis: document.visibilityState,
    inert: [...document.body.children].map((e) => e.tagName + ':' + (e as HTMLElement).inert),
    dis: document.querySelector<HTMLButtonElement>('button.Button-module__e7WGRa__ghost')?.disabled, body: document.body.innerText.slice(0, 200),
  }))));
  await expect(page.getByRole('button', { name: 'Try demo' })).toBeFocused();
});
