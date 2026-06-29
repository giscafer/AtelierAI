import { useCallback, useMemo, useState } from 'react';
import { useQuery } from '@tanstack/react-query';

import { apiJson } from '@/lib/apiClient.js';

export function useVideoEntitlement() {
  const [upgradeOpen, setUpgradeOpen] = useState(false);

  const { data: status } = useQuery({
    queryKey: ['billing', 'status'],
    queryFn: () => apiJson('/api/billing/status'),
    staleTime: 60_000,
  });

  const billingEnabled = status?.enabled === true;
  const contactEmail = status?.contact_email ?? '';

  const { data: billing } = useQuery({
    queryKey: ['billing', 'me'],
    queryFn: () => apiJson('/api/billing/me'),
    enabled: billingEnabled,
    staleTime: 30_000,
  });

  const { data: plansData } = useQuery({
    queryKey: ['billing', 'plans'],
    queryFn: () => apiJson('/api/billing/plans'),
    enabled: billingEnabled,
    staleTime: 60_000,
  });

  const videoAllowed = !billingEnabled || billing?.plan?.video_allowed === true;

  const upgradePlan = useMemo(
    () => plansData?.plans?.find((plan) => plan.video_allowed) ?? null,
    [plansData],
  );

  const requireVideo = useCallback(
    (action) => {
      if (videoAllowed) {
        action();
        return true;
      }
      setUpgradeOpen(true);
      return false;
    },
    [videoAllowed],
  );

  return {
    billingEnabled,
    contactEmail,
    videoAllowed,
    currentPlan: billing?.plan ?? null,
    upgradePlan,
    upgradeOpen,
    setUpgradeOpen,
    requireVideo,
  };
}
