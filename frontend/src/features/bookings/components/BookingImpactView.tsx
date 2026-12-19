import { Suspense, lazy, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip as RechartsTooltip,
  XAxis,
  YAxis,
} from 'recharts';
import {
  ArrowDown,
  ArrowUp,
  Bell,
  CalendarClock,
  CloudRain,
  Compass,
  ExternalLink,
  IndianRupee,
  ListOrdered,
  ShieldCheck,
  Tractor,
} from 'lucide-react';
import { Badge, Button, Card, ErrorState, Progress, Skeleton, StatusBadge } from '@/components/ui';
import { mutate, request } from '@/lib/api/client';
import type { BookingImpactResponse, ImpactDisplacedBooking } from '@/lib/api/types';
import { formatINR } from '@/lib/money';
import { formatTimeIST } from '@/lib/dates';
import { DataSourceChip } from '@/features/agripulse/DataSourceBanner';
import { FlipList, NumberTicker } from '@/components/shared/MotionHelpers';

const LazyGeoMap = lazy(() =>
  import('@/features/map/components/GeoMap').then((m) => ({ default: m.GeoMap })),
);

const FACTOR_NAME: Record<string, string> = {
  U: 'Urgency',
  W: 'Waiting',
  F: 'Fairness',
  G: 'Group',
  D: 'Distance',
};

interface MiniQueueRow {
  key: string;
  rank: number;
  label: string;
  sublabel: string;
  isNew?: boolean;
  delta?: number;
}

