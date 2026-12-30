import { Link } from 'react-router-dom';
import { useApi } from '../hooks.js';
import { ErrorAlert, Loading } from '../components/Alerts.jsx';
import { formatSpread } from '../utils.js';
import { useTournament } from './Tournament.jsx';

export default function Standings() {
  const { tournament, base } = useTournament();
  const { data: participants, error, loading } = useApi(`/api/${tournament.id}/participant/`);

  if (error) return <ErrorAlert>{error}</ErrorAlert>;
  if (loading || !participants) return <Loading />;
  if (participants.length === 0) {
    return (
      <p>
        No players have been added yet. <Link to={`${base}/players`}>Add players</Link>
      </p>
    );
  }

  return (
    <table className="table table-striped">
      <thead>
        <tr>
          <th scope="col">Position</th>
          <th scope="col">Player</th>
          <th scope="col">Wins</th>
          <th scope="col">Losses</th>
          <th scope="col">Spread</th>
        </tr>
      </thead>
      <tbody>
        {participants.map((p) => (
          <tr key={p.id} className={p.offed ? 'withdrawn' : undefined}>
            <td>{p.position}</td>
            <td>
              <Link to={`${base}/player/${p.id}`}>{p.player.full_name}</Link>
              {p.offed ? <span className="ms-2 small">(withdrawn)</span> : null}
            </td>
            <td>{p.wins}</td>
            <td>{p.games - p.wins}</td>
            <td>{formatSpread(p.spread)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
