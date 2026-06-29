import { fetchEventSource } from '@microsoft/fetch-event-source';

import { authHeaders, API_BASE, handleUnauthorized, UnauthorizedError } from '@/lib/apiClient.js';

export class InsufficientCreditsError extends Error {
  constructor(detail) {
    super(typeof detail === 'string' ? detail : 'Insufficient credits');
    this.name = 'InsufficientCreditsError';
    this.detail = typeof detail === 'string' ? detail : 'Insufficient credits';
  }
}

export function isInsufficientCreditsError(err) {
  return err instanceof InsufficientCreditsError
    || err?.name === 'InsufficientCreditsError';
}

export class StreamDoneError extends Error {
  constructor() {
    super('STREAM_DONE');
    this.name = 'StreamDoneError';
  }
}

export function isStreamDoneError(err) {
  return err instanceof StreamDoneError
    || err?.name === 'StreamDoneError'
    || err?.message === 'STREAM_DONE';
}

export async function checkApiHealth() {
  try {
    const res = await fetch(`${API_BASE}/api/`, { credentials: 'include' });
    return res.ok;
  } catch {
    return false;
  }
}

/**
 * POST a workflow job and subscribe to its SSE event stream on the same connection.
 * Avoids a separate GET /jobs/{id}/events request that can 404 on multi-instance Cloud Run.
 * @param {string} workflowPath e.g. "start-design", "fabric-weaver/images"
 * @param {object} body JSON request body
 * @param {{ onEvent?: (event: string, data: unknown) => void, signal?: AbortSignal }} options
 * @returns {Promise<string>} job_id
 */
export async function runWorkflow(workflowPath, body, { onEvent, signal } = {}) {
  const headers = await authHeaders({
    'Content-Type': 'application/json',
    Accept: 'text/event-stream',
  });

  let jobId = null;

  try {
    await fetchEventSource(`${API_BASE}/api/workflows/${workflowPath}`, {
      method: 'POST',
      headers,
      body: JSON.stringify(body),
      signal,
      credentials: 'include',
      async onopen(response) {
        if (response.ok) return;
        if (response.status === 401) {
          await handleUnauthorized();
          throw new UnauthorizedError();
        }
        const text = await response.text().catch(() => '');
        let detail = text || `HTTP ${response.status}`;
        try {
          const parsed = JSON.parse(text);
          if (parsed?.detail) {
            detail = typeof parsed.detail === 'string' ? parsed.detail : JSON.stringify(parsed.detail);
          }
        } catch {
          // keep raw text
        }
        if (response.status === 402) {
          throw new InsufficientCreditsError(detail);
        }
        throw new Error(detail);
      },
      onmessage(ev) {
        if (!ev.data) return;
        const data = JSON.parse(ev.data);
        if (ev.event === 'job_started') {
          jobId = data.job_id;
        }
        onEvent?.(ev.event, data);
        if (ev.event === 'done') {
          throw new StreamDoneError();
        }
      },
      onerror(err) {
        if (isStreamDoneError(err)) {
          throw err;
        }
        throw err;
      },
    });
  } catch (err) {
    if (isStreamDoneError(err)) {
      return jobId;
    }
    throw err;
  }

  return jobId;
}
