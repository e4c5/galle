import { Link } from 'react-router-dom';
import { useCanEdit } from '../auth.jsx';
import { useApi } from '../hooks.js';
import { ErrorAlert, Loading } from '../components/Alerts.jsx';

export default function TournamentList() {
  const canEdit = useCanEdit();
  const { data: tournaments, error, loading } = useApi('/api/');

  return (
    <>
      <div className="d-flex flex-wrap align-items-center justify-content-between mb-3">
        <h1>Tournaments</h1>
        {canEdit && (
          <div className="d-flex gap-2">
            <Link className="btn btn-primary" to="/new/">
              New Tournament
            </Link>
            <Link className="btn btn-outline-secondary" to="/import/">
              TSH Import
            </Link>
          </div>
        )}
      </div>
      <ErrorAlert>{error}</ErrorAlert>
      {loading && <Loading />}
      {tournaments && tournaments.length === 0 && <p>No tournaments yet.</p>}
      {tournaments && tournaments.length > 0 && (
        <table className="table table-striped">
          <thead>
            <tr>
              <th scope="col">Tournament</th>
              <th scope="col">Date</th>
            </tr>
          </thead>
          <tbody>
            {tournaments.map((t) => (
              <tr key={t.id}>
                <td>
                  <Link to={`/tournament/${t.slug}/`}>{t.name}</Link>
                </td>
                <td>{t.start_date}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </>
  );
}
