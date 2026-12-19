import { expect, test, type Page } from '@playwright/test';

import { loginAs, shot as snap, signUp, silentSocket } from '../helpers';

// Full-page capture of a scrolled page smears sticky headings: capture from the top.
const shot = async (page: Page, name: string) => {
  await page.evaluate(() => window.scrollTo(0, 0));
  await snap(page, name);
};

test.beforeEach(async ({ page }) => {
  await loginAs(page);
});

const cards = (page: Page) => page.getByRole('article');

test('months, sticky month, Load more by 10 with focus kept, end of list', { tag: '@screens' }, async ({ page }) => {
  await page.goto('/home');
  await page.getByRole('link', { name: 'Show all' }).click();
  await expect(page).toHaveURL('/history');
  await expect(page.getByRole('heading', { name: 'Tracking history' })).toBeVisible();
  await expect(cards(page)).toHaveCount(10);
  await expect(page.getByRole('heading', { level: 2 }).nth(1)).toBeVisible(); // grouped by month (dates of the demo are relative to now)
  await expect(cards(page).first()).toContainText('Pet Supplies Plus'); // newest delivery first
  await shot(page, 'history');

  // The next page comes after a pause, so that the busy state ("Loading…") is there to be seen on a fast machine too.
  await page.route('**/api/history?*cursor=*', async (r) => {
    await new Promise((done) => setTimeout(done, 700));
    await r.continue();
  });
  const more = page.getByRole('button', { name: 'Load more' });
  await more.focus();
  await more.press('Enter');
  await expect(page.getByRole('button', { name: 'Loading…' })).toBeFocused();
  await expect(cards(page)).toHaveCount(20);
  await expect(page.getByRole('status').filter({ hasText: 'loaded' })).toHaveText('10 more deliveries loaded');
  await expect(more).toBeFocused();

  await more.click();
  await expect(cards(page)).toHaveCount(21);
  await expect(page.getByText('All deliveries loaded')).toBeVisible();
  await expect(more).toHaveCount(0);
  await expect(cards(page).nth(20).getByRole('button')).toBeFocused();
  await shot(page, 'history-end');

  // month heading sticks to the top while its cards scroll
  // (the demo dates are relative to now: on some days too little follows this month to scroll it to the top, so the test
  // adds room below the list; it scrolls only a few px into the month, which any month's cards cover)
  const april = page.getByRole('heading', { level: 2 }).nth(2);
  await page.evaluate(() => (document.body.style.paddingBottom = '100vh'));
  await april.evaluate((e) => window.scrollTo(0, e.getBoundingClientRect().top + window.scrollY + 20));
  await expect.poll(() => april.evaluate((e) => Math.round(e.getBoundingClientRect().top))).toBe(0);
});

test('pages by cursor: no repeats; search by number or shop runs over the whole history', { tag: '@screens' }, async ({ page }) => {
  const cursors: string[] = [];
  page.on('request', (r) => r.url().includes('/api/history') && new URL(r.url()).searchParams.has('cursor') && cursors.push(new URL(r.url()).searchParams.get('cursor')!));
  await page.goto('/history');
  await expect(cards(page)).toHaveCount(10);
  await page.getByRole('button', { name: 'Load more' }).click();
  await expect(cards(page)).toHaveCount(20);
  await page.getByRole('button', { name: 'Load more' }).click();
  await expect(cards(page)).toHaveCount(21);
  expect(cursors).toHaveLength(2); // the first page has no cursor, the next two do
  expect(cursors[0]).not.toBe(cursors[1]);
  const numbers = await cards(page).evaluateAll((els) => els.map((e) => e.textContent));
  expect(new Set(numbers).size).toBe(21);

  const search = page.getByPlaceholder('Search by number or store');
  await search.fill('dxl');
  await expect(page.getByText('All deliveries loaded')).toBeVisible();
  const byNumber = await cards(page).count();
  expect(byNumber).toBeGreaterThan(0);
  await search.fill('yy54');
  await expect(cards(page).first()).toContainText(/YY54/i);
  await shot(page, 'history-search');

  await search.fill('zzz');
  await expect(page.getByText('Nothing found')).toBeVisible();
  await shot(page, 'history-not-found');
  await page.getByRole('button', { name: 'Clear search' }).click();
  await expect(search).toHaveValue('');
  await expect(cards(page)).toHaveCount(10);
});

