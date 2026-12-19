import { useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { toast } from 'sonner';
import {
  AlertTriangle,
  CheckCircle2,
  CloudDrizzle,
  CloudLightning,
  CloudOff,
  FastForward,
  Play,
  RefreshCw,
  RotateCcw,
  Sparkles,
  Sun,
} from 'lucide-react';
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  StatTile,
  StatusBadge,
  Textarea,
} from '@/components/ui';
import { mutate, request, type Paginated } from '@/lib/api/client';
import type {
  AgriPulseEvaluateResponse,
  AgriPulseOverviewResponse,
  AgriPulsePlan,
  AgriPulsePlanPreview,
  AgriPulseRainfallSeries,
  AgriPulseScenario,
  AgriPulseTrigger,
} from '@/lib/api/types';
import { computeGaugePercent } from '@/lib/agripulse';
import { GeoMap, type SuggestedMoveOverlay } from '@/features/map/components/GeoMap';
import { PageHeader, TableSkeleton } from '@/components/shared/LayoutHelpers';
import { DataSourceChip, EstimateAssumptionsBadge, SimulatedBanner } from './DataSourceBanner';

function CircularRainGauge({
  cumulative,
  threshold,
  pct,
  status,
}: {
  cumulative: number;
  threshold: number;
  pct: number;
  status: string;
}) {
  const radius = 26;
  const circ = 2 * Math.PI * radius;
  const strokeDashoffset = circ - (Math.min(100, Math.max(0, pct)) / 100) * circ;
  const strokeColor =
    status === 'crossed'
      ? '#1d4ed8'
      : status === 'warning'
        ? '#d97706'
        : status === 'building'
          ? '#0284c7'
          : '#64748b';

  return (
    <div className="relative inline-flex h-16 w-16 items-center justify-center shrink-0">
      <svg className="h-16 w-16 -rotate-90" viewBox="0 0 64 64" aria-hidden="true">
        <circle cx="32" cy="32" r={radius} strokeWidth="6" fill="none" className="stroke-muted" />
        <circle
          cx="32"
          cy="32"
          r={radius}
          strokeWidth="6"
          fill="none"
          stroke={strokeColor}
          strokeDasharray={circ}
          strokeDashoffset={strokeDashoffset}
          strokeLinecap="round"
          className="transition-all duration-500 motion-reduce:transition-none"
        />
      </svg>
      <div className="absolute inset-0 flex flex-col items-center justify-center leading-none">
        <span className="text-xs font-extrabold tabular-nums">{Math.round(pct)}%</span>
        <span className="text-[9px] text-muted-foreground tabular-nums">
          {Math.round(cumulative)}/{Math.round(threshold)}
        </span>
      </div>
    </div>
  );
}

function VillageSparkline({ villageId }: { villageId: string }) {
  const q = useQuery({
    queryKey: ['agripulse-rainfall-mini', villageId],
    queryFn: () =>
      request<AgriPulseRainfallSeries>('/agripulse/rainfall', { query: { village_id: villageId } }),
    staleTime: 10_000,
  });

  const bars = useMemo(() => {
    const obs = (q.data?.observations ?? []).map((o) => ({ mm: Number(o.mm), isFc: false }));
    const fcs = (q.data?.forecasts ?? []).map((f) => ({ mm: Number(f.mm), isFc: true }));
    return [...obs, ...fcs].slice(-12);
  }, [q.data]);

  if (bars.length === 0) {
    return <p className="text-[10px] text-muted-foreground h-6 flex items-center">No rain observations yet</p>;
  }
  const maxMm = Math.max(10, ...bars.map((b) => b.mm));
  return (
    <div className="flex items-end gap-0.5 h-6 pt-1" aria-label="12-day rainfall sparkline">
      {bars.map((b, i) => {
        const hPct = Math.max(12, Math.round((b.mm / maxMm) * 100));
        return (
          <span
            key={i}
            title={`${b.mm} mm${b.isFc ? ' (forecast)' : ''}`}
            className={`flex-1 rounded-t-sm ${
              b.isFc ? 'border border-dashed border-info bg-info/30' : 'bg-primary'
            }`}
            style={{ height: `${hPct}%` }}
          />
        );
      })}
    </div>
  );
}

