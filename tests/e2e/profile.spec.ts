import { expect, test, type Page } from '@playwright/test';

import { DEMO_EMAIL, loginAs, newCard, newOrder, shot, signUp } from '../helpers';

// The demo (Julia) is shared by all tests and both projects at once: her data is only read here.
// Every change goes to a fresh user (signUp, named "E2E User"), whose cards are added straight through the API.
// Cardholder names have no digits (the browser and the server refuse them), hence "Jane Doe".
async function addCards(page: Page, cards: { brand: 'visa' | 'mastercard'; last4: string }[]): Promise<void> {
  for (const c of cards) {
    const r = await page.request.post('/api/cards', { data: { holder: 'Jane Doe', exp: '12/30', ...c } });
    expect(r.status()).toBe(201);
  }
}
const twoVisas = [{ brand: 'visa' as const, last4: '0055' }, { brand: 'visa' as const, last4: '8668' }];

test('Julia sees her personal data, accounts and cards', { tag: '@screens' }, async ({ page }) => {
  await loginAs(page);
  await page.goto('/profile');
  await expect(page.getByText('Julia Mayer').first()).toBeVisible();
  await expect(page.getByText(DEMO_EMAIL)).toBeVisible();
  await expect(page.getByText('Connected', { exact: true })).toBeVisible();
  await expect(page.getByText('Disconnected')).toBeVisible();
  await expect(page.getByRole('group', { name: 'visa card ending 0055' })).toBeVisible();
  await expect(page.getByRole('group', { name: 'visa card ending 8668' })).toBeVisible();
  await expect(page.getByRole('group', { name: /card ending/ })).toHaveCount(2); // exactly the seeded two: no test adds to hers
  await expect(page.getByRole('link', { name: /Notifications, 1 unread/ })).toBeVisible();
  await shot(page, 'profile');
});

test('profile, edit profile and edit cards: a failed load says so and "Try again" loads it', async ({ page }) => {
  await signUp(page);
  await addCards(page, twoVisas);
  // The API is down until "Try again" (the side menu asks for the profile too, so failing one request is not enough).
  const fail = (url: string) => page.route(url, (r) => r.fulfill({ status: 500, json: { message: 'Unavailable', field: null } }));
  for (const [path, url, text, loaded] of [
    ['/profile', '**/api/me', 'Couldn’t load your profile.', page.getByText('E2E User')],
    ['/profile', '**/api/cards', 'Couldn’t load your cards.', page.getByRole('group', { name: 'visa card ending 0055' })],
    ['/profile/edit', '**/api/me', 'Couldn’t load your profile.', page.getByRole('textbox', { name: 'Name' })],
    ['/profile/cards', '**/api/cards', 'Couldn’t load your cards.', page.getByRole('radio', { name: /0055/ })],
  ] as const) {
    await fail(url);
    await page.goto(path);
    const alert = page.getByRole('alert').filter({ hasText: text }); // not Next's empty route announcer
    await expect(alert).toBeVisible();
    await page.unroute(url);
    await page.getByRole('button', { name: 'Try again' }).click();
    await expect(loaded).toBeVisible();
    await expect(alert).toHaveCount(0);
  }
});

