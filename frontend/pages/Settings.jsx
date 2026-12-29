import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import api, { errorMessage } from '../api.js';
import { useCanEdit } from '../auth.jsx';
import { LoginHint, Notice } from '../components/Alerts.jsx';
import TournamentForm from '../components/TournamentForm.jsx';
import { useTournament } from './Tournament.jsx';

export default function Settings() {
  const { tournament, reloadTournament } = useTournament();
  const canEdit = useCanEdit();
  const navigate = useNavigate();
  const [error, setError] = useState('');
  const [saved, setSaved] = useState(false);
  const [busy, setBusy] = useState(false);

  async function save(payload) {
    setBusy(true);
    setError('');
    setSaved(false);
    try {
      const updated = await api.put(`/api/${tournament.slug}/`, payload);
      if (updated?.slug && updated.slug !== tournament.slug) {
        navigate(`/tournament/${updated.slug}/settings`, { replace: true });
      } else {
        await reloadTournament();
      }
      setSaved(true);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  async function remove() {
    if (!window.confirm(`Delete "${tournament.name}" and all of its results?`)) return;
    setError('');
    try {
      await api.delete(`/api/${tournament.slug}/`);
      navigate('/');
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  return (
    <>
      <h2>Edit Settings</h2>
      {!canEdit ? (
        <LoginHint />
      ) : (
        <>
          <Notice>{saved ? 'Settings saved' : ''}</Notice>
          <TournamentForm
            key={tournament.id}
            tournament={tournament}
            submitLabel="Save settings"
            onSubmit={save}
            error={error}
            busy={busy}
          />
          <hr className="my-4" />
          <button type="button" className="btn btn-outline-danger" onClick={remove}>
            Delete tournament
          </button>
        </>
      )}
    </>
  );
}
