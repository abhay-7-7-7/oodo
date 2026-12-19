import { Suspense, lazy, useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { useMutation, useQuery } from '@tanstack/react-query';
import { toast } from 'sonner';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip as RechartsTooltip,
  XAxis,
  YAxis,
} from 'recharts';
import {
  AlertTriangle,
  ArrowUpDown,
  CalendarPlus,
  CloudRain,
  Copy,
  Download,
  ExternalLink,
  IndianRupee,
  Maximize2,
  PhoneIncoming,
  Share2,
  Tractor,
  TrendingUp,
  Wrench,
} from 'lucide-react';
import {
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
  ErrorState,
  Progress,
  SegmentedControl,
  Skeleton,
  StatTile,
  StatusBadge,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui';
import { request, mutate, type Paginated } from '@/lib/api/client';
import type {
  AgriPulseOverviewResponse,
  Booking,
  DashboardSummary,
  FleetLocationKind,
  GeoFleetResponse,
  MachineMetric,
  SharedReport,
  VillageDuesRow,
} from '@/lib/api/types';
import { computeGaugePercent } from '@/lib/agripulse';
import { DataSourceChip } from '@/features/agripulse/DataSourceBanner';
import { formatINR, formatINRCompact } from '@/lib/money';
import { formatDateTimeIST, formatTimeIST, todayIST } from '@/lib/dates';
import { downloadBlob } from '@/lib/format';
const GeoMap = lazy(() =>
  import('@/features/map/components/GeoMap').then((m) => ({ default: m.GeoMap })),
);
import { PageHeader } from '@/components/shared/LayoutHelpers';
import { EvidenceIntegrityWidget } from '@/features/fieldproof/FieldProofWidgets';
import { LiveActivityFeed } from '@/features/activity/LiveActivityFeed';

const EXPORT_DATASETS = [
  'villages',
  'farmers',
  'fields',
  'bookings',
  'invoices',
  'payments',
  'expenses',
  'machines',
];

export function DashboardPage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const [period, setPeriod] = useState<'today' | 'week' | 'season'>('today');
  const [focusVillageId, setFocusVillageId] = useState<string | null>(null);
  const [locationKindFilter, setLocationKindFilter] = useState<FleetLocationKind | null>(null);
  const [sortBy, setSortBy] = useState<'revenue' | 'hours' | 'utilisation_pct'>('revenue');

  const agriOverviewQ = useQuery({
    queryKey: ['agripulse', 'overview'],
    queryFn: () => request<AgriPulseOverviewResponse>('/agripulse/overview'),
  });
  const [shareOpen, setShareOpen] = useState(false);
  const [sharedLink, setSharedLink] = useState<SharedReport | null>(null);

  const summaryQ = useQuery({
    queryKey: ['dashboard-summary', period],
    queryFn: () => request<DashboardSummary>(`/dashboard/summary?period=${period}`),
  });

  const machinesQ = useQuery({
    queryKey: ['dashboard-machines'],
    queryFn: () => request<MachineMetric[]>('/dashboard/machines'),
  });

  const duesQ = useQuery({
    queryKey: ['dashboard-dues-village'],
    queryFn: () => request<VillageDuesRow[]>('/dashboard/dues-by-village'),
  });

  const fleetGeoQ = useQuery({
    queryKey: ['geo-fleet'],
    queryFn: () => request<GeoFleetResponse>('/geo/fleet'),
    staleTime: 30_000,
  });

  const todayBookingsQ = useQuery({
    queryKey: ['bookings-today'],
    queryFn: () => request<Paginated<Booking>>(`/bookings?from=${todayIST()}&to=${todayIST()}&limit=10`),
  });

  const shareMut = useMutation({
    mutationFn: () =>
      mutate<SharedReport>('/reports/share', 'POST', { scope: 'summary', expires_in_hours: 72 }),
    onSuccess: (data) => {
      setSharedLink(data);
      setShareOpen(true);
      toast.success(t('dashboard.shareReportSuccess'));
    },
    onError: () => toast.error('Could not create share link'),
  });

  const handleExport = async (dataset: string) => {
    try {
      const blob = await request<Blob>(`/exports/${dataset}.csv`, { responseType: 'blob' });
      downloadBlob(blob, `dharti-${dataset}.csv`);
      toast.success(`Exported ${dataset}.csv`);
    } catch {
      toast.error(`Export failed for ${dataset}`);
    }
  };

  const sortedMachines = useMemo(() => {
    const rows = [...(machinesQ.data ?? [])];
    rows.sort((a, b) => {
      if (sortBy === 'revenue') return Number(b.revenue) - Number(a.revenue);
      if (sortBy === 'hours') return Number(b.hours) - Number(a.hours);
      return b.utilisation_pct - a.utilisation_pct;
    });
    return rows;
  }, [machinesQ.data, sortBy]);

  const duesChartData = useMemo(
    () =>
      (duesQ.data ?? []).slice(0, 8).map((r) => ({
        village_id: r.village_id,
        name: r.village_name,
        dues: Number(r.dues_total),
      })),
    [duesQ.data],
  );

  const fleetRingData = useMemo(() => {
    const counts = fleetGeoQ.data?.summary.by_location_kind ?? {};
    const defs: Array<{ key: FleetLocationKind; label: string; color: string }> = [
      { key: 'in_inventory', label: 'In Yard', color: '#6b7280' },
      { key: 'deployed', label: 'Deployed', color: '#2d6a4f' },
      { key: 'on_job', label: 'On Job', color: '#d97706' },
      { key: 'broken', label: 'Broken', color: '#b84a39' },
      { key: 'in_service', label: 'In Service', color: '#2563eb' },
    ];
    return defs.map((d) => ({ ...d, value: counts[d.key] ?? 0 })).filter((d) => d.value > 0);
  }, [fleetGeoQ.data]);

  const summary = summaryQ.data;
  const totalBookings = summary
    ? Object.values(summary.bookings_by_status).reduce((a, b) => a + b, 0)
    : 0;

  const fullShareUrl = sharedLink
    ? `${window.location.origin}/r/${sharedLink.token}`
    : '';

  return (
    <div className="space-y-6">
      <PageHeader
        title={t('dashboard.title')}
        subtitle="Indore Operations · Live fleet, demand & collections"
        actions={
          <>
            <SegmentedControl
              ariaLabel="Reporting period"
              value={period}
              onChange={setPeriod}
              options={[
                { value: 'today', label: t('dashboard.period.today') },
                { value: 'week', label: t('dashboard.period.week') },
                { value: 'season', label: t('dashboard.period.season') },
              ]}
            />
            <Button
              variant="flat"
              size="sm"
              className="gap-1.5"
              onClick={() => shareMut.mutate()}
              disabled={shareMut.isPending}
            >
              <Share2 className="h-4 w-4 text-primary" />
              {t('dashboard.shareReport')}
            </Button>
            <DropdownMenu>
              <DropdownMenuTrigger asChild>
                <Button variant="flat" size="sm" className="gap-1.5">
                  <Download className="h-4 w-4 text-primary" />
                  {t('common.export')}
                </Button>
              </DropdownMenuTrigger>
              <DropdownMenuContent align="end">
                {EXPORT_DATASETS.map((ds) => (
                  <DropdownMenuItem key={ds} onClick={() => void handleExport(ds)} className="capitalize">
                    {ds}.csv
                  </DropdownMenuItem>
                ))}
              </DropdownMenuContent>
            </DropdownMenu>
            <Button variant="primary" size="sm" className="gap-1.5" onClick={() => navigate('/bookings/new')}>
              <CalendarPlus className="h-4 w-4" />
              {t('dashboard.quickActions.newBooking')}
            </Button>
          </>
        }
      />

      {/* Quick Actions Bar */}
      <div className="flex flex-wrap gap-2">
        <Button variant="flat" size="sm" className="gap-1.5" onClick={() => navigate('/inbox')}>
          <PhoneIncoming className="h-4 w-4 text-info" />
          {t('dashboard.quickActions.logCall')}
        </Button>
        <Button variant="flat" size="sm" className="gap-1.5" onClick={() => navigate('/tools')}>
          <Wrench className="h-4 w-4 text-warning" />
          {t('dashboard.quickActions.toolCheckout')}
        </Button>
        <Button variant="flat" size="sm" className="gap-1.5" onClick={() => navigate('/dues')}>
          <IndianRupee className="h-4 w-4 text-success" />
          {t('dashboard.quickActions.recordPayment')}
        </Button>
      </div>

      {/* KPI Tiles */}
      {summaryQ.isError ? (
        <ErrorState onRetry={() => void summaryQ.refetch()} />
      ) : summaryQ.isLoading || !summary ? (
        <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-5 gap-4">
          {Array.from({ length: 5 }).map((_, i) => (
            <Skeleton key={i} className="h-28 rounded-[22px]" />
          ))}
        </div>
      ) : (
        <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-5 gap-4">
          <StatTile
            label={t('dashboard.kpis.income')}
            value={formatINRCompact(summary.income)}
            subtext={formatINR(summary.income)}
            icon={<TrendingUp className="h-5 w-5" />}
            tone="success"
            onClick={() => navigate('/billing')}
          />
          <StatTile
            label={t('dashboard.kpis.dues')}
            value={formatINRCompact(summary.outstanding_dues)}
            subtext={formatINR(summary.outstanding_dues)}
            icon={<IndianRupee className="h-5 w-5" />}
            tone="warning"
            onClick={() => navigate('/dues')}
          />
          <StatTile
            label={t('dashboard.kpis.bookings')}
            value={totalBookings}
            subtext={`${summary.bookings_by_status.requested} req · ${summary.bookings_by_status.scheduled} sched`}
            icon={<CalendarPlus className="h-5 w-5" />}
            tone="info"
            onClick={() => navigate('/bookings')}
          />
          <StatTile
            label={t('dashboard.kpis.utilisation')}
            value={`${summary.utilisation_pct}%`}
            subtext={`${t('dashboard.kpis.busiest')}: ${summary.busiest_machine?.code ?? '—'}`}
            icon={<Tractor className="h-5 w-5" />}
            tone="primary"
            onClick={() => navigate('/fleet/machines')}
          />
          <StatTile
            label={t('dashboard.kpis.idlest')}
            value={summary.idlest_machine?.code ?? '—'}
            subtext={`${summary.idlest_machine?.hours ?? '0'} h`}
            tone="default"
            onClick={() => navigate('/fleet/machines')}
          />
        </div>
      )}

      {/* Hero Map Card + Alerts Panel */}
      <div className="grid grid-cols-1 xl:grid-cols-3 gap-6">
        <Card variant="flat" className="xl:col-span-2 rounded-[24px] p-4 space-y-3 border border-border/60">
          <div className="flex items-center justify-between gap-2 px-1">
            <div>
              <h2 className="text-lg font-bold text-foreground">{t('dashboard.heroMapTitle')}</h2>
              <p className="text-xs text-muted-foreground">
                Click any village knob to inspect demand, dues, route or reachability
              </p>
            </div>
            <Button variant="flat" size="sm" className="gap-1.5" onClick={() => navigate('/map')}>
              <Maximize2 className="h-4 w-4 text-primary" />
              {t('dashboard.expandMap')}
            </Button>
          </div>
          <Suspense fallback={<Skeleton className="h-[440px] w-full rounded-3xl" />}>
            <GeoMap
              height={440}
              focusVillageId={focusVillageId}
              locationKindFilter={locationKindFilter}
              compact
            />
          </Suspense>
          {duesChartData.length > 0 && (
            <div className="flex flex-wrap items-center gap-1.5 px-1 pt-1">
              {duesChartData.map((row) => (
                <button
                  key={row.village_id}
                  type="button"
                  onClick={() =>
                    setFocusVillageId((prev) => (prev === row.village_id ? null : row.village_id))
                  }
                  className={`rounded-full border px-2.5 py-1 text-[11px] font-semibold transition-colors ${
                    focusVillageId === row.village_id
                      ? 'border-primary bg-primary text-primary-foreground'
                      : 'border-border bg-background/70 text-foreground hover:bg-muted'
                  }`}
                >
                  {row.name} · {formatINRCompact(row.dues)}
                </button>
              ))}
            </div>
          )}
        </Card>

        <div className="space-y-6 flex flex-col">
          {/* Fleet at a glance ring chart */}
          <Card variant="flat" className="rounded-[24px] border border-border/60">
            <CardHeader className="pb-2">
              <div className="flex items-center justify-between gap-2">
                <CardTitle className="text-lg">Fleet at a glance</CardTitle>
                {locationKindFilter && (
                  <Button
                    variant="ghost"
                    size="sm"
                    className="h-6 px-2 text-[11px]"
                    onClick={() => setLocationKindFilter(null)}
                  >
                    Clear filter
                  </Button>
                )}
              </div>
              <p className="text-xs text-muted-foreground">
                Click a segment to filter machines on the map
              </p>
            </CardHeader>
            <CardContent className="space-y-3">
              <div className="h-[160px]">
                <ResponsiveContainer width="100%" height="100%">
                  <PieChart>
                    <Pie
                      data={fleetRingData}
                      dataKey="value"
                      nameKey="label"
                      innerRadius={44}
                      outerRadius={68}
                      paddingAngle={3}
                      onClick={(entry: { key?: FleetLocationKind }) => {
                        if (!entry?.key) return;
                        setLocationKindFilter((prev) => (prev === entry.key ? null : entry.key!));
                      }}
                      cursor="pointer"
                    >
                      {fleetRingData.map((entry) => (
                        <Cell
                          key={entry.key}
                          fill={entry.color}
                          opacity={locationKindFilter && locationKindFilter !== entry.key ? 0.35 : 1}
                        />
                      ))}
                    </Pie>
                    <RechartsTooltip />
                  </PieChart>
                </ResponsiveContainer>
              </div>
              <div className="flex flex-wrap gap-1.5">
                {fleetRingData.map((seg) => (
                  <button
                    key={seg.key}
                    type="button"
                    onClick={() =>
                      setLocationKindFilter((prev) => (prev === seg.key ? null : seg.key))
                    }
                    className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[11px] font-semibold transition-colors ${
                      locationKindFilter === seg.key
                        ? 'border-foreground bg-foreground text-background'
                        : 'border-border bg-background/70 text-foreground hover:bg-muted'
                    }`}
                  >
                    <span
                      className="h-2 w-2 rounded-full"
                      style={{ backgroundColor: seg.color }}
                    />
                    {seg.label}: {seg.value}
                  </button>
                ))}
              </div>
            </CardContent>
          </Card>

          <Card variant="flat" className="rounded-[24px] border border-border/60 flex flex-col flex-1">
          <CardHeader className="pb-3">
            <CardTitle className="flex items-center gap-2 text-lg">
              <AlertTriangle className="h-5 w-5 text-warning" />
              {t('dashboard.alertsTitle')}
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-2.5 flex-1">
            {[
              { label: t('dashboard.alerts.serviceDue'), count: summary?.alerts.service_due ?? 0, to: '/fleet/machines', tone: 'text-destructive bg-destructive/10' },
              { label: t('dashboard.alerts.overdueTools'), count: summary?.alerts.overdue_tools ?? 0, to: '/tools', tone: 'text-destructive bg-destructive/10' },
              { label: t('dashboard.alerts.overduePayments'), count: summary?.alerts.overdue_payments ?? 0, to: '/dues', tone: 'text-warning-dark dark:text-warning-light bg-warning/15' },
              { label: t('dashboard.alerts.inboundOpen'), count: summary?.alerts.open_inbound ?? 0, to: '/inbox', tone: 'text-info bg-info/12' },
              { label: t('dashboard.alerts.openBreakdowns'), count: summary?.alerts.open_breakdowns ?? 0, to: '/fleet/breakdowns', tone: 'text-destructive bg-destructive/10' },
            ].map((alert) => (
              <button
                key={alert.label}
                type="button"
                onClick={() => navigate(alert.to)}
                className="flex w-full items-center justify-between gap-3 rounded-2xl border border-border/70 bg-background/60 px-4 py-3 text-left transition-all hover:bg-muted"
              >
                <span className="text-sm font-semibold text-foreground">{alert.label}</span>
                <span className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-bold tabular-nums ${alert.tone}`}>
                  {alert.count}
                  <ExternalLink className="h-3 w-3" />
                </span>
              </button>
            ))}
          </CardContent>
        </Card>
        </div>
      </div>

      {/* AgriPulse Rain Watch Card */}
      {agriOverviewQ.data && (
        <Card variant="flat" className="rounded-[24px] border border-border/60 p-5 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <CloudRain className="h-5 w-5 text-primary" />
              <h2 className="text-lg font-bold text-foreground">Rain watch (AgriPulse)</h2>
              <DataSourceChip source={agriOverviewQ.data.data_source} showAttribution={false} />
            </div>
            <div className="flex items-center gap-2">
              {agriOverviewQ.data.open_triggers > 0 && (
                <span className="rounded-full bg-warning/20 px-2.5 py-0.5 text-xs font-bold text-warning-dark dark:text-warning-light">
                  {agriOverviewQ.data.open_triggers} open trigger(s)
                </span>
              )}
              <Button variant="flat" size="sm" onClick={() => navigate('/agripulse')}>
                Open AgriPulse →
              </Button>
            </div>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            {[...agriOverviewQ.data.villages]
              .sort((a, b) => Number(b.pct) - Number(a.pct))
              .slice(0, 3)
              .map((v) => {
                const pct = computeGaugePercent(v.cumulative_mm, v.threshold_mm);
                return (
                  <button
                    key={v.village_id}
                    type="button"
                    onClick={() => navigate('/agripulse')}
                    className="rounded-2xl border border-border/70 bg-background/70 p-3 text-left hover:bg-muted transition-colors space-y-1.5"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-bold text-sm">{v.name}</span>
                      <StatusBadge status={v.status} />
                    </div>
                    <Progress value={pct} aria-label={`${v.name} rainfall progress`} className="h-2" />
                    <div className="flex items-center justify-between text-[11px] text-muted-foreground tabular-nums">
                      <span>{v.cumulative_mm} / {v.threshold_mm} mm</span>
                      <span className="font-bold text-foreground">{pct}%</span>
                    </div>
                  </button>
                );
              })}
          </div>
        </Card>
      )}

      {/* Evidence Integrity Widget (FieldProof) & Live Activity */}
      <div className="grid grid-cols-1 xl:grid-cols-2 gap-6 items-start">
        <EvidenceIntegrityWidget />
        <LiveActivityFeed compact />
      </div>

      {/* Today's Schedule Strip */}
      <Card variant="flat" className="rounded-[24px] border border-border/60 p-5 space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="text-lg font-bold">{t('dashboard.todaySchedule')}</h2>
          <Button variant="ghost" size="sm" onClick={() => navigate('/schedule')}>
            Open Scheduler →
          </Button>
        </div>
        <div className="flex gap-3 overflow-x-auto pb-2">
          {(todayBookingsQ.data?.items ?? []).filter((b) => b.scheduled_start).map((b) => (
            <button
              key={b.id}
              type="button"
              onClick={() => navigate(`/bookings/${b.id}`)}
              className="min-w-[230px] rounded-2xl border border-border bg-background/70 p-3.5 text-left hover:bg-muted transition-colors space-y-1.5"
            >
              <div className="flex items-center justify-between gap-2">
                <span className="text-xs font-bold text-primary tabular-nums">
                  {formatTimeIST(b.scheduled_start)}
                </span>
                <StatusBadge status={b.status} />
              </div>
              <p className="text-sm font-bold truncate">{b.service_name}</p>
              <p className="text-xs text-muted-foreground truncate">
                {b.farmer_name} · {b.village_name}
              </p>
            </button>
          ))}
        </div>
      </Card>

      {/* Dues-by-village Chart & Machine Performance Table */}
      <div className="grid grid-cols-1 xl:grid-cols-5 gap-6">
        <Card variant="flat" className="xl:col-span-2 rounded-[24px] border border-border/60">
          <CardHeader>
            <CardTitle className="text-lg">{t('dashboard.duesByVillage')}</CardTitle>
            <p className="text-xs text-muted-foreground">Click a bar to focus that village on the map</p>
          </CardHeader>
          <CardContent className="h-[310px]">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={duesChartData} layout="vertical" margin={{ left: 10, right: 16 }}>
                <CartesianGrid strokeDasharray="3 3" opacity={0.25} />
                <XAxis type="number" tickFormatter={(v) => `₹${Math.round(v / 1000)}k`} fontSize={11} />
                <YAxis type="category" dataKey="name" width={88} fontSize={11} />
                <RechartsTooltip formatter={(v: number) => formatINR(v)} />
                <Bar
                  dataKey="dues"
                  radius={[0, 8, 8, 0]}
                  cursor="pointer"
                  onClick={(data) => {
                    if (data && data.village_id) {
                      setFocusVillageId(String(data.village_id));
                      window.scrollTo({ top: 180, behavior: 'smooth' });
                    }
                  }}
                >
                  {duesChartData.map((entry) => (
                    <Cell
                      key={entry.village_id}
                      fill={entry.village_id === focusVillageId ? '#b84a39' : '#2d5e3a'}
                    />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>

        <Card variant="flat" className="xl:col-span-3 rounded-[24px] border border-border/60 overflow-hidden">
          <CardHeader className="flex-row items-center justify-between space-y-0">
            <CardTitle className="text-lg">{t('dashboard.machinePerformance')}</CardTitle>
            <div className="flex gap-1">
              {(['revenue', 'hours', 'utilisation_pct'] as const).map((key) => (
                <Button
                  key={key}
                  size="sm"
                  variant={sortBy === key ? 'pressed' : 'ghost'}
                  className="h-7 px-2 text-xs gap-1"
                  onClick={() => setSortBy(key)}
                >
                  <ArrowUpDown className="h-3 w-3" />
                  {key === 'utilisation_pct' ? 'Util' : key}
                </Button>
              ))}
            </div>
          </CardHeader>
          <CardContent className="p-0 overflow-x-auto">
            <Table variant="minimal">
              <TableHeader>
                <TableRow>
                  <TableHead>Machine</TableHead>
                  <TableHead className="text-right">Revenue</TableHead>
                  <TableHead className="text-right">Cost</TableHead>
                  <TableHead className="text-right">Hours</TableHead>
                  <TableHead className="w-36">Utilisation</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {sortedMachines.slice(0, 8).map((m) => (
                  <TableRow
                    key={m.machine_id}
                    variant="clickable"
                    onClick={() => navigate(`/fleet/machines/${m.machine_id}`)}
                  >
                    <TableCell className="font-bold">
                      <div className="flex items-center gap-2">
                        <span>{m.code}</span>
                        <StatusBadge status={m.status} />
                      </div>
                    </TableCell>
                    <TableCell className="text-right tabular-nums font-medium">{formatINR(m.revenue, { stripZeroDecimals: true })}</TableCell>
                    <TableCell className="text-right tabular-nums text-muted-foreground">{formatINR(m.running_cost, { stripZeroDecimals: true })}</TableCell>
                    <TableCell className="text-right tabular-nums">{m.hours} h</TableCell>
                    <TableCell>
                      <div className="flex items-center gap-2">
                        <Progress
                          value={m.utilisation_pct}
                          aria-label={`${m.code} utilisation percentage`}
                          indicatorVariant={m.utilisation_pct > 75 ? 'success' : m.utilisation_pct < 35 ? 'warning' : 'default'}
                          className="h-2"
                        />
                        <span className="text-xs font-semibold tabular-nums w-8 text-right">{m.utilisation_pct}%</span>
                      </div>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </CardContent>
        </Card>
      </div>

      {/* Share Report Dialog */}
      <Dialog open={shareOpen} onOpenChange={setShareOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{t('dashboard.shareReportTitle')}</DialogTitle>
            <DialogDescription>
              {sharedLink
                ? t('publicReport.expiresAt', { date: formatDateTimeIST(sharedLink.expires_at) })
                : ''}
            </DialogDescription>
          </DialogHeader>
          {sharedLink && (
            <div className="space-y-3">
              <div className="flex items-center gap-2">
                <input
                  readOnly
                  value={fullShareUrl}
                  className="h-10 flex-1 rounded-xl bg-input px-3 text-xs font-mono"
                />
                <Button
                  variant="primary"
                  size="sm"
                  className="gap-1.5"
                  onClick={() => {
                    void navigator.clipboard.writeText(fullShareUrl);
                    toast.success(t('common.copied'));
                  }}
                >
                  <Copy className="h-4 w-4" />
                  {t('common.copyLink')}
                </Button>
              </div>
              <Button variant="flat" size="sm" onClick={() => navigate(`/r/${sharedLink.token}`)}>
                Preview public report →
              </Button>
            </div>
          )}
        </DialogContent>
      </Dialog>
    </div>
  );
}
