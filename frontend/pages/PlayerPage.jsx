import { useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import api, { errorMessage } from '../api.js';
import { useCanEdit } from '../auth.jsx';
import { useApi } from '../hooks.js';
import { ErrorAlert, Loading } from '../components/Alerts.jsx';
import { formatSpread, isBye, isScored, ordinal } from '../utils.js';
import { useTournament } from './Tournament.jsx';

function EditRow({ row, onSave, onCancel }) {
  const [scoreFor, setScoreFor] = useState(row.score_for ?? '');
  const [scoreAgainst, setScoreAgainst] = useState(row.score_against ?? '');

  function submit(evt) {
    evt.preventDefault();
    onSave(row, scoreFor, scoreAgainst);
  }

  // The form lives in one cell; inputs in other cells join it via form="...".
  const formId = `edit-result-${row.id}`;
  return (
    <tr>
      <td>{row.round_no}</td>
      <td>{row.opponent}</td>
      <td>
        <input
          form={formId}
          className="form-control form-control-sm score-input"
          type="number"
          aria-label="Score for"
          value={scoreFor}
          onChange={(e) => setScoreFor(e.target.value)}
          autoFocus
        />
      </td>
      <td>
        <input
          form={formId}
          className="form-control form-control-sm score-input"
          type="number"
          aria-label="Score against"
          value={scoreAgainst}
          onChange={(e) => setScoreAgainst(e.target.value)}
        />
      </td>
      <td />
      <td>
        <form id={formId} onSubmit={submit} className="d-flex gap-2">
          <button type="submit" className="btn btn-primary btn-sm">
            Save
          </button>
          <button type="button" className="btn btn-outline-secondary btn-sm" onClick={onCancel}>
            Cancel
          </button>
        </form>
      </td>
    </tr>
  );
}

export default function PlayerPage() {
  const { id } = useParams();
  // Remount per player so edit state never leaks from one player to the next.
  return <PlayerResults key={id} id={id} />;
}

function PlayerResults({ id }) {
  const { tournament, base } = useTournament();
  const canEdit = useCanEdit();
  const participants = useApi(`/api/${tournament.id}/participant/`);
  const results = useApi(`/api/${tournament.id}/results/?participant=${id}`);
  const [editing, setEditing] = useState(null);
  const [error, setError] = useState('');

  async function save(row, scoreFor, scoreAgainst) {
    setError('');
    const a = Number(scoreFor);
    const b = Number(scoreAgainst);
    if (scoreFor === '' || scoreAgainst === '' || !Number.isInteger(a) || !Number.isInteger(b)) {
      setError('Enter both scores as whole numbers');
      return;
    }
    try {
      await api.patch(`/api/${tournament.id}/results/${row.id}/`, {
        score_for: a,
        score_against: b,
      });
      setEditing(null);
    } catch (err) {
      setError(errorMessage(err));
    }
    await Promise.all([results.reload(), participants.reload()]);
  }

  if (participants.error || results.error) {
    return <ErrorAlert>{participants.error || results.error}</ErrorAlert>;
  }
  if (!participants.data || !results.data) return <Loading />;

  const me = participants.data.find((p) => String(p.id) === String(id));
  if (!me) return <ErrorAlert>Player not found in this tournament</ErrorAlert>;

  const rows = results.data.slice().sort((a, b) => a.round_no - b.round_no);

  return (
    <>
      <h2>{me.player.full_name}</h2>
      <p>
        In {ordinal(me.position)} place with {me.wins} wins and a margin of {me.spread}
      </p>
      <ErrorAlert>{error}</ErrorAlert>
      {rows.length === 0 ? (
        <p>No games yet.</p>
      ) : (
        <table className="table table-striped align-middle">
          <thead>
            <tr>
              <th scope="col">Round</th>
              <th scope="col">Opponent</th>
              <th scope="col">Score</th>
              <th scope="col">Opponent score</th>
              <th scope="col">Spread</th>
              <th scope="col">
                <span className="visually-hidden">Actions</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) =>
              editing === row.id ? (
                <EditRow key={row.id} row={row} onSave={save} onCancel={() => setEditing(null)} />
              ) : (
                <tr key={row.id}>
                  <td>{row.round_no}</td>
                  <td>
                    {isBye(row) ? (
                      row.opponent
                    ) : (
                      <Link to={`${base}/player/${row.opponent_id}`}>{row.opponent}</Link>
                    )}
                  </td>
                  <td>{row.score_for}</td>
                  <td>{row.score_against}</td>
                  <td>{isScored(row) ? formatSpread(row.spread ?? row.score_for - row.score_against) : ''}</td>
                  <td>
                    {canEdit && !isBye(row) && (
                      <button
                        type="button"
                        className="btn btn-outline-secondary btn-sm"
                        onClick={() => {
                          setError('');
                          setEditing(row.id);
                        }}
                      >
                        Edit
                      </button>
                    )}
                  </td>
                </tr>
              ),
            )}
          </tbody>
        </table>
      )}
    </>
  );
}
