import { useState } from 'react';
import { Link } from 'react-router-dom';
import api, { errorMessage } from '../api.js';
import { useCanEdit } from '../auth.jsx';
import { useApi } from '../hooks.js';
import { ErrorAlert, Loading, LoginHint } from '../components/Alerts.jsx';
import { dedupeGames, isBye, isScored, resolveQuickEntry } from '../utils.js';
import { useTournament } from './Tournament.jsx';

function toScore(text) {
  if (String(text).trim() === '') return null;
  const n = Number(text);
  return Number.isInteger(n) ? n : null;
}

/** One game: two score inputs and a Save button. Enter in an input saves. */
function GameRow({ game, canEdit, onSave }) {
  const [scoreFor, setScoreFor] = useState(game.score_for ?? '');
  const [scoreAgainst, setScoreAgainst] = useState(game.score_against ?? '');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  async function submit(evt) {
    evt.preventDefault();
    const a = toScore(scoreFor);
    const b = toScore(scoreAgainst);
    if (a === null || b === null) {
      setError('Enter both scores as whole numbers');
      return;
    }
    setError('');
    setBusy(true);
    const message = await onSave(game, a, b);
    setBusy(false);
    if (message) setError(message);
  }

  const formId = `score-${game.id}`;
  const scored = isScored(game);
  return (
    <tr data-testid="score-row" className={scored ? 'table-success' : undefined}>
      <td>
        {game.participant}
      </td>
      <td>
        {canEdit ? (
          <input
            id={`${formId}-for`}
            form={formId}
            className="form-control score-input"
            type="number"
            aria-label={`${game.participant} score`}
            value={scoreFor}
            onChange={(e) => setScoreFor(e.target.value)}
          />
        ) : (
          game.score_for
        )}
      </td>
      <td>
        {game.opponent}
      </td>
      <td>
        {canEdit ? (
          <input
            id={`${formId}-against`}
            form={formId}
            className="form-control score-input"
            type="number"
            aria-label={`${game.opponent} score`}
            value={scoreAgainst}
            onChange={(e) => setScoreAgainst(e.target.value)}
          />
        ) : (
          game.score_against
        )}
      </td>
      <td>
        {canEdit && (
          <form id={formId} onSubmit={submit} className="d-flex align-items-center gap-2">
            <button
              type="submit"
              className="btn btn-primary btn-sm"
              disabled={busy}
            >
              Save
            </button>
            {error && (
              <span className="text-danger small" role="alert">
                {error}
              </span>
            )}
          </form>
        )}
      </td>
    </tr>
  );
}

function QuickEntry({ games, onSave }) {
  const [text, setText] = useState('');
  const [error, setError] = useState('');

  async function submit(evt) {
    evt.preventDefault();
    if (!text.trim()) return;
    const resolved = resolveQuickEntry(games, text);
    if (resolved.error) {
      setError(resolved.error);
      return;
    }
    setError('');
    const message = await onSave(resolved.game, resolved.score_for, resolved.score_against);
    if (message) setError(message);
    else setText('');
  }

  return (
    <form onSubmit={submit} className="mb-4">
      <label className="form-label" htmlFor="quick-entry">
        Quick entry
      </label>
      <input
        id="quick-entry"
        className={`form-control${error ? ' is-invalid' : ''}`}
        type="text"
        autoComplete="off"
        placeholder="name score-for score-against"
        value={text}
        onChange={(e) => {
          setText(e.target.value);
          setError('');
        }}
        aria-describedby="quick-entry-help"
      />
      {error && (
        <div className="invalid-feedback d-block" role="alert">
          {error}
        </div>
      )}
      <div id="quick-entry-help" className="form-text">
        Type part of a player&apos;s name followed by their score and their opponent&apos;s score,
        then press Enter.
      </div>
    </form>
  );
}

export default function Scoring() {
  const { tournament, base } = useTournament();
  const canEdit = useCanEdit();
  const round = tournament.current_round;
  const {
    data: results,
    error,
    loading,
    reload,
  } = useApi(round > 0 ? `/api/${tournament.id}/results/?round=${round}` : null);

  /** PATCH one game; resolves to an error message, or '' on success. */
  async function save(game, scoreFor, scoreAgainst) {
    let message = '';
    try {
      await api.patch(`/api/${tournament.id}/results/${game.id}/`, {
        score_for: scoreFor,
        score_against: scoreAgainst,
      });
    } catch (err) {
      message = errorMessage(err);
    }
    await reload();
    return message;
  }

  if (round <= 0) {
    return (
      <p>
        No rounds have been paired yet. Pair the first round from the{' '}
        <Link to={`${base}/draw`}>Draw</Link> tab.
      </p>
    );
  }
  if (error) return <ErrorAlert>{error}</ErrorAlert>;
  if (loading || !results) return <Loading />;

  const all = dedupeGames(results);
  const byes = all.filter(isBye);
  const games = all.filter((g) => !isBye(g));
  const entered = games.filter(isScored).length;

  return (
    <>
      <h2>Round {round}</h2>
      <p data-testid="score-counter">
        {entered} of {games.length} games entered
      </p>
      {canEdit ? <QuickEntry games={games} onSave={save} /> : <LoginHint />}
      <div className="table-responsive">
      <table className="table align-middle">
        <thead>
          <tr>
            <th scope="col">Player</th>
            <th scope="col">Score</th>
            <th scope="col">Opponent</th>
            <th scope="col">Score</th>
            <th scope="col">
              <span className="visually-hidden">Actions</span>
            </th>
          </tr>
        </thead>
        <tbody>
          {games.map((game) => (
            <GameRow
              // Remount when the server's scores change so the inputs show them.
              key={`${game.id}:${game.score_for}:${game.score_against}`}
              game={game}
              canEdit={canEdit}
              onSave={save}
            />
          ))}
          {byes.map((bye) => (
            <tr key={bye.id} className="text-body-secondary">
              <td>{bye.participant}</td>
              <td>{bye.score_for}</td>
              <td>Bye</td>
              <td>{bye.score_against}</td>
              <td />
            </tr>
          ))}
        </tbody>
      </table>
      </div>
    </>
  );
}
