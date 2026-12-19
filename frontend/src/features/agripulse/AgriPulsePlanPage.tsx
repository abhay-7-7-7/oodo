import { useEffect, useMemo, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { toast } from 'sonner';
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  Clock,
  Info,
  MapPin,
  MessageSquare,
  Printer,
  RefreshCw,
  RotateCcw,
  Save,
  Sparkles,
  Trash2,
  Truck,
  Users,
  Wrench,
  XCircle,
} from 'lucide-react';
import {
  Bar,
  CartesianGrid,
  ComposedChart,
  Legend,
  Line,
  ReferenceArea,
  ResponsiveContainer,
  Tooltip as RechartsTooltip,
  XAxis,
  YAxis,
} from 'recharts';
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
  EmptyState,
  StatusBadge,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
  Textarea,
} from '@/components/ui';
import { TableSkeleton } from '@/components/shared/LayoutHelpers';
import { mutate, request, type Paginated } from '@/lib/api/client';
import type {
  AgriPulseNotifyFarmersResponse,
  AgriPulsePlan,
  AgriPulsePlanPreview,
  AgriPulseRecommendation,
  AgriPulseTrigger,
  FairQueueExplainResponse,
  GeoVillageCollection,
  Service,
} from '@/lib/api/types';
import { formatDateIST, formatDateTimeIST } from '@/lib/dates';
import { formatPoolBottleneckSentence, renormalizeDailyProfile } from '@/lib/agripulse';
import { GeoMap, type SuggestedMoveOverlay } from '@/features/map/components/GeoMap';
import { DataSourceChip, EstimateAssumptionsBadge, SimulatedBanner } from './DataSourceBanner';

interface ApplyAllocationsResult {
  plan_id: number;
  status: string;
  scheduled_count: number;
  skipped_count: number;
  already_scheduled_count: number;
  outcomes: Array<{ booking_id: string; outcome: string; start?: string; reason?: string }>;
}

const DEFAULT_PROFILE = [0.3, 0.3, 0.2, 0.12, 0.08];

function extractNumericInput(inputs: Record<string, unknown>, key: string, fallback: number): number {
  const raw = inputs[key];
  if (typeof raw === 'number' && Number.isFinite(raw)) return raw;
  const n = Number(raw);
  return Number.isFinite(n) && n > 0 ? n : fallback;
}

function extractProfileInput(inputs: Record<string, unknown>): number[] {
  const raw = inputs.daily_profile;
  if (Array.isArray(raw) && raw.length >= 2) {
    const nums = raw.slice(0, 5).map((x) => Number(x) || 0);
    while (nums.length < 5) nums.push(0);
    return renormalizeDailyProfile(nums);
  }
  return DEFAULT_PROFILE;
}

function getRecIcon(type: string) {
  switch (type) {
    case 'MOVE_MACHINE':
      return <Truck className="h-4 w-4 text-primary" />;
    case 'PRE_SEASON_SERVICE':
    case 'BRING_BACK_MACHINE':
    case 'SPARES_LOW':
      return <Wrench className="h-4 w-4 text-warning" />;
    case 'OPERATOR_COVER':
    case 'EXTEND_SHIFT':
      return <Users className="h-4 w-4 text-info" />;
    case 'FARMER_OUTREACH':
      return <MessageSquare className="h-4 w-4 text-success" />;
    default:
      return <Sparkles className="h-4 w-4 text-primary" />;
  }
}

function describeConsequence(rec: AgriPulseRecommendation): string {
  const p = rec.params ?? {};
  if (rec.type === 'MOVE_MACHINE') {
    const code = String(p.machine_code ?? 'machine');
    const fromName = String(p.from_village_name ?? 'current location');
    const toName = String(p.to_village_name ?? 'target village');
    return `Moves ${code} from ${fromName} to ${toName} and writes an audit log entry.`;
  }
  return `${rec.rationale} (${rec.impact})`;
}

