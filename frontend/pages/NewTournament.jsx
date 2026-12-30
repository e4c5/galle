import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import api, { errorMessage } from '../api.js';
import { useAuth } from '../auth.jsx';
import { LoginHint } from '../components/Alerts.jsx';
import TournamentForm from '../components/TournamentForm.jsx';

export default function NewTournament() {
  const { user, loaded } = useAuth();
  const navigate = useNavigate();
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  async function create(payload) {
    setBusy(true);
    setError('');
    try {
      const tournament = await api.post('/api/', payload);
      navigate(`/tournament/${tournament.slug}/players`);
    } catch (err) {
      setError(errorMessage(err));
      setBusy(false);
    }
  }

  return (
    <>
      <h1>Create new tournament</h1>
      {loaded && !user.is_authenticated ? (
        <LoginHint />
      ) : (
        <TournamentForm submitLabel="Create tournament" onSubmit={create} error={error} busy={busy} />
      )}
    </>
  );
}
