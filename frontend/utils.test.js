import { describe, expect, it } from 'vitest';
import {
  dedupeGames,
  findMirror,
  matchQuickEntry,
  ordinal,
  parseQuickEntry,
  resizeRounds,
  resolveQuickEntry,
} from './utils.js';

const row = (id, pid, participant, oid, opponent, extra = {}) => ({
  id,
  round_no: 1,
  participant_id: pid,
  participant,
  opponent_id: oid,
  opponent,
  score_for: null,
  score_against: null,
  ...extra,
});

const ROWS = [
  row(1, 10, 'Alice Smith', 11, 'Bob Jones'),
  row(2, 11, 'Bob Jones', 10, 'Alice Smith'),
  row(3, 13, 'Dan (Jr.) Brown', 12, 'Carol White'),
  row(4, 12, 'Carol White', 13, 'Dan (Jr.) Brown'),
  row(5, 14, 'Eve Black', 99, 'Bye', { score_for: 100, score_against: 0 }),
];

describe('ordinal', () => {
  it.each([
    [1, '1st'],
    [2, '2nd'],
    [3, '3rd'],
    [4, '4th'],
    [10, '10th'],
    [11, '11th'],
    [12, '12th'],
    [13, '13th'],
    [21, '21st'],
    [22, '22nd'],
    [23, '23rd'],
    [101, '101st'],
    [111, '111th'],
    [112, '112th'],
  ])('%i -> %s', (n, expected) => {
    expect(ordinal(n)).toBe(expected);
  });

  it('accepts numeric strings', () => {
    expect(ordinal('2')).toBe('2nd');
  });
});

describe('dedupeGames', () => {
  it('keeps one row per game, the one with the lower participant id', () => {
    expect(dedupeGames(ROWS).map((r) => r.id)).toEqual([1, 4, 5]);
  });

  it('always keeps a bye row, even when the bye has the lower id', () => {
    const bye = row(7, 20, 'Zed', 1, 'Bye');
    expect(dedupeGames([bye])).toEqual([bye]);
  });

  it("drops the Bye's own side of a bye", () => {
    const rows = [row(7, 20, 'Zed', 1, 'Bye'), row(8, 1, 'Bye', 20, 'Zed')];
    expect(dedupeGames(rows).map((r) => r.id)).toEqual([7]);
  });
});

describe('findMirror', () => {
  it('finds the other side of the game', () => {
    expect(findMirror(ROWS, ROWS[0]).id).toBe(2);
    expect(findMirror(ROWS, ROWS[3]).id).toBe(3);
  });
});

describe('resizeRounds', () => {
  it('grows with default rounds numbered on from the existing ones', () => {
    const rounds = resizeRounds([], 3);
    expect(rounds.map((r) => r.round_no)).toEqual([1, 2, 3]);
    expect(rounds[0]).toEqual({
      round_no: 1,
      pairing_system: 'SWISS',
      spread_cap: null,
      repeats: 0,
      based_on: 0,
    });
    expect(rounds[2].based_on).toBe(2);
  });

  it('keeps the FIRST n rounds when shrinking', () => {
    const rounds = resizeRounds([], 5).map((r, i) => ({ ...r, spread_cap: i * 100 }));
    const shrunk = resizeRounds(rounds, 2);
    expect(shrunk.map((r) => r.round_no)).toEqual([1, 2]);
    expect(shrunk.map((r) => r.spread_cap)).toEqual([0, 100]);
  });

  it('preserves edits to existing rounds when growing', () => {
    const rounds = resizeRounds([], 2);
    rounds[1] = { ...rounds[1], pairing_system: 'KOTH' };
    const grown = resizeRounds(rounds, 4);
    expect(grown).toHaveLength(4);
    expect(grown[1].pairing_system).toBe('KOTH');
  });

  it('clamps to 0..50 and ignores junk', () => {
    expect(resizeRounds([], 500)).toHaveLength(50);
    expect(resizeRounds(resizeRounds([], 3), -1)).toHaveLength(0);
    const rounds = resizeRounds([], 3);
    expect(resizeRounds(rounds, 'abc')).toBe(rounds);
  });

  it('does not mutate its input', () => {
    const rounds = resizeRounds([], 2);
    resizeRounds(rounds, 5);
    expect(rounds).toHaveLength(2);
  });
});

describe('parseQuickEntry', () => {
  it('splits the name from the two trailing scores', () => {
    expect(parseQuickEntry('  alice smith 450 380 ')).toEqual({
      name: 'alice smith',
      scoreFor: 450,
      scoreAgainst: 380,
    });
  });

  it('allows negative scores', () => {
    expect(parseQuickEntry('bob -10 300')).toMatchObject({ scoreFor: -10, scoreAgainst: 300 });
  });

  it.each(['alice', 'alice 400', '400 380', '', 'alice 400 abc'])('rejects %j', (text) => {
    expect(parseQuickEntry(text)).toBeNull();
  });
});

describe('quick entry matching', () => {
  const games = dedupeGames(ROWS);

  it('matches the participant name, case-insensitively', () => {
    const matches = matchQuickEntry(games, 'ALICE');
    expect(matches).toHaveLength(1);
    expect(matches[0]).toMatchObject({ side: 'participant' });
    expect(matches[0].game.id).toBe(1);
  });

  it('matches on the opponent name too', () => {
    expect(matchQuickEntry(games, 'bob')[0]).toMatchObject({ side: 'opponent' });
  });

  it('treats regex characters literally', () => {
    expect(matchQuickEntry(games, '(jr.)')).toHaveLength(1);
    expect(matchQuickEntry(games, '.*')).toHaveLength(0);
  });

  it('ignores byes and games that are already scored', () => {
    expect(matchQuickEntry(games, 'eve')).toHaveLength(0);
    const scored = games.map((g) => (g.id === 1 ? { ...g, score_for: 1, score_against: 2 } : g));
    expect(matchQuickEntry(scored, 'alice')).toHaveLength(0);
  });

  it('resolves scores from the point of view of the kept row', () => {
    expect(resolveQuickEntry(games, 'alice 400 350')).toMatchObject({
      game: { id: 1 },
      score_for: 400,
      score_against: 350,
    });
  });

  it("swaps the scores when the opponent's name was typed", () => {
    expect(resolveQuickEntry(games, 'bob 400 350')).toMatchObject({
      game: { id: 1 },
      score_for: 350,
      score_against: 400,
    });
  });

  it('reports no / multiple matches', () => {
    expect(resolveQuickEntry(games, 'nobody 1 2')).toEqual({ error: 'No matches' });
    // "o" is in Bob Jones and in Dan (Jr.) Brown / Carol White
    expect(resolveQuickEntry(games, 'o 1 2')).toEqual({ error: 'Multiple matches' });
  });

  it('reports unparseable input', () => {
    expect(resolveQuickEntry(games, 'alice').error).toMatch(/two scores/);
  });
});