test('edit profile: errors (empty name, e-mail change needs the password), new name kept after reload', { tag: '@screens' }, async ({ page }) => {
  const user = await signUp(page);
  await page.goto('/profile');
  await page.getByRole('link', { name: 'Edit personal information' }).click();
  await expect(page).toHaveURL('/profile/edit');
  const name = page.getByRole('textbox', { name: 'Name' });
  const email = page.getByRole('textbox', { name: 'E-mail' });
  await expect(name).toHaveValue('E2E User');
  await shot(page, 'edit-profile');

  await name.fill('  ');
  await page.getByRole('button', { name: 'Save changes' }).click();
  await expect(name).toHaveAttribute('aria-invalid', 'true');
  await expect(page.getByText('Enter your name')).toBeVisible();

  const mine = await email.inputValue();
  await name.fill('Julia Smith');
  // a new e-mail needs the current password: the field shows up only for a changed e-mail (case and spaces alone do not count)
  const password = page.getByRole('textbox', { name: 'Current password' });
  await email.fill(` ${mine.toUpperCase()} `);
  await expect(password).toHaveCount(0);
  await email.fill(DEMO_EMAIL);
  await expect(password).toBeVisible();
  await expect(page.getByRole('button', { name: 'Save changes' })).toBeDisabled();
  await shot(page, 'edit-profile-current-password');
  await password.fill('not-my-password');
  await page.getByRole('button', { name: 'Save changes' }).click();
  await expect(password).toHaveAttribute('aria-invalid', 'true');
  await expect(page.getByText('Wrong password')).toBeVisible();
  await expect(email).not.toHaveAttribute('aria-invalid');
  await shot(page, 'edit-profile-wrong-password');
  // right password: the taken e-mail is a 409 at the e-mail field
  await password.fill(user.password);
  await page.getByRole('button', { name: 'Save changes' }).click();
  await expect(email).toHaveAttribute('aria-invalid', 'true');
  await expect(password).not.toHaveAttribute('aria-invalid');
  await expect(name).not.toHaveAttribute('aria-invalid');

  await email.fill(mine);
  await page.getByRole('button', { name: 'Save changes' }).click();
  await expect(page).toHaveURL('/profile');
  await expect(page.getByText('Julia Smith')).toBeVisible();
  await page.reload();
  await expect(page.getByText('Julia Smith')).toBeVisible();
  await page.getByRole('button', { name: 'Menu' }).click();
  const menu = page.getByRole('dialog', { name: 'Menu' });
  await expect(menu.getByText('Julia Smith')).toBeVisible();
  // /avatar.png exists and loads (was a broken image before)
  await expect.poll(() => menu.locator('img').evaluate((i: HTMLImageElement) => i.complete && i.naturalWidth)).toBeGreaterThan(0);
});

test('remove card is only marked until "Save changes"; leaving without saving removes nothing', { tag: '@screens' }, async ({ page }) => {
  await signUp(page);
  await addCards(page, twoVisas);
  await page.goto('/profile');
  await page.getByRole('link', { name: 'Edit credit cards' }).click();
  await expect(page).toHaveURL('/profile/cards');
  await expect(page.getByRole('radio', { name: /0055/ })).toBeChecked();
  await shot(page, 'edit-cards');

  await page.getByRole('button', { name: 'Remove card ending 8668' }).click();
  const confirm = page.getByRole('dialog', { name: 'Remove card?' });
  await expect(confirm).toContainText('**** 8668');
  await confirm.getByRole('button', { name: 'Remove' }).click();
  await expect(page.getByText('Will be removed on save')).toBeVisible();
  await expect(page.getByRole('radio', { name: /8668/ })).toBeDisabled();

  await page.goBack(); // leave without saving
  await expect(page).toHaveURL('/profile');
  await page.reload();
  await expect(page.getByRole('group', { name: 'visa card ending 8668' })).toBeVisible();
});

test('"Save changes" removes cards and moves the default; kept after reload', async ({ page }) => {
  await signUp(page);
  await addCards(page, [...twoVisas, { brand: 'visa', last4: '1111' }]);
  await page.goto('/profile/cards');
  for (const last4 of ['0055', '8668']) {
    await page.getByRole('button', { name: `Remove card ending ${last4}` }).click();
    await page.getByRole('dialog', { name: 'Remove card?' }).getByRole('button', { name: 'Remove' }).click();
    await expect(page.getByRole('button', { name: `Keep card ending ${last4}` })).toBeVisible();
  }
  await page.getByRole('button', { name: 'Keep card ending 8668' }).click(); // undo works
  await page.getByRole('radio', { name: /8668/ }).check(); // new default
  await page.getByRole('button', { name: 'Save changes' }).click();
  await expect(page).toHaveURL('/profile');
  await page.reload();
  await expect(page.getByRole('group', { name: 'visa card ending 0055' })).toHaveCount(0);
  await expect(page.getByRole('group', { name: 'visa card ending 8668' })).toBeVisible();
  await page.goto('/profile/cards');
  await expect(page.getByRole('radio', { name: /8668/ })).toBeChecked();
});

test('remove all cards, saved with "Save changes", shows "Add credit card" after reload', { tag: '@screens' }, async ({ page }) => {
  await signUp(page);
  await addCards(page, twoVisas);
  await page.goto('/profile/cards');
  for (const last4 of ['0055', '8668']) {
    await page.getByRole('button', { name: `Remove card ending ${last4}` }).click();
    await page.getByRole('dialog', { name: 'Remove card?' }).getByRole('button', { name: 'Remove' }).click();
  }
  await page.getByRole('button', { name: 'Save changes' }).click();
  await expect(page).toHaveURL('/profile');
  await page.reload();
  await expect(page.getByText('Add credit card')).toBeVisible(); // the full-width row, shown only without cards
  await expect(page.getByRole('group', { name: /card ending/ })).toHaveCount(0);
  await expect(page.getByText('E2E User')).toBeVisible(); // the profile has loaded too, as in 32-profile-no-cards
  await shot(page, 'profile-no-cards');
});

