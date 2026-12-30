import { render } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { vi } from 'vitest';
import App from '../App.jsx';

/**
 * Stub global fetch with a routing table: {'METHOD /url': body | (body) => [status, body]}.
 * Unknown requests fail the test loudly with a 500.
 */
export function stubApi(routes) {
  const fn = vi.fn(async (url, options = {}) => {
    const method = options.method || 'GET';
    const key = `${method} ${url}`;
    if (!(key in routes)) {
      return { ok: false, status: 500, text: async () => JSON.stringify({ detail: `unmocked ${key}` }) };
    }
    let result = routes[key];
    let status = 200;
    if (typeof result === 'function') {
      [status, result] = result(options.body ? JSON.parse(options.body) : undefined);
    }
    return {
      ok: status >= 200 && status < 300,
      status,
      text: async () => (result === undefined ? '' : JSON.stringify(result)),
    };
  });
  vi.stubGlobal('fetch', fn);
  return fn;
}

export const ME = { username: 'bob', is_authenticated: true };
export const ANON = { username: null, is_authenticated: false };

export function renderApp(path) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  );
}

/** The calls made with the given method, as [url, parsedBody] pairs. */
export function calls(fetchMock, method) {
  return fetchMock.mock.calls
    .filter(([, options]) => (options?.method || 'GET') === method)
    .map(([url, options]) => [url, options.body ? JSON.parse(options.body) : undefined]);
}