test('typing waits for a pause; the answer to an older query never replaces the latest', async ({ page }) => {
  const queries: string[] = [];
  await page.route('**/api/history**', async (route) => {
    const q = new URL(route.request().url()).searchParams.get('query') ?? '';
    queries.push(q);
    if (q === 'zz') await new Promise((r) => setTimeout(r, 1500)); // the slow, older answer
    await route.continue();
  });
  await page.goto('/history');
  await expect(cards(page)).toHaveCount(10);
  const search = page.getByPlaceholder('Search by number or store');
  await search.pressSequentially('zz', { delay: 20 });
  await expect.poll(() => queries.includes('zz')).toBe(true);
  await search.fill('');
  await search.pressSequentially('yy54', { delay: 20 });
  await expect(cards(page).first()).toContainText(/YY54/i);
  await page.waitForTimeout(2000);
  await expect(cards(page).first()).toContainText(/YY54/i);
  expect(queries.filter((q) => q.length === 1 || q === 'y' || q === 'yy' || q === 'yy5')).toEqual([]); // keystrokes did not each hit the server
});

test('a new user has an empty history', { tag: '@screens' }, async ({ page }) => {
  await signUp(page);
  await page.goto('/history');
  await expect(page.getByText('No deliveries yet')).toBeVisible();
  await expect(page.getByRole('button', { name: 'Load more' })).toHaveCount(0);
  await shot(page, 'history-empty');
});

test('Load more error keeps the loaded cards; Try again recovers', { tag: '@screens' }, async ({ page }) => {
  await page.goto('/history');
  await expect(cards(page)).toHaveCount(10);
  let fail = true;
  await page.route('**/api/history**', (route) => {
    if (fail && route.request().url().includes('cursor=')) {
      fail = false;
      return route.fulfill({ status: 500, contentType: 'application/json', body: '{"message":"Down"}' });
    }
    return route.continue();
  });
  await page.getByRole('button', { name: 'Load more' }).click();
  await expect(page.locator('main').getByRole('alert')).toHaveText('Couldn’t load more deliveries.');
  await expect(cards(page)).toHaveCount(10);
  const retry = page.getByRole('button', { name: 'Try again' });
  await expect(retry).toBeFocused();
  await shot(page, 'history-error');
  await retry.click();
  await expect(cards(page)).toHaveCount(20);
  await expect(page.locator('main').getByRole('alert')).toHaveCount(0);
});

test('the session gone while paging: Load more leads to /sign', async ({ page }) => {
  await silentSocket(page); // else the first-tick refetch gets the 401 before the click
  await page.goto('/history');
  await expect(cards(page)).toHaveCount(10);
  await page.context().clearCookies();
  await page.getByRole('button', { name: 'Load more' }).click();
  await expect(page).toHaveURL('/sign');
});

test('Shift+Tab up the list keeps the focused card below the sticky month heading', async ({ page }) => {
  await page.goto('/history');
  await expect(cards(page)).toHaveCount(10);
  await page.getByRole('button', { name: 'Load more' }).click();
  await expect(cards(page)).toHaveCount(20);
  await cards(page).nth(19).getByRole('button').focus();
  for (let i = 0; i < 12; i++) {
    await page.keyboard.press('Shift+Tab');
    const gap = await page.evaluate(() => {
      const top = document.activeElement!.getBoundingClientRect().top;
      const heads = [...document.querySelectorAll('h2')].map((h) => h.getBoundingClientRect()).filter((r) => r.top <= 1);
      return top - Math.max(0, ...heads.map((r) => r.bottom)); // sticky heading = the last one scrolled to the top
    });
    expect(gap).toBeGreaterThanOrEqual(0);
  }
});