test('add card: the number from the hint adds a card', async ({ page }) => {
  await signUp(page);
  await page.goto('/profile/cards/new');
  const sheet = page.getByRole('dialog', { name: 'Add card' });
  const hint = await sheet.getByText(/^Test card: /).innerText();
  await sheet.getByRole('textbox', { name: 'Name' }).fill('Jane Doe');
  await sheet.getByRole('textbox', { name: 'Card number' }).fill(hint.replace('Test card: ', ''));
  await sheet.getByRole('textbox', { name: 'MM/YY' }).fill('12/30');
  await sheet.getByRole('textbox', { name: 'CVV' }).fill('987');
  await sheet.getByRole('button', { name: 'Add card' }).click();
  await expect(page).toHaveURL('/profile');
  await expect(page.getByText('4242')).toBeVisible();
});

test('add card: errors at the fields, only {holder, brand, last4, exp} leave the browser', { tag: '@screens' }, async ({ page }) => {
  // Every request of the whole scenario: neither the number nor the CVV may appear in a URL or a body.
  const sent: { method: string; url: string; body: string }[] = [];
  page.on('request', (r) => sent.push({ method: r.method(), url: r.url(), body: r.postData() ?? '' }));
  await signUp(page);
  await page.goto('/profile');
  await page.getByRole('link', { name: 'Add credit card' }).click();
  await expect(page).toHaveURL('/profile/cards/new');
  const sheet = page.getByRole('dialog', { name: 'Add card' });
  await expect(sheet).toBeVisible();
  await expect(page.getByText('E2E User')).toBeVisible(); // profile behind the sheet has loaded
  await shot(page, 'add-card');

  const holder = sheet.getByRole('textbox', { name: 'Name' });
  const number = sheet.getByRole('textbox', { name: 'Card number' });
  const exp = sheet.getByRole('textbox', { name: 'MM/YY' });
  const cvv = sheet.getByRole('textbox', { name: 'CVV' });
  const submit = sheet.getByRole('button', { name: 'Add card' });
  const hint = sheet.getByText('Test card: 4242 4242 4242 4242');
  await expect(hint).toBeVisible();
  await expect(number).toHaveAccessibleDescription('Test card: 4242 4242 4242 4242');
  await expect(number).toHaveAttribute('autocomplete', 'cc-number');
  await expect(number).not.toHaveAttribute('name');
  await expect(cvv).not.toHaveAttribute('name');
  await expect(cvv).toHaveAttribute('inputmode', 'numeric');

  // Browser checks: nothing is sent while any of them fails.
  await holder.fill('Jane Doe');
  await number.fill('5555 5555 5555 4443');
  await exp.fill('12/30');
  await cvv.fill('987');
  await submit.click();
  await expect(number).toHaveAttribute('aria-invalid', 'true');
  await expect(sheet.getByText('Check the card number')).toBeVisible();
  await expect(hint).toBeVisible(); // hint stays next to the error
  await shot(page, 'add-card-error');
  await expect(cvv).toHaveValue(''); // CVV is dropped after every submit

  await number.fill('5555 5555 5555 4444');
  await exp.fill('01/20');
  await cvv.fill('987');
  await submit.click();
  await expect(exp).toHaveAttribute('aria-invalid', 'true');
  await expect(number).not.toHaveAttribute('aria-invalid');

  await exp.fill('12/30');
  await cvv.fill('98');
  await submit.click();
  await expect(cvv).toHaveAttribute('aria-invalid', 'true');
  await expect(sheet.getByText('CVV must be 3 or 4 digits')).toBeVisible();

  await holder.fill('5555 5555 5555 4444'); // the number pasted into the name never leaves the browser either
  await cvv.fill('987');
  await submit.click();
  await expect(holder).toHaveAttribute('aria-invalid', 'true');
  await expect(sheet.getByText("The name can't contain digits")).toBeVisible();
  expect(sent.filter((r) => r.method === 'POST' && r.url.endsWith('/api/cards'))).toEqual([]);

  // A server error (e.g. its clock says the card has expired) is shown at its field.
  await page.route('**/api/cards', (r) => r.fulfill({ status: 422, json: { message: 'Check the expiry date', field: 'exp' } }), { times: 1 });
  await holder.fill('Jane Doe');
  await cvv.fill('987');
  await submit.click();
  await expect(exp).toHaveAttribute('aria-invalid', 'true');
  await expect(sheet.getByText('Check the expiry date')).toBeVisible();

  await cvv.fill('987');
  const post = page.waitForRequest((r) => r.url().endsWith('/api/cards') && r.method() === 'POST');
  await submit.click();
  expect((await post).postDataJSON()).toEqual({ holder: 'Jane Doe', brand: 'mastercard', last4: '4444', exp: '12/30' });
  await expect(page).toHaveURL('/profile');
  await expect(page.getByRole('group', { name: 'mastercard card ending 4444' })).toBeVisible();
  await page.reload();
  await expect(page.getByRole('group', { name: 'mastercard card ending 4444' })).toBeVisible();

  const storage = await page.evaluate(() => JSON.stringify({ ...localStorage, ...sessionStorage }));
  for (const secret of ['5555555555554444', '5555 5555', '987']) {
    expect(storage).not.toContain(secret);
    for (const r of sent) expect(r.url + r.body).not.toContain(secret);
  }
});