export function BookingImpactView({
  bookingId,
  onCloseDrawer,
}: {
  bookingId: string;
  onCloseDrawer?: () => void;
}) {
  const { t, i18n } = useTranslation();
  const navigate = useNavigate();
  const qc = useQueryClient();
  const [scheduledCode, setScheduledCode] = useState<string | null>(null);

  const impactQ = useQuery({
    queryKey: ['booking-impact', bookingId],
    queryFn: () => request<BookingImpactResponse>(`/bookings/${bookingId}/impact`),
    enabled: Boolean(bookingId),
  });

  const scheduleNearestMut = useMutation({
    mutationFn: (opts: { machineId: string; startIso: string }) =>
      mutate(`/bookings/${bookingId}/schedule`, 'POST', {
        start: opts.startIso,
        machine_ids: [opts.machineId],
      }),
    onSuccess: (_res, vars) => {
      toast.success(`Scheduled with ${vars.machineId}`);
      void qc.invalidateQueries({ queryKey: ['booking-impact', bookingId] });
      void qc.invalidateQueries({ queryKey: ['bookings'] });
      void qc.invalidateQueries({ queryKey: ['bookings-queue'] });
      void qc.invalidateQueries({ queryKey: ['activity-feed'] });
    },
    onError: (err) => {
      toast.error(err instanceof Error ? err.message : 'Unable to schedule');
    },
  });

  if (impactQ.isLoading) {
    return (
      <div className="space-y-3">
        <Skeleton className="h-24 w-full rounded-2xl" />
        <Skeleton className="h-44 w-full rounded-2xl" />
        <Skeleton className="h-44 w-full rounded-2xl" />
      </div>
    );
  }

  if (impactQ.isError || !impactQ.data) {
    return (
      <ErrorState
        title={t('common.errorTitle')}
        message={impactQ.error?.message ?? 'Unable to compute booking impact'}
        retryLabel={t('common.retry')}
        onRetry={() => void impactQ.refetch()}
      />
    );
  }

  const data = impactQ.data;
  const bk = data.booking;
  const fq = data.fairqueue;
  const geo = data.georoute;
  const ap = data.agripulse;
  const fp = data.fieldproof;
  const bill = data.billing;
  const isHi = i18n.language === 'hi';

  const openModule = (path: string) => {
    onCloseDrawer?.();
    navigate(path);
  };

  // Build mini FLIP queue list showing new booking + displaced rows
  const miniQueueRows: MiniQueueRow[] = [];
  if (fq.in_queue && fq.rank !== null && fq.rank !== undefined) {
    miniQueueRows.push({
      key: bk.id,
      rank: fq.rank,
      label: `${bk.farmer_name} (${bk.service_name})`,
      sublabel: bk.village_name,
      isNew: true,
    });
  }
  for (const d of (fq.displaced_top_5 ?? []) as ImpactDisplacedBooking[]) {
    miniQueueRows.push({
      key: d.booking_id,
      rank: d.new_rank,
      label: `${d.farmer_name}`,
      sublabel: `${d.village_name} · #${d.old_rank} → #${d.new_rank}`,
      delta: d.old_rank - d.new_rank,
    });
  }
  miniQueueRows.sort((a, b) => a.rank - b.rank);

  const agriChartData = [
    {
      metric: t('impact.knownAcres'),
      Before: ap.before.known_acres,
      After: ap.after.known_acres,
    },
    {
      metric: t('impact.expectedExtra'),
      Before: ap.before.expected_additional_acres,
      After: ap.after.expected_additional_acres,
    },
    {
      metric: t('impact.shortageDays'),
      Before: ap.before.shortage_days,
      After: ap.after.shortage_days,
    },
  ];

  return (
    <div className="space-y-4">
      {/* 1. Bookings Card */}
      <Card variant="flat" className="rounded-[22px] border border-border/60 p-4 space-y-2">
        <div className="flex items-center justify-between gap-2">
          <h3 className="text-sm font-extrabold flex items-center gap-1.5">
            <Tractor className="h-4 w-4 text-primary" /> {t('impact.bookingsCard')}
          </h3>
          <div className="flex items-center gap-1.5">
            <StatusBadge status={bk.status} />
            <Button size="sm" variant="ghost" className="h-7 px-2 text-xs" onClick={() => openModule(`/bookings/${bk.id}`)}>
              {t('impact.openModule')} <ExternalLink className="h-3 w-3 ml-1" />
            </Button>
          </div>
        </div>
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs pt-1">
          <div>
            <p className="text-muted-foreground">{t('common.farmer')}</p>
            <p className="font-bold text-foreground truncate">{bk.farmer_name}</p>
            <p className="text-muted-foreground truncate">{bk.village_name}</p>
          </div>
          <div>
            <p className="text-muted-foreground">{t('common.field')}</p>
            <p className="font-bold tabular-nums">
              <NumberTicker value={Number(bk.area_acres)} format={(n) => `${n.toFixed(2)} ac`} />
            </p>
            {bk.entered_unit === 'bigha' && (
              <p className="text-muted-foreground tabular-nums">
                ({bk.entered_value} {t('common.bigha')})
              </p>
            )}
          </div>
          <div>
            <p className="text-muted-foreground">{t('common.hours')}</p>
            <p className="font-bold tabular-nums">
              <NumberTicker value={bk.est_duration_minutes} format={(n) => `${Math.round(n)} min`} />
            </p>
            <p className="text-muted-foreground">{bk.requested_date}</p>
          </div>
          <div>
            <p className="text-muted-foreground">{t('common.amount')}</p>
            <p className="font-extrabold text-primary text-sm tabular-nums">
              <NumberTicker
                value={Number(bk.est_amount)}
                format={(n) => formatINR(n.toFixed(2))}
              />
            </p>
            <p className="text-muted-foreground">{t('common.noGstNote')}</p>
          </div>
        </div>
      </Card>

      {/* 2. FairQueue Card */}
      <Card variant="flat" className="rounded-[22px] border border-border/60 p-4 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-sm font-extrabold flex items-center gap-1.5">
            <ListOrdered className="h-4 w-4 text-info" /> {t('impact.fairqueueCard')}
          </h3>
          <div className="flex items-center gap-1.5">
            {fq.rank !== null && fq.rank !== undefined && (
              <Badge variant="primary" className="tabular-nums">
                #<NumberTicker value={fq.rank} /> / {fq.queue_size}
              </Badge>
            )}
            {fq.urgency_source && (
              <Badge variant={fq.urgency_source === 'rainfall_trigger' ? 'warning' : 'secondary'}>
                {fq.urgency_source === 'rainfall_trigger' ? 'Rainfall trigger' : 'Crop calendar'}
              </Badge>
            )}
            <Button size="sm" variant="ghost" className="h-7 px-2 text-xs" onClick={() => openModule('/bookings/queue')}>
              {t('impact.openModule')} <ExternalLink className="h-3 w-3 ml-1" />
            </Button>
          </div>
        </div>

        {/* Factor Bars */}
        {fq.factors && Object.keys(fq.factors).length > 0 && (
          <div className="space-y-1.5 text-xs">
            {Object.entries(fq.factors).map(([k, raw]) => {
              const f = raw as { normalised?: number; contribution?: number; weight?: number };
              return (
                <div key={k} className="grid grid-cols-12 items-center gap-2">
                  <span className="col-span-3 font-medium truncate">{FACTOR_NAME[k] ?? k}</span>
                  <div className="col-span-6">
                    <Progress
                      value={Math.round((f.normalised ?? 0) * 100)}
                      aria-label={`${FACTOR_NAME[k] ?? k} priority factor`}
                      className="h-2"
                    />
                  </div>
                  <span className="col-span-3 text-right tabular-nums text-muted-foreground">
                    {(f.contribution ?? 0).toFixed(3)}
                  </span>
                </div>
              );
            })}
          </div>
        )}

        {/* FLIP Displaced Queue Preview */}
        <div className="space-y-1.5 pt-1">
          <p className="text-xs font-semibold text-muted-foreground">
            {fq.displaced_count > 0
              ? t('impact.displacedCount', { count: fq.displaced_count })
              : t('impact.noDisplaced')}
          </p>
          {miniQueueRows.length > 0 && (
            <FlipList
              items={miniQueueRows}
              getKey={(r) => r.key}
              className="space-y-1.5"
              renderItem={(r) => (
                <div
                  className={`flex items-center justify-between gap-2 rounded-xl border px-3 py-1.5 text-xs ${
                    r.isNew
                      ? 'border-primary/40 bg-primary/8 font-semibold'
                      : 'border-border/50 bg-muted/40'
                  }`}
                >
                  <div className="flex items-center gap-2 min-w-0">
                    <span className="font-bold text-primary tabular-nums">#{r.rank}</span>
                    <span className="truncate">{r.label}</span>
                  </div>
                  <div className="flex items-center gap-1.5 shrink-0">
                    <span className="text-[11px] text-muted-foreground">{r.sublabel}</span>
                    {r.isNew ? (
                      <Badge variant="success" className="text-[10px] gap-0.5">
                        <ArrowUp className="h-3 w-3" /> NEW
                      </Badge>
                    ) : (
                      <Badge variant="warning" className="text-[10px] gap-0.5 tabular-nums">
                        <ArrowDown className="h-3 w-3" /> {Math.abs(r.delta ?? 1)}
                      </Badge>
                    )}
                  </div>
                </div>
              )}
            />
          )}
        </div>
      </Card>

      {/* 3. GeoRoute Card */}
      <Card variant="flat" className="rounded-[22px] border border-border/60 p-4 space-y-3">
        <div className="flex items-center justify-between gap-2">
          <h3 className="text-sm font-extrabold flex items-center gap-1.5">
            <Compass className="h-4 w-4 text-success" /> {t('impact.georouteCard')}
          </h3>
          <div className="flex items-center gap-1.5">
            <Badge variant="secondary" className="tabular-nums">
              Depot: {geo.depot_travel_minutes} min
            </Badge>
            <Button size="sm" variant="ghost" className="h-7 px-2 text-xs" onClick={() => openModule('/map')}>
              {t('impact.openModule')} <ExternalLink className="h-3 w-3 ml-1" />
            </Button>
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-3 items-start">
          <div className="rounded-2xl overflow-hidden border border-border/60 h-[180px]">
            <Suspense fallback={<Skeleton className="h-full w-full" />}>
              <LazyGeoMap
                height={180}
                compact
                showControls={false}
                initialLayer="fleet"
                focusVillageId={bk.village_id}
              />
            </Suspense>
          </div>

          <div className="space-y-2">
            {(geo.nearest_machines ?? []).length === 0 ? (
              <p className="text-xs text-muted-foreground">No feasible machines found for this window.</p>
            ) : (
              (geo.nearest_machines ?? []).map((m, idx) => (
                <div
                  key={m.machine_id}
                  className="rounded-xl border border-border/60 bg-background/60 p-2.5 text-xs flex items-center justify-between gap-2"
                >
                  <div className="min-w-0">
                    <p className="font-bold truncate">
                      {m.code} · {m.current_village_name ?? 'Yard'}
                    </p>
                    <p className="text-muted-foreground tabular-nums">
                      <NumberTicker value={m.travel_minutes} format={(n) => `${n.toFixed(0)} min travel`} />
                      {m.earliest_feasible_start ? ` · ${formatTimeIST(m.earliest_feasible_start)}` : ''}
                    </p>
                  </div>
                  {idx === 0 && bk.status === 'requested' && m.feasible && m.earliest_feasible_start && (
                    <Button
                      size="sm"
                      variant="primary"
                      className="h-7 text-[11px] shrink-0"
                      disabled={scheduleNearestMut.isPending}
                      onClick={() => {
                        setScheduledCode(m.code);
                        scheduleNearestMut.mutate({
                          machineId: m.machine_id,
                          startIso: m.earliest_feasible_start!,
                        });
                      }}
                    >
                      <CalendarClock className="h-3 w-3 mr-1" />
                      {scheduledCode === m.code && scheduleNearestMut.isPending
                        ? t('common.loading')
                        : t('impact.scheduleNearest')}
                    </Button>
                  )}
                </div>
              ))
            )}
          </div>
        </div>
      </Card>

      {/* 4. AgriPulse Card */}
      <Card variant="flat" className="rounded-[22px] border border-border/60 p-4 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-sm font-extrabold flex items-center gap-1.5">
            <CloudRain className="h-4 w-4 text-info" /> {t('impact.agripulseCard')}
          </h3>
          <div className="flex items-center gap-1.5">
            <DataSourceChip source={ap.data_source} showAttribution={false} />
            <Badge variant={ap.village_status === 'crossed' ? 'destructive' : ap.village_status === 'warning' ? 'warning' : 'secondary'}>
              {ap.village_status} ({ap.cumulative_mm}/{ap.threshold_mm} mm)
            </Badge>
            <Button size="sm" variant="ghost" className="h-7 px-2 text-xs" onClick={() => openModule('/agripulse')}>
              {t('impact.openModule')} <ExternalLink className="h-3 w-3 ml-1" />
            </Button>
          </div>
        </div>

        <div className="h-[150px] w-full">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={agriChartData} margin={{ top: 8, right: 12, left: -16, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" opacity={0.25} />
              <XAxis dataKey="metric" tick={{ fontSize: 11 }} />
              <YAxis tick={{ fontSize: 11 }} />
              <RechartsTooltip />
              <Legend wrapperStyle={{ fontSize: 11 }} />
              <Bar dataKey="Before" name={t('impact.beforeLabel')} fill="hsl(var(--muted-foreground))" radius={[4, 4, 0, 0]} />
              <Bar dataKey="After" name={t('impact.afterLabel')} fill="hsl(var(--primary))" radius={[4, 4, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </Card>

      {/* 5 & 6. FieldProof + Billing */}
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
        <Card variant="flat" className="rounded-[22px] border border-border/60 p-4 space-y-2">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-extrabold flex items-center gap-1.5">
              <ShieldCheck className="h-4 w-4 text-warning" /> {t('impact.fieldproofCard')}
            </h3>
            <Button size="sm" variant="ghost" className="h-7 px-2 text-xs" onClick={() => openModule('/fieldproof/review')}>
              {t('impact.openModule')} <ExternalLink className="h-3 w-3 ml-1" />
            </Button>
          </div>
          <p className="text-xs text-muted-foreground">
            Basis: <strong className="text-foreground uppercase">{fp.billing_basis}</strong>
          </p>
          <ul className="space-y-1 text-xs text-muted-foreground">
            {fp.required_evidence.map((item) => (
              <li key={item}>• {item}</li>
            ))}
          </ul>
        </Card>

        <Card variant="flat" className="rounded-[22px] border border-border/60 p-4 space-y-2">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-extrabold flex items-center gap-1.5">
              <IndianRupee className="h-4 w-4 text-success" /> {t('impact.billingCard')}
            </h3>
            <Button size="sm" variant="ghost" className="h-7 px-2 text-xs" onClick={() => openModule('/billing/invoices')}>
              {t('impact.openModule')} <ExternalLink className="h-3 w-3 ml-1" />
            </Button>
          </div>
          {bill.group_rate_applied && (
            <Badge variant="success" className="text-[10px]">
              Group rate: {bill.group_name ?? 'Applied'}
            </Badge>
          )}
          {bill.lines.map((ln, idx) => (
            <div key={idx} className="text-xs space-y-0.5 border-b border-border/40 pb-1.5">
              <div className="flex justify-between gap-2 font-semibold">
                <span className="truncate">{ln.description}</span>
                <span className="tabular-nums">{formatINR(ln.amount)}</span>
              </div>
              <p className="text-[11px] text-muted-foreground font-mono">{ln.formula}</p>
            </div>
          ))}
          <div className="flex justify-between text-xs font-extrabold pt-0.5">
            <span>{t('common.total')} (GST {formatINR(bill.tax)})</span>
            <span className="text-primary tabular-nums">{formatINR(bill.total)}</span>
          </div>
        </Card>
      </div>

      {/* 7. Notifications & Timeline */}
      {data.notifications.length > 0 && (
        <Card variant="flat" className="rounded-[22px] border border-border/60 p-4 space-y-2">
          <h3 className="text-sm font-extrabold flex items-center gap-1.5">
            <Bell className="h-4 w-4 text-primary" /> {t('impact.notificationsCard')}
          </h3>
          <div className="space-y-1.5">
            {data.notifications.map((n, idx) => {
              const row = n as { body?: string; channel?: string };
              return (
                <div key={idx} className="rounded-xl bg-muted/40 px-3 py-2 text-xs">
                  <span className="font-bold uppercase text-[10px] text-primary mr-2">
                    {row.channel ?? 'sms'}
                  </span>
                  <span>{row.body ?? (isHi ? 'पुष्टि संदेश भेजा गया' : 'Notification sent')}</span>
                </div>
              );
            })}
          </div>
        </Card>
      )}
    </div>
  );
}
