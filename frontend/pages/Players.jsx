import { useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import api, { errorMessage } from '../api.js';
import { useCanEdit } from '../auth.jsx';
import { useApi } from '../hooks.js';
import { ErrorAlert, Loading, LoginHint } from '../components/Alerts.jsx';
import { playerRating } from '../utils.js';
import { useTournament } from './Tournament.jsx';

const SEARCH_DELAY = 250;

/** Search box that finds existing players and registers the chosen one. */
function AddPlayer({ onAdd }) {
  const [query, setQuery] = useState('');
  const [matches, setMatches] = useState([]);
  const [active, setActive] = useState(0);
  const [searched, setSearched] = useState(false);
  const latest = useRef(0);

  useEffect(() => {
    const q = query.trim();
    const ticket = ++latest.current;
    if (q.length < 2) {
      setMatches([]);
      setSearched(false);
      return undefined;
    }
    const timer = setTimeout(async () => {
      try {
        const found = await api.get(`/api/player/search/?q=${encodeURIComponent(q)}`);
        if (ticket !== latest.current) return; // a newer search has started
        setMatches(Array.isArray(found) ? found : []);
      } catch {
        if (ticket !== latest.current) return;
        setMatches([]);
      }
      setActive(0);
      setSearched(true);
    }, SEARCH_DELAY);
    return () => clearTimeout(timer);
  }, [query]);

  async function choose(player) {
    const ok = await onAdd(player);
    if (ok) {
      setQuery('');
      setMatches([]);
    }
  }

  function onKeyDown(evt) {
    if (evt.key === 'ArrowDown') {
      evt.preventDefault();
      setActive((a) => Math.min(a + 1, matches.length - 1));
    } else if (evt.key === 'ArrowUp') {
      evt.preventDefault();
      setActive((a) => Math.max(a - 1, 0));
    } else if (evt.key === 'Enter') {
      evt.preventDefault();
      if (matches[active]) choose(matches[active]);
    } else if (evt.key === 'Escape') {
      setMatches([]);
    }
  }

  return (
    <div className="mb-3 position-relative">
      <label className="form-label" htmlFor="add-player">
        Add player
      </label>
      <input
        id="add-player"
        className="form-control"
        type="search"
        role="combobox"
        aria-autocomplete="list"
        aria-expanded={matches.length > 0}
        aria-controls="add-player-matches"
        aria-activedescendant={matches[active] ? `add-player-match-${matches[active].id}` : undefined}
        autoComplete="off"
        placeholder="Start typing a name"
        value={query}
        onChange={(e) => setQuery(e.target.value)}
        onKeyDown={onKeyDown}
      />
      {matches.length > 0 && (
        <ul
          id="add-player-matches"
          className="list-group suggestions"
          role="listbox"
          aria-label="Matching players"
        >
          {matches.map((player, i) => (
            <li
              key={player.id}
              id={`add-player-match-${player.id}`}
              role="option"
              aria-selected={i === active}
              className={`list-group-item list-group-item-action${
                i === active ? ' suggestion-active' : ''
              }`}
              // keep the focus in the input so the list stays open until the click lands
              onMouseDown={(e) => e.preventDefault()}
              onClick={() => choose(player)}
              onMouseEnter={() => setActive(i)}
            >
              {player.full_name}
              <span className="text-body-secondary ms-2">{playerRating(player) ?? 'unrated'}</span>
            </li>
          ))}
        </ul>
      )}
      {searched && matches.length === 0 && (
        <div className="form-text">No players found. You can create one below.</div>
      )}
    </div>
  );
}

/** Create a brand new player, then register them in the tournament. */
function CreatePlayer({ onCreate }) {
  const [name, setName] = useState('');
  const [rating, setRating] = useState('');
  const [busy, setBusy] = useState(false);

  async function submit(evt) {
    evt.preventDefault();
    setBusy(true);
    const ok = await onCreate(name.trim(), rating === '' ? null : Number(rating));
    setBusy(false);
    if (ok) {
      setName('');
      setRating('');
    }
  }

  return (
    <form onSubmit={submit} className="row g-2 align-items-end mb-4">
      <div className="col-md-5">
        <label className="form-label" htmlFor="new-player-name">
          Full name
        </label>
        <input
          id="new-player-name"
          className="form-control"
          type="text"
          value={name}
          onChange={(e) => setName(e.target.value)}
        />
      </div>
      <div className="col-md-2">
        <label className="form-label" htmlFor="new-player-rating">
          Rating
        </label>
        <input
          id="new-player-rating"
          className="form-control"
          type="number"
          min="0"
          value={rating}
          onChange={(e) => setRating(e.target.value)}
        />
      </div>
      <div className="col-auto">
        <button type="submit" className="btn btn-outline-primary" disabled={busy}>
          Create player
        </button>
      </div>
    </form>
  );
}

export default function Players() {
  const { tournament, base } = useTournament();
  const canEdit = useCanEdit();
  const url = `/api/${tournament.id}/participant/`;
  const { data: participants, error: loadError, loading, reload } = useApi(url);
  const [error, setError] = useState('');

  /** Register an existing player. Resolves true on success. */
  async function register(player) {
    setError('');
    if (participants?.some((p) => p.player.id === player.id)) {
      setError('Already added');
      return false;
    }
    try {
      await api.post(url, { player_id: player.id });
    } catch (err) {
      const message = errorMessage(err);
      setError(err.status === 400 && /already registered/i.test(message) ? 'Already added' : message);
      await reload();
      return false;
    }
    await reload();
    return true;
  }

  async function createAndRegister(fullName, rating) {
    setError('');
    if (!fullName) {
      setError('Please enter the full name of the player');
      return false;
    }
    let player;
    try {
      player = await api.post('/api/player/', {
        full_name: fullName,
        country: 'SL',
        national_rating: rating,
        wespa_rating: null,
      });
    } catch (err) {
      setError(errorMessage(err));
      return false;
    }
    return register(player);
  }

  /** Run a mutation, show its error if any, then refetch the participants. */
  async function mutate(action) {
    setError('');
    try {
      await action();
    } catch (err) {
      setError(errorMessage(err));
    }
    await reload();
  }

  const setOffed = (p, offed) => mutate(() => api.patch(`${url}${p.id}/`, { offed }));
  const remove = (p) => mutate(() => api.delete(`${url}${p.id}/`));

  return (
    <>
      <ErrorAlert>{error || loadError}</ErrorAlert>
      {canEdit ? (
        <>
          <AddPlayer onAdd={register} />
          <CreatePlayer onCreate={createAndRegister} />
        </>
      ) : (
        <LoginHint />
      )}
      {loading && <Loading />}
      {participants && participants.length === 0 && <p>No players have been added yet.</p>}
      {participants && participants.length > 0 && (
        <>
          <p data-testid="player-count">{participants.length} players</p>
          <table className="table table-striped align-middle">
            <thead>
              <tr>
                <th scope="col">Name</th>
                <th scope="col">Rating</th>
                <th scope="col">Status</th>
                {canEdit && (
                  <th scope="col">
                    <span className="visually-hidden">Actions</span>
                  </th>
                )}
              </tr>
            </thead>
            <tbody>
              {participants.map((p) => (
                <tr key={p.id} className={p.offed ? 'withdrawn' : undefined}>
                  <td>
                    <Link to={`${base}/player/${p.id}`}>{p.player.full_name}</Link>
                  </td>
                  <td>{playerRating(p.player) ?? ''}</td>
                  <td>{p.offed ? 'Withdrawn' : 'Active'}</td>
                  {canEdit && (
                    <td>
                      <div className="d-flex gap-2">
                        {p.offed ? (
                          <button
                            type="button"
                            className="btn btn-outline-secondary btn-sm"
                            onClick={() => setOffed(p, 0)}
                          >
                            Reinstate
                          </button>
                        ) : (
                          <button
                            type="button"
                            className="btn btn-outline-secondary btn-sm"
                            onClick={() => setOffed(p, 1)}
                          >
                            Withdraw
                          </button>
                        )}
                        <button
                          type="button"
                          className="btn btn-outline-danger btn-sm"
                          onClick={() => remove(p)}
                        >
                          Remove
                        </button>
                      </div>
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </>
      )}
    </>
  );
}
