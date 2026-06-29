'use client';

import React, {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useRef,
  useState,
} from 'react';
import { useQuery } from '@tanstack/react-query';

import InsufficientCreditsDialog from '@/components/InsufficientCreditsDialog/index.jsx';
import { apiJson } from '@/lib/apiClient.js';
import {
  checkApiHealth,
  isInsufficientCreditsError,
  runWorkflow,
} from '@/lib/agentStream.js';

const AgentStreamContext = createContext(null);

export function AgentStreamProvider({ children }) {
  const [isApiHealthy, setIsApiHealthy] = useState(false);
  const [insufficientCreditsOpen, setInsufficientCreditsOpen] = useState(false);
  const [insufficientCreditsMessage, setInsufficientCreditsMessage] = useState('');
  const abortRef = useRef(null);

  const { data: billingStatus } = useQuery({
    queryKey: ['billing', 'status'],
    queryFn: () => apiJson('/api/billing/status'),
    staleTime: 60_000,
  });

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
    } catch (err) {
      if (isInsufficientCreditsError(err)) {
        setInsufficientCreditsMessage(err.detail || err.message);
        setInsufficientCreditsOpen(true);
      }
      throw err;
    } finally {
      if (abortRef.current === controller) {
        abortRef.current = null;
      }
    }
  }, []);

  return (
    <AgentStreamContext.Provider value={{ isApiHealthy, runWorkflowJob, abortJob }}>
      {children}
      <InsufficientCreditsDialog
        open={insufficientCreditsOpen}
        onOpenChange={setInsufficientCreditsOpen}
        message={insufficientCreditsMessage}
        contactEmail={billingStatus?.contact_email}
      />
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
