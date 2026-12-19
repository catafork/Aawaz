export const IS_STATIC_PREVIEW =
  typeof window !== 'undefined' &&
  (window.location.pathname.startsWith('/frontend/') || window.location.pathname.endsWith('.html'));

export const API_BASE = IS_STATIC_PREVIEW
  ? `${window.location.protocol === 'https:' ? 'https:' : 'http:'}//${window.location.hostname || '127.0.0.1'}:4000`
  : '';

export function apiUrl(path) {
  if (!path) return path;
  if (/^https?:\/\//i.test(path)) return path;
  return `${API_BASE}${path}`;
}

export class ApiError extends Error {
  constructor(message, code, status, details) {
    super(message);
    this.name = 'ApiError';
    this.code = code;
    this.status = status;
    this.details = details;
  }
}

async function parseError(res) {
  let code = 'request_failed';
  let message = `Request failed (${res.status}). Please try again.`;
  let details;
  try {
    const data = await res.json();
    if (data?.error?.message) message = data.error.message;
    if (data?.error?.code) code = data.error.code;
    details = data?.error?.details;
  } catch {
    /* non-JSON response */
  }
  return new ApiError(message, code, res.status, details);
}

export async function api(path, options = {}) {
  const { body, json, headers = {}, ...rest } = options;
  const init = {
    credentials: IS_STATIC_PREVIEW ? 'include' : 'same-origin',
    ...rest,
    headers: { ...headers },
  };
  if (json !== undefined) {
    init.body = JSON.stringify(json);
    init.headers['Content-Type'] = 'application/json';
  } else if (body !== undefined) {
    init.body = body;
  }
  init.headers['Accept'] = 'application/json';

  let res;
  try {
    res = await fetch(apiUrl(path), init);
  } catch {
    const msg = IS_STATIC_PREVIEW
      ? `Cannot reach the Python API at ${API_BASE}. Make sure "python -m backend.main" is running.`
      : 'You appear to be offline. Check your connection and try again.';
    throw new ApiError(msg, 'network_error', 0);
  }
  if (!res.ok) throw await parseError(res);
  if (res.status === 204) return undefined;
  return res.json();
}

export function errorMessage(err) {
  if (err instanceof ApiError) return err.message;
  if (err instanceof Error) return err.message;
  return 'Something went wrong. Please try again.';
}

export function isNetworkError(err) {
  return err instanceof ApiError && (err.code === 'network_error' || err.status === 0);
}
