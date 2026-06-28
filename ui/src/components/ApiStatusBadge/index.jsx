import { useTranslation } from 'react-i18next';
import { Wifi, WifiOff } from 'lucide-react';

import { useAgentStreamContext } from '@/contexts/AgentStreamContext/index.jsx';
import { cn } from '@/lib/utils';

export default function ApiStatusBadge({ className }) {
  const { t } = useTranslation();
  const { isApiHealthy } = useAgentStreamContext();

  return (
    <div
      className={cn(
        'inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-[11px] font-medium',
        isApiHealthy
          ? 'bg-emerald-500/10 text-emerald-700 dark:text-emerald-400'
          : 'bg-amber-500/10 text-amber-700 dark:text-amber-400',
        className,
      )}
      title={isApiHealthy ? t('common.apiOnline') : t('common.apiOffline')}
    >
      {isApiHealthy ? (
        <Wifi className="h-3 w-3" aria-hidden />
      ) : (
        <WifiOff className="h-3 w-3" aria-hidden />
      )}
      <span>{isApiHealthy ? t('common.apiOnline') : t('common.apiOffline')}</span>
    </div>
  );
}
