import { NavLink, Outlet, useOutletContext, useParams } from 'react-router-dom';
import { useApi } from '../hooks.js';
import { ErrorAlert, Loading } from '../components/Alerts.jsx';

const TABS = [
  ['', 'Standings'],
  ['scoring', 'Scoring'],
  ['draw', 'Draw'],
  ['rounds', 'Rounds'],
  ['players', 'Players'],
  ['settings', 'Settings'],
];

/** Layout for /tournament/:slug/*: loads the tournament and shows the tabs. */
export default function Tournament() {
  const { slug } = useParams();
  const { data: tournament, error, loading, reload } = useApi(`/api/${slug}/`);

  if (error) return <ErrorAlert>{error}</ErrorAlert>;
  if (loading || !tournament) return <Loading />;

  const base = `/tournament/${slug}`;
  return (
    <>
      <h1>{tournament.name}</h1>
      <ul className="nav nav-tabs mb-4" aria-label="Tournament">
        {TABS.map(([path, label]) => (
          <li className="nav-item" key={label}>
            <NavLink
              className={({ isActive }) => `nav-link${isActive ? ' active' : ''}`}
              to={path ? `${base}/${path}` : `${base}/`}
              end={path === ''}
            >
              {label}
            </NavLink>
          </li>
        ))}
      </ul>
      <Outlet context={{ tournament, base, reloadTournament: reload }} />
    </>
  );
}

/** {tournament, base, reloadTournament} for the pages under a tournament. */
export function useTournament() {
  return useOutletContext();
}
