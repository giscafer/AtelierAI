import { authDisabled, firebaseSignOut, getIdToken } from '@/lib/firebase.js';

const API_BASE = import.meta.env.VITE_API_BASE ?? '';

export class UnauthorizedError extends Error {
  constructor(message = 'Unauthorized') {
    super(message);
    this.name = 'UnauthorizedError';
  }
}

let unauthorizedRedirecting = false;

/** Clear session and navigate to login (deduped; skips when already on /login). */
export async function handleUnauthorized() {
  if (typeof window === 'undefined') return;
  if (unauthorizedRedirecting || window.location.pathname === '/login') return;

  unauthorizedRedirecting = true;

  if (!authDisabled) {
    try {
      await firebaseSignOut();
    } catch {
      /* ignore sign-out errors */
    }
  }

  const from = `${window.location.pathname}${window.location.search}`;
  window.location.assign(`/login?from=${encodeURIComponent(from)}`);
}

export async function authHeaders(extra = {}) {
  const token = await getIdToken();
  const headers = { ...extra };
  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }
  return headers;
}

export async function apiFetch(path, options = {}) {
  const headers = await authHeaders(options.headers ?? {});
  const res = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
    credentials: 'include',
  });
  if (res.status === 401) {
    await handleUnauthorized();
    throw new UnauthorizedError();
  }
  return res;
}

export async function apiJson(path, options = {}) {
  const res = await apiFetch(path, options);
  if (!res.ok) {
    const text = await res.text();
    throw new Error(text || `HTTP ${res.status}`);
  }
  return res.json();
}

export { API_BASE };
