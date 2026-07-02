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

export class WorkflowInProgressError extends Error {
  constructor(detail) {
    super(typeof detail === 'string' ? detail : 'Workflow already running');
    this.name = 'WorkflowInProgressError';
    this.detail = typeof detail === 'string' ? detail : 'Workflow already running';
  }
}

export function isWorkflowInProgressError(err) {
  return err instanceof WorkflowInProgressError
    || err?.name === 'WorkflowInProgressError';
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
  let streamFinished = false;
  const closeController = new AbortController();

  if (signal) {
    if (signal.aborted) {
      closeController.abort();
    } else {
      signal.addEventListener('abort', () => closeController.abort(), { once: true });
    }
  }

  try {
    await fetchEventSource(`${API_BASE}/api/workflows/${workflowPath}`, {
      method: 'POST',
      headers,
      body: JSON.stringify(body),
      signal: closeController.signal,
      credentials: 'include',
      // Prevent visibility-change reconnect from re-POSTing the same paid job body.
      openWhenHidden: true,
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
        if (response.status === 409) {
          throw new WorkflowInProgressError(detail);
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
          streamFinished = true;
          // Abort closes the stream cleanly; fetch-event-source resolves on abort.
          closeController.abort();
        }
      },
      onerror(err) {
        // Never return a retry interval — duplicate POSTs would re-run paid workflows.
        throw err;
      },
    });
  } catch (err) {
    if (streamFinished && (err?.name === 'AbortError' || closeController.signal.aborted)) {
      return jobId;
    }
    throw err;
  }

  return jobId;
}
