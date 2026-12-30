import { test, expect } from '@playwright/test';
import { login, createTournament, tab } from './helpers.js';

const PLAYERS = ['Kasun Wickramasinghe', 'Tharushi Gunawardena', 'Mahesh Rodrigo', 'Sanduni Dissanayake'];
const [KASUN, THARUSHI, MAHESH, SANDUNI] = PLAYERS;

async function pairAndScore(page, round, entries) {
  await tab(page, 'Draw').click();
  await page.getByRole('button', { name: 'Pair next round' }).click();
  await expect(page.getByRole('heading', { name: `Round ${round}` })).toBeVisible();
  await tab(page, 'Scoring').click();
  for (const [i, entry] of entries.entries()) {
    await page.getByLabel('Quick entry').fill(entry);
    await page.getByLabel('Quick entry').press('Enter');
    await expect(page.getByTestId('score-counter')).toHaveText(new RegExp(`${i + 1} of 2 games entered`));
  }
}

test('Swiss with repeats lets the leader meet the best chaser again', async ({ page }) => {
  await login(page);
  // No repeats in rounds 1 and 2, one repeat in round 3.
  await createTournament(page, 'Repeat Swiss', 3, {}, { 3: 1 });
  for (const name of PLAYERS) {
    await page.getByLabel('Add player').fill(name.slice(0, 5));
    await page.getByRole('option', { name: new RegExp(name) }).click();
    await expect(page.getByRole('row', { name: new RegExp(name) })).toBeVisible();
  }

  // Round 1 is top half v bottom half: Kasun v Mahesh, Tharushi v Sanduni.
  await pairAndScore(page, 1, ['kasun 450 350', 'tharushi 450 350']);
  // Round 2: the winners meet, Kasun wins again.
  await pairAndScore(page, 2, ['kasun 450 350', 'mahesh 400 390']);

  // Round 3: the only player Kasun has not met is Sanduni, in last place.
  // With a repeat allowed he plays the best of the chasers instead.
  await tab(page, 'Draw').click();
  await page.getByRole('button', { name: 'Pair next round' }).click();
  await expect(page.getByRole('heading', { name: 'Round 3' })).toBeVisible();
  const games = page.getByTestId('draw-game');
  await expect(games).toHaveCount(2);
  await expect(games.filter({ hasText: KASUN })).toContainText(THARUSHI);
  await expect(games.filter({ hasText: MAHESH })).toContainText(SANDUNI);

  // The setting survives a reload of the settings page.
  await tab(page, 'Settings').click();
  await expect(page.getByLabel('Round 3 repeats')).toHaveValue('1');
  await expect(page.getByLabel('Round 1 repeats')).toHaveValue('0');
});