function statusMeta(status: string) {
  if (status === 'crossed') return { icon: CloudLightning, variant: 'primary' as const, label: 'Crossed' };
  if (status === 'warning') return { icon: AlertTriangle, variant: 'warning' as const, label: 'Warning' };
  if (status === 'building') return { icon: CloudDrizzle, variant: 'secondary' as const, label: 'Building' };
  return { icon: Sun, variant: 'outline' as const, label: 'Dry' };
}

export function AgriPulseCommandPage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const qc = useQueryClient();

  const [scenarioId, setScenarioId] = useState<string>('');
  const [dismissTarget, setDismissTarget] = useState<AgriPulseTrigger | null>(null);
  const [dismissReason, setDismissReason] = useState('');

  const overviewQ = useQuery({
    queryKey: ['agripulse-overview'],
    queryFn: () => request<AgriPulseOverviewResponse>('/agripulse/overview'),
  });
  const scenariosQ = useQuery({
    queryKey: ['agripulse-scenarios'],
    queryFn: () => request<AgriPulseScenario[]>('/agripulse/scenarios'),
  });
  const triggersQ = useQuery({
    queryKey: ['agripulse-triggers'],
    queryFn: () => request<Paginated<AgriPulseTrigger>>('/agripulse/triggers?limit=50'),
  });
  const previewQ = useQuery({
    queryKey: ['agripulse-preview-quick', triggersQ.data?.total ?? 0],
    queryFn: () => mutate<AgriPulsePlanPreview>('/agripulse/plans/preview', 'POST', {}),
  });

  const invalidateAll = () => {
    void qc.invalidateQueries({ queryKey: ['agripulse-overview'] });
    void qc.invalidateQueries({ queryKey: ['agripulse-triggers'] });
    void qc.invalidateQueries({ queryKey: ['agripulse-rainfall-mini'] });
    void qc.invalidateQueries({ queryKey: ['agripulse-preview-quick'] });
    void qc.invalidateQueries({ queryKey: ['geo-villages'] });
    void qc.invalidateQueries({ queryKey: ['geo-fleet'] });
    void qc.invalidateQueries({ queryKey: ['fairqueue-queue'] });
  };

  const activeScenarioId =
    scenarioId || String(overviewQ.data?.simulation.scenario_id ?? scenariosQ.data?.[0]?.id ?? 1);

  const startMut = useMutation({
    mutationFn: () =>
      mutate<AgriPulseEvaluateResponse>('/agripulse/simulation/start', 'POST', {
        scenario_id: Number(activeScenarioId),
      }),
    onSuccess: (res) => {
      toast.success(`Simulation started (${res.evaluated_on})`);
      invalidateAll();
    },
    onError: (err) => toast.error(err instanceof Error ? err.message : 'Start failed'),
  });

  const advanceMut = useMutation({
    mutationFn: (days: number) =>
      mutate<{ simulation: { sim_today?: string }; new_triggers: AgriPulseTrigger[] }>(
        '/agripulse/simulation/advance',
        'POST',
        { days },
      ),
    onSuccess: (res) => {
      toast.success(`Advanced to ${res.simulation.sim_today ?? 'next day'}`);
      if (res.new_triggers.length > 0) {
        const crossed = res.new_triggers.filter((tr) => tr.kind === 'crossed');
        const msg =
          crossed.length > 0
            ? `${crossed[0]!.village_name} crossed threshold! (+${res.new_triggers.length} trigger)`
            : `${res.new_triggers.length} forecast warning trigger(s) raised`;
        toast.warning(msg);
      }
      invalidateAll();
    },
    onError: (err) => toast.error(err instanceof Error ? err.message : 'Advance failed'),
  });

  const resetMut = useMutation({
    mutationFn: () => mutate('/agripulse/simulation/reset', 'POST', {}),
    onSuccess: () => {
      toast.success('Simulation reset');
      invalidateAll();
    },
  });

  const evalMut = useMutation({
    mutationFn: () => mutate<AgriPulseEvaluateResponse>('/agripulse/evaluate', 'POST', {}),
    onSuccess: (res) => {
      toast.success(`Evaluated (${res.new_triggers_count} new triggers)`);
      invalidateAll();
    },
  });

  const syncMut = useMutation({
    mutationFn: () => mutate<{ synced_villages: number }>('/agripulse/rainfall/sync', 'POST', {}),
    onSuccess: (res) => {
      toast.success(`Synced ${res.synced_villages} villages from Open-Meteo`);
      invalidateAll();
    },
  });

  const createPlanMut = useMutation({
    mutationFn: (triggerId?: number) =>
      mutate<AgriPulsePlan>('/agripulse/plans', 'POST', triggerId ? { trigger_ids: [triggerId] } : {}),
    onSuccess: (plan) => {
      toast.success(`Created AgriPulse Plan #${plan.id}`);
      invalidateAll();
      navigate(`/agripulse/plans/${plan.id}`);
    },
  });

  const applyMoveFromMapMut = useMutation({
    mutationFn: (vars: { machineId: string; toVillageId: string; code: string; vName: string }) =>
      mutate(`/machines/${vars.machineId}/location`, 'PUT', {
        village_id: vars.toVillageId,
        note: `AgriPulse pre-position move to ${vars.vName}`,
      }),
    onSuccess: (_res, vars) => {
      toast.success(`Moved ${vars.code} to ${vars.vName}`);
      invalidateAll();
    },
  });

  const suggestedMoves: SuggestedMoveOverlay[] = useMemo(() => {
    const recs = previewQ.data?.recommendations ?? [];
    return recs
      .filter((r) => r.type === 'MOVE_MACHINE' && r.status !== 'applied')
      .map((r) => {
        const p = r.params ?? {};
        const fromId = String(p.from_village_id ?? '');
        const toId = String(p.to_village_id ?? '');
        const mId = String(p.machine_id ?? '');
        const code = String(p.machine_code ?? 'Machine');
        const vName = String(p.to_village_name ?? 'target village');
        return {
          recommendationId: String(r.id),
          title: r.title,
          rationale: r.rationale,
          fromVillageId: fromId,
          toVillageId: toId,
          machineId: mId,
          machineCode: code,
          toVillageName: vName,
          status: r.status as 'proposed' | 'applied' | 'dismissed',
        };
      })
      .filter((m) => m.fromVillageId && m.toVillageId);
  }, [previewQ.data?.recommendations]);

  if (overviewQ.isLoading) return <TableSkeleton rows={6} />;

  const ov = overviewQ.data;
  const sim = ov?.simulation;
  const trList = triggersQ.data?.items ?? [];
  const warningCount = (ov?.villages ?? []).filter((v) => v.status === 'warning').length;
  const shortageDays = (previewQ.data?.shortages ?? []).filter((s) => s.shortage_acres > 0).length;
  const expExtra = previewQ.data?.demand?.total_expected_additional_acres ?? 0;

  return (
    <div className="space-y-5">
      <PageHeader
        title={t('agripulse.title')}
        subtitle={t('agripulse.subtitle')}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            {ov && <DataSourceChip source={ov.data_source} />}
            <EstimateAssumptionsBadge />
          </div>
        }
      />

      {ov && <SimulatedBanner source={ov.data_source} />}

      {/* Controls Status Bar */}
      <Card variant="flat" className="rounded-[24px] p-4 border border-border/60 flex flex-wrap items-center gap-3">
        <select
          aria-label="Rainfall scenario"
          value={activeScenarioId}
          onChange={(e) => setScenarioId(e.target.value)}
          className="h-10 rounded-xl border border-border bg-input px-3 text-xs font-semibold"
        >
          {(scenariosQ.data ?? []).map((sc) => (
            <option key={sc.id} value={String(sc.id)}>
              {sc.name}
            </option>
          ))}
        </select>
        <Button size="sm" variant="primary" className="gap-1.5" disabled={startMut.isPending} onClick={() => startMut.mutate()}>
          <Play className="h-3.5 w-3.5" /> {t('agripulse.startScenario')}
        </Button>
        <Button
          size="sm"
          variant="flat"
          className="gap-1.5"
          disabled={!sim?.active || advanceMut.isPending}
          onClick={() => advanceMut.mutate(1)}
        >
          <FastForward className="h-3.5 w-3.5" /> {t('agripulse.advance1d')}
        </Button>
        <Button
          size="sm"
          variant="flat"
          className="gap-1.5"
          disabled={!sim?.active || advanceMut.isPending}
          onClick={() => advanceMut.mutate(3)}
        >
          <FastForward className="h-3.5 w-3.5" /> {t('agripulse.advance3d')}
        </Button>
        <Button size="sm" variant="outline" className="gap-1.5" disabled={evalMut.isPending} onClick={() => evalMut.mutate()}>
          <Sparkles className="h-3.5 w-3.5 text-primary" /> {t('agripulse.evaluateNow')}
        </Button>
        {ov?.provider === 'open_meteo' && (
          <Button size="sm" variant="outline" className="gap-1.5" disabled={syncMut.isPending} onClick={() => syncMut.mutate()}>
            <RefreshCw className="h-3.5 w-3.5" /> {t('agripulse.syncWeather')}
          </Button>
        )}
        <Button size="sm" variant="ghost" className="gap-1.5" disabled={resetMut.isPending} onClick={() => resetMut.mutate()}>
          <RotateCcw className="h-3.5 w-3.5" /> {t('agripulse.resetSim')}
        </Button>
        <div className="ml-auto flex items-center gap-3 text-xs text-muted-foreground tabular-nums">
          {sim?.active ? (
            <span>
              Sim Date: <strong className="text-foreground">{sim.sim_today}</strong> ({sim.scenario_name})
            </span>
          ) : (
            <span>Season start: {ov?.season_start}</span>
          )}
        </div>
      </Card>

      {/* Quick Stats */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <StatTile label="Open Triggers" value={ov?.open_triggers ?? 0} tone={(ov?.open_triggers ?? 0) > 0 ? 'warning' : 'default'} />
        <StatTile label="Villages in Warning" value={warningCount} tone={warningCount > 0 ? 'warning' : 'default'} />
        <StatTile label="Expected Extra Acres (Est.)" value={`${Number(expExtra).toFixed(1)} ac`} tone="primary" />
        <StatTile label="Projected Shortage Days" value={shortageDays} tone={shortageDays > 0 ? 'destructive' : 'success'} />
      </div>

      {/* 7 Village Rain Gauges */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 xl:grid-cols-7 gap-3">
        {(ov?.villages ?? []).map((v) => {
          const cum = Number(v.cumulative_mm);
          const thr = Number(v.threshold_mm ?? 100);
          const pct = v.pct ?? computeGaugePercent(cum, thr);
          const meta = statusMeta(v.status);
          const Icon = meta.icon;
          return (
            <Card key={v.village_id} variant="flat" className="rounded-[22px] p-3.5 border border-border/60 space-y-2">
              <div className="flex items-start justify-between gap-1">
                <div>
                  <p className="font-extrabold text-sm truncate">{v.name}</p>
                  <p className="text-[11px] text-muted-foreground tabular-nums">Today: {Number(v.today_mm).toFixed(1)} mm</p>
                </div>
                <Badge variant={meta.variant} className="gap-1 text-[10px]">
                  <Icon className="h-3 w-3" />
                  {meta.label}
                </Badge>
              </div>
              <div className="flex items-center gap-2.5">
                <CircularRainGauge cumulative={cum} threshold={thr} pct={pct} status={v.status} />
                <div className="flex-1 min-w-0">
                  <VillageSparkline villageId={v.village_id} />
                </div>
              </div>
              {v.expected_cross_date && v.status === 'warning' && (
                <p className="text-[10px] font-semibold text-warning-dark dark:text-warning-light">
                  Forecast cross: {v.expected_cross_date}
                </p>
              )}
            </Card>
          );
        })}
      </div>

      {/* Map + Trigger Feed */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-5">
        <Card variant="flat" className="xl:col-span-7 rounded-[24px] p-3 border border-border/60">
          <GeoMap
            height={420}
            initialLayer="rain"
            showControls
            suggestedMoves={suggestedMoves}
            onApplySuggestedMove={(move) => {
              if (move.machineId) {
                applyMoveFromMapMut.mutate({
                  machineId: move.machineId,
                  toVillageId: move.toVillageId,
                  code: move.machineCode ?? 'Machine',
                  vName: move.toVillageName ?? 'target village',
                });
              }
            }}
          />
        </Card>

        <Card variant="flat" className="xl:col-span-5 rounded-[24px] border border-border/60 flex flex-col">
          <CardHeader className="pb-2 flex-row items-center justify-between gap-2 space-y-0">
            <CardTitle className="text-base">Demand Triggers ({trList.length})</CardTitle>
            <Button size="sm" variant="primary" disabled={createPlanMut.isPending} onClick={() => createPlanMut.mutate(undefined)}>
              + New Plan
            </Button>
          </CardHeader>
          <CardContent className="space-y-2.5 max-h-[380px] overflow-y-auto">
            {trList.length === 0 ? (
              <div className="text-center py-8 text-xs text-muted-foreground space-y-2">
                <CloudOff className="h-7 w-7 mx-auto opacity-50" />
                <p>No active triggers yet. Start a scenario and advance days.</p>
              </div>
            ) : (
              trList.map((tr) => (
                <div key={tr.id} className="rounded-2xl border border-border/70 bg-muted/30 p-3 space-y-2 text-xs">
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <p className="font-bold text-sm text-foreground">
                        {tr.village_name ?? tr.village_id}:{' '}
                        {tr.kind === 'crossed'
                          ? `Crossed ${tr.threshold_mm} mm on ${tr.detected_on}`
                          : `Forecast warning (est. ${tr.expected_cross_date ?? tr.window_start})`}
                      </p>
                      <p className="text-muted-foreground">
                        {tr.crop ?? 'crop'} · {tr.service_name ?? 'service'} · Window {tr.window_start} → {tr.window_end}
                      </p>
                    </div>
                    <StatusBadge status={tr.status} />
                  </div>
                  <div className="flex flex-wrap items-center gap-2">
                    <DataSourceChip source={tr.data_source} showAttribution={false} />
                    <div className="ml-auto flex gap-1.5">
                      <Button
                        size="sm"
                        variant="primary"
                        className="h-8 px-2.5 text-[11px]"
                        disabled={createPlanMut.isPending}
                        onClick={() => createPlanMut.mutate(tr.id)}
                      >
                        {t('agripulse.createPlan')}
                      </Button>
                      <Button
                        size="sm"
                        variant="ghost"
                        className="h-8 px-2.5 text-[11px]"
                        onClick={() => setDismissTarget(tr)}
                      >
                        {t('agripulse.dismiss')}
                      </Button>
                    </div>
                  </div>
                </div>
              ))
            )}
          </CardContent>
        </Card>
      </div>

      <Dialog open={Boolean(dismissTarget)} onOpenChange={(o) => !o && setDismissTarget(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Dismiss Trigger #{dismissTarget?.id}</DialogTitle>
          </DialogHeader>
          <Textarea
            value={dismissReason}
            onChange={(e) => setDismissReason(e.target.value)}
            placeholder="Reason for dismissing trigger..."
          />
          <DialogFooter>
            <Button variant="outline" onClick={() => setDismissTarget(null)}>Cancel</Button>
            <Button
              variant="primary"
              onClick={() => {
                toast.success(`Trigger #${dismissTarget?.id} dismissed (${dismissReason || 'acknowledged'})`);
                setDismissTarget(null);
                setDismissReason('');
              }}
            >
              <CheckCircle2 className="h-4 w-4 mr-1" /> Confirm
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
