import { test, expect } from '@playwright/test';

test('anonymous visitors can read but not write', async ({ page, request }) => {
  await page.goto('/');
  await expect(page.getByRole('heading', { name: 'Tournaments' })).toBeVisible();
  await expect(page.getByRole('link', { name: 'Log in' })).toBeVisible();
  await expect(page.getByRole('link', { name: 'New Tournament' })).toHaveCount(0);

  await page.goto('/new/');
  await expect(page.getByText('Log in to make changes')).toBeVisible();
  await expect(page.getByRole('button', { name: 'Create tournament' })).toHaveCount(0);

  const res = await request.post('/api/', {
    data: { name: 'Nope', start_date: '2026-01-01', rated: true, rounds: [] },
  });
  expect(res.status()).toBe(403);
});

test('a wrong password is rejected', async ({ page }) => {
  await page.goto('/accounts/login/');
  await page.getByLabel('Username').fill('admin');
  await page.getByLabel('Password').fill('wrong');
  await page.getByRole('button', { name: 'Sign in' }).click();
  await expect(page.getByRole('alert')).toContainText("didn't match");
});
