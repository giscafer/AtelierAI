import { fetchEventSource } from '@microsoft/fetch-event-source';

import { authHeaders, API_BASE } from '@/lib/apiClient.js';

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
