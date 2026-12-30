import { useCallback, useEffect, useRef, useState } from 'react';
import api, { errorMessage } from './api.js';

/**
 * GET `url` (skipped while url is null). Returns {data, error, loading, reload}.
 * `reload()` refetches without clearing the data that is already on screen.
 */
export function useApi(url) {
  const [state, setState] = useState({ url: null, data: null, error: null, loading: !!url });
  const latest = useRef(0);

  const load = useCallback(async () => {
    if (!url) return null;
    const ticket = ++latest.current;
    try {
      const data = await api.get(url);
      if (ticket === latest.current) setState({ url, data, error: null, loading: false });
      return data;
    } catch (err) {
      if (ticket === latest.current) {
        setState({ url, data: null, error: errorMessage(err), loading: false });
      }
      return null;
    }
  }, [url]);

  useEffect(() => {
    load();
    return () => {
      latest.current++; // ignore responses for a URL we have moved away from
    };
  }, [load]);

  // Never show data that belongs to a previous URL.
  if (state.url !== url) {
    return { data: null, error: null, loading: !!url, reload: load };
  }
  return { ...state, reload: load };
}