test('edit cards: spinner while loading (no "Add credit card" flash), Mastercard shown with its logo', { tag: '@screens' }, async ({ page }) => {
  await signUp(page);
  await addCards(page, [{ brand: 'visa', last4: '0055' }, { brand: 'mastercard', last4: '4444' }]);
  let release = () => {};
  const held = new Promise<void>((r) => (release = r));
  await page.route('**/api/cards', async (r) => (await held, r.continue()));
  await page.goto('/profile/cards');
  await expect(page.getByRole('status', { name: 'Loading' })).toBeVisible();
  await expect(page.getByText('Add credit card')).toHaveCount(0);
  release();
  const row = page.getByRole('listitem').filter({ hasText: '**** 4444' });
  await expect(row.locator('img[src*="mastercard_logo"]')).toBeVisible();
  await expect(row).not.toContainText('MC');
  await shot(page, 'edit-cards-mastercard');
});

// Review Focus 4: the session is gone and the 401 comes on a data request (not on the session check) → /sign.
// The form stays on its screen, so no screen change re-asks the session first.
const actions = {
  'save profile (PATCH /api/me)': {
    url: '/api/me',
    open: async (page: Page) => {
      await page.goto('/profile/edit');
      await expect(page.getByRole('textbox', { name: 'Name' })).toHaveValue('E2E User');
    },
    act: (page: Page) => page.getByRole('button', { name: 'Save changes' }).click(),
  },
  'add card (POST /api/cards)': {
    url: '/api/cards',
    open: async (page: Page) => {
      await page.goto('/profile/cards/new');
      await expect(page.getByText('E2E User')).toBeVisible();
    },
    act: async (page: Page) => {
      const sheet = page.getByRole('dialog', { name: 'Add card' });
      await sheet.getByRole('textbox', { name: 'Name' }).fill('Jane Doe');
      await sheet.getByRole('textbox', { name: 'Card number' }).fill('5555 5555 5555 4444');
      await sheet.getByRole('textbox', { name: 'MM/YY' }).fill('12/30');
      await sheet.getByRole('textbox', { name: 'CVV' }).fill('987');
      await sheet.getByRole('button', { name: 'Add card' }).click();
    },
  },
};
for (const [name, { url, open, act }] of Object.entries(actions)) {
  test(`session gone, 401 on ${name} → /sign`, async ({ page }) => {
    const errors: string[] = [];
    page.on('pageerror', (e) => errors.push(e.message));
    await signUp(page);
    const checked = page.waitForResponse((r) => r.url().endsWith('/api/auth/session') && r.ok());
    await open(page);
    await checked;
    const denied: string[] = [];
    page.on('response', (r) => r.status() === 401 && denied.push(new URL(r.url()).pathname));
    await page.context().clearCookies();
    await act(page);

    await expect(page).toHaveURL('/sign');
    await expect(page.getByRole('heading', { name: 'Sign In' })).toBeVisible();
    expect(denied[0]).toBe(url);
    expect(errors).toEqual([]);
  });
}

// Delete account (M5c): a fresh user, never Julia.
const openDelete = async (page: Page) => {
  await page.goto('/profile/edit');
  await page.getByRole('button', { name: 'Delete account' }).click();
  const dialog = page.getByRole('dialog', { name: 'Delete your account?' });
  await expect(dialog).toBeVisible();
  return dialog;
};

