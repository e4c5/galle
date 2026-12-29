import { describe, expect, it, vi } from 'vitest';
import api, { ApiError, describeError, errorMessage, getCookie } from './api.js';

function mockFetch(status, body, { text } = {}) {
  const fn = vi.fn(async () => ({
    ok: status >= 200 && status < 300,
    status,
    text: async () => (text !== undefined ? text : body === undefined ? '' : JSON.stringify(body)),
  }));
  vi.stubGlobal('fetch', fn);
  return fn;
}

describe('api wrapper', () => {
  it('GETs JSON with the session cookie and no CSRF header', async () => {
    document.cookie = 'csrftoken=tok123';
    const fetch = mockFetch(200, [{ id: 1 }]);
    await expect(api.get('/api/')).resolves.toEqual([{ id: 1 }]);
    const [url, options] = fetch.mock.calls[0];
    expect(url).toBe('/api/');
    expect(options.method).toBe('GET');
    expect(options.credentials).toBe('same-origin');
    expect(options.headers['X-CSRFToken']).toBeUndefined();
    expect(options.body).toBeUndefined();
  });

  it.each(['post', 'put', 'patch'])('%s sends JSON and the CSRF token', async (method) => {
    document.cookie = 'other=1';
    document.cookie = 'csrftoken=tok123';
    const fetch = mockFetch(200, { ok: true });
    await api[method]('/api/x/', { a: 1 });
    const options = fetch.mock.calls[0][1];
    expect(options.method).toBe(method.toUpperCase());
    expect(options.headers['X-CSRFToken']).toBe('tok123');
    expect(options.headers['Content-Type']).toBe('application/json');
    expect(options.body).toBe('{"a":1}');
    expect(options.credentials).toBe('same-origin');
  });

  it('DELETE sends the CSRF token and copes with 204', async () => {
    document.cookie = 'csrftoken=tok123';
    const fetch = mockFetch(204);
    await expect(api.delete('/api/x/')).resolves.toBeNull();
    expect(fetch.mock.calls[0][1].headers['X-CSRFToken']).toBe('tok123');
  });

  it('omits the CSRF header when there is no cookie', async () => {
    const fetch = mockFetch(200, {});
    await api.post('/api/x/', {});
    expect(fetch.mock.calls[0][1].headers).not.toHaveProperty('X-CSRFToken');
  });

  it('passes FormData through without a JSON content type', async () => {
    const fetch = mockFetch(200, { status: 'ok' });
    const form = new FormData();
    form.append('config', new Blob(['x']), 'config.tsh');
    await api.post('/api/upload/', form);
    const options = fetch.mock.calls[0][1];
    expect(options.body).toBe(form);
    expect(options.headers['Content-Type']).toBeUndefined();
  });

  it('throws an ApiError with status and parsed body on non-2xx', async () => {
    mockFetch(400, { detail: 'Round 1 is not complete' });
    const err = await api.post('/api/1/pair/', {}).catch((e) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect(err).toBeInstanceOf(Error);
    expect(err.status).toBe(400);
    expect(err.body).toEqual({ detail: 'Round 1 is not complete' });
    expect(err.message).toBe('Round 1 is not complete');
    expect(errorMessage(err)).toBe('Round 1 is not complete');
  });

  it('keeps a non-JSON error body as text but never shows HTML', async () => {
    mockFetch(500, undefined, { text: '<html><h1>Server Error</h1></html>' });
    const err = await api.get('/api/').catch((e) => e);
    expect(err.status).toBe(500);
    expect(err.body).toContain('Server Error');
    expect(errorMessage(err)).toBe('GET /api/ failed (500)');
  });

  it('gives a login hint for 403 without a body', async () => {
    mockFetch(403, undefined);
    const err = await api.post('/api/', {}).catch((e) => e);
    expect(errorMessage(err)).toBe('You must be logged in to do that.');
  });
});

describe('describeError', () => {
  it('reads DRF field errors', () => {
    expect(describeError({ name: ['This field is required.'] })).toBe(
      'name: This field is required.',
    );
  });

  it('reads detail, error, non_field_errors and nested lists', () => {
    expect(describeError({ detail: 'Nope' })).toBe('Nope');
    expect(describeError({ error: 'Bad file' })).toBe('Bad file');
    expect(describeError({ non_field_errors: ['Already registered'] })).toBe('Already registered');
    expect(describeError({ rounds: [{}, { spread_cap: ['Too small'] }] })).toBe(
      'rounds: spread_cap: Too small',
    );
  });

  it('falls back when there is nothing to say', () => {
    expect(describeError(null, 'fallback')).toBe('fallback');
    expect(describeError({}, 'fallback')).toBe('fallback');
  });
});

describe('getCookie', () => {
  it('decodes the named cookie', () => {
    document.cookie = 'csrftoken=a%20b';
    expect(getCookie('csrftoken')).toBe('a b');
    expect(getCookie('missing')).toBeNull();
  });
});
