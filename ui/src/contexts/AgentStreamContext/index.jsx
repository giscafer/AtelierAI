'use client';

import React, {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useRef,
  useState,
} from 'react';

import { checkApiHealth, runWorkflow } from '@/lib/agentStream.js';

const AgentStreamContext = createContext(null);

export function AgentStreamProvider({ children }) {
  const [isApiHealthy, setIsApiHealthy] = useState(false);
  const abortRef = useRef(null);

  useEffect(() => {
    let cancelled = false;

    const poll = async () => {
      const ok = await checkApiHealth();
      if (!cancelled) setIsApiHealthy(ok);
    };

    poll();
    const intervalId = setInterval(poll, 30_000);
    return () => {
      cancelled = true;
      clearInterval(intervalId);
    };
  }, []);

  useEffect(() => () => abortRef.current?.abort(), []);

  const abortJob = useCallback(() => {
    abortRef.current?.abort();
    abortRef.current = null;
  }, []);

  const runWorkflowJob = useCallback(async (workflowPath, body, onEvent) => {
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    try {
      return await runWorkflow(workflowPath, body, {
        onEvent,
        signal: controller.signal,
      });
    } finally {
      if (abortRef.current === controller) {
        abortRef.current = null;
      }
    }
  }, []);

  return (
    <AgentStreamContext.Provider value={{ isApiHealthy, runWorkflowJob, abortJob }}>
      {children}
    </AgentStreamContext.Provider>
  );
}

export function useAgentStreamContext() {
  const ctx = useContext(AgentStreamContext);
  if (!ctx) {
    throw new Error('useAgentStreamContext must be used within AgentStreamProvider');
  }
  return ctx;
}
