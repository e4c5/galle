import { useState } from 'react';
import { Link } from 'react-router-dom';
import { useApi } from '../hooks.js';
import { ErrorAlert, Loading } from '../components/Alerts.jsx';
import { dedupeGames, formatSpread, isBye, isScored } from '../utils.js';
import { useTournament } from './Tournament.jsx';

export default function Rounds() {
  const { tournament, base } = useTournament();
  const [roundText, setRoundText] = useState(String(tournament.current_round || 1));
  const roundNo = Number(roundText);
  const valid = Number.isInteger(roundNo) && roundNo >= 1;
  const { data: results, error, loading } = useApi(
    valid ? `/api/${tournament.id}/results/?round=${roundNo}` : null,
  );
  const games = results ? dedupeGames(results) : [];

  return (
    <>
      <div className="row g-2 align-items-center mb-3">
        <div className="col-auto">
          <label className="col-form-label" htmlFor="round-picker">
            Round
          </label>
        </div>
        <div className="col-auto">
          <input
            id="round-picker"
            className="form-control"
            type="number"
            min="1"
            max={tournament.num_rounds || undefined}
            value={roundText}
            onChange={(e) => setRoundText(e.target.value)}
          />
        </div>
      </div>
      <ErrorAlert>{error}</ErrorAlert>
      {valid && loading && <Loading />}
      {valid && results && games.length === 0 && <p>No results for round {roundNo}.</p>}
      {games.length > 0 && (
        <table className="table table-striped">
          <thead>
            <tr>
              <th scope="col">Player</th>
              <th scope="col">Score</th>
              <th scope="col">Opponent</th>
              <th scope="col">Opponent score</th>
              <th scope="col">Spread</th>
            </tr>
          </thead>
          <tbody>
            {games.map((g) => (
              <tr key={g.id}>
                <td>
                  <Link to={`${base}/player/${g.participant_id}`}>{g.participant}</Link>
                </td>
                <td>{g.score_for}</td>
                <td>
                  {isBye(g) ? (
                    g.opponent
                  ) : (
                    <Link to={`${base}/player/${g.opponent_id}`}>{g.opponent}</Link>
                  )}
                </td>
                <td>{g.score_against}</td>
                <td>{isScored(g) ? formatSpread(g.spread ?? g.score_for - g.score_against) : ''}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </>
  );
}
