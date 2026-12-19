import { useEffect, useMemo, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { useQuery } from '@tanstack/react-query';
import { toast } from 'sonner';
import {
  Activity,
  CalendarCheck,
  CloudRain,
  Cog,
  Compass,
  ExternalLink,
  IndianRupee,
  ListOrdered,
  Pause,
  Play,
  ShieldCheck,
  Sparkles,
  Tractor,
} from 'lucide-react';
import { Badge, Button, Card, EmptyState, ErrorState, Skeleton } from '@/components/ui';
import { request } from '@/lib/api/client';
import type { ActivityEventItem, ActivityFeedResponse, ActivityModule, HealthResponse } from '@/lib/api/types';
import { formatRelativeTime } from '@/lib/dates';
import { useUiStore } from '@/lib/stores/uiStore';
import { usePrefersReducedMotion } from '@/lib/usePrefersReducedMotion';
import { cn } from '@/lib/utils';

const MODULE_META: Record<
  ActivityModule,
  { icon: React.ReactNode; badgeClass: string; label: string }
> = {
  bookings: {
    icon: <CalendarCheck className="h-3.5 w-3.5" />,
    badgeClass: 'bg-primary/12 text-primary border-primary/25',
    label: 'Bookings',
  },
  fairqueue: {
    icon: <ListOrdered className="h-3.5 w-3.5" />,
    badgeClass: 'bg-info/12 text-info border-info/25',
    label: 'FairQueue',
  },
  georoute: {
    icon: <Compass className="h-3.5 w-3.5" />,
    badgeClass: 'bg-success/12 text-success border-success/25',
    label: 'GeoRoute',
  },
  fieldproof: {
    icon: <ShieldCheck className="h-3.5 w-3.5" />,
    badgeClass: 'bg-warning/15 text-warning-dark dark:text-warning-light border-warning/30',
    label: 'FieldProof',
  },
  agripulse: {
    icon: <CloudRain className="h-3.5 w-3.5" />,
    badgeClass: 'bg-info/15 text-info border-info/30',
    label: 'AgriPulse',
  },
  billing: {
    icon: <IndianRupee className="h-3.5 w-3.5" />,
    badgeClass: 'bg-success/15 text-success border-success/30',
    label: 'Billing',
  },
  fleet: {
    icon: <Tractor className="h-3.5 w-3.5" />,
    badgeClass: 'bg-secondary text-foreground border-border',
    label: 'Fleet',
  },
  tools: {
    icon: <Cog className="h-3.5 w-3.5" />,
    badgeClass: 'bg-muted text-foreground border-border',
    label: 'Tools',
  },
};

const MODULES: ActivityModule[] = [
  'bookings',
  'fairqueue',
  'georoute',
  'fieldproof',
  'agripulse',
  'billing',
  'fleet',
  'tools',
];

function entityRoute(ev: ActivityEventItem): string | null {
  if (!ev.entity_id) {
    if (ev.module === 'agripulse') return '/agripulse';
    if (ev.module === 'fairqueue') return '/bookings/queue';
    if (ev.module === 'georoute') return '/map';
    return null;
  }
  switch (ev.entity_type) {
    case 'booking':
      return `/bookings/${ev.entity_id}`;
    case 'job':
      return `/jobs/${ev.entity_id}`;
    case 'machine':
      return `/fleet/machines/${ev.entity_id}`;
    case 'invoice':
      return `/billing/invoices/${ev.entity_id}`;
    case 'farmer':
      return `/farmers/${ev.entity_id}`;
    case 'plan':
      return `/agripulse/plans/${ev.entity_id}`;
    default:
      if (ev.module === 'agripulse') return '/agripulse';
      if (ev.module === 'tools') return '/tools';
      return null;
  }
}

export interface LiveActivityFeedProps {
  compact?: boolean;
  limit?: number;
  enableBookingImpactToast?: boolean;
  onSelectBookingImpact?: (bookingId: string) => void;
}

export function LiveActivityFeed({
  compact = false,
  limit = compact ? 10 : 50,
  enableBookingImpactToast = true,
  onSelectBookingImpact,
}: LiveActivityFeedProps) {
  const { t, i18n } = useTranslation();
  const navigate = useNavigate();
  const reduced = usePrefersReducedMotion();
  const setImpactBookingId = useUiStore((s) => s.setImpactBookingId);

  const [paused, setPaused] = useState(false);
  const [moduleFilter, setModuleFilter] = useState<string>('');
  const [newIds, setNewIds] = useState<Set<number>>(new Set());
  const seenMaxIdRef = useRef<number | null>(null);

  const healthQ = useQuery({
    queryKey: ['system-health'],
    queryFn: () => request<HealthResponse>('/health'),
    staleTime: 60_000,
    retry: 0,
  });
  const demoMode = Boolean(healthQ.data?.demo_tools);
  const pollMs = paused ? false : demoMode ? 2000 : 15000;

  const feedQ = useQuery({
    queryKey: ['activity-feed', moduleFilter, limit],
    queryFn: () =>
      request<ActivityFeedResponse>('/activity', {
        query: { module: moduleFilter || undefined, limit },
      }),
    refetchInterval: pollMs,
  });

  const items = useMemo(() => feedQ.data?.items ?? [], [feedQ.data?.items]);

  useEffect(() => {
    if (items.length === 0) return;
    const maxId = Math.max(...items.map((x) => x.id));
    if (seenMaxIdRef.current === null) {
      seenMaxIdRef.current = maxId;
      return;
    }
    if (maxId > seenMaxIdRef.current) {
      const fresh = items.filter((x) => x.id > seenMaxIdRef.current!);
      seenMaxIdRef.current = maxId;

      setNewIds(new Set(fresh.map((x) => x.id)));
      const timer = window.setTimeout(() => setNewIds(new Set()), 2200);

      if (enableBookingImpactToast) {
        const newBk = fresh.find(
          (ev) => ev.module === 'bookings' && ev.entity_type === 'booking' && ev.entity_id,
        );
        if (newBk && newBk.entity_id) {
          const bookingId = newBk.entity_id;
          const title = i18n.language === 'hi' ? newBk.title_hi : newBk.title_en;
          toast.info(title, {
            description: i18n.language === 'hi' ? newBk.detail_hi : newBk.detail_en,
            action: {
              label: t('activity.viewImpact'),
              onClick: () => {
                if (onSelectBookingImpact) {
                  onSelectBookingImpact(bookingId);
                } else {
                  setImpactBookingId(bookingId);
                }
              },
            },
          });
        }
      }
      return () => window.clearTimeout(timer);
    }
  }, [items, enableBookingImpactToast, i18n.language, onSelectBookingImpact, setImpactBookingId, t]);

  const isHi = i18n.language === 'hi';

  return (
    <Card variant="flat" className="rounded-[24px] border border-border/60 p-4 sm:p-5 space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Activity className="h-4 w-4 text-primary" />
          <h2 className="text-base sm:text-lg font-bold text-foreground">{t('activity.title')}</h2>
          <Badge variant={paused ? 'secondary' : 'success'} className="text-[10px]">
            <span
              className={cn(
                'mr-1.5 inline-block h-1.5 w-1.5 rounded-full',
                paused ? 'bg-muted-foreground' : 'bg-success',
                !paused && !reduced && 'animate-pulse',
              )}
            />
            {paused ? t('activity.paused') : `${t('activity.live')} (${demoMode ? '2s' : '15s'})`}
          </Badge>
        </div>
        <div className="flex items-center gap-1.5">
          <Button
            size="sm"
            variant="flat"
            className="h-8 gap-1 px-2.5 text-xs"
            onClick={() => setPaused((p) => !p)}
          >
            {paused ? <Play className="h-3.5 w-3.5" /> : <Pause className="h-3.5 w-3.5" />}
            {paused ? t('activity.resume') : t('activity.pause')}
          </Button>
          {compact && (
            <Button size="sm" variant="ghost" className="h-8 text-xs" onClick={() => navigate('/activity')}>
              {t('common.view')} →
            </Button>
          )}
        </div>
      </div>

      {!compact && (
        <div className="flex flex-wrap gap-1.5" role="group" aria-label="Filter by module">
          <Button
            size="sm"
            variant={moduleFilter === '' ? 'primary' : 'flat'}
            className="h-8 text-xs"
            onClick={() => setModuleFilter('')}
          >
            {t('activity.allModules')}
          </Button>
          {MODULES.map((m) => {
            const meta = MODULE_META[m];
            return (
              <Button
                key={m}
                size="sm"
                variant={moduleFilter === m ? 'primary' : 'flat'}
                className="h-8 gap-1 text-xs"
                onClick={() => setModuleFilter(m)}
              >
                {meta.icon}
                {meta.label}
              </Button>
            );
          })}
        </div>
      )}

      {feedQ.isLoading ? (
        <div className="space-y-2">
          {Array.from({ length: compact ? 4 : 6 }).map((_, idx) => (
            <Skeleton key={idx} className="h-14 w-full rounded-2xl" />
          ))}
        </div>
      ) : feedQ.isError ? (
        <ErrorState
          title={t('common.errorTitle')}
          message={feedQ.error.message}
          retryLabel={t('common.retry')}
          onRetry={() => void feedQ.refetch()}
        />
      ) : items.length === 0 ? (
        <EmptyState title={t('activity.empty')} />
      ) : (
        <ul className="space-y-2">
          {items.map((ev) => {
            const meta = MODULE_META[ev.module as ActivityModule] ?? MODULE_META.bookings;
            const route = entityRoute(ev);
            const isNew = newIds.has(ev.id);
            const severityRing =
              ev.severity === 'critical'
                ? 'border-destructive/50 bg-destructive/5'
                : ev.severity === 'warning'
                  ? 'border-warning/50 bg-warning/5'
                  : ev.severity === 'success'
                    ? 'border-success/35 bg-success/5'
                    : 'border-border/60 bg-background/60';

            return (
              <li
                key={ev.id}
                className={cn(
                  'rounded-2xl border p-3 transition-all',
                  severityRing,
                  isNew && 'ring-2 ring-primary/50 bg-primary/5',
                  isNew && !reduced && 'animate-in fade-in slide-in-from-top-1 duration-200',
                )}
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0 flex-1 space-y-1">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <span
                        className={cn(
                          'inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[10px] font-bold',
                          meta.badgeClass,
                        )}
                      >
                        {meta.icon}
                        {meta.label}
                      </span>
                      {ev.severity !== 'info' && (
                        <Badge
                          variant={
                            ev.severity === 'critical'
                              ? 'destructive'
                              : ev.severity === 'warning'
                                ? 'warning'
                                : 'success'
                          }
                          className="text-[10px] uppercase"
                        >
                          {ev.severity}
                        </Badge>
                      )}
                      {ev.actor_name && (
                        <span className="text-[11px] text-muted-foreground truncate">
                          · {ev.actor_name}
                        </span>
                      )}
                    </div>
                    <p className="text-sm font-bold text-foreground leading-snug">
                      {isHi ? ev.title_hi : ev.title_en}
                    </p>
                    <p className="text-xs text-muted-foreground leading-relaxed">
                      {isHi ? ev.detail_hi : ev.detail_en}
                    </p>
                  </div>

                  <div className="flex flex-col items-end gap-1.5 shrink-0">
                    <span className="text-[11px] text-muted-foreground tabular-nums">
                      {formatRelativeTime(ev.at, i18n.language)}
                    </span>
                    <div className="flex items-center gap-1">
                      {ev.entity_type === 'booking' && ev.entity_id && (
                        <Button
                          size="sm"
                          variant="flat"
                          className="h-7 px-2 text-[11px] gap-1"
                          onClick={() => {
                            if (onSelectBookingImpact) {
                              onSelectBookingImpact(ev.entity_id!);
                            } else {
                              setImpactBookingId(ev.entity_id!);
                            }
                          }}
                        >
                          <Sparkles className="h-3 w-3 text-primary" />
                          {t('activity.viewImpact')}
                        </Button>
                      )}
                      {route && (
                        <Button
                          size="icon-sm"
                          variant="ghost"
                          className="h-7 w-7"
                          aria-label={`${t('activity.openEntity')} ${ev.title_en}`}
                          onClick={() => navigate(route)}
                        >
                          <ExternalLink className="h-3.5 w-3.5" />
                        </Button>
                      )}
                    </div>
                  </div>
                </div>
              </li>
            );
          })}
        </ul>
      )}
    </Card>
  );
}
