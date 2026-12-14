import { expect, test, type Page } from '@playwright/test';

import { loginAs, shot as snap } from '../helpers';

// Full-page capture of a scrolled page smears sticky headings: capture from the top.
const shot = async (page: Page, name: string) => {
  await page.evaluate(() => window.scrollTo(0, 0));
  await snap(page, name);
};

test.beforeEach(async ({ page }) => {
  await loginAs(page);
});

const cards = (page: Page) => page.getByRole('article');

test('months, sticky month, Load more by 10 with focus kept, end of list', async ({ page }) => {
  await page.goto('/home');
  await page.getByRole('link', { name: 'Show all' }).click();
  await expect(page).toHaveURL('/history');
  await expect(page.getByRole('heading', { name: 'Tracking history' })).toBeVisible();
  await expect(cards(page)).toHaveCount(10);
  await expect(page.getByRole('heading', { name: 'June 2023' })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'May 2023' })).toBeVisible();
  await expect(cards(page).first()).toContainText('Samsung Service Center'); // newest first
  await shot(page, 'history');

  const more = page.getByRole('button', { name: 'Load more' });
  await more.focus();
  await more.press('Enter');
  await expect(page.getByRole('button', { name: 'Loading…' })).toBeFocused();
  await expect(cards(page)).toHaveCount(20);
  await expect(page.getByRole('status').filter({ hasText: 'loaded' })).toHaveText('10 more deliveries loaded, 20 of 21 shown');
  await expect(more).toBeFocused();
  await expect(page.getByRole('heading', { name: 'April 2023' })).toBeVisible();

  await more.click();
  await expect(cards(page)).toHaveCount(21);
  await expect(page.getByText('All deliveries loaded')).toBeVisible();
  await expect(more).toHaveCount(0);
  await expect(cards(page).nth(20).getByRole('button')).toBeFocused();
  await shot(page, 'history-end');

  // month heading sticks to the top while its cards scroll
  const april = page.getByRole('heading', { name: 'April 2023' });
  await april.evaluate((e) => window.scrollTo(0, e.getBoundingClientRect().top + window.scrollY + 150));
  await expect.poll(() => april.evaluate((e) => Math.round(e.getBoundingClientRect().top))).toBe(0);
});

test('search runs over the whole history, not only the loaded page', async ({ page }) => {
  await page.goto('/history');
  await expect(cards(page)).toHaveCount(10);
  const search = page.getByPlaceholder('Search by number or store');
  await search.fill('colson'); // 5 matches in older months, none on the first page
  await expect(cards(page)).toHaveCount(5);
  await expect(page.getByText('All deliveries loaded')).toBeVisible();
  await shot(page, 'history-search');

  await search.fill('zzz');
  await expect(page.getByText('Nothing found')).toBeVisible();
  await shot(page, 'history-not-found');
  await page.getByRole('button', { name: 'Clear search' }).click();
  await expect(search).toHaveValue('');
  await expect(cards(page)).toHaveCount(10);
});

test('empty history', async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem('dronex.mock.history', 'empty'));
  await page.goto('/history');
  await expect(page.getByText('No deliveries yet')).toBeVisible();
  await expect(page.getByRole('button', { name: 'Load more' })).toHaveCount(0);
  await shot(page, 'history-empty');
});

test('Load more error keeps the loaded cards; Try again recovers', async ({ page }) => {
  await page.goto('/history');
  await expect(cards(page)).toHaveCount(10);
  await page.evaluate(() => localStorage.setItem('dronex.mock.history', 'fail-more'));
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
