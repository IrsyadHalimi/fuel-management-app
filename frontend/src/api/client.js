const API_BASE = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000/svc/fuel/api/v1';
const API_ORIGIN = API_BASE.replace(/\/api\/v1\/?$/, '');

const ACCESS_KEY = 'fuel_management_access_token';
const REFRESH_KEY = 'fuel_management_refresh_token';

const STATUS_MESSAGES = {
  400: 'Invalid request. Please check your input and try again.',
  401: 'Your session has expired. Please sign in again.',
  403: 'You do not have permission to perform this action.',
  404: 'The requested record was not found.',
  409: 'This action conflicts with existing data. Please review and try again.',
  413: 'The uploaded file is too large (max 10 MB).',
  422: 'Some fields have invalid values. Please check your input.',
  500: 'A server error occurred. Please try again later.',
  502: 'The server is temporarily unavailable. Please try again.',
  503: 'The server is temporarily unavailable. Please try again.',
};

function formatFieldName(loc) {
  if (!Array.isArray(loc)) return '';
  const parts = loc.filter((p) => !['body', 'query', 'path'].includes(p));
  return parts
    .map((p) => String(p).replace(/_/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase()))
    .join(' > ');
}

export function extractApiError(data, status) {
  if (data) {
    if (typeof data.detail === 'string' && data.detail.trim()) return data.detail.trim();
    if (Array.isArray(data.detail) && data.detail.length > 0) {
      const msgs = data.detail
        .map((item) => {
          const msg = String(item?.msg || 'Invalid value').replace(/^Value error,\s*/i, '');
          const field = formatFieldName(item?.loc);
          return field ? `${field}: ${msg}` : msg;
        })
        .filter(Boolean);
      if (msgs.length) return msgs.join('; ');
    }
    if (typeof data.message === 'string' && data.message.trim()) return data.message.trim();
  }
  return STATUS_MESSAGES[status] || `Request failed (HTTP ${status || 'Unknown'}).`;
}

export function getMediaUrl(path) {
  if (!path) return '';
  if (path.startsWith('http://') || path.startsWith('https://') || path.startsWith('blob:') || path.startsWith('data:')) {
    return path;
  }
  return `${API_ORIGIN}${path.startsWith('/') ? path : `/${path}`}`;
}

export const tokenStorage = {
  getAccess: () => localStorage.getItem(ACCESS_KEY),
  getRefresh: () => localStorage.getItem(REFRESH_KEY),
  setTokens: (access, refresh) => {
    if (access) localStorage.setItem(ACCESS_KEY, access);
    if (refresh) localStorage.setItem(REFRESH_KEY, refresh);
  },
  clear: () => {
    localStorage.removeItem(ACCESS_KEY);
    localStorage.removeItem(REFRESH_KEY);
  },
};

export function buildQuery(params = {}) {
  const qs = new URLSearchParams();
  Object.entries(params).forEach(([k, v]) => {
    if (v !== undefined && v !== null && v !== '') qs.set(k, String(v));
  });
  const str = qs.toString();
  return str ? `?${str}` : '';
}

let refreshPromise = null;

async function refreshAccessToken() {
  const refresh = tokenStorage.getRefresh();
  if (!refresh) return null;
  if (!refreshPromise) {
    refreshPromise = fetch(`${API_BASE}/auth/refresh`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ refresh_token: refresh }),
    })
      .then(async (res) => {
        if (!res.ok) {
          tokenStorage.clear();
          return null;
        }
        const data = await res.json().catch(() => null);
        if (!data?.access_token) {
          tokenStorage.clear();
          return null;
        }
        tokenStorage.setTokens(data.access_token, data.refresh_token);
        return data.access_token;
      })
      .catch(() => null)
      .finally(() => {
        refreshPromise = null;
      });
  }
  return refreshPromise;
}

export async function apiRequest(path, { method = 'GET', body, params, auth = true } = {}) {
  const url = `${API_BASE}${path}${buildQuery(params)}`;
  const isFormData = body instanceof FormData;

  const doFetch = async (token) => {
    const headers = {};
    if (!isFormData && body !== undefined) headers['Content-Type'] = 'application/json';
    if (auth && token) headers.Authorization = `Bearer ${token}`;
    try {
      return await fetch(url, {
        credentials: 'include',
        method,
        headers,
        body: isFormData ? body : body !== undefined ? JSON.stringify(body) : undefined,
      });
    } catch {
      const err = new Error('Unable to connect to FuelFlow server. Please ensure backend/gateway is running.');
      err.status = 0;
      throw err;
    }
  };

  let res = await doFetch(tokenStorage.getAccess());
  if (res.status === 401 && auth && tokenStorage.getRefresh()) {
    const newAccess = await refreshAccessToken();
    if (newAccess) res = await doFetch(newAccess);
  }

  const ct = res.headers.get('content-type') || '';
  const data = ct.includes('application/json') ? await res.json().catch(() => null) : null;

  if (!res.ok) {
    const err = new Error(extractApiError(data, res.status));
    err.status = res.status;
    throw err;
  }
  return data;
}

export async function downloadCsv(path, { params, filename = 'fuel_export.csv' } = {}) {
  const url = `${API_BASE}${path}${buildQuery(params)}`;
  const headers = {};
  const token = tokenStorage.getAccess();
  if (token) headers.Authorization = `Bearer ${token}`;

  const res = await fetch(url, { credentials: 'include', headers });
  if (!res.ok) {
    const data = await res.json().catch(() => null);
    throw new Error(extractApiError(data, res.status));
  }
  const blob = await res.blob();
  const blobUrl = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = blobUrl;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(blobUrl);
}

export function getGatewayOrigin() {
  try {
    return new URL(API_BASE).origin;
  } catch {
    return 'http://localhost:8000';
  }
}

export async function ssoGatewayLogin(email, password) {
  const res = await fetch(`${getGatewayOrigin()}/auth/login`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    credentials: 'include',
    body: JSON.stringify({ email, password }),
  });
  const data = await res.json().catch(() => null);
  if (!res.ok) {
    const err = new Error(data?.detail || `SSO sign-in failed (HTTP ${res.status}).`);
    err.status = res.status;
    throw err;
  }
  return data;
}

export async function ssoGatewayLogout() {
  try {
    await fetch(`${getGatewayOrigin()}/auth/logout`, {
      method: 'POST',
      credentials: 'include',
    });
  } catch {
    // Ignore network errors during single logout
  }
}
