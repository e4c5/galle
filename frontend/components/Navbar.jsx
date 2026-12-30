import { Link, useLocation } from 'react-router-dom';
import api from '../api.js';
import { useAuth } from '../auth.jsx';

export default function Navbar() {
  const { user, loaded } = useAuth();
  const location = useLocation();
  const next = encodeURIComponent(location.pathname + location.search);

  async function logout() {
    try {
      await api.post('/accounts/logout/');
    } catch {
      // Whatever happened, reloading shows the real session state.
    }
    window.location.assign('/');
  }

  return (
    <nav className="navbar navbar-expand bg-dark mb-4" data-bs-theme="dark" aria-label="Main">
      <div className="container">
        <Link className="navbar-brand" to="/">
          Galle
        </Link>
        {loaded && (
          <div className="d-flex align-items-center gap-3">
            {user.is_authenticated ? (
              <>
                <span className="navbar-text" data-testid="username">
                  {user.username}
                </span>
                <button type="button" className="btn btn-outline-light btn-sm" onClick={logout}>
                  Log out
                </button>
              </>
            ) : (
              <a className="btn btn-outline-light btn-sm" href={`/accounts/login/?next=${next}`}>
                Log in
              </a>
            )}
          </div>
        )}
      </div>
    </nav>
  );
}
