import { test, expect } from '@playwright/test';
import { login, createTournament, tab } from './helpers.js';

const SEEDED = ['Nigel Fernando', 'Amara Perera', 'Dilan Jayasuriya', 'Ruwani Silva'];

test('run a Swiss tournament from creation to the second round', async ({ page }) => {
  await login(page);
  await createTournament(page, 'Galle Open', 3, { 1: 100 });
  await expect(page.getByRole('heading', { level: 1, name: 'Galle Open' })).toBeVisible();

  // Register four known players through the search box.
  for (const name of SEEDED) {
    await page.getByLabel('Add player').fill(name.slice(0, 5));
    await page.getByRole('button', { name: new RegExp(name) }).click();
    await expect(page.getByRole('row', { name: new RegExp(name) })).toBeVisible();
  }
  // And a brand new one, who becomes the lowest rated.
  await page.getByLabel('Full name').fill('Zed Newbie');
  await page.getByLabel('Rating').fill('900');
  await page.getByRole('button', { name: 'Create player' }).click();
  await expect(page.getByRole('row', { name: /Zed Newbie/ })).toBeVisible();
  await expect(page.getByTestId('player-count')).toContainText('5');

  // Withdraw and reinstate.
  const zed = page.getByRole('row', { name: /Zed Newbie/ });
  await zed.getByRole('button', { name: 'Withdraw' }).click();
  await expect(zed).toContainText('Withdrawn');
  await zed.getByRole('button', { name: 'Reinstate' }).click();
  await expect(zed).toContainText('Active');

  // Round 1: top half against bottom half, the odd player out gets the bye.
  await tab(page, 'Draw').click();
  await expect(page.getByText('No rounds have been paired yet.')).toBeVisible();
  await page.getByRole('button', { name: 'Pair next round' }).click();
  await expect(page.getByRole('heading', { name: 'Round 1' })).toBeVisible();
  const games = page.getByTestId('draw-game');
  await expect(games).toHaveCount(3);
  await expect(games.filter({ hasText: 'Nigel Fernando' })).toContainText('Dilan Jayasuriya');
  await expect(games.filter({ hasText: 'Amara Perera' })).toContainText('Ruwani Silva');
  await expect(games.filter({ hasText: 'Zed Newbie' })).toContainText('Bye');

  // Enter one result with the per-game inputs.
  await tab(page, 'Scoring').click();
  await expect(page.getByTestId('score-counter')).toHaveText(/0 of 2 games entered/);
  const row = page.getByTestId('score-row').filter({ hasText: 'Nigel Fernando' });
  await page.getByLabel('Nigel Fernando score').fill('450');
  await page.getByLabel('Dilan Jayasuriya score').fill('300');
  await row.getByRole('button', { name: 'Save' }).click();
  await expect(page.getByTestId('score-counter')).toHaveText(/1 of 2 games entered/);

  // The next round can't be paired while a game is outstanding.
  await tab(page, 'Draw').click();
  await page.getByRole('button', { name: 'Pair next round' }).click();
  await expect(page.getByRole('alert')).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Round 1' })).toBeVisible();

  // Enter the other result through quick entry.
  await tab(page, 'Scoring').click();
  await page.getByLabel('Quick entry').fill('amara 400 380');
  await page.getByLabel('Quick entry').press('Enter');
  await expect(page.getByTestId('score-counter')).toHaveText(/2 of 2 games entered/);

  // Standings: Nigel's 150 point win is capped at 100, the bye is worth 50.
  await tab(page, 'Standings').click();
  const rows = page.locator('tbody tr');
  await expect(rows).toHaveCount(5);
  await expect(rows.nth(0)).toContainText('Nigel Fernando');
  await expect(rows.nth(0)).toContainText('+100');
  await expect(rows.nth(1)).toContainText('Zed Newbie');
  await expect(rows.nth(1)).toContainText('+50');
  await expect(rows.nth(2)).toContainText('Amara Perera');
  await expect(rows.nth(2)).toContainText('+20');
  await expect(page.getByRole('row', { name: /Dilan Jayasuriya/ })).toContainText('-100');

  // Correct a score from the player page; the standings follow.
  await page.getByRole('link', { name: 'Nigel Fernando' }).click();
  await expect(page.getByText(/In 1st place with 1 wins and a margin of \+?100/)).toBeVisible();
  await page.getByRole('button', { name: 'Edit' }).click();
  await page.getByLabel('Score for').fill('310');
  await page.getByLabel('Score against').fill('300');
  await page.getByRole('button', { name: 'Save' }).click();
  await expect(page.getByText(/In 3rd place with 1 wins and a margin of \+?10\b/)).toBeVisible();

  // Round 2: pair, undo, pair again. Nobody meets the same opponent twice
  // and the bye moves to somebody else.
  await tab(page, 'Draw').click();
  await page.getByRole('button', { name: 'Pair next round' }).click();
  await expect(page.getByRole('heading', { name: 'Round 2' })).toBeVisible();
  await page.getByRole('button', { name: 'Undo pairing' }).click();
  await expect(page.getByRole('heading', { name: 'Round 1' })).toBeVisible();
  await page.getByRole('button', { name: 'Pair next round' }).click();
  await expect(page.getByRole('heading', { name: 'Round 2' })).toBeVisible();
  await expect(games).toHaveCount(3);
  const texts = await games.allTextContents();
  const names = [...SEEDED, 'Zed Newbie'];
  for (const name of names) {
    expect(texts.filter((t) => t.includes(name)), name).toHaveLength(1);
  }
  expect(texts.some((t) => t.includes('Nigel Fernando') && t.includes('Dilan Jayasuriya'))).toBe(false);
  expect(texts.some((t) => t.includes('Amara Perera') && t.includes('Ruwani Silva'))).toBe(false);
  expect(texts.find((t) => t.includes('Bye'))).not.toContain('Zed Newbie');

  // The rounds tab shows round 1 on request.
  await tab(page, 'Rounds').click();
  await page.getByLabel('Round', { exact: true }).fill('1');
  await expect(page.getByRole('row', { name: /Amara Perera/ }).first()).toContainText('400');

  // Settings can be changed after the start.
  await tab(page, 'Settings').click();
  await expect(page.getByRole('heading', { name: 'Edit Settings' })).toBeVisible();
  await expect(page.getByLabel('Tournament name')).toHaveValue('Galle Open');
  await page.getByLabel('Round 3 spread cap').fill('200');
  await page.getByRole('button', { name: 'Save settings' }).click();
  await expect(page.getByText('Settings saved')).toBeVisible();
  await page.reload();
  await expect(page.getByLabel('Round 3 spread cap')).toHaveValue('200');
  await expect(page.getByLabel('Round 1 spread cap')).toHaveValue('100');
});

test('the tournament is listed and readable after logging out', async ({ page }) => {
  await login(page);
  await page.getByRole('button', { name: 'Log out' }).click();
  await expect(page.getByRole('link', { name: 'Log in' })).toBeVisible();
  await page.getByRole('link', { name: 'Galle Open' }).click();
  await expect(page.locator('tbody tr')).toHaveCount(5);
  await tab(page, 'Scoring').click();
  await expect(page.getByText('Log in to make changes')).toBeVisible();
  await expect(page.getByRole('button', { name: 'Save' })).toHaveCount(0);
});

test('a tournament can be deleted', async ({ page }) => {
  await login(page);
  await createTournament(page, 'Throwaway Cup', 2);
  await tab(page, 'Settings').click();
  page.once('dialog', (dialog) => dialog.accept());
  await page.getByRole('button', { name: 'Delete tournament' }).click();
  await expect(page.getByRole('heading', { name: 'Tournaments' })).toBeVisible();
  await expect(page.getByRole('link', { name: 'Throwaway Cup' })).toHaveCount(0);
  await expect(page.getByRole('link', { name: 'Galle Open' })).toBeVisible();
});
