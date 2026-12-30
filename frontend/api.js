/**
 * Tiny fetch wrapper for the Django REST API.
 *
 * - always sends the session cookie (same-origin)
 * - sends JSON (or FormData untouched, for uploads)
 * - adds the X-CSRFToken header on unsafe methods
 * - throws an ApiError carrying `status` and the parsed `body` on non-2xx
 */
const SAFE_METHODS = ['GET', 'HEAD', 'OPTIONS', 'TRACE'];

export class ApiError extends Error {
  constructor(message, status, body) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.body = body;
  }
}

export function getCookie(name) {
  const prefix = `${name}=`;
  for (const part of document.cookie.split(';')) {
    const c = part.trim();
    if (c.startsWith(prefix)) return decodeURIComponent(c.slice(prefix.length));
  }
  return null;
}

/** Turn a DRF error body into a single human readable line. */
export function describeError(body, fallback = 'Request failed') {
  if (body == null || body === '') return fallback;
  if (typeof body === 'string') {
    // Don't dump an HTML error page on the user.
    return body.trimStart().startsWith('<') ? fallback : body;
  }
  if (Array.isArray(body)) {
    const parts = body.map((b) => describeError(b, '')).filter(Boolean);
    return parts.length ? parts.join(' ') : fallback;
  }
  if (typeof body === 'object') {
    if (typeof body.detail === 'string') return body.detail;
    if (typeof body.error === 'string') return body.error;
    const parts = Object.entries(body)
      .map(([key, value]) => {
        const text = describeError(value, '');
        if (!text) return '';
        return key === 'non_field_errors' ? text : `${key}: ${text}`;
      })
      .filter(Boolean);
    return parts.length ? parts.join(' ') : fallback;
  }
  return String(body);
}

/** Message suitable for showing to the user for any thrown error. */
export function errorMessage(err) {
  if (err instanceof ApiError) {
    if (err.status === 401 || err.status === 403) {
      return describeError(err.body, 'You must be logged in to do that.');
    }
    return describeError(err.body, err.message);
  }
  return err?.message || 'Something went wrong';
}

export async function request(method, url, data) {
  method = method.toUpperCase();
  const headers = { Accept: 'application/json' };
  const options = { method, headers, credentials: 'same-origin' };

  if (data !== undefined) {
    if (typeof FormData !== 'undefined' && data instanceof FormData) {
      options.body = data; // the browser sets the multipart boundary
    } else {
      headers['Content-Type'] = 'application/json';
      options.body = JSON.stringify(data);
    }
  }
  if (!SAFE_METHODS.includes(method)) {
    const token = getCookie('csrftoken');
    if (token) headers['X-CSRFToken'] = token;
  }

  const response = await fetch(url, options);

  let body = null;
  if (response.status !== 204) {
    const text = await response.text();
    if (text) {
      try {
        body = JSON.parse(text);
      } catch {
        body = text;
      }
    }
  }
  if (!response.ok) {
    throw new ApiError(
      describeError(body, `${method} ${url} failed (${response.status})`),
      response.status,
      body,
    );
  }
  return body;
}

const api = {
  get: (url) => request('GET', url),
  post: (url, data = {}) => request('POST', url, data),
  put: (url, data) => request('PUT', url, data),
  patch: (url, data) => request('PATCH', url, data),
  delete: (url) => request('DELETE', url),
};

export default api;
