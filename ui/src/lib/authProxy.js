import { API_BASE } from '@/lib/apiClient.js';

function parseErrorDetail(text, status) {
  try {
    const body = JSON.parse(text);
    if (typeof body?.detail === 'string') return body.detail;
  } catch {
    /* ignore */
  }
  return text || `HTTP ${status}`;
}

async function authPost(path, body) {
  const res = await fetch(`${API_BASE}${path}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    credentials: 'include',
    body: JSON.stringify(body),
  });
  if (!res.ok) {
    const text = await res.text();
    throw new Error(parseErrorDetail(text, res.status));
  }
  if (res.status === 204) return null;
  return res.json();
}

export async function proxyRegister(email, password) {
  return authPost('/api/auth/register', { email, password });
}

export async function proxyLogin(email, password) {
  return authPost('/api/auth/login', { email, password });
}

export async function proxyLogout() {
  await authPost('/api/auth/logout', {});
}

export async function proxyRefreshSession() {
  return authPost('/api/auth/session/refresh', {});
}

export async function proxyPasswordReset(email, options = {}) {
  const continueUrl = options.continueUrl ?? `${window.location.origin}/login`;
  await authPost('/api/auth/password-reset', {
    email,
    continue_url: continueUrl,
  });
}

export async function verifyPasswordResetOob(oobCode) {
  const res = await fetch(
    `${API_BASE}/api/auth/password-reset/verify?oob_code=${encodeURIComponent(oobCode)}`,
    { credentials: 'include' },
  );
  if (!res.ok) {
    const text = await res.text();
    throw new Error(parseErrorDetail(text, res.status));
  }
  return res.json();
}

export async function confirmPasswordReset(oobCode, password) {
  return authPost('/api/auth/password-reset/confirm', {
    oob_code: oobCode,
    password,
  });
}

export async function resendEmailVerification(email) {
  await authPost('/api/auth/email-verification/resend', { email });
}

export async function confirmEmailVerification(oobCode) {
  return authPost('/api/auth/email-verification/confirm', { oob_code: oobCode });
}

export async function fetchAuthConfig() {
  const res = await fetch(`${API_BASE}/api/auth/config`, { credentials: 'include' });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
}
