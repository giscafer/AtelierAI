import { useCookieAuth, useFirebaseOAuth } from '@/lib/authConfig.js';
import { authDisabled, firebaseSignOut, getIdToken } from '@/lib/firebase.js';
import { proxyLogout } from '@/lib/authProxy.js';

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
      if (useCookieAuth) {
        await proxyLogout();
      }
      if (useFirebaseOAuth) {
        await firebaseSignOut();
      }
    } catch {
      /* ignore sign-out errors */
    }
  }

  const from = `${window.location.pathname}${window.location.search}`;
  window.location.assign(`/login?from=${encodeURIComponent(from)}`);
}

export async function authHeaders(extra = {}) {
  const headers = { ...extra };
  if (useFirebaseOAuth) {
    const token = await getIdToken();
    if (token) {
      headers.Authorization = `Bearer ${token}`;
    }
  }
  return headers;
}

export async function apiFetch(path, options = {}) {
  const { skipUnauthorizedRedirect = false, ...fetchOptions } = options;
  const headers = await authHeaders(fetchOptions.headers ?? {});
  const res = await fetch(`${API_BASE}${path}`, {
    ...fetchOptions,
    headers,
    credentials: 'include',
  });
  if (res.status === 401) {
    if (!skipUnauthorizedRedirect) {
      await handleUnauthorized();
    }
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
