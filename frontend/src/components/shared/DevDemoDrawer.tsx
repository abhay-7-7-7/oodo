import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import {
  CalendarCheck,
  CloudRain,
  FastForward,
  ListPlus,
  Play,
  RotateCcw,
  ShieldAlert,
  Shuffle,
  Sparkles,
  Wrench,
} from 'lucide-react';
import {
  Button,
  DialogDescription,
  DialogHeader,
  DialogTitle,
  Sheet,
  SheetContent,
} from '@/components/ui';
import { mutate, request, type Paginated } from '@/lib/api/client';
import type { AgriPulseTrigger, GeoSettings, HealthResponse, Machine } from '@/lib/api/types';
import { useUiStore } from '@/lib/stores/uiStore';

/**
 * Interactive Demo Control Drawer.
 * Visible ONLY when VITE_DEMO_TOOLS=true AND backend /health reports demo_tools=true.
 */
export function DevDemoDrawer() {
  const qc = useQueryClient();
  const navigate = useNavigate();
  const open = useUiStore((s) => s.devDrawerOpen);
  const setOpen = useUiStore((s) => s.setDevDrawerOpen);

  const clientEnabled = import.meta.env.VITE_DEMO_TOOLS === 'true';
  const healthQ = useQuery({
    queryKey: ['health'],
    queryFn: () => request<HealthResponse>('/health', { skipAuth: true }),
    enabled: clientEnabled,
    staleTime: 60_000,
  });

  const geoSettingsQ = useQuery({
    queryKey: ['geo-settings'],
    queryFn: () => request<GeoSettings>('/geo/settings'),
    enabled: clientEnabled && Boolean(healthQ.data?.demo_tools) && open,
  });

  const [rainVal, setRainVal] = useState<number | null>(null);
  const [lastRecomputeMs, setLastRecomputeMs] = useState<number | null>(null);

  const invalidateAll = () => {
    void qc.invalidateQueries({ queryKey: ['geo-fleet'] });
    void qc.invalidateQueries({ queryKey: ['geo-villages'] });
    void qc.invalidateQueries({ queryKey: ['geo-roads'] });
    void qc.invalidateQueries({ queryKey: ['bookings'] });
    void qc.invalidateQueries({ queryKey: ['bookings-queue'] });
    void qc.invalidateQueries({ queryKey: ['fairqueue-queue'] });
    void qc.invalidateQueries({ queryKey: ['dashboard-summary'] });
    void qc.invalidateQueries({ queryKey: ['machines'] });
    void qc.invalidateQueries({ queryKey: ['geo-settings'] });
    void qc.invalidateQueries({ queryKey: ['agripulse'] });
    void qc.invalidateQueries({ queryKey: ['geo'] });
  };

  const shuffleMut = useMutation({
    mutationFn: () => mutate<{ seed: number; machines_updated: number }>('/geo/fleet/shuffle', 'POST', {}),
    onSuccess: (res) => {
      toast.success(`Fleet shuffled (${res.machines_updated} machines moved, seed ${res.seed})`);
      invalidateAll();
    },
    onError: (err) => toast.error(err instanceof Error ? err.message : 'Shuffle failed'),
  });

  const burstMut = useMutation({
    mutationFn: () => mutate<{ created: number }>('/dev/demo/booking-burst', 'POST', { n: 20 }),
    onSuccess: (res) => {
      toast.success(`Created ${res.created} demo bookings across 7 villages`);
      invalidateAll();
    },
    onError: (err) => toast.error(err instanceof Error ? err.message : 'Booking burst failed'),
  });

  const breakMut = useMutation({
    mutationFn: async () => {
      const list = await request<Paginated<Machine>>('/machines?status=available&limit=25');
      const target = list.items.find((m) => m.type === 'tractor') ?? list.items[0];
      if (!target) throw new Error('No available machine to break');
      await mutate(`/machines/${target.id}/breakdowns`, 'POST', {
        description: 'Demo hydraulic hose leak (simulated)',
      });
      return target.code;
    },
    onSuccess: (code) => {
      toast.warning(`Reported breakdown on ${code}`);
      invalidateAll();
    },
    onError: (err) => toast.error(err instanceof Error ? err.message : 'Breakdown simulation failed'),
  });

  const rainMut = useMutation({
    mutationFn: (multiplier: number) =>
      mutate<GeoSettings>('/geo/settings', 'PUT', { rain_multiplier: multiplier }),
    onSuccess: (res) => {
      setLastRecomputeMs(res.elapsed_ms ?? null);
      toast.success(
        `Rain multiplier set to ${res.rain_multiplier.toFixed(1)}×${
          res.elapsed_ms != null ? ` (matrix rebuilt in ${res.elapsed_ms.toFixed(2)} ms)` : ''
        }`,
      );
      invalidateAll();
    },
    onError: (err) => toast.error(err instanceof Error ? err.message : 'Failed to update rain multiplier'),
  });

  const dailyTasksMut = useMutation({
    mutationFn: () => mutate<Record<string, unknown>>('/admin/run-daily-tasks', 'POST', {}),
    onSuccess: () => {
      toast.success('Daily reminders & alerts generated');
      invalidateAll();
    },
    onError: (err) => toast.error(err instanceof Error ? err.message : 'Daily tasks failed'),
  });

  const allocateMut = useMutation({
    mutationFn: (dryRun: boolean) =>
      mutate<{ dry_run: boolean; results?: Array<{ outcome: string }> }>(
        '/fairqueue/allocate-next',
        'POST',
        { max_bookings: 5, dry_run: dryRun },
      ),
    onSuccess: (res) => {
      const scheduled = (res.results ?? []).filter((r) => r.outcome === 'scheduled').length;
      toast.success(
        res.dry_run
          ? `Dry run complete: ${scheduled} of ${res.results?.length ?? 0} bookings fit`
          : `Allocated ${scheduled} bookings`,
      );
      if (!res.dry_run) invalidateAll();
    },
    onError: (err) => toast.error(err instanceof Error ? err.message : 'Allocate next failed'),
  });

  const tamperMut = useMutation({
    mutationFn: () =>
      mutate<{ job_id: string; broken_at_seq?: number }>('/dev/demo/tamper', 'POST', {}),
    onSuccess: (res) => {
      toast.error(
        `Tampered demo job ${res.job_id} at event #${res.broken_at_seq ?? 2} — opening Evidence tab`,
      );
      void qc.invalidateQueries({ queryKey: ['fieldproof-stats'] });
      void qc.invalidateQueries({ queryKey: ['fieldproof-job', res.job_id] });
      void qc.invalidateQueries({ queryKey: ['jobs'] });
      setOpen(false);
      navigate(`/jobs/${res.job_id}?tab=evidence`);
    },
    onError: (err) => toast.error(err instanceof Error ? err.message : 'Tamper simulation failed'),
  });

  const runMonsoonMut = useMutation({
    mutationFn: async () => {
      await mutate('/agripulse/simulation/start', 'POST', { scenario_id: 1 });
      return mutate<{ new_triggers?: AgriPulseTrigger[]; simulation?: { sim_today?: string } }>(
        '/agripulse/simulation/advance',
        'POST',
        { days: 3 },
      );
    },
    onSuccess: (res) => {
      toast.success(
        `Monsoon scenario running (${res.simulation?.sim_today ?? 'Day 4'}) · ${res.new_triggers?.length ?? 0} trigger(s)`,
      );
      invalidateAll();
    },
    onError: (err) => toast.error(err instanceof Error ? err.message : 'Monsoon start failed'),
  });

  const advanceDayMut = useMutation({
    mutationFn: () =>
      mutate<{ new_triggers?: AgriPulseTrigger[]; simulation?: { sim_today?: string } }>(
        '/agripulse/simulation/advance',
        'POST',
        { days: 1 },
      ),
    onSuccess: (res) => {
      toast.success(
        `Advanced to ${res.simulation?.sim_today ?? 'next day'} (${res.new_triggers?.length ?? 0} new triggers)`,
      );
      invalidateAll();
    },
    onError: (err) => toast.error(err instanceof Error ? err.message : 'Start a simulation first'),
  });

  const generateDemandMut = useMutation({
    mutationFn: async () => {
      const trs = await request<Paginated<AgriPulseTrigger>>('/agripulse/triggers?limit=50');
      const target = (trs.items ?? []).find((x) => x.status === 'open') ?? trs.items?.[0];
      if (!target) throw new Error('No open AgriPulse trigger yet — run Monsoon first');
      return mutate<{ created_bookings: number }>('/agripulse/simulation/generate-demand', 'POST', {
        trigger_id: target.id,
        pct_of_expected: 0.5,
      });
    },
    onSuccess: (res) => {
      toast.success(`Generated ${res.created_bookings} expected bookings from trigger`);
      invalidateAll();
    },
    onError: (err) => toast.error(err instanceof Error ? err.message : 'Generate demand failed'),
  });

  const resetSimMut = useMutation({
    mutationFn: () => mutate('/agripulse/simulation/reset', 'POST', {}),
    onSuccess: () => {
      toast.success('AgriPulse simulation reset');
      invalidateAll();
    },
    onError: (err) => toast.error(err instanceof Error ? err.message : 'Reset simulation failed'),
  });

  useEffect(() => {
    if (!clientEnabled || !healthQ.data?.demo_tools) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (!e.shiftKey || e.key.toLowerCase() !== 'a') return;
      const tag = (e.target as HTMLElement | null)?.tagName;
      if (tag && ['INPUT', 'TEXTAREA', 'SELECT'].includes(tag)) return;
      e.preventDefault();
      advanceDayMut.mutate();
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [advanceDayMut, clientEnabled, healthQ.data?.demo_tools]);

  if (!clientEnabled || !healthQ.data?.demo_tools) return null;

  const sliderValue = rainVal ?? geoSettingsQ.data?.rain_multiplier ?? 1.0;

  return (
    <Sheet open={open} onOpenChange={setOpen}>
      <SheetContent side="right" className="space-y-5 overflow-y-auto">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <Sparkles className="h-4 w-4 text-primary" />
            Demo Controls
          </DialogTitle>
          <DialogDescription>
            Live simulation actions against the active backend (DEMO_TOOLS=true).
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-2.5">
          <Button
            variant="flat"
            className="w-full justify-start gap-2"
            disabled={shuffleMut.isPending}
            onClick={() => shuffleMut.mutate()}
          >
            <Shuffle className="h-4 w-4 text-primary" />
            Shuffle fleet positions
          </Button>
          <Button
            variant="flat"
            className="w-full justify-start gap-2"
            disabled={burstMut.isPending}
            onClick={() => burstMut.mutate()}
          >
            <ListPlus className="h-4 w-4 text-info" />
            Create 20 bookings burst
          </Button>
          <Button
            variant="flat"
            className="w-full justify-start gap-2"
            disabled={breakMut.isPending}
            onClick={() => breakMut.mutate()}
          >
            <Wrench className="h-4 w-4 text-destructive" />
            Break a random machine
          </Button>
          <Button
            variant="flat"
            className="w-full justify-start gap-2"
            disabled={dailyTasksMut.isPending}
            onClick={() => dailyTasksMut.mutate()}
          >
            <CalendarCheck className="h-4 w-4 text-success" />
            Run daily tasks
          </Button>
        </div>

        <div className="rounded-2xl border border-border bg-muted/40 p-3.5 space-y-2">
          <div className="flex items-center justify-between text-xs font-semibold">
            <span className="flex items-center gap-1.5">
              <CloudRain className="h-4 w-4 text-info" />
              Rain multiplier
            </span>
            <span className="tabular-nums">{sliderValue.toFixed(1)}×</span>
          </div>
          <input
            type="range"
            min={1.0}
            max={2.5}
            step={0.1}
            value={sliderValue}
            onChange={(e) => setRainVal(Number(e.target.value))}
            aria-label="Rain multiplier"
            className="w-full accent-primary"
          />
          <div className="flex items-center justify-between gap-2">
            <span className="text-[11px] text-muted-foreground">
              {lastRecomputeMs != null
                ? `Recomputed in ${lastRecomputeMs.toFixed(2)} ms`
                : 'Adjusts road travel times'}
            </span>
            <Button
              size="sm"
              variant="primary"
              className="h-7 px-2.5 text-xs"
              disabled={rainMut.isPending}
              onClick={() => rainMut.mutate(sliderValue)}
            >
              Apply
            </Button>
          </div>
        </div>

        <div className="rounded-2xl border border-border bg-muted/40 p-3.5 space-y-2">
          <p className="text-xs font-semibold">FairQueue Allocate Next (top 5)</p>
          <div className="flex gap-2">
            <Button
              size="sm"
              variant="flat"
              className="flex-1"
              disabled={allocateMut.isPending}
              onClick={() => allocateMut.mutate(true)}
            >
              Dry run
            </Button>
            <Button
              size="sm"
              variant="primary"
              className="flex-1"
              disabled={allocateMut.isPending}
              onClick={() => allocateMut.mutate(false)}
            >
              Confirm
            </Button>
          </div>
        </div>

        <div className="rounded-2xl border border-primary/30 bg-primary/5 p-3.5 space-y-2">
          <div className="flex items-center justify-between text-xs font-semibold">
            <span>AgriPulse Simulation</span>
            <span className="text-[10px] text-muted-foreground">Shortcut: Shift+A</span>
          </div>
          <div className="grid grid-cols-2 gap-2">
            <Button
              size="sm"
              variant="primary"
              className="justify-start gap-1.5 text-xs"
              disabled={runMonsoonMut.isPending}
              onClick={() => runMonsoonMut.mutate()}
            >
              <Play className="h-3.5 w-3.5" />
              Run Monsoon
            </Button>
            <Button
              size="sm"
              variant="flat"
              className="justify-start gap-1.5 text-xs"
              disabled={advanceDayMut.isPending}
              onClick={() => advanceDayMut.mutate()}
            >
              <FastForward className="h-3.5 w-3.5" />
              Advance day
            </Button>
            <Button
              size="sm"
              variant="flat"
              className="justify-start gap-1.5 text-xs"
              disabled={generateDemandMut.isPending}
              onClick={() => generateDemandMut.mutate()}
            >
              <Sparkles className="h-3.5 w-3.5" />
              Gen. demand
            </Button>
            <Button
              size="sm"
              variant="flat"
              className="justify-start gap-1.5 text-xs"
              disabled={resetSimMut.isPending}
              onClick={() => resetSimMut.mutate()}
            >
              <RotateCcw className="h-3.5 w-3.5" />
              Reset sim
            </Button>
          </div>
        </div>

        <div className="rounded-2xl border border-destructive/40 bg-destructive/8 p-3.5 space-y-2">
          <Button
            variant="destructive"
            size="sm"
            className="w-full justify-start gap-2"
            disabled={tamperMut.isPending}
            onClick={() => tamperMut.mutate()}
          >
            <ShieldAlert className="h-4 w-4" />
            Tamper with evidence (demo)
          </Button>
          <p className="text-[11px] text-muted-foreground">
            Creates a throwaway demo job with 4 events and edits event #2 with the trigger temporarily disabled so verify-chain highlights the break.
          </p>
        </div>
      </SheetContent>
    </Sheet>
  );
}
