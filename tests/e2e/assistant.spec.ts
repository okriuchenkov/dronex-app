import { expect, test, type Page } from '@playwright/test';

import { shot, signUp } from '../helpers';

async function tryDemo(page: Page) {
  await page.goto('/sign');
  await page.getByRole('button', { name: 'Try demo' }).click();
  await expect(page).toHaveURL('/home');
}

const send = (page: Page, text: string) => page.getByLabel('Message').fill(text).then(() => page.getByRole('button', { name: 'Send' }).click());

test('demo user asks the main question', { tag: '@screens' }, async ({ page }) => {
  await tryDemo(page);
  await shot(page, 'assistant-entry-home');
  await page.getByRole('link', { name: /Ask the assistant/ }).click();
  await expect(page).toHaveURL('/assistant');
  await expect(page.getByRole('heading', { name: 'How can I help?' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Clear chat' })).toHaveCount(0);
  await shot(page, 'assistant-empty');

  await page.getByRole('button', { name: 'Where is my parcel?' }).click();
  await expect(page.getByRole('status').filter({ hasText: /\w/ })).toBeVisible(); // the tool's status line
  await expect(page.getByLabel('Message')).toBeDisabled();
  await shot(page, 'assistant-status');

  const link = page.getByRole('link', { name: 'Open live map' });
  await expect(link).toBeVisible({ timeout: 30_000 });
  await expect(page.getByText(/on time|instead of/).first()).toBeVisible();
  await expect(page.getByLabel('Message')).toBeEnabled();
  await expect(page.getByLabel('Message')).toBeFocused();
  await shot(page, 'assistant-answer');
  await link.click();
  await expect(page).toHaveURL(/\/track\/[0-9a-f-]+$/);
});

test('conversation survives reload and clears', { tag: '@screens' }, async ({ page }) => {
  await tryDemo(page);
  await page.goto('/assistant');
  await send(page, 'Where is my parcel?');
  await expect(page.getByRole('link', { name: 'Open live map' })).toBeVisible({ timeout: 30_000 });
  await page.reload();
  await expect(page.getByText('Where is my parcel?')).toBeVisible();
  await expect(page.getByRole('link', { name: 'Open live map' })).toBeVisible();

  await page.getByRole('button', { name: 'Clear chat' }).click();
  await expect(page.getByRole('button', { name: 'Keep chat' })).toBeFocused();
  await shot(page, 'assistant-clear');
  await page.getByRole('dialog').getByRole('button', { name: 'Clear chat' }).click();
  await expect(page.getByRole('heading', { name: 'How can I help?' })).toBeVisible();
  await page.reload();
  await expect(page.getByRole('heading', { name: 'How can I help?' })).toBeVisible();
});

test('non-demo user sees demo-only screen', { tag: '@screens' }, async ({ page }) => {
  await signUp(page);
  await page.goto('/assistant');
  await expect(page.getByRole('heading', { name: 'The assistant is available in the demo' })).toBeVisible();
  await expect(page.getByLabel('Message')).toHaveCount(0);
  await shot(page, 'assistant-demo-only');
  await page.getByRole('button', { name: 'Back to home' }).click();
  await expect(page).toHaveURL('/home');
});

test('limit disables input', { tag: '@screens' }, async ({ page }) => {
  await tryDemo(page);
  await page.route('**/api/assistant/chat', (r) =>
    r.fulfill({ status: 429, json: { message: "You've used today's messages", code: 'assistant_user_limit' } }));
  await page.goto('/assistant');
  await send(page, 'Where is my parcel?');
  await expect(page.getByRole('status').getByText("You've used today's messages")).toBeVisible();
  await expect(page.getByLabel('Message')).toBeDisabled();
  await expect(page.getByLabel('Message')).toHaveAttribute('placeholder', "You've used today's messages");
  await shot(page, 'assistant-limit');
});

test('a failed answer offers Try again', { tag: '@screens' }, async ({ page }) => {
  await tryDemo(page);
  await page.route('**/api/assistant/chat', (r) =>
    r.fulfill({ status: 200, contentType: 'text/event-stream', body: 'event: error\ndata: {"code":"assistant_failed","message":"Something went wrong, try again"}\n\n' }), { times: 1 });
  await page.goto('/assistant');
  await send(page, 'Where is my parcel?');
  await expect(page.getByText('Something went wrong', { exact: true })).toBeVisible();
  await expect(page.getByLabel('Message')).toBeEnabled();
  await shot(page, 'assistant-error');
  await page.getByRole('button', { name: 'Try again' }).click();
  await expect(page.getByRole('link', { name: 'Open live map' })).toBeVisible({ timeout: 30_000 });
  await expect(page.getByText('Where is my parcel?')).toHaveCount(1);
});

test('ask about this order from tracking', { tag: '@screens' }, async ({ page }) => {
  await tryDemo(page);
  const [order] = (await (await page.request.get('/api/orders')).json()).filter((o: { status: string }) => o.status === 'in_progress');
  await page.goto(`/track/${order.id}`);
  await expect(page.getByText('Estimated time', { exact: true })).toBeVisible();
  await shot(page, 'assistant-entry-tracking');
  await page.getByRole('link', { name: 'Ask about this order' }).click();
  await expect(page).toHaveURL(/\/assistant\?q=/);
  await expect(page.getByLabel('Message')).toHaveValue(`Where is my parcel ${order.trackingNumber}?`);
  await expect(page.getByRole('heading', { name: 'How can I help?' })).toBeVisible(); // prefilled, not sent
});

test('an answer cut off mid-stream keeps the partial text and Try again leaves one question', { tag: '@screens' }, async ({ page }) => {
  await tryDemo(page);
  await page.route('**/api/assistant/chat', (r) => r.fulfill({
    status: 200,
    contentType: 'text/event-stream',
    body: 'event: delta\r\ndata: {"text":"Your parcel is"}\r\n\r\nevent: error\r\ndata: {"code":"assistant_failed","message":"Something went wrong, try again"}\r\n\r\n',
  }), { times: 1 });
  await page.goto('/assistant');
  await send(page, 'Where is my parcel?');
  await expect(page.getByText('Your parcel is', { exact: true })).toBeVisible();
  await expect(page.getByText('The answer was cut off.')).toBeVisible();
  await expect(page.getByText('Your question was not saved')).toHaveCount(0);
  await shot(page, 'assistant-cut-off');
  await page.getByRole('button', { name: 'Try again' }).click();
  await expect(page.getByRole('link', { name: 'Open live map' })).toBeVisible({ timeout: 30_000 });
  await expect(page.getByText('Where is my parcel?')).toHaveCount(1);
  await expect(page.getByText('Your parcel is', { exact: true })).toHaveCount(0);
});

test('a busy or rate-limited error after text still says the answer was cut off', async ({ page }) => {
  await tryDemo(page);
  await page.route('**/api/assistant/chat', (r) => r.fulfill({
    status: 200,
    contentType: 'text/event-stream',
    body: 'event: delta\r\ndata: {"text":"Your parcel is"}\r\n\r\nevent: error\r\ndata: {"code":"assistant_overloaded","message":"The assistant is busy right now — try again in a minute"}\r\n\r\n',
  }), { times: 1 });
  await page.goto('/assistant');
  await send(page, 'Where is my parcel?');
  await expect(page.getByText('The answer was cut off.')).toBeVisible();
  await expect(page.getByText('The assistant is busy right now')).toHaveCount(0);
});

test('a per-minute model limit shows a notice and keeps the input', { tag: '@screens' }, async ({ page }) => {
  await tryDemo(page);
  await page.route('**/api/assistant/chat', (r) =>
    r.fulfill({ status: 200, contentType: 'text/event-stream', body: 'event: error\ndata: {"code":"assistant_rate_limited","message":"Too many questions right now — try again in a minute"}\n\n' }), { times: 1 });
  await page.goto('/assistant');
  await send(page, 'Where is my parcel?');
  await expect(page.getByRole('status').getByText('Too many questions right now — try again in a minute')).toBeVisible();
  await expect(page.getByText('Your daily limit resets tomorrow.')).toHaveCount(0);
  await expect(page.getByLabel('Message')).toBeEnabled();
  await shot(page, 'assistant-rate-limited');
  await send(page, 'Where is my parcel?');
  await expect(page.getByRole('link', { name: 'Open live map' })).toBeVisible({ timeout: 30_000 });
});

test('a busy model shows a notice and keeps the input', { tag: '@screens' }, async ({ page }) => {
  await tryDemo(page);
  await page.route('**/api/assistant/chat', (r) =>
    r.fulfill({ status: 200, contentType: 'text/event-stream', body: 'event: error\ndata: {"code":"assistant_overloaded","message":"The assistant is busy right now — try again in a minute"}\n\n' }), { times: 1 });
  await page.goto('/assistant');
  await send(page, 'Where is my parcel?');
  await expect(page.getByRole('status').getByText('The assistant is busy right now — try again in a minute')).toBeVisible();
  await expect(page.getByText('Your daily limit resets tomorrow.')).toHaveCount(0);
  await expect(page.getByLabel('Message')).toBeEnabled();
  await shot(page, 'assistant-overloaded');
  await send(page, 'Where is my parcel?');
  await expect(page.getByRole('link', { name: 'Open live map' })).toBeVisible({ timeout: 30_000 });
});
