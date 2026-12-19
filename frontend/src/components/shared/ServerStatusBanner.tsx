import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { RefreshCw, WifiOff } from 'lucide-react';
import { Button } from '@/components/ui';
import { request } from '@/lib/api/client';
import type { HealthResponse } from '@/lib/api/types';
import { useUiStore } from '@/lib/stores/uiStore';
import { activateOfflineDemo, deactivateOfflineDemo } from '@/mocks/runtimeFallback';

export function ServerStatusBanner() {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const offlineDemoActive = useUiStore((s) => s.offlineDemoActive);
  const setOfflineDemoActive = useUiStore((s) => s.setOfflineDemoActive);
  const envMocksOnly = import.meta.env.VITE_USE_MOCKS === 'true';

  const healthQ = useQuery({
    queryKey: ['health'],
    queryFn: () => request<HealthResponse>('/health', { skipAuth: true }),
    retry: 0,
    staleTime: 30_000,
    enabled: !envMocksOnly && !offlineDemoActive,
  });

  const handleUseOffline = async () => {
    await activateOfflineDemo();
    setOfflineDemoActive(true);
    await qc.invalidateQueries();
  };

  const handleReconnect = async () => {
    deactivateOfflineDemo();
    setOfflineDemoActive(false);
    await qc.invalidateQueries();
  };

  if (offlineDemoActive) {
    return (
      <div
        role="status"
        className="flex flex-wrap items-center justify-between gap-2 border-b border-warning/40 bg-warning/15 px-4 py-1.5 text-xs font-semibold text-foreground"
      >
        <span className="flex items-center gap-1.5">
          <WifiOff className="h-3.5 w-3.5 text-warning-dark dark:text-warning-light" />
          {t('demo.offlineRibbon')}
        </span>
        {!envMocksOnly && (
          <Button size="sm" variant="flat" className="h-7 px-2.5 text-[11px]" onClick={() => void handleReconnect()}>
            <RefreshCw className="h-3 w-3 mr-1" /> {t('demo.reconnectBackend')}
          </Button>
        )}
      </div>
    );
  }

  if (!envMocksOnly && healthQ.isError) {
    return (
      <div
        role="alert"
        className="flex flex-wrap items-center justify-between gap-2 border-b border-destructive/40 bg-destructive/10 px-4 py-2 text-xs font-semibold text-foreground"
      >
        <span className="flex items-center gap-1.5">
          <WifiOff className="h-4 w-4 text-destructive" />
          {t('demo.offlineBanner')}
        </span>
        <div className="flex items-center gap-2">
          <Button size="sm" variant="flat" className="h-7 px-2.5 text-[11px]" onClick={() => void healthQ.refetch()}>
            <RefreshCw className="h-3 w-3 mr-1" /> {t('common.retry')}
          </Button>
          <Button size="sm" variant="primary" className="h-7 px-2.5 text-[11px]" onClick={() => void handleUseOffline()}>
            {t('demo.useOfflineData')}
          </Button>
        </div>
      </div>
    );
  }

  return null;
}
