import { useEffect } from 'react';
import { Outlet } from 'react-router';
import { useQueryClient } from '@tanstack/react-query';
import { useWebSocketContext } from '@/contexts/WebSocketContext/index.jsx';
import { isFabricWeaverWorkflow } from '@/constants/workflows.js';

export default function App() {
  const queryClient = useQueryClient();
  const { lastJsonMessage } = useWebSocketContext();

  useEffect(() => {
    if (!lastJsonMessage) return;

    const { event, data } = lastJsonMessage;

    if (['function_call', 'function_response', 'text_response'].includes(event)) {
      if (isFabricWeaverWorkflow(data?.workflow) || data?.workflow === 'garment_three_view') return;
      queryClient.setQueryData(['agentLogs'], (prev = []) => [...prev, { event, data }]);
    }
    if (event === 'artifact') {
      if (
        isFabricWeaverWorkflow(data?.workflow) ||
        data?.workflow === 'garment_three_view' ||
        data?.workflow === 'library_video'
      ) {
        return;
      }
      if (data?.mime_type?.startsWith('video/')) return;
      queryClient.setQueryData(['agentArtifacts'], (prev = []) => [...prev, data]);
    }
    if (event === 'state') {
      queryClient.setQueryData(['agentState'], (prev = {}) => ({ ...prev, ...data }));
    }
  }, [lastJsonMessage, queryClient]);

  return <Outlet />;
}
