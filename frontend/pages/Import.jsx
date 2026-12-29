import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import api, { errorMessage } from '../api.js';
import { useAuth } from '../auth.jsx';
import { ErrorAlert, LoginHint } from '../components/Alerts.jsx';

export default function Import() {
  const { user, loaded } = useAuth();
  const navigate = useNavigate();
  const [config, setConfig] = useState(null);
  const [data, setData] = useState(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  async function upload(evt) {
    evt.preventDefault();
    setError('');
    if (!config || !data) {
      setError('Please choose both the config.tsh and a.t files');
      return;
    }
    const body = new FormData();
    body.append('config', config);
    body.append('data', data);
    setBusy(true);
    try {
      const result = await api.post('/api/upload/', body);
      navigate(result?.slug ? `/tournament/${result.slug}/` : '/');
    } catch (err) {
      setError(errorMessage(err));
      setBusy(false);
    }
  }

  return (
    <>
      <h1>TSH Import</h1>
      <p>Import a tournament from the two files produced by TSH.</p>
      {loaded && !user.is_authenticated ? (
        <LoginHint />
      ) : (
        <form onSubmit={upload} className="col-md-6">
          <ErrorAlert>{error}</ErrorAlert>
          <div className="mb-3">
            <label className="form-label" htmlFor="import-config">
              config.tsh
            </label>
            <input
              id="import-config"
              className="form-control"
              type="file"
              onChange={(e) => setConfig(e.target.files[0] || null)}
            />
          </div>
          <div className="mb-3">
            <label className="form-label" htmlFor="import-data">
              a.t
            </label>
            <input
              id="import-data"
              className="form-control"
              type="file"
              onChange={(e) => setData(e.target.files[0] || null)}
            />
          </div>
          <button type="submit" className="btn btn-primary" disabled={busy}>
            Upload
          </button>
        </form>
      )}
    </>
  );
}
