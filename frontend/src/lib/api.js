// API client: JWT auth with automatic refresh, JSON + multipart, typed errors.
const BASE = (import.meta.env.VITE_API_URL || '/api').replace(/\/$/, '');
const ACCESS = 'bizloop.access';
const REFRESH = 'bizloop.refresh';

const store = {
  get(k) { try { return localStorage.getItem(k); } catch { return null; } },
  set(k, v) { try { v ? localStorage.setItem(k, v) : localStorage.removeItem(k); } catch { /* private mode */ } },
};

export class ApiError extends Error {
  constructor(status, data) {
    super(ApiError.message(data) || `Request failed (${status})`);
    this.status = status;
    this.data = data;
  }
  static message(data) {
    if (!data) return '';
    if (typeof data === 'string') return data;
    if (data.detail) return data.detail;
    if (Array.isArray(data)) return data.join(' ');
    if (data.non_field_errors) return data.non_field_errors.join(' ');
    const first = Object.entries(data)[0];
    if (!first) return '';
    const [k, v] = first;
    const text = Array.isArray(v) ? v.join(' ') : typeof v === 'object' ? ApiError.message(v) : String(v);
    return k === 'detail' ? text : `${k.replace(/_/g, ' ')}: ${text}`;
  }
  fieldErrors() {
    return this.data && typeof this.data === 'object' && !Array.isArray(this.data) ? this.data : {};
  }
}

let onLogout = () => {};
export function setLogoutHandler(fn) { onLogout = fn; }
export function setTokens(access, refresh) { store.set(ACCESS, access); if (refresh !== undefined) store.set(REFRESH, refresh); }
export function hasSession() { return Boolean(store.get(REFRESH)); }
export function clearTokens() { store.set(ACCESS, null); store.set(REFRESH, null); }

let refreshing = null;
async function refreshAccess() {
  const refresh = store.get(REFRESH);
  if (!refresh) throw new ApiError(401, { detail: 'Session expired' });
  if (!refreshing) {
    refreshing = fetch(`${BASE}/auth/refresh/`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ refresh }),
    }).then(async (r) => {
      if (!r.ok) throw new ApiError(401, { detail: 'Session expired' });
      const data = await r.json();
      setTokens(data.access, data.refresh || refresh);
      return data.access;
    }).finally(() => { refreshing = null; });
  }
  return refreshing;
}

function buildUrl(path, params) {
  const url = path.startsWith('http') ? path : `${BASE}${path.startsWith('/') ? '' : '/'}${path}`;
  if (!params) return url;
  const qs = new URLSearchParams();
  Object.entries(params).forEach(([k, v]) => {
    if (v === undefined || v === null || v === '') return;
    if (Array.isArray(v)) qs.set(k, v.join(','));
    else qs.set(k, String(v));
  });
  const s = qs.toString();
  return s ? `${url}${url.includes('?') ? '&' : '?'}${s}` : url;
}

export async function request(path, { method = 'GET', body, params, raw = false, signal, retry = true } = {}) {
  const headers = {};
  const token = store.get(ACCESS);
  if (token) headers.Authorization = `Bearer ${token}`;
  let payload = body;
  if (body && !(body instanceof FormData)) {
    headers['Content-Type'] = 'application/json';
    payload = JSON.stringify(body);
  }
  const res = await fetch(buildUrl(path, params), { method, headers, body: payload, signal });
  if (res.status === 401 && retry && store.get(REFRESH)) {
    try {
      await refreshAccess();
    } catch (e) {
      clearTokens();
      onLogout();
      throw e;
    }
    return request(path, { method, body, params, raw, signal, retry: false });
  }
  if (raw) {
    if (!res.ok) throw new ApiError(res.status, await res.json().catch(() => null));
    return res;
  }
  if (res.status === 204) return null;
  const data = await res.json().catch(() => null);
  if (!res.ok) throw new ApiError(res.status, data);
  return data;
}

export const api = {
  get: (p, params, opts) => request(p, { params, ...opts }),
  post: (p, body) => request(p, { method: 'POST', body }),
  patch: (p, body) => request(p, { method: 'PATCH', body }),
  put: (p, body) => request(p, { method: 'PUT', body }),
  del: (p) => request(p, { method: 'DELETE' }),
};

// Ends this device's session on the server (or every session with `everywhere`), then forgets the tokens.
// Best effort: a network failure still signs out locally.
export async function signOut({ everywhere = false } = {}) {
  const refresh = store.get(REFRESH);
  try {
    if (everywhere) await request('/auth/logout/', { method: 'POST', body: { everywhere: true }, retry: false });
    else if (refresh) await request('/auth/logout/', { method: 'POST', body: { refresh }, retry: false });
  } catch { /* already signed out on the server */ }
  clearTokens();
}

export async function login(username, password) {
  const r = await fetch(`${BASE}/auth/login/`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ username, password }),
  });
  const data = await r.json().catch(() => null);
  if (!r.ok) throw new ApiError(r.status, data);
  setTokens(data.access, data.refresh);
  return data;
}

// Download or open a protected file (PDF, CSV, XLSX) using the auth header.
export async function download(path, params, filename, { open = false } = {}) {
  const res = await request(path, { params, raw: true });
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  if (open) {
    window.open(url, '_blank', 'noopener');
  } else {
    const a = document.createElement('a');
    a.href = url;
    a.download = filename || 'download';
    document.body.appendChild(a);
    a.click();
    a.remove();
  }
  setTimeout(() => URL.revokeObjectURL(url), 60000);
}

export function toFormData(obj) {
  const fd = new FormData();
  Object.entries(obj).forEach(([k, v]) => {
    if (v === undefined || v === null || v === '') return;
    fd.append(k, v);
  });
  return fd;
}