test('delete account: a wrong password stays at the field, the right one signs out and frees the e-mail', { tag: '@screens' }, async ({ page }) => {
  const user = await signUp(page);
  await page.goto('/profile/edit');
  await expect(page.getByRole('button', { name: 'Save changes' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Delete account' })).toBeVisible();
  await shot(page, 'delete-account-link');
  const dialog = await openDelete(page);
  const confirm = dialog.getByRole('button', { name: 'Delete account' });
  const field = dialog.getByRole('textbox', { name: 'Enter your password' });
  await expect(confirm).toBeDisabled();
  await expect(dialog.getByRole('button', { name: 'Keep account' })).toBeFocused();
  await shot(page, 'delete-account-dialog');

  await field.fill('wrong-password');
  await confirm.click();
  await expect(dialog.getByText('Wrong password')).toBeVisible();
  await expect(field).toHaveAttribute('aria-invalid', 'true');
  await shot(page, 'delete-account-wrong-password');

  // Esc closes, focus goes back to the link and the password is dropped
  await page.keyboard.press('Escape');
  await expect(dialog).toBeHidden();
  await expect(page.getByRole('button', { name: 'Delete account' })).toBeFocused();
  await page.getByRole('button', { name: 'Delete account' }).click();
  await expect(field).toHaveValue('');

  await field.fill(user.password);
  await confirm.click();
  await expect(page).toHaveURL('/sign');
  await page.goBack();
  await expect(page).not.toHaveURL('/profile/edit');

  expect((await page.request.post('/api/auth/login', { data: user })).status()).toBe(401);
  const again = await page.request.post('/api/auth/register', { data: { name: 'E2E User', ...user } });
  expect(again.status()).toBe(201); // the old e-mail is free again
});

test('delete account: a delivery on the way is refused with the server text', { tag: '@screens' }, async ({ page }) => {
  await signUp(page);
  const card = await newCard(page);
  await newOrder(page, { cardId: card.id }); // paid, not delivered yet
  const dialog = await openDelete(page);
  await dialog.getByRole('textbox', { name: 'Enter your password' }).fill('e2e-password');
  await dialog.getByRole('button', { name: 'Delete account' }).click();
  await expect(dialog.getByRole('alert')).toHaveText('You have a delivery on the way. Cancel it or wait until it arrives.');
  await expect(dialog).toBeVisible();
  await shot(page, 'delete-account-refused');
});

test('delete account: the processing text and the limit text are shown as the server sends them', { tag: '@screens' }, async ({ page }) => {
  await signUp(page);
  const dialog = await openDelete(page);
  for (const [status, message] of [[409, 'A payment is still being processed. Try again in a few minutes.'], [429, 'Too many attempts. Try again in 10 minutes.']] as const) {
    await page.route('**/api/me/delete', (r) => r.fulfill({ status, json: { message } }));
    await dialog.getByRole('textbox', { name: 'Enter your password' }).fill('e2e-password');
    await dialog.getByRole('button', { name: 'Delete account' }).click();
    await expect(dialog.getByRole('alert')).toHaveText(message);
    await expect(dialog).toBeVisible();
    if (status === 409) await shot(page, 'delete-account-processing');
  }
});

test('delete account: the request in flight shows the busy state', { tag: '@screens' }, async ({ page }) => {
  await signUp(page);
  const dialog = await openDelete(page);
  let release!: () => void;
  const held = new Promise<void>((r) => { release = r; });
  await page.route('**/api/me/delete', async (r) => { await held; await r.fulfill({ status: 409, json: { message: 'A payment is still being processed. Try again in a few minutes.' } }); });
  await dialog.getByRole('textbox', { name: 'Enter your password' }).fill('e2e-password');
  await dialog.getByRole('button', { name: 'Delete account' }).click();
  await expect(dialog.getByRole('textbox', { name: 'Enter your password' })).toBeDisabled();
  await expect(dialog.getByRole('button', { name: 'Keep account' })).toBeDisabled();
  await shot(page, 'delete-account-busy');
  release();
  await expect(dialog.getByRole('alert')).toBeVisible();
});

test('delete account: a demo account does not see the action', async ({ page }) => {
  expect((await page.request.post('/api/auth/demo')).status()).toBe(201);
  await page.goto('/profile/edit');
  await expect(page.getByRole('button', { name: 'Save changes' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Delete account' })).toHaveCount(0);
});
