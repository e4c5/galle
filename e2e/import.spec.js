import { test, expect } from '@playwright/test';
import path from 'node:path';
import { login } from './helpers.js';

const DATA = path.join(import.meta.dirname, '..', 'tools', 'tests', 'data');

async function upload(page) {
  await page.goto('/import/');
  await expect(page.getByRole('heading', { name: 'TSH Import' })).toBeVisible();
  await page.getByLabel('config.tsh').setInputFiles(path.join(DATA, 'config.tsh'));
  await page.getByLabel('a.t').setInputFiles(path.join(DATA, 'a.t'));
  await page.getByRole('button', { name: 'Upload' }).click();
}

test('import a TSH tournament once, and refuse it the second time', async ({ page, request }) => {
  await login(page);
  await upload(page);
  await expect(page.getByRole('heading', { level: 1, name: 'Round Robin Tournament' })).toBeVisible();
  await expect(page.locator('tbody tr')).toHaveCount(8);
  const before = await (await request.get('/api/')).json();
  const tid = before.find((t) => t.name === 'Round Robin Tournament').id;
  const results = await (await request.get(`/api/${tid}/results/`)).json();
  expect(results.length).toBeGreaterThan(0);

  await upload(page);
  await expect(page.getByText(/exists/i)).toBeVisible();
  const after = await (await request.get(`/api/${tid}/results/`)).json();
  expect(after.length).toBe(results.length);
});
