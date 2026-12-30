import { useState } from 'react';
import { MAX_ROUNDS, PAIRING_SYSTEMS, resizeRounds } from '../utils.js';
import { ErrorAlert } from './Alerts.jsx';

function today() {
  const d = new Date();
  const pad = (n) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

function initialState(tournament) {
  if (tournament) {
    const rounds = (tournament.rounds || [])
      .slice()
      .sort((a, b) => a.round_no - b.round_no)
      .map((r) => ({ ...r }));
    return {
      name: tournament.name || '',
      start_date: tournament.start_date || today(),
      rated: !!tournament.rated,
      numRounds: String(rounds.length),
      rounds,
    };
  }
  return { name: '', start_date: today(), rated: false, numRounds: '0', rounds: [] };
}

/**
 * Tournament settings form, shared by "Create new tournament" and
 * "Edit Settings". Calls onSubmit({name, start_date, rated, rounds}).
 */
export default function TournamentForm({ tournament, submitLabel, onSubmit, error, busy }) {
  const [form, setForm] = useState(() => initialState(tournament));
  const [localError, setLocalError] = useState('');

  const set = (patch) => setForm((f) => ({ ...f, ...patch }));

  function changeNumRounds(value) {
    // Keep whatever is typed (it may be blank mid-edit) but only resize on a number.
    setForm((f) => ({
      ...f,
      numRounds: value,
      rounds: value.trim() === '' ? f.rounds : resizeRounds(f.rounds, value),
    }));
  }

  function changeRound(index, patch) {
    setForm((f) => ({
      ...f,
      rounds: f.rounds.map((r, i) => (i === index ? { ...r, ...patch } : r)),
    }));
  }

  function submit(evt) {
    evt.preventDefault();
    setLocalError('');
    if (!form.name.trim()) return setLocalError('Please enter a tournament name');
    if (!form.start_date) return setLocalError('Please choose a date');
    const n = Number(form.numRounds);
    if (!Number.isInteger(n) || n < 1 || n > MAX_ROUNDS) {
      return setLocalError(`Number of rounds must be between 1 and ${MAX_ROUNDS}`);
    }
    return onSubmit({
      name: form.name.trim(),
      start_date: form.start_date,
      rated: form.rated,
      rounds: form.rounds.map((r, i) => ({ ...r, round_no: i + 1 })),
    });
  }

  return (
    <form onSubmit={submit} noValidate>
      <ErrorAlert>{localError || error}</ErrorAlert>
      <div className="row g-3 mb-3">
        <div className="col-md-5">
          <label className="form-label" htmlFor="tf-name">
            Tournament name
          </label>
          <input
            id="tf-name"
            className="form-control"
            type="text"
            value={form.name}
            onChange={(e) => set({ name: e.target.value })}
          />
        </div>
        <div className="col-md-3">
          <label className="form-label" htmlFor="tf-date">
            Date
          </label>
          <input
            id="tf-date"
            className="form-control"
            type="date"
            value={form.start_date}
            onChange={(e) => set({ start_date: e.target.value })}
          />
        </div>
        <div className="col-md-2">
          <label className="form-label" htmlFor="tf-rounds">
            Number of rounds
          </label>
          <input
            id="tf-rounds"
            className="form-control"
            type="number"
            min="1"
            max={MAX_ROUNDS}
            value={form.numRounds}
            onChange={(e) => changeNumRounds(e.target.value)}
          />
        </div>
        <div className="col-md-2 d-flex align-items-end">
          <div className="form-check mb-2">
            <input
              id="tf-rated"
              className="form-check-input"
              type="checkbox"
              checked={form.rated}
              onChange={(e) => set({ rated: e.target.checked })}
            />
            <label className="form-check-label" htmlFor="tf-rated">
              Rated
            </label>
          </div>
        </div>
      </div>

      {form.rounds.length > 0 && (
        <div className="table-responsive">
        <table className="table table-sm align-middle">
          <thead>
            <tr>
              <th scope="col">Round</th>
              <th scope="col">Pairing system</th>
              <th scope="col">Spread cap</th>
              <th scope="col" title="How many times two players may meet again (Swiss only)">
                Repeats
              </th>
            </tr>
          </thead>
          <tbody>
            {form.rounds.map((round, i) => (
              <tr key={i}>
                <th scope="row">{i + 1}</th>
                <td>
                  <select
                    className="form-select"
                    aria-label={`Round ${i + 1} pairing system`}
                    value={round.pairing_system}
                    onChange={(e) => changeRound(i, { pairing_system: e.target.value })}
                  >
                    {PAIRING_SYSTEMS.map(([value, label]) => (
                      <option key={value} value={value}>
                        {label}
                      </option>
                    ))}
                  </select>
                </td>
                <td>
                  <input
                    className="form-control"
                    type="number"
                    min="0"
                    aria-label={`Round ${i + 1} spread cap`}
                    value={round.spread_cap ?? ''}
                    onChange={(e) =>
                      changeRound(i, {
                        spread_cap: e.target.value === '' ? null : Number(e.target.value),
                      })
                    }
                  />
                </td>
                <td>
                  <input
                    className="form-control"
                    type="number"
                    min="0"
                    max="20"
                    aria-label={`Round ${i + 1} repeats`}
                    title="How many times two players may meet again. 0 means no rematches."
                    disabled={round.pairing_system !== 'SWISS'}
                    value={round.repeats ?? 0}
                    onChange={(e) =>
                      changeRound(i, { repeats: Math.max(0, Math.trunc(Number(e.target.value)) || 0) })
                    }
                  />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        </div>
      )}

      <button type="submit" className="btn btn-primary" disabled={busy}>
        {submitLabel}
      </button>
    </form>
  );
}
