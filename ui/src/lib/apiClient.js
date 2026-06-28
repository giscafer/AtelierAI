import { getIdToken } from '@/lib/firebase.js';

const API_BASE = import.meta.env.VITE_API_BASE ?? '';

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
