/** Pure helpers; unit tested in utils.test.js. */

export const PAIRING_SYSTEMS = [
  ['SWISS', 'Swiss'],
  ['ROUND_ROBIN', 'Round Robin'],
  ['KOTH', 'King of the Hill'],
  ['RANDOM', 'Random'],
  ['MANUAL', 'Manual'],
];

export const MAX_ROUNDS = 50;

/** 1 -> "1st", 2 -> "2nd", 11 -> "11th", 21 -> "21st" ... */
export function ordinal(n) {
  const num = Number(n);
  if (!Number.isFinite(num)) return String(n);
  const abs = Math.abs(Math.trunc(num));
  const lastTwo = abs % 100;
  if (lastTwo >= 11 && lastTwo <= 13) return `${num}th`;
  switch (abs % 10) {
    case 1:
      return `${num}st`;
    case 2:
      return `${num}nd`;
    case 3:
      return `${num}rd`;
    default:
      return `${num}th`;
  }
}

export function isBye(row) {
  return row.opponent === 'Bye';
}

/** A game has been scored once both scores are present. */
export function isScored(row) {
  return row.score_for != null && row.score_against != null;
}

/**
 * The API returns two mirrored rows per game (A v B and B v A). Keep one row
 * per game: the one where participant_id < opponent_id. A player's bye row is
 * always kept (the Bye's own mirror row is dropped).
 */
export function dedupeGames(rows) {
  return rows.filter((row) => {
    if (row.participant === 'Bye') return false; // the Bye's own side, if the API sends it
    return isBye(row) || row.opponent_id == null || row.participant_id < row.opponent_id;
  });
}

/** Find the mirror image (B v A) of a result row (A v B). */
export function findMirror(rows, row) {
  return rows.find(
    (r) =>
      r.id !== row.id &&
      r.round_no === row.round_no &&
      r.participant_id === row.opponent_id &&
      r.opponent_id === row.participant_id,
  );
}

export function defaultRound(roundNo) {
  return {
    round_no: roundNo,
    pairing_system: 'SWISS',
    spread_cap: null,
    repeats: 0,
    based_on: roundNo - 1,
  };
}

/**
 * Grow or shrink the list of round settings to `count` entries. Existing
 * rounds are preserved; when shrinking the FIRST `count` rounds are kept.
 */
export function resizeRounds(rounds, count) {
  let n = Math.trunc(Number(count));
  if (!Number.isFinite(n)) return rounds;
  n = Math.max(0, Math.min(MAX_ROUNDS, n));
  if (n <= rounds.length) return rounds.slice(0, n);
  const grown = rounds.slice();
  for (let i = rounds.length; i < n; i++) grown.push(defaultRound(i + 1));
  return grown;
}

/**
 * Parse quick entry text such as "nigel richards 450 380".
 * Returns {name, scoreFor, scoreAgainst} or null when the text does not end
 * in two integers preceded by a name.
 */
export function parseQuickEntry(text) {
  const match = /^(.*\S)\s+(-?\d+)\s+(-?\d+)$/.exec(String(text).trim());
  if (!match) return null;
  return {
    name: match[1].trim(),
    scoreFor: Number(match[2]),
    scoreAgainst: Number(match[3]),
  };
}

/**
 * Find the pending games whose participant or opponent name contains `name`
 * (case-insensitive, plain substring). `games` must be de-duplicated rows.
 * Each match says which side of the row was matched.
 */
export function matchQuickEntry(games, name) {
  const needle = String(name).trim().toLowerCase();
  if (!needle) return [];
  const matches = [];
  for (const game of games) {
    if (isBye(game) || isScored(game)) continue;
    if (String(game.participant).toLowerCase().includes(needle)) {
      matches.push({ game, side: 'participant' });
    } else if (String(game.opponent).toLowerCase().includes(needle)) {
      matches.push({ game, side: 'opponent' });
    }
  }
  return matches;
}

/**
 * Resolve quick entry text against the pending games.
 * Returns {error} or {game, score_for, score_against} where the scores are
 * from the point of view of `game` (the participant_id < opponent_id row).
 */
export function resolveQuickEntry(games, text) {
  const parsed = parseQuickEntry(text);
  if (!parsed) return { error: 'Enter a name followed by two scores' };
  const matches = matchQuickEntry(games, parsed.name);
  if (matches.length === 0) return { error: 'No matches' };
  if (matches.length > 1) return { error: 'Multiple matches' };
  const { game, side } = matches[0];
  const swap = side === 'opponent';
  return {
    game,
    score_for: swap ? parsed.scoreAgainst : parsed.scoreFor,
    score_against: swap ? parsed.scoreFor : parsed.scoreAgainst,
  };
}

export function playerRating(player) {
  return player?.national_rating ?? player?.wespa_rating ?? null;
}

export function formatSpread(n) {
  if (n == null) return '';
  return n > 0 ? `+${n}` : String(n);
}
