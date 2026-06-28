import { fetchEventSource } from '@microsoft/fetch-event-source';

import { authHeaders, API_BASE } from '@/lib/apiClient.js';

export class StreamDoneError extends Error {
  constructor() {
    super('STREAM_DONE');
    this.name = 'StreamDoneError';
  }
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
 * POST a workflow job and subscribe to its SSE event stream.
 * @param {string} workflowPath e.g. "start-design", "fabric-weaver/images"
 * @param {object} body JSON request body
 * @param {{ onEvent?: (event: string, data: unknown) => void, signal?: AbortSignal }} options
 * @returns {Promise<string>} job_id
 */
export async function runWorkflow(workflowPath, body, { onEvent, signal } = {}) {
  const headers = await authHeaders({ 'Content-Type': 'application/json' });
  const res = await fetch(`${API_BASE}/api/workflows/${workflowPath}`, {
    method: 'POST',
    headers,
    body: JSON.stringify(body),
    signal,
    credentials: 'include',
  });

  if (!res.ok) {
    const text = await res.text();
    throw new Error(text || `HTTP ${res.status}`);
  }

  const { job_id, stream_url: streamUrlPath } = await res.json();
  const streamUrl = streamUrlPath.startsWith('http')
    ? streamUrlPath
    : `${window.location.origin}${streamUrlPath}`;

  const sseHeaders = await authHeaders({ Accept: 'text/event-stream' });

  await fetchEventSource(streamUrl, {
    method: 'GET',
    headers: sseHeaders,
    signal,
    credentials: 'include',
    onmessage(ev) {
      if (!ev.data) return;
      const data = JSON.parse(ev.data);
      onEvent?.(ev.event, data);
      if (ev.event === 'done') {
        throw new StreamDoneError();
      }
    },
    onerror(err) {
      if (err instanceof StreamDoneError || err?.message === 'STREAM_DONE') {
        throw err;
      }
      throw err;
    },
  });

  return job_id;
}
