import { expect, test, type Locator, type Page } from '@playwright/test';

import { addToCart, newCard, newOrder, signUp, silentSocket } from '../helpers';

// #256: a shop name of one unbroken word never makes a screen or the payment sheet scroll sideways.
const LONG = 'Supercalifragilisticexpialidociousnonstopdronedeliveryshopxy'; // 60 letters, no spaces

const noSideScroll = (page: Page) =>
  page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth);

// the API still answers with the seeded shop; the browser sees it under the long name
async function renameShop(page: Page, urls: string[], shop: string, method = 'GET'): Promise<void> {
  for (const url of urls) {
    await page.route(url, async (route) => {
      if (route.request().method() !== method) return route.continue();
      const res = await route.fetch();
      await route.fulfill({ response: res, body: (await res.text()).replaceAll(shop, LONG) });
    });
  }
}

test('a 60-letter one-word shop name wraps in the promo card, the status line and the sheet\'s promo row', { tag: '@screens' }, async ({ page }) => {
  expect(LONG).toHaveLength(60);
  await signUp(page);
  await newCard(page);
  await newOrder(page);
  await renameShop(page, ['**/api/promos', '**/api/orders**'], 'American Eagle');
  await silentSocket(page);
  await page.goto('/home');
  await expect(page.getByText(LONG).first()).toBeVisible();
  expect(await noSideScroll(page)).toBe(true); // the order card on home
  await page.getByRole('button', { name: /^Pay / }).click();
  const sheet = page.getByRole('dialog', { name: 'Payment' });
  await expect(sheet).toContainText(LONG);
  const sheetFits = () => sheet.evaluate((el) => el.scrollWidth <= el.clientWidth);
  expect(await sheetFits()).toBe(true);

  await sheet.getByRole('link', { name: 'Promocode' }).click();
  await expect(page).toHaveURL(/\/promo\?order=/);
  const cards = page.getByRole('main').getByRole('button');
  await expect(cards.nth(0)).toContainText(LONG);
  expect(await noSideScroll(page)).toBe(true);
  expect(await cards.nth(0).evaluate((el) => el.scrollWidth <= el.clientWidth)).toBe(true);

  // another shop's promo: the reason in the status line names the long shop
  await cards.nth(1).focus();
  await page.keyboard.press('Enter');
  await expect(page.getByText('This promo is for DXL orders')).toContainText(LONG);
  expect(await noSideScroll(page)).toBe(true);

  // the chosen promo shows in the sheet's promo row
  await cards.nth(0).click();
  await expect(sheet.getByText(`${LONG} -20% on delivery`)).toBeVisible();
  expect(await sheetFits()).toBe(true);
  expect(await noSideScroll(page)).toBe(true);
  await page.unrouteAll({ behavior: 'ignoreErrors' }); // a poll still in flight at the end is not an error
});

// a clipped overflow does not scroll the page: the text itself must end inside the screen
const insideScreen = (text: Locator) => text.evaluate((el) => el.getBoundingClientRect().right <= document.documentElement.clientWidth);

test('a 60-letter one-word shop name wraps in the cart, the product shop rows and the replace dialog', { tag: '@screens' }, async ({ page }) => {
  await signUp(page);
  await addToCart(page, 'Paracetamol 500 mg', '10 tablets', 'Meds Pharmacy', 3);
  await renameShop(page, ['**/api/cart'], 'Meds Pharmacy');
  await renameShop(page, ['**/api/products/**'], 'American Eagle');
  await renameShop(page, ['**/api/cart/items'], 'Meds Pharmacy', 'POST'); // the 409 that opens the dialog names the cart's shop
  await page.goto('/cart');
  await expect(page.getByText(LONG).first()).toBeVisible();
  expect(await noSideScroll(page)).toBe(true);
  expect(await insideScreen(page.getByText(LONG).first())).toBe(true);

  await page.goto('/catalog');
  await page.getByRole('searchbox', { name: 'Search products' }).fill('t-shirt');
  await page.getByRole('link', { name: /Classic crew T-shirt/ }).click();
  await expect(page.getByRole('radio', { name: new RegExp(LONG) })).toBeChecked(); // the shop row
  expect(await noSideScroll(page)).toBe(true);
  expect(await insideScreen(page.getByText(LONG).first())).toBe(true);

  await page.getByRole('button', { name: 'Add to cart' }).click();
  const dialog = page.getByRole('dialog', { name: `Replace the cart from ${LONG}?` });
  await expect(dialog).toContainText(`removes the 3 items from ${LONG}`);
  expect(await dialog.evaluate((el) => el.scrollWidth <= el.clientWidth)).toBe(true);
  expect(await insideScreen(dialog.getByText(LONG).first())).toBe(true);
  expect(await insideScreen(dialog.getByText(`removes the 3 items from ${LONG}`))).toBe(true);
  expect(await noSideScroll(page)).toBe(true);
  await page.unrouteAll({ behavior: 'ignoreErrors' });
});
