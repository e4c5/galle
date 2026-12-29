import { expect } from '@playwright/test';

export async function login(page, next = '/') {
  await page.goto(`/accounts/login/?next=${encodeURIComponent(next)}`);
  await page.getByLabel('Username').fill('admin');
  await page.getByLabel('Password').fill('admin');
  await page.getByRole('button', { name: 'Sign in' }).click();
  await expect(page.getByTestId('username')).toHaveText('admin');
}

export async function createTournament(page, name, rounds, caps = {}, repeats = {}) {
  await page.goto('/new/');
  await expect(page.getByRole('heading', { name: 'Create new tournament' })).toBeVisible();
  await page.getByLabel('Tournament name').fill(name);
  await page.getByLabel('Date').fill('2026-12-29');
  await page.getByLabel('Number of rounds').fill(String(rounds));
  for (const [round, cap] of Object.entries(caps)) {
    await page.getByLabel(`Round ${round} spread cap`).fill(String(cap));
  }
  for (const [round, count] of Object.entries(repeats)) {
    await page.getByLabel(`Round ${round} repeats`).fill(String(count));
  }
  await page.getByRole('button', { name: 'Create tournament' }).click();
  await expect(page).toHaveURL(/\/tournament\/[^/]+\/players\/?$/);
}

export function tab(page, name) {
  return page.getByRole('link', { name, exact: true });
}
