import { useState } from 'react';
import api, { errorMessage } from '../api.js';
import { useCanEdit } from '../auth.jsx';
import { useApi } from '../hooks.js';
import { ErrorAlert, Loading, LoginHint } from '../components/Alerts.jsx';
import { dedupeGames, isBye } from '../utils.js';
import { useTournament } from './Tournament.jsx';

export default function Draw() {
  const { tournament, reloadTournament } = useTournament();
  const canEdit = useCanEdit();
  const round = tournament.current_round;
  const {
    data: results,
    error: loadError,
    loading,
    reload,
  } = useApi(round > 0 ? `/api/${tournament.id}/results/?round=${round}` : null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  async function mutate(action) {
    setBusy(true);
    setError('');
    try {
      await action();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      // Refetch either way so the screen shows what the server really has.
      await reloadTournament();
      await reload();
      setBusy(false);
    }
  }

  const pairNext = () => mutate(() => api.post(`/api/${tournament.id}/pair/`, {}));
  const undo = () => mutate(() => api.delete(`/api/${tournament.id}/pair/?round_no=${round}`));

  const games = results ? dedupeGames(results) : [];
  const allPaired = tournament.num_rounds > 0 && round >= tournament.num_rounds;

  return (
    <>
      <ErrorAlert>{error || loadError}</ErrorAlert>
      {round > 0 ? <h2>Round {round}</h2> : <p>No rounds have been paired yet.</p>}
      {round > 0 && loading && <Loading />}
      {games.length > 0 && (
        <table className="table">
          <tbody>
            {games.map((g) => (
              <tr key={g.id} data-testid="draw-game">
                <td>
                  {g.participant}
                  {g.first === 1 && <span className="badge text-bg-secondary ms-2">first</span>}
                </td>
                <td className="text-body-secondary">{isBye(g) ? 'has a' : 'vs'}</td>
                <td>
                  {g.opponent}
                  {g.first === 2 && <span className="badge text-bg-secondary ms-2">first</span>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {canEdit ? (
        <div className="d-flex gap-2">
          <button
            type="button"
            className="btn btn-primary"
            onClick={pairNext}
            disabled={busy}
            title={allPaired ? 'All rounds have been paired' : undefined}
          >
            Pair next round
          </button>
          {round > 0 && (
            <button type="button" className="btn btn-outline-danger" onClick={undo} disabled={busy}>
              Undo pairing
            </button>
          )}
        </div>
      ) : (
        <LoginHint />
      )}
    </>
  );
}