export function AgriPulsePlanPage() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const qc = useQueryClient();
  const { t } = useTranslation();

  const plansListQ = useQuery({
    queryKey: ['agripulse', 'plans'],
    queryFn: () => request<Paginated<AgriPulsePlan>>('/agripulse/plans'),
  });

  const activePlanId = id ? Number(id) : plansListQ.data?.items[0]?.id;

  const planQ = useQuery({
    queryKey: ['agripulse', 'plan', activePlanId],
    queryFn: () => request<AgriPulsePlan>(`/agripulse/plans/${activePlanId}`),
    enabled: Boolean(activePlanId),
  });

  const triggersQ = useQuery({
    queryKey: ['agripulse', 'triggers'],
    queryFn: () => request<Paginated<AgriPulseTrigger>>('/agripulse/triggers?limit=50'),
  });

  const servicesQ = useQuery({
    queryKey: ['services'],
    queryFn: () => request<Paginated<Service>>('/services?limit=50'),
  });

  const villagesQ = useQuery({
    queryKey: ['geo', 'villages'],
    queryFn: () => request<GeoVillageCollection>('/geo/villages'),
  });

  // What-If controls state
  const [adoptionRate, setAdoptionRate] = useState(0.6);
  const [dailyProfile, setDailyProfile] = useState<number[]>(DEFAULT_PROFILE);
  const [utilisationFactor, setUtilisationFactor] = useState(0.7);
  const [shiftHours, setShiftHours] = useState(14);
  const [hasWhatIfEdits, setHasWhatIfEdits] = useState(false);
  const [debouncedOverrides, setDebouncedOverrides] = useState<{
    adoption_rate: number;
    daily_profile: number[];
    utilisation_factor: number;
    shift_hours: number;
  } | null>(null);

  const [selectedServiceId, setSelectedServiceId] = useState<string>('');
  const [confirmDiscard, setConfirmDiscard] = useState(false);
  const [applyRecConfirm, setApplyRecConfirm] = useState<AgriPulseRecommendation | null>(null);
  const [dismissRecModal, setDismissRecModal] = useState<AgriPulseRecommendation | null>(null);
  const [dismissReason, setDismissReason] = useState('');
  const [mapMoveModal, setMapMoveModal] = useState<SuggestedMoveOverlay | null>(null);
  const [confirmAllocModal, setConfirmAllocModal] = useState(false);
  const [allocResults, setAllocResults] = useState<ApplyAllocationsResult | null>(null);
  const [explainBookingId, setExplainBookingId] = useState<string | null>(null);
  const [outreachTriggerId, setOutreachTriggerId] = useState<number | null>(null);
  const [outreachPreview, setOutreachPreview] = useState<AgriPulseNotifyFarmersResponse | null>(null);
  const [confirmSendOutreach, setConfirmSendOutreach] = useState(false);

  const plan = planQ.data;

  // Sync What-If sliders when switching to a plan
  useEffect(() => {
    if (!plan) return;
    const inp = plan.inputs ?? {};
    setAdoptionRate(extractNumericInput(inp, 'adoption_rate', 0.6));
    setDailyProfile(extractProfileInput(inp));
    setUtilisationFactor(extractNumericInput(inp, 'utilisation_factor', 0.7));
    setShiftHours(extractNumericInput(inp, 'shift_hours', 14));
    setHasWhatIfEdits(false);
    setDebouncedOverrides(null);
    setAllocResults(null);
    setOutreachPreview(null);
    setOutreachTriggerId(plan.trigger_ids[0] ?? triggersQ.data?.items?.[0]?.id ?? 1);
  }, [plan, triggersQ.data]);

  // 400ms debounced preview query trigger
  useEffect(() => {
    if (!hasWhatIfEdits) return;
    const timer = setTimeout(() => {
      setDebouncedOverrides({
        adoption_rate: adoptionRate,
        daily_profile: dailyProfile,
        utilisation_factor: utilisationFactor,
        shift_hours: shiftHours,
      });
    }, 400);
    return () => clearTimeout(timer);
  }, [adoptionRate, dailyProfile, hasWhatIfEdits, shiftHours, utilisationFactor]);

  const previewQ = useQuery({
    queryKey: ['agripulse', 'plan-preview', activePlanId, debouncedOverrides],
    queryFn: () =>
      mutate<AgriPulsePlanPreview>('/agripulse/plans/preview', 'POST', {
        trigger_ids: plan?.trigger_ids ?? [],
        window_start: plan?.window_start,
        window_end: plan?.window_end,
        overrides: debouncedOverrides ?? undefined,
      }),
    enabled: Boolean(hasWhatIfEdits && debouncedOverrides && plan),
  });

  const explainQ = useQuery({
    queryKey: ['fairqueue', 'explain', explainBookingId],
    queryFn: () => request<FairQueueExplainResponse>(`/fairqueue/bookings/${explainBookingId}/explain`),
    enabled: Boolean(explainBookingId),
  });

  const invalidatePlanData = () => {
    qc.invalidateQueries({ queryKey: ['agripulse'] });
    qc.invalidateQueries({ queryKey: ['geo'] });
    qc.invalidateQueries({ queryKey: ['bookings'] });
  };

  const createFromTriggersMut = useMutation({
    mutationFn: () => {
      const openIds = (triggersQ.data?.items ?? [])
        .filter((tr) => tr.status === 'open')
        .map((tr) => tr.id);
      return mutate<AgriPulsePlan>('/agripulse/plans', 'POST', { trigger_ids: openIds });
    },
    onSuccess: (created) => {
      toast.success(`Created plan #${created.id}`);
      invalidatePlanData();
      navigate(`/agripulse/plans/${created.id}`);
    },
  });

  const savePreviewAsPlanMut = useMutation({
    mutationFn: () =>
      mutate<AgriPulsePlan>('/agripulse/plans', 'POST', {
        trigger_ids: plan?.trigger_ids ?? [],
        window_start: plan?.window_start,
        window_end: plan?.window_end,
        overrides: {
          adoption_rate: adoptionRate,
          daily_profile: dailyProfile,
          utilisation_factor: utilisationFactor,
          shift_hours: shiftHours,
        },
      }),
    onSuccess: (created) => {
      toast.success(`Saved What-If preview as Plan #${created.id}`);
      setHasWhatIfEdits(false);
      setDebouncedOverrides(null);
      invalidatePlanData();
      navigate(`/agripulse/plans/${created.id}`);
    },
  });

  const approveMut = useMutation({
    mutationFn: () => mutate<AgriPulsePlan>(`/agripulse/plans/${activePlanId}/approve`, 'POST', {}),
    onSuccess: () => {
      toast.success('Plan approved. You can now apply proposed allocations.');
      invalidatePlanData();
    },
  });

  const discardMut = useMutation({
    mutationFn: () => mutate<AgriPulsePlan>(`/agripulse/plans/${activePlanId}/discard`, 'POST', {}),
    onSuccess: () => {
      toast.success('Plan discarded');
      setConfirmDiscard(false);
      invalidatePlanData();
    },
  });

  const applyRecMut = useMutation({
    mutationFn: (rid: string) =>
      mutate<AgriPulsePlan>(`/agripulse/plans/${activePlanId}/recommendations/${rid}/apply`, 'POST', {}),
    onSuccess: () => {
      toast.success('Recommendation applied');
      setApplyRecConfirm(null);
      invalidatePlanData();
    },
  });

  const dismissRecMut = useMutation({
    mutationFn: (vars: { rid: string; reason: string }) =>
      mutate<AgriPulsePlan>(`/agripulse/plans/${activePlanId}/recommendations/${vars.rid}/dismiss`, 'POST', {
        reason: vars.reason,
      }),
    onSuccess: () => {
      toast.success('Recommendation dismissed');
      setDismissRecModal(null);
      setDismissReason('');
      invalidatePlanData();
    },
  });

  const applyAllocMut = useMutation({
    mutationFn: () =>
      mutate<ApplyAllocationsResult>(`/agripulse/plans/${activePlanId}/apply-allocations`, 'POST', {}),
    onSuccess: (res) => {
      setAllocResults(res);
      setConfirmAllocModal(false);
      toast.success(`Scheduled ${res.scheduled_count} booking(s)`);
      invalidatePlanData();
    },
    onError: (err: Error) => {
      toast.error(err.message || 'Approve plan before applying allocations');
    },
  });

  const outreachMut = useMutation({
    mutationFn: (vars: { triggerId: number; dryRun: boolean }) =>
      mutate<AgriPulseNotifyFarmersResponse>(
        `/agripulse/triggers/${vars.triggerId}/notify-farmers`,
        'POST',
        { dry_run: vars.dryRun },
      ),
    onSuccess: (res) => {
      setOutreachPreview(res);
      if (!res.dry_run) {
        setConfirmSendOutreach(false);
        toast.success(`Sent alerts to ${res.total_recipients} farmer(s)`);
      }
    },
  });

  const villageNames = useMemo(() => {
    const map = new Map<string, string>();
    for (const f of villagesQ.data?.features ?? []) {
      map.set(f.properties.id, f.properties.name);
    }
    return map;
  }, [villagesQ.data?.features]);

  const activeData = hasWhatIfEdits && previewQ.data ? previewQ.data : plan;

  const capacityDays = useMemo(() => activeData?.capacity?.days ?? [], [activeData?.capacity?.days]);
  const serviceOptions = useMemo(() => {
    const ids = new Map<string, string>();
    for (const d of capacityDays) {
      ids.set(d.service_id, d.service_name);
    }
    if (ids.size === 0) {
      for (const s of servicesQ.data?.items ?? []) {
        if (['seed_drill', 'combine_harvester', 'straw_reaper'].includes(s.code)) {
          ids.set(s.id, s.name);
        }
      }
    }
    return Array.from(ids.entries()).map(([sid, sname]) => ({ id: sid, name: sname }));
  }, [capacityDays, servicesQ.data?.items]);

  const effectiveServiceId = selectedServiceId || serviceOptions[0]?.id || '';
  const effectiveServiceName =
    serviceOptions.find((s) => s.id === effectiveServiceId)?.name ?? 'Seed Drill';

  // Merge daily demand across triggers with daily remaining capacity for chart + accessible table
  const chartRows = useMemo(() => {
    if (!activeData) return [];
    const perTrigger = (activeData.demand?.per_trigger ?? []) as Array<{
      service_id?: string;
      daily?: Array<{
        day: string;
        known_acres: number;
        expected_additional_acres: number;
        total_demand_acres: number;
      }>;
    }>;
    const capForService = capacityDays.filter(
      (c) => !effectiveServiceId || c.service_id === effectiveServiceId,
    );
    const daysSet = new Set<string>(capForService.map((c) => c.day));
    for (const pt of perTrigger) {
      for (const d of pt.daily ?? []) daysSet.add(d.day);
    }
    const sortedDays = Array.from(daysSet).sort();
    return sortedDays.map((day) => {
      let known = 0;
      let expectedAdd = 0;
      for (const pt of perTrigger) {
        if (effectiveServiceId && pt.service_id && pt.service_id !== effectiveServiceId) continue;
        const match = (pt.daily ?? []).find((x) => x.day === day);
        if (match) {
          known += Number(match.known_acres || 0);
          expectedAdd += Number(match.expected_additional_acres || 0);
        }
      }
      const capDay = capForService.find((c) => c.day === day);
      const remCap = Number(capDay?.remaining_capacity_acres ?? 0);
      const totalDemand = Number((known + expectedAdd).toFixed(2));
      const shortage = Math.max(0, Number((totalDemand - remCap).toFixed(2)));
      return {
        day,
        dayLabel: day.slice(5),
        known_acres: Number(known.toFixed(2)),
        expected_additional_acres: Number(expectedAdd.toFixed(2)),
        total_demand_acres: totalDemand,
        remaining_capacity_acres: remCap,
        shortage_acres: shortage,
      };
    });
  }, [activeData, capacityDays, effectiveServiceId]);

  const shortageWindows = useMemo(
    () => chartRows.filter((r) => r.shortage_acres > 0),
    [chartRows],
  );

  const bottleneckSample = useMemo(
    () =>
      capacityDays.find((c) => !effectiveServiceId || c.service_id === effectiveServiceId) ??
      capacityDays[0],
    [capacityDays, effectiveServiceId],
  );

  const dataSource = String(
    previewQ.data?.data_source ?? plan?.inputs?.data_source ?? 'simulated',
  );

  if (plansListQ.isLoading || (activePlanId && planQ.isLoading)) {
    return <TableSkeleton rows={6} />;
  }

  if (!plan) {
    return (
      <div className="space-y-4">
        <SimulatedBanner source={dataSource} />
        <Card variant="flat" className="rounded-[24px] p-6 border border-border/60">
          <EmptyState
            icon={<Sparkles className="h-8 w-8 text-primary" />}
            title="No AgriPulse capacity plan yet"
            description="Generate a draft plan from open rainfall or calendar triggers to model demand vs fleet capacity."
            action={
              <div className="flex gap-2">
                <Button
                  variant="primary"
                  disabled={createFromTriggersMut.isPending}
                  onClick={() => createFromTriggersMut.mutate()}
                >
                  Create plan from triggers
                </Button>
                <Button variant="flat" onClick={() => navigate('/agripulse')}>
                  Back to Command Center
                </Button>
              </div>
            }
          />
        </Card>
      </div>
    );
  }

  const steps = ['draft', 'approved', 'applied'];
  const currentStepIdx = steps.indexOf(plan.status);

  return (
    <div className="space-y-5 pb-10">
      <SimulatedBanner source={dataSource} />

      {/* Top Plan Selector Bar (if multiple plans exist) */}
      <div className="flex flex-wrap items-center justify-between gap-2 print:hidden">
        <div className="flex flex-wrap items-center gap-2">
          <Link to="/agripulse" className="text-xs font-semibold text-primary hover:underline">
            ← {t('agripulse.title', 'AgriPulse Command')}
          </Link>
          {(plansListQ.data?.items?.length ?? 0) > 1 && (
            <select
              aria-label="Select AgriPulse plan"
              value={String(plan.id)}
              onChange={(e) => navigate(`/agripulse/plans/${e.target.value}`)}
              className="h-9 rounded-xl bg-input px-3 text-xs font-semibold"
            >
              {plansListQ.data!.items.map((p) => (
                <option key={p.id} value={String(p.id)}>
                  Plan #{p.id} ({p.window_start} → {p.window_end}) · {p.status}
                </option>
              ))}
            </select>
          )}
        </div>
        <Button
          size="sm"
          variant="flat"
          disabled={createFromTriggersMut.isPending}
          onClick={() => createFromTriggersMut.mutate()}
        >
          + New Plan
        </Button>
      </div>

      {/* Header & Stepper */}
      <Card variant="flat" className="rounded-[24px] p-5 border border-border/60">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="space-y-2">
            <div className="flex flex-wrap items-center gap-2">
              <h1 className="font-display text-2xl font-bold text-foreground">
                AgriPulse Plan #{plan.id}
              </h1>
              <StatusBadge status={plan.status} />
              <DataSourceChip source={dataSource} />
              <EstimateAssumptionsBadge
                assumptions={{
                  adoption_rate: adoptionRate,
                  utilisation_factor: utilisationFactor,
                  shift_hours: shiftHours,
                }}
              />
            </div>
            <p className="text-xs text-muted-foreground">
              Window: <strong className="text-foreground">{formatDateIST(plan.window_start)} → {formatDateIST(plan.window_end)}</strong> · Triggers:{' '}
              {plan.trigger_ids.length > 0 ? plan.trigger_ids.map((tid) => `#${tid}`).join(', ') : 'Manual / Ad-hoc'}
            </p>
            {/* Status Stepper */}
            {plan.status !== 'discarded' && (
              <div className="flex items-center gap-2 pt-1 text-xs">
                {steps.map((st, idx) => {
                  const done = idx <= currentStepIdx;
                  return (
                    <div key={st} className="flex items-center gap-2">
                      <span
                        className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 font-semibold capitalize ${
                          done
                            ? 'bg-primary/15 text-primary'
                            : 'bg-muted text-muted-foreground'
                        }`}
                      >
                        {done && <CheckCircle2 className="h-3 w-3" />}
                        {st}
                      </span>
                      {idx < steps.length - 1 && <ArrowRight className="h-3.5 w-3.5 text-muted-foreground" />}
                    </div>
                  );
                })}
              </div>
            )}
          </div>

          <div className="flex flex-wrap items-center gap-2 print:hidden">
            {plan.status === 'draft' && (
              <Button
                variant="primary"
                size="sm"
                disabled={approveMut.isPending}
                onClick={() => approveMut.mutate()}
              >
                <CheckCircle2 className="h-4 w-4 mr-1" />
                Approve Plan
              </Button>
            )}
            {(plan.status === 'draft' || plan.status === 'approved') && (
              <Button
                variant="flat"
                size="sm"
                className="text-destructive"
                onClick={() => setConfirmDiscard(true)}
              >
                <Trash2 className="h-4 w-4 mr-1" />
                Discard
              </Button>
            )}
            <Button variant="flat" size="sm" onClick={() => window.print()}>
              <Printer className="h-4 w-4 mr-1" />
              Print
            </Button>
          </div>
        </div>
      </Card>

      {/* Preview Not Saved Ribbon */}
      {hasWhatIfEdits && (
        <div
          role="status"
          className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-info/40 bg-info/10 px-4 py-2.5 text-xs print:hidden"
        >
          <div className="flex items-center gap-2 font-semibold text-foreground">
            <Sparkles className="h-4 w-4 text-info" />
            <span>Preview (not saved) — Chart, bottleneck &amp; recommendations reflect live What-If assumptions.</span>
          </div>
          <div className="flex items-center gap-2">
            <Button
              size="sm"
              variant="primary"
              disabled={savePreviewAsPlanMut.isPending}
              onClick={() => savePreviewAsPlanMut.mutate()}
            >
              <Save className="h-3.5 w-3.5 mr-1" />
              Save as plan
            </Button>
            <Button
              size="sm"
              variant="flat"
              onClick={() => {
                const inp = plan.inputs ?? {};
                setAdoptionRate(extractNumericInput(inp, 'adoption_rate', 0.6));
                setDailyProfile(extractProfileInput(inp));
                setUtilisationFactor(extractNumericInput(inp, 'utilisation_factor', 0.7));
                setShiftHours(extractNumericInput(inp, 'shift_hours', 14));
                setHasWhatIfEdits(false);
                setDebouncedOverrides(null);
              }}
            >
              <RotateCcw className="h-3.5 w-3.5 mr-1" />
              Reset to defaults
            </Button>
          </div>
        </div>
      )}

      {/* Main Analytics Grid: Demand vs Capacity Chart + What-If Panel */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-5">
        {/* Left 8 cols: Chart + Accessible Table + Bottleneck Card */}
        <div className="xl:col-span-8 space-y-5">
          <Card variant="flat" className="rounded-[24px] border border-border/60">
            <CardHeader className="pb-2 flex-row flex-wrap items-center justify-between gap-2 space-y-0">
              <div className="flex items-center gap-2">
                <CardTitle className="text-base">
                  Demand vs Capacity (Estimate)
                </CardTitle>
                {shortageWindows.length > 0 && (
                  <Badge variant="destructive">
                    <AlertTriangle className="h-3 w-3 mr-1" />
                    {shortageWindows.length} shortage day(s)
                  </Badge>
                )}
              </div>
              {serviceOptions.length > 0 && (
                <select
                  aria-label="Service selector"
                  value={effectiveServiceId}
                  onChange={(e) => setSelectedServiceId(e.target.value)}
                  className="h-8 rounded-xl bg-input px-2.5 text-xs font-semibold"
                >
                  {serviceOptions.map((s) => (
                    <option key={s.id} value={s.id}>
                      {s.name}
                    </option>
                  ))}
                </select>
              )}
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="h-[280px] w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <ComposedChart data={chartRows} margin={{ top: 10, right: 14, left: 0, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="rgba(128,128,128,0.2)" />
                    <XAxis dataKey="dayLabel" tick={{ fontSize: 11 }} />
                    <YAxis tick={{ fontSize: 11 }} unit=" ac" />
                    <RechartsTooltip
                      formatter={(val: unknown, name: string) => [`${val} ac`, name]}
                    />
                    <Legend wrapperStyle={{ fontSize: 11 }} />
                    {shortageWindows.map((sw) => (
                      <ReferenceArea
                        key={`sh-${sw.dayLabel}`}
                        x1={sw.dayLabel}
                        x2={sw.dayLabel}
                        fill="#b84a39"
                        fillOpacity={0.14}
                        label={{
                          value: `-${sw.shortage_acres}ac`,
                          position: 'top',
                          fill: '#b84a39',
                          fontSize: 10,
                        }}
                      />
                    ))}
                    <Bar dataKey="known_acres" stackId="demand" name="Known booked (ac)" fill="#2d5e3a" radius={[0, 0, 0, 0]} />
                    <Bar dataKey="expected_additional_acres" stackId="demand" name="Expected additional (Estimate)" fill="#3b7ea1" radius={[6, 6, 0, 0]} />
                    <Line
                      type="monotone"
                      dataKey="remaining_capacity_acres"
                      name="Remaining capacity (ac)"
                      stroke="#c47e18"
                      strokeWidth={3}
                      dot={{ r: 4 }}
                    />
                  </ComposedChart>
                </ResponsiveContainer>
              </div>

              {/* Accessible Data Table Equivalent */}
              <div className="overflow-x-auto">
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>Date</TableHead>
                      <TableHead className="text-right">Known (ac)</TableHead>
                      <TableHead className="text-right">Expected Add (ac)</TableHead>
                      <TableHead className="text-right">Remaining Cap (ac)</TableHead>
                      <TableHead className="text-right">Shortage</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {chartRows.map((row) => (
                      <TableRow key={row.day}>
                        <TableCell className="font-medium tabular-nums">{row.day}</TableCell>
                        <TableCell className="text-right tabular-nums">{row.known_acres}</TableCell>
                        <TableCell className="text-right tabular-nums">{row.expected_additional_acres}</TableCell>
                        <TableCell className="text-right tabular-nums">{row.remaining_capacity_acres}</TableCell>
                        <TableCell className="text-right tabular-nums">
                          {row.shortage_acres > 0 ? (
                            <span className="font-bold text-destructive">-{row.shortage_acres} ac</span>
                          ) : (
                            <span className="text-success">OK</span>
                          )}
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </div>
            </CardContent>
          </Card>

          {/* Bottleneck Pool Card */}
          {bottleneckSample && (
            <Card variant="flat" className="rounded-[24px] border border-border/60">
              <CardHeader className="pb-2">
                <CardTitle className="text-base flex items-center gap-2">
                  <Info className="h-4 w-4 text-primary" />
                  Capacity Bottleneck Analysis
                </CardTitle>
              </CardHeader>
              <CardContent className="space-y-3 text-xs">
                <p className="text-sm font-semibold text-foreground">
                  {formatPoolBottleneckSentence(
                    effectiveServiceName,
                    bottleneckSample.bottleneck_pool,
                    bottleneckSample.pool_sizes ?? {},
                  )}
                </p>
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                  {Object.entries(bottleneckSample.pool_sizes ?? {}).map(([poolKey, count]) => {
                    const isBinding = poolKey === bottleneckSample.bottleneck_pool;
                    return (
                      <div
                        key={poolKey}
                        className={`rounded-2xl border p-3 ${
                          isBinding
                            ? 'border-warning bg-warning/10'
                            : 'border-border/70 bg-muted/30'
                        }`}
                      >
                        <div className="flex items-center justify-between gap-1">
                          <span className="capitalize text-muted-foreground font-semibold">{poolKey.replace('_', ' ')}</span>
                          {isBinding && <Badge variant="warning">Binding</Badge>}
                        </div>
                        <p className="text-xl font-bold tabular-nums mt-1">{count}</p>
                      </div>
                    );
                  })}
                  <div className="rounded-2xl border border-border/70 bg-muted/30 p-3">
                    <span className="text-muted-foreground font-semibold">Deployable Units</span>
                    <p className="text-xl font-bold tabular-nums mt-1">{bottleneckSample.units}</p>
                  </div>
                </div>
              </CardContent>
            </Card>
          )}
        </div>

        {/* Right 4 cols: What-If Assumptions Panel */}
        <Card variant="flat" className="xl:col-span-4 rounded-[24px] border border-border/60 h-fit print:hidden">
          <CardHeader className="pb-2">
            <CardTitle className="text-base flex items-center justify-between gap-2">
              <span>What-If Simulator</span>
              {previewQ.isFetching && <RefreshCw className="h-3.5 w-3.5 animate-spin text-primary" />}
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-4 text-xs">
            {/* Adoption rate */}
            <div className="space-y-1.5">
              <div className="flex items-center justify-between gap-2">
                <label htmlFor="whatif-adoption" className="font-semibold flex items-center gap-1.5">
                  Adoption rate
                  <Badge variant="warning">Assumption</Badge>
                </label>
                <span className="font-bold tabular-nums">{Math.round(adoptionRate * 100)}%</span>
              </div>
              <input
                id="whatif-adoption"
                type="range"
                min={0.1}
                max={1}
                step={0.05}
                value={adoptionRate}
                onChange={(e) => {
                  setAdoptionRate(Number(e.target.value));
                  setHasWhatIfEdits(true);
                }}
                className="w-full accent-[hsl(var(--primary))]"
              />
              <p className="text-[11px] text-muted-foreground">
                Share of eligible unbooked crop acres expected to request service after trigger.
              </p>
            </div>

            {/* Utilisation factor */}
            <div className="space-y-1.5">
              <div className="flex items-center justify-between gap-2">
                <label htmlFor="whatif-util" className="font-semibold flex items-center gap-1.5">
                  Utilisation factor
                  <Badge variant="warning">Assumption</Badge>
                </label>
                <span className="font-bold tabular-nums">{Math.round(utilisationFactor * 100)}%</span>
              </div>
              <input
                id="whatif-util"
                type="range"
                min={0.3}
                max={1}
                step={0.05}
                value={utilisationFactor}
                onChange={(e) => {
                  setUtilisationFactor(Number(e.target.value));
                  setHasWhatIfEdits(true);
                }}
                className="w-full accent-[hsl(var(--primary))]"
              />
              <p className="text-[11px] text-muted-foreground">
                Productive field share of operator shift (accounts for loading &amp; turnarounds).
              </p>
            </div>

            {/* Shift hours */}
            <div className="space-y-1.5">
              <div className="flex items-center justify-between gap-2">
                <label htmlFor="whatif-shift" className="font-semibold flex items-center gap-1.5">
                  Shift hours / day
                  <Badge variant="warning">Assumption</Badge>
                </label>
                <span className="font-bold tabular-nums">{shiftHours} h</span>
              </div>
              <input
                id="whatif-shift"
                type="range"
                min={6}
                max={18}
                step={1}
                value={shiftHours}
                onChange={(e) => {
                  setShiftHours(Number(e.target.value));
                  setHasWhatIfEdits(true);
                }}
                className="w-full accent-[hsl(var(--primary))]"
              />
            </div>

            {/* 5-day Daily Profile Sliders */}
            <div className="space-y-2 pt-2 border-t border-border/60">
              <div className="flex items-center justify-between">
                <span className="font-semibold flex items-center gap-1.5">
                  Daily arrival profile (100%)
                  <Badge variant="warning">Assumption</Badge>
                </span>
                <span className="tabular-nums text-[11px] text-muted-foreground">
                  Sum: {Math.round(dailyProfile.reduce((a, b) => a + b, 0) * 100)}%
                </span>
              </div>
              {dailyProfile.map((val, idx) => (
                <div key={idx} className="flex items-center gap-2">
                  <span className="w-12 text-[11px] font-medium text-muted-foreground">Day +{idx}</span>
                  <input
                    aria-label={`Daily profile day ${idx + 1}`}
                    type="range"
                    min={0}
                    max={0.8}
                    step={0.02}
                    value={val}
                    onChange={(e) => {
                      const next = [...dailyProfile];
                      next[idx] = Number(e.target.value);
                      setDailyProfile(renormalizeDailyProfile(next, idx));
                      setHasWhatIfEdits(true);
                    }}
                    className="flex-1 accent-[hsl(var(--primary))]"
                  />
                  <span className="w-10 text-right font-bold tabular-nums">{Math.round(val * 100)}%</span>
                </div>
              ))}
            </div>
          </CardContent>
        </Card>
      </div>

      {/* Recommendations Section */}
      <Card variant="flat" className="rounded-[24px] border border-border/60">
        <CardHeader className="pb-2">
          <CardTitle className="text-base">
            Actionable Recommendations ({(activeData?.recommendations ?? []).length})
          </CardTitle>
        </CardHeader>
        <CardContent>
          {(activeData?.recommendations ?? []).length === 0 ? (
            <p className="text-xs text-muted-foreground py-4">No corrective actions needed under current inputs.</p>
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              {(activeData?.recommendations ?? []).map((rec) => {
                const isMove = rec.type === 'MOVE_MACHINE';
                const p = rec.params ?? {};
                const canShowMap = Boolean(isMove && p.from_village_id && p.to_village_id);
                return (
                  <div
                    key={rec.id}
                    className={`rounded-2xl border p-3.5 space-y-2 text-xs ${
                      rec.status === 'applied'
                        ? 'border-success/40 bg-success/5'
                        : rec.status === 'dismissed'
                        ? 'border-border/50 bg-muted/20 opacity-75'
                        : 'border-border/80 bg-card'
                    }`}
                  >
                    <div className="flex items-start justify-between gap-2">
                      <div className="flex items-center gap-2 font-bold text-sm text-foreground">
                        {getRecIcon(rec.type)}
                        <span>{rec.title}</span>
                      </div>
                      <StatusBadge status={rec.status} />
                    </div>
                    <p className="text-muted-foreground">{rec.rationale}</p>
                    <p className="font-semibold text-primary">Impact: {rec.impact}</p>

                    {rec.status === 'applied' && (
                      <p className="text-[11px] text-success font-medium flex items-center gap-1">
                        <CheckCircle2 className="h-3.5 w-3.5" />
                        Applied by {rec.acted_by ?? 'staff'}
                        {rec.acted_at ? ` at ${formatDateTimeIST(rec.acted_at)}` : ''}
                      </p>
                    )}

                    {rec.status === 'dismissed' && rec.dismiss_reason && (
                      <p className="text-[11px] text-muted-foreground flex items-center gap-1">
                        <XCircle className="h-3.5 w-3.5" />
                        Dismissed: {rec.dismiss_reason}
                      </p>
                    )}

                    {rec.status === 'proposed' && !hasWhatIfEdits && (
                      <div className="flex flex-wrap gap-1.5 pt-1 print:hidden">
                        <Button
                          size="sm"
                          variant="primary"
                          className="h-7 px-2.5 text-[11px]"
                          onClick={() => setApplyRecConfirm(rec)}
                        >
                          Apply
                        </Button>
                        <Button
                          size="sm"
                          variant="flat"
                          className="h-7 px-2.5 text-[11px]"
                          onClick={() => setDismissRecModal(rec)}
                        >
                          Dismiss
                        </Button>
                        {canShowMap && (
                          <Button
                            size="sm"
                            variant="flat"
                            className="h-7 px-2.5 text-[11px]"
                            onClick={() =>
                              setMapMoveModal({
                                recommendationId: rec.id,
                                title: rec.title,
                                rationale: rec.rationale,
                                fromVillageId: String(p.from_village_id),
                                toVillageId: String(p.to_village_id),
                                machineId: String(p.machine_id ?? ''),
                                machineCode: String(p.machine_code ?? 'Machine'),
                                toVillageName: String(p.to_village_name ?? ''),
                                status: rec.status as 'proposed' | 'applied' | 'dismissed',
                              })
                            }
                          >
                            <MapPin className="h-3 w-3 mr-1" />
                            Show on map
                          </Button>
                        )}
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          )}
        </CardContent>
      </Card>

      {/* Proposed Allocations + Farmer Outreach Grid */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-5">
        {/* Proposed Allocations */}
        <Card variant="flat" className="xl:col-span-7 rounded-[24px] border border-border/60">
          <CardHeader className="pb-2 flex-row flex-wrap items-center justify-between gap-2 space-y-0">
            <CardTitle className="text-base">
              Proposed FairQueue Allocations ({(activeData?.proposed_allocations ?? []).length})
            </CardTitle>
            <Button
              size="sm"
              variant="primary"
              className="print:hidden"
              disabled={(activeData?.proposed_allocations ?? []).length === 0 || hasWhatIfEdits}
              onClick={() => setConfirmAllocModal(true)}
            >
              Apply allocations
            </Button>
          </CardHeader>
          <CardContent className="space-y-3">
            {(activeData?.proposed_allocations ?? []).length === 0 ? (
              <p className="text-xs text-muted-foreground py-3">
                No pending bookings queued for this service window.
              </p>
            ) : (
              <div className="overflow-x-auto">
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>Rank</TableHead>
                      <TableHead>Booking</TableHead>
                      <TableHead>Village</TableHead>
                      <TableHead>Date</TableHead>
                      <TableHead className="text-right">Area</TableHead>
                      <TableHead className="text-right">Score</TableHead>
                      <TableHead />
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {(activeData?.proposed_allocations ?? []).map((a) => (
                      <TableRow key={a.booking_id}>
                        <TableCell>
                          <Badge variant="primary">#{a.fairqueue_rank}</Badge>
                        </TableCell>
                        <TableCell className="font-mono text-xs">{a.booking_id.slice(0, 8)}</TableCell>
                        <TableCell>{(a.village_id && villageNames.get(a.village_id)) || a.village_id || '—'}</TableCell>
                        <TableCell className="tabular-nums">{a.requested_date}</TableCell>
                        <TableCell className="text-right tabular-nums">{a.area_acres} ac</TableCell>
                        <TableCell className="text-right tabular-nums font-semibold">
                          {Number(a.fairqueue_score).toFixed(2)}
                        </TableCell>
                        <TableCell className="text-right print:hidden">
                          <Button
                            size="sm"
                            variant="flat"
                            className="h-7 px-2 text-[11px]"
                            onClick={() => setExplainBookingId(a.booking_id)}
                          >
                            Why this order?
                          </Button>
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </div>
            )}

            {allocResults && (
              <div className="rounded-2xl border border-border bg-muted/40 p-3 text-xs space-y-1.5">
                <p className="font-bold">
                  Allocation run result: {allocResults.scheduled_count} scheduled, {allocResults.already_scheduled_count} already scheduled, {allocResults.skipped_count} skipped
                </p>
                {allocResults.outcomes.map((o) => (
                  <div key={o.booking_id} className="flex items-center justify-between gap-2">
                    <span className="font-mono">{o.booking_id.slice(0, 8)}</span>
                    <StatusBadge status={o.outcome} />
                  </div>
                ))}
              </div>
            )}
          </CardContent>
        </Card>

        {/* Farmer Outreach Card */}
        <Card variant="flat" className="xl:col-span-5 rounded-[24px] border border-border/60 print:hidden">
          <CardHeader className="pb-2">
            <CardTitle className="text-base flex items-center gap-2">
              <MessageSquare className="h-4 w-4 text-primary" />
              Farmer Outreach (Hindi SMS / WhatsApp)
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-3 text-xs">
            <div className="flex flex-wrap items-center gap-2">
              <select
                aria-label="Trigger for outreach"
                value={String(outreachTriggerId ?? '')}
                onChange={(e) => {
                  setOutreachTriggerId(Number(e.target.value));
                  setOutreachPreview(null);
                }}
                className="h-9 flex-1 rounded-xl bg-input px-2.5 text-xs font-semibold"
              >
                {(triggersQ.data?.items ?? []).map((tr) => (
                  <option key={tr.id} value={String(tr.id)}>
                    Trigger #{tr.id}: {tr.village_name ?? tr.village_id} ({tr.kind})
                  </option>
                ))}
                {(triggersQ.data?.items ?? []).length === 0 && (
                  <option value="1">Default Trigger #1</option>
                )}
              </select>
              <Button
                size="sm"
                variant="flat"
                disabled={outreachMut.isPending}
                onClick={() =>
                  outreachMut.mutate({ triggerId: outreachTriggerId ?? 1, dryRun: true })
                }
              >
                Preview messages
              </Button>
            </div>

            {outreachPreview && (
              <div className="space-y-2.5 rounded-2xl border border-border/70 bg-muted/30 p-3">
                <div className="flex items-center justify-between">
                  <span className="font-bold">
                    {outreachPreview.total_recipients} eligible farmer(s)
                  </span>
                  {outreachPreview.skipped_cooldown > 0 && (
                    <Badge variant="warning">
                      <Clock className="h-3 w-3 mr-1" />
                      {outreachPreview.skipped_cooldown} in 24h cooldown
                    </Badge>
                  )}
                </div>

                {Object.keys(outreachPreview.by_village).length > 0 && (
                  <div className="flex flex-wrap gap-1.5">
                    {Object.entries(outreachPreview.by_village).map(([vName, count]) => (
                      <Badge key={vName} variant="secondary">
                        {vName}: {count}
                      </Badge>
                    ))}
                  </div>
                )}

                {outreachPreview.sample_messages.length > 0 && (
                  <div className="rounded-xl bg-card p-2.5 border border-border/60 space-y-1">
                    <span className="text-[10px] font-bold uppercase text-muted-foreground block">
                      Sample Hindi Message
                    </span>
                    <p className="text-foreground leading-relaxed">
                      {outreachPreview.sample_messages[0]}
                    </p>
                  </div>
                )}

                {outreachPreview.dry_run && outreachPreview.total_recipients > 0 && (
                  <Button
                    size="sm"
                    variant="primary"
                    className="w-full"
                    onClick={() => setConfirmSendOutreach(true)}
                  >
                    Send to {outreachPreview.total_recipients} farmers
                  </Button>
                )}

                {outreachPreview.total_recipients === 0 && outreachPreview.skipped_cooldown > 0 && (
                  <p className="text-[11px] text-warning-dark dark:text-warning-light font-semibold">
                    All eligible farmers were recently notified (24h notify cooldown active).
                  </p>
                )}
              </div>
            )}
          </CardContent>
        </Card>
      </div>

      {/* Discard Confirmation Dialog */}
      <Dialog open={confirmDiscard} onOpenChange={setConfirmDiscard}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Discard Plan #{plan.id}?</DialogTitle>
          </DialogHeader>
          <p className="text-sm text-muted-foreground">
            Discarding stops this draft/approved plan from being applied. Underlying bookings remain unchanged in the queue.
          </p>
          <DialogFooter>
            <Button variant="flat" onClick={() => setConfirmDiscard(false)}>Cancel</Button>
            <Button
              variant="destructive"
              disabled={discardMut.isPending}
              onClick={() => discardMut.mutate()}
            >
              Discard Plan
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {/* Recommendation Apply Dialog */}
      <Dialog open={Boolean(applyRecConfirm)} onOpenChange={(o) => !o && setApplyRecConfirm(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Apply recommendation: {applyRecConfirm?.title}</DialogTitle>
          </DialogHeader>
          <p className="text-sm text-foreground font-medium">
            {applyRecConfirm && describeConsequence(applyRecConfirm)}
          </p>
          <DialogFooter>
            <Button variant="flat" onClick={() => setApplyRecConfirm(null)}>Cancel</Button>
            <Button
              variant="primary"
              disabled={applyRecMut.isPending}
              onClick={() => applyRecConfirm && applyRecMut.mutate(applyRecConfirm.id)}
            >
              Confirm Apply
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {/* Recommendation Dismiss Dialog */}
      <Dialog open={Boolean(dismissRecModal)} onOpenChange={(o) => !o && setDismissRecModal(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Dismiss recommendation</DialogTitle>
          </DialogHeader>
          <Textarea
            value={dismissReason}
            onChange={(e) => setDismissReason(e.target.value)}
            placeholder="Reason for dismissing (min 5 characters)..."
          />
          <DialogFooter>
            <Button variant="flat" onClick={() => setDismissRecModal(null)}>Cancel</Button>
            <Button
              variant="destructive"
              disabled={dismissReason.trim().length < 5 || dismissRecMut.isPending}
              onClick={() =>
                dismissRecModal &&
                dismissRecMut.mutate({ rid: dismissRecModal.id, reason: dismissReason.trim() })
              }
            >
              Confirm Dismiss
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {/* Show Move on Map Dialog */}
      <Dialog open={Boolean(mapMoveModal)} onOpenChange={(o) => !o && setMapMoveModal(null)}>
        <DialogContent className="max-w-3xl">
          <DialogHeader>
            <DialogTitle>{mapMoveModal?.title}</DialogTitle>
          </DialogHeader>
          {mapMoveModal && (
            <GeoMap
              height={360}
              initialLayer="fleet"
              focusVillageId={mapMoveModal.toVillageId}
              suggestedMoves={[mapMoveModal]}
              onApplySuggestedMove={() => {
                applyRecMut.mutate(mapMoveModal.recommendationId);
                setMapMoveModal(null);
              }}
            />
          )}
        </DialogContent>
      </Dialog>

      {/* Apply Allocations Confirm Dialog */}
      <Dialog open={confirmAllocModal} onOpenChange={setConfirmAllocModal}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>
              Schedule {(activeData?.proposed_allocations ?? []).length} proposed booking(s)?
            </DialogTitle>
          </DialogHeader>
          <p className="text-sm text-muted-foreground">
            Each booking will be scheduled in FairQueue order using GeoRoute nearest-feasible allocation and database exclusion locks.
          </p>
          <DialogFooter>
            <Button variant="flat" onClick={() => setConfirmAllocModal(false)}>Cancel</Button>
            <Button
              variant="primary"
              disabled={applyAllocMut.isPending}
              onClick={() => applyAllocMut.mutate()}
            >
              Confirm Schedule
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {/* FairQueue Explain Modal */}
      <Dialog open={Boolean(explainBookingId)} onOpenChange={(o) => !o && setExplainBookingId(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Why this FairQueue order?</DialogTitle>
          </DialogHeader>
          {explainQ.isLoading ? (
            <TableSkeleton rows={3} />
          ) : explainQ.data ? (
            <div className="space-y-3 text-xs">
              <p className="font-semibold text-sm text-foreground">
                Rank #{explainQ.data.entry.rank} · Score {explainQ.data.entry.score.toFixed(3)}
              </p>
              <p className="text-muted-foreground">{explainQ.data.entry.explanation}</p>
              <div className="space-y-1.5">
                {Object.entries(explainQ.data.entry.factors).map(([fk, fv]) => (
                  <div key={fk} className="flex items-center justify-between rounded-xl bg-muted/50 px-3 py-1.5">
                    <span className="font-semibold">{fk}</span>
                    <span className="tabular-nums">
                      norm {fv.normalised.toFixed(2)} × wt {fv.weight.toFixed(2)} = <strong>{fv.contribution.toFixed(3)}</strong>
                    </span>
                  </div>
                ))}
              </div>
            </div>
          ) : (
            <p className="text-xs text-muted-foreground">Explanation unavailable.</p>
          )}
        </DialogContent>
      </Dialog>

      {/* Confirm Send Outreach Dialog */}
      <Dialog open={confirmSendOutreach} onOpenChange={setConfirmSendOutreach}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Send Hindi alerts to {outreachPreview?.total_recipients ?? 0} farmer(s)?</DialogTitle>
          </DialogHeader>
          <p className="text-sm text-muted-foreground">
            Notifications will be logged and a 24-hour cooldown will apply to prevent duplicate messages.
          </p>
          <DialogFooter>
            <Button variant="flat" onClick={() => setConfirmSendOutreach(false)}>Cancel</Button>
            <Button
              variant="primary"
              disabled={outreachMut.isPending}
              onClick={() =>
                outreachMut.mutate({ triggerId: outreachTriggerId ?? 1, dryRun: false })
              }
            >
              Confirm Send
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
