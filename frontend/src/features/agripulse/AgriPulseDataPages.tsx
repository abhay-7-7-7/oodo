import { useMemo, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import {
  CheckCircle2,
  CloudRain,
  Plus,
  RefreshCw,
  Save,
  SlidersHorizontal,
  Sparkles,
} from 'lucide-react';
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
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
  Input,
  StatusBadge,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui';
import { TableSkeleton } from '@/components/shared/LayoutHelpers';
import { mutate, request, type Paginated } from '@/lib/api/client';
import type {
  AgriPulseRule,
  AgriPulseSetting,
  GeoVillageCollection,
  Service,
} from '@/lib/api/types';
import { OPEN_METEO_ATTRIBUTION, renormalizeDailyProfile } from '@/lib/agripulse';
import { DataSourceChip, SimulatedBanner } from './DataSourceBanner';

interface RainfallResponse {
  data_source: string;
  attribution?: string | null;
  stale?: boolean;
  observations: Array<{ id: number; village_id: string; obs_date: string; mm: number | string; source: string }>;
  forecasts: Array<{ id: number; village_id: string; forecast_date: string; mm: number | string; source: string }>;
}

const DEFAULT_PROFILE = [0.3, 0.3, 0.2, 0.12, 0.08];

/* ────────────────────────────────────────────────────────────────────────── */
/* 1. AgriPulse Rules Page (/agripulse/rules)                                */
/* ────────────────────────────────────────────────────────────────────────── */

export function AgriPulseRulesPage() {
  const qc = useQueryClient();
  const [modalOpen, setModalOpen] = useState(false);
  const [editingRule, setEditingRule] = useState<AgriPulseRule | null>(null);

  const [name, setName] = useState('');
  const [ruleType, setRuleType] = useState<'rainfall_cumulative' | 'rainfall_rolling' | 'calendar_window'>(
    'rainfall_cumulative',
  );
  const [crop, setCrop] = useState('soybean');
  const [serviceId, setServiceId] = useState('');
  const [thresholdMm, setThresholdMm] = useState('100');
  const [rollingDays, setRollingDays] = useState('7');
  const [calendarStartMd, setCalendarStartMd] = useState('03-10');
  const [calendarLengthDays, setCalendarLengthDays] = useState('25');
  const [windowDays, setWindowDays] = useState('5');
  const [adoptionRate, setAdoptionRate] = useState('0.60');
  const [profile, setProfile] = useState<number[]>(DEFAULT_PROFILE);
  const [followUpServiceId, setFollowUpServiceId] = useState('');
  const [followUpPct, setFollowUpPct] = useState('0.80');
  const [active, setActive] = useState(true);
  const [auditNote, setAuditNote] = useState('');

  const rulesQ = useQuery({
    queryKey: ['agripulse', 'rules'],
    queryFn: () => request<AgriPulseRule[]>('/agripulse/rules'),
  });

  const servicesQ = useQuery({
    queryKey: ['services'],
    queryFn: () => request<Paginated<Service>>('/services?limit=50'),
  });

  const serviceNameMap = useMemo(() => {
    const m = new Map<string, string>();
    for (const s of servicesQ.data?.items ?? []) m.set(s.id, s.name);
    return m;
  }, [servicesQ.data?.items]);

  const openCreate = () => {
    setEditingRule(null);
    setName('Soybean Monsoon Sowing');
    setRuleType('rainfall_cumulative');
    setCrop('soybean');
    setServiceId(servicesQ.data?.items.find((s) => s.code === 'seed_drill')?.id ?? servicesQ.data?.items[0]?.id ?? '');
    setThresholdMm('100');
    setRollingDays('7');
    setCalendarStartMd('03-10');
    setCalendarLengthDays('25');
    setWindowDays('5');
    setAdoptionRate('0.60');
    setProfile(DEFAULT_PROFILE);
    setFollowUpServiceId('');
    setFollowUpPct('0.80');
    setActive(true);
    setAuditNote('');
    setModalOpen(true);
  };

  const openEdit = (r: AgriPulseRule) => {
    setEditingRule(r);
    setName(r.name);
    setRuleType((r.rule_type as typeof ruleType) ?? 'rainfall_cumulative');
    setCrop(r.crop);
    setServiceId(r.service_id);
    setThresholdMm(String(r.threshold_mm ?? 100));
    setRollingDays(String(r.rolling_days ?? 7));
    setCalendarStartMd(r.calendar_start_md ?? '03-10');
    setCalendarLengthDays(String(r.calendar_length_days ?? 25));
    setWindowDays(String(r.demand_window_days));
    setAdoptionRate(String(r.adoption_rate));
    setProfile(r.daily_profile?.length ? renormalizeDailyProfile(r.daily_profile.slice(0, 5)) : DEFAULT_PROFILE);
    setFollowUpServiceId(r.follow_up_service_id ?? '');
    setFollowUpPct(String(r.follow_up_area_pct ?? '0.80'));
    setActive(r.active);
    setAuditNote('');
    setModalOpen(true);
  };

  const saveMut = useMutation({
    mutationFn: () => {
      const payload = {
        name: name.trim(),
        rule_type: ruleType,
        crop,
        service_id: serviceId,
        threshold_mm: ruleType !== 'calendar_window' ? Number(thresholdMm) : null,
        rolling_days: ruleType === 'rainfall_rolling' ? Number(rollingDays) : null,
        calendar_start_md: ruleType === 'calendar_window' ? calendarStartMd : null,
        calendar_length_days: ruleType === 'calendar_window' ? Number(calendarLengthDays) : null,
        demand_window_days: Number(windowDays) || 5,
        adoption_rate: Number(adoptionRate) || 0.6,
        daily_profile: profile,
        follow_up_service_id: followUpServiceId || null,
        follow_up_area_pct: followUpServiceId ? Number(followUpPct) : null,
        active,
        note: auditNote.trim() || undefined,
      };
      return editingRule
        ? mutate<AgriPulseRule>(`/agripulse/rules/${editingRule.id}`, 'PUT', payload)
        : mutate<AgriPulseRule>('/agripulse/rules', 'POST', payload);
    },
    onSuccess: () => {
      toast.success(editingRule ? 'Rule updated' : 'Rule created');
      setModalOpen(false);
      qc.invalidateQueries({ queryKey: ['agripulse'] });
    },
  });

  if (rulesQ.isLoading) return <TableSkeleton rows={5} />;

  return (
    <div className="space-y-5 pb-10">
      <Card variant="flat" className="rounded-[24px] p-5 border border-border/60">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="font-display text-2xl font-bold text-foreground flex items-center gap-2">
              <Sparkles className="h-6 w-6 text-primary" />
              AgriPulse Trigger Rules
            </h1>
            <p className="text-xs text-muted-foreground mt-0.5">
              Define rainfall thresholds or calendar windows that generate demand triggers and capacity plans.
            </p>
          </div>
          <Button variant="primary" size="sm" onClick={openCreate}>
            <Plus className="h-4 w-4 mr-1" />
            New Rule
          </Button>
        </div>
      </Card>

      <Card variant="flat" className="rounded-[24px] border border-border/60 overflow-hidden">
        <CardContent className="p-0">
          <div className="overflow-x-auto">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Name</TableHead>
                  <TableHead>Type</TableHead>
                  <TableHead>Crop &amp; Service</TableHead>
                  <TableHead>Condition</TableHead>
                  <TableHead className="text-right">Adoption</TableHead>
                  <TableHead>Status</TableHead>
                  <TableHead />
                </TableRow>
              </TableHeader>
              <TableBody>
                {(rulesQ.data ?? []).map((r) => (
                  <TableRow key={r.id}>
                    <TableCell className="font-bold">{r.name}</TableCell>
                    <TableCell>
                      <Badge variant="secondary">{r.rule_type}</Badge>
                    </TableCell>
                    <TableCell className="text-xs">
                      <span className="capitalize font-semibold">{r.crop}</span> →{' '}
                      {serviceNameMap.get(r.service_id) ?? r.service_id}
                    </TableCell>
                    <TableCell className="text-xs tabular-nums">
                      {r.rule_type === 'calendar_window'
                        ? `Starts ${r.calendar_start_md} (${r.calendar_length_days ?? 25}d)`
                        : r.rule_type === 'rainfall_rolling'
                        ? `${r.threshold_mm} mm in ${r.rolling_days ?? 7}d`
                        : `Cumulative ≥ ${r.threshold_mm} mm`}
                    </TableCell>
                    <TableCell className="text-right tabular-nums text-xs">
                      <Badge variant="warning">{Math.round(Number(r.adoption_rate) * 100)}%</Badge>
                    </TableCell>
                    <TableCell>
                      <StatusBadge status={r.active ? 'active' : 'inactive'} />
                    </TableCell>
                    <TableCell className="text-right">
                      <Button size="sm" variant="flat" onClick={() => openEdit(r)}>
                        Edit
                      </Button>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
        </CardContent>
      </Card>

      <Dialog open={modalOpen} onOpenChange={setModalOpen}>
        <DialogContent className="max-w-lg max-h-[90vh] overflow-y-auto">
          <DialogHeader>
            <DialogTitle>{editingRule ? `Edit Rule: ${editingRule.name}` : 'Create AgriPulse Rule'}</DialogTitle>
          </DialogHeader>
          <div className="space-y-3 text-xs">
            <label className="block space-y-1">
              <span className="font-semibold">Rule Name</span>
              <Input value={name} onChange={(e) => setName(e.target.value)} />
            </label>

            <div className="grid grid-cols-2 gap-3">
              <label className="block space-y-1">
                <span className="font-semibold">Rule Type</span>
                <select
                  value={ruleType}
                  onChange={(e) => setRuleType(e.target.value as typeof ruleType)}
                  className="h-10 w-full rounded-xl bg-input px-2.5 text-xs font-semibold"
                >
                  <option value="rainfall_cumulative">rainfall_cumulative</option>
                  <option value="rainfall_rolling">rainfall_rolling</option>
                  <option value="calendar_window">calendar_window</option>
                </select>
              </label>

              <label className="block space-y-1">
                <span className="font-semibold">Crop</span>
                <select
                  value={crop}
                  onChange={(e) => setCrop(e.target.value)}
                  className="h-10 w-full rounded-xl bg-input px-2.5 text-xs font-semibold"
                >
                  <option value="soybean">soybean</option>
                  <option value="wheat">wheat</option>
                  <option value="other">other</option>
                </select>
              </label>
            </div>

            <label className="block space-y-1">
              <span className="font-semibold">Primary Service</span>
              <select
                value={serviceId}
                onChange={(e) => setServiceId(e.target.value)}
                className="h-10 w-full rounded-xl bg-input px-2.5 text-xs font-semibold"
              >
                {(servicesQ.data?.items ?? []).map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.name} ({s.code})
                  </option>
                ))}
              </select>
            </label>

            {ruleType !== 'calendar_window' ? (
              <div className="grid grid-cols-2 gap-3">
                <label className="block space-y-1">
                  <span className="font-semibold">Threshold (mm)</span>
                  <Input type="number" value={thresholdMm} onChange={(e) => setThresholdMm(e.target.value)} />
                </label>
                {ruleType === 'rainfall_rolling' && (
                  <label className="block space-y-1">
                    <span className="font-semibold">Rolling days</span>
                    <Input type="number" value={rollingDays} onChange={(e) => setRollingDays(e.target.value)} />
                  </label>
                )}
              </div>
            ) : (
              <div className="grid grid-cols-2 gap-3">
                <label className="block space-y-1">
                  <span className="font-semibold">Calendar start (MM-DD)</span>
                  <Input value={calendarStartMd} onChange={(e) => setCalendarStartMd(e.target.value)} />
                </label>
                <label className="block space-y-1">
                  <span className="font-semibold">Length (days)</span>
                  <Input type="number" value={calendarLengthDays} onChange={(e) => setCalendarLengthDays(e.target.value)} />
                </label>
              </div>
            )}

            <div className="grid grid-cols-2 gap-3">
              <label className="block space-y-1">
                <span className="font-semibold">Demand window (days)</span>
                <Input type="number" value={windowDays} onChange={(e) => setWindowDays(e.target.value)} />
              </label>
              <label className="block space-y-1">
                <span className="font-semibold flex items-center gap-1">
                  Adoption rate <Badge variant="warning">Assumption</Badge>
                </span>
                <Input type="number" step="0.05" min="0.1" max="1" value={adoptionRate} onChange={(e) => setAdoptionRate(e.target.value)} />
              </label>
            </div>

            <div className="space-y-1.5 rounded-xl bg-muted/40 p-3">
              <div className="flex items-center justify-between">
                <span className="font-semibold flex items-center gap-1">
                  Daily arrival profile <Badge variant="warning">Assumption</Badge>
                </span>
                <span className="tabular-nums text-[11px]">
                  {Math.round(profile.reduce((a, b) => a + b, 0) * 100)}%
                </span>
              </div>
              <div className="grid grid-cols-5 gap-1.5">
                {profile.map((v, i) => (
                  <Input
                    key={i}
                    type="number"
                    step="0.05"
                    min="0"
                    max="1"
                    aria-label={`Rule profile day ${i + 1}`}
                    value={v}
                    onChange={(e) => {
                      const next = [...profile];
                      next[i] = Number(e.target.value) || 0;
                      setProfile(renormalizeDailyProfile(next, i));
                    }}
                  />
                ))}
              </div>
            </div>

            <div className="grid grid-cols-2 gap-3">
              <label className="block space-y-1">
                <span className="font-semibold">Follow-up service (optional)</span>
                <select
                  value={followUpServiceId}
                  onChange={(e) => setFollowUpServiceId(e.target.value)}
                  className="h-10 w-full rounded-xl bg-input px-2.5 text-xs font-semibold"
                >
                  <option value="">None</option>
                  {(servicesQ.data?.items ?? []).map((s) => (
                    <option key={s.id} value={s.id}>
                      {s.name}
                    </option>
                  ))}
                </select>
              </label>
              {followUpServiceId && (
                <label className="block space-y-1">
                  <span className="font-semibold">Follow-up area ratio</span>
                  <Input type="number" step="0.05" value={followUpPct} onChange={(e) => setFollowUpPct(e.target.value)} />
                </label>
              )}
            </div>

            <label className="flex items-center gap-2 font-semibold">
              <input type="checkbox" checked={active} onChange={(e) => setActive(e.target.checked)} />
              Rule active
            </label>

            <label className="block space-y-1">
              <span className="font-semibold">Audit note</span>
              <Input
                value={auditNote}
                onChange={(e) => setAuditNote(e.target.value)}
                placeholder="Reason for creating/updating rule..."
              />
            </label>
          </div>
          <DialogFooter>
            <Button variant="flat" onClick={() => setModalOpen(false)}>Cancel</Button>
            <Button
              variant="primary"
              disabled={!name.trim() || !serviceId || saveMut.isPending}
              onClick={() => saveMut.mutate()}
            >
              <Save className="h-3.5 w-3.5 mr-1" />
              Save Rule
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}

/* ────────────────────────────────────────────────────────────────────────── */
/* 2. AgriPulse Settings Page (/agripulse/settings)                          */
/* ────────────────────────────────────────────────────────────────────────── */

export function AgriPulseSettingsPage() {
  const qc = useQueryClient();
  const [draftValues, setDraftValues] = useState<Record<string, string>>({});

  const settingsQ = useQuery({
    queryKey: ['agripulse', 'settings'],
    queryFn: () => request<AgriPulseSetting[]>('/agripulse/settings'),
  });

  const saveMut = useMutation({
    mutationFn: (values: Record<string, unknown>) =>
      mutate<AgriPulseSetting[]>('/agripulse/settings', 'PUT', { values }),
    onSuccess: () => {
      toast.success('AgriPulse settings updated');
      setDraftValues({});
      qc.invalidateQueries({ queryKey: ['agripulse'] });
    },
  });

  const syncTestMut = useMutation({
    mutationFn: () => mutate<{ synced_villages: number; attribution?: string }>('/agripulse/rainfall/sync', 'POST', {}),
    onSuccess: (res) => {
      toast.success(`Open-Meteo connectivity OK: synced ${res.synced_villages} villages`);
      qc.invalidateQueries({ queryKey: ['agripulse'] });
    },
    onError: (e: Error) => toast.error(e.message || 'Open-Meteo test failed'),
  });

  if (settingsQ.isLoading) return <TableSkeleton rows={6} />;

  const list = settingsQ.data ?? [];
  const providerSetting = list.find((s) => s.key === 'provider');
  const activeProvider = draftValues.provider ?? String(providerSetting?.value ?? 'simulated');

  const handleSave = () => {
    const parsed: Record<string, unknown> = {};
    for (const [k, raw] of Object.entries(draftValues)) {
      if (raw === 'true' || raw === 'false') parsed[k] = raw === 'true';
      else if (raw.startsWith('[')) {
        try {
          parsed[k] = JSON.parse(raw);
        } catch {
          parsed[k] = raw;
        }
      } else if (raw !== '' && !Number.isNaN(Number(raw)) && k !== 'season_start_md') {
        parsed[k] = Number(raw);
      } else {
        parsed[k] = raw;
      }
    }
    saveMut.mutate(parsed);
  };

  return (
    <div className="space-y-5 pb-10">
      <SimulatedBanner source={activeProvider} />

      <Card variant="flat" className="rounded-[24px] p-5 border border-border/60">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="font-display text-2xl font-bold text-foreground flex items-center gap-2">
              <SlidersHorizontal className="h-6 w-6 text-primary" />
              AgriPulse Settings &amp; Assumptions
            </h1>
            <p className="text-xs text-muted-foreground mt-0.5">
              Fields marked with &ldquo;Assumption&rdquo; directly scale estimated demand &amp; capacity outputs.
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <Button
              size="sm"
              variant="flat"
              disabled={syncTestMut.isPending}
              onClick={() => syncTestMut.mutate()}
            >
              <RefreshCw className={`h-3.5 w-3.5 mr-1 ${syncTestMut.isPending ? 'animate-spin' : ''}`} />
              Test Open-Meteo Sync
            </Button>
            <Button
              size="sm"
              variant="primary"
              disabled={Object.keys(draftValues).length === 0 || saveMut.isPending}
              onClick={handleSave}
            >
              <Save className="h-3.5 w-3.5 mr-1" />
              Save Changes
            </Button>
          </div>
        </div>
        <p className="text-[11px] text-muted-foreground mt-2 flex items-center gap-1.5">
          <CheckCircle2 className="h-3.5 w-3.5 text-primary" />
          Open-Meteo Attribution: <strong>{OPEN_METEO_ATTRIBUTION}</strong>
        </p>
      </Card>

      <Card variant="flat" className="rounded-[24px] border border-border/60">
        <CardContent className="p-5 grid grid-cols-1 md:grid-cols-2 gap-4 text-xs">
          {list.map((s) => {
            const currentVal =
              draftValues[s.key] ??
              (typeof s.value === 'object' ? JSON.stringify(s.value) : String(s.value ?? ''));
            return (
              <div key={s.key} className="rounded-2xl border border-border/70 bg-muted/20 p-3.5 space-y-2">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-mono font-bold text-foreground">{s.key}</span>
                  {s.is_assumption && <Badge variant="warning">Assumption</Badge>}
                </div>
                {s.key === 'provider' ? (
                  <select
                    aria-label="Rainfall provider"
                    value={currentVal}
                    onChange={(e) => setDraftValues((prev) => ({ ...prev, [s.key]: e.target.value }))}
                    className="h-10 w-full rounded-xl bg-input px-2.5 text-xs font-semibold"
                  >
                    <option value="simulated">simulated (Scenario clock)</option>
                    <option value="manual">manual (Gauge readings)</option>
                    <option value="open_meteo">open_meteo (Live forecast &amp; archive)</option>
                  </select>
                ) : (
                  <Input
                    value={currentVal}
                    aria-label={s.key}
                    onChange={(e) => setDraftValues((prev) => ({ ...prev, [s.key]: e.target.value }))}
                  />
                )}
              </div>
            );
          })}
        </CardContent>
      </Card>
    </div>
  );
}

/* ────────────────────────────────────────────────────────────────────────── */
/* 3. AgriPulse Rainfall History & Manual Log (/agripulse/rainfall)          */
/* ────────────────────────────────────────────────────────────────────────── */

export function AgriPulseRainfallPage() {
  const qc = useQueryClient();
  const villagesQ = useQuery({
    queryKey: ['geo', 'villages'],
    queryFn: () => request<GeoVillageCollection>('/geo/villages'),
  });

  const nonDepotVillages = useMemo(
    () => (villagesQ.data?.features ?? []).filter((v) => !v.properties.is_depot),
    [villagesQ.data?.features],
  );

  const [selectedVillageId, setSelectedVillageId] = useState<string>('');
  const effectiveVillageId = selectedVillageId || nonDepotVillages[0]?.properties.id || '';

  const [gaugeDate, setGaugeDate] = useState(() => new Date().toISOString().slice(0, 10));
  const [gaugeMm, setGaugeMm] = useState('18.5');

  const rainfallQ = useQuery({
    queryKey: ['agripulse', 'rainfall', effectiveVillageId],
    queryFn: () => request<RainfallResponse>(`/agripulse/rainfall?village_id=${effectiveVillageId}`),
    enabled: Boolean(effectiveVillageId),
  });

  const logGaugeMut = useMutation({
    mutationFn: () =>
      mutate('/agripulse/rainfall', 'POST', {
        village_id: effectiveVillageId,
        date: gaugeDate,
        mm: Number(gaugeMm) || 0,
      }),
    onSuccess: () => {
      toast.success('Gauge rainfall observation logged');
      qc.invalidateQueries({ queryKey: ['agripulse'] });
      qc.invalidateQueries({ queryKey: ['geo'] });
    },
  });

  const syncMut = useMutation({
    mutationFn: () => mutate<{ synced_villages: number }>('/agripulse/rainfall/sync', 'POST', {}),
    onSuccess: (res) => {
      toast.success(`Synced ${res.synced_villages} villages from Open-Meteo`);
      qc.invalidateQueries({ queryKey: ['agripulse'] });
    },
  });

  const chartSeries = useMemo(() => {
    const map = new Map<string, { date: string; observed_mm?: number; forecast_mm?: number }>();
    for (const o of rainfallQ.data?.observations ?? []) {
      map.set(o.obs_date, { date: o.obs_date, observed_mm: Number(o.mm) });
    }
    for (const f of rainfallQ.data?.forecasts ?? []) {
      const existing = map.get(f.forecast_date) ?? { date: f.forecast_date };
      existing.forecast_mm = Number(f.mm);
      map.set(f.forecast_date, existing);
    }
    return Array.from(map.values()).sort((a, b) => a.date.localeCompare(b.date));
  }, [rainfallQ.data]);

  const dataSource = rainfallQ.data?.data_source ?? 'simulated';

  return (
    <div className="space-y-5 pb-10">
      <SimulatedBanner source={dataSource} />

      <Card variant="flat" className="rounded-[24px] p-5 border border-border/60">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="space-y-1">
            <div className="flex flex-wrap items-center gap-2">
              <h1 className="font-display text-2xl font-bold text-foreground flex items-center gap-2">
                <CloudRain className="h-6 w-6 text-primary" />
                Village Rainfall Observations &amp; Forecasts
              </h1>
              <DataSourceChip source={dataSource} showAttribution />
            </div>
            <p className="text-xs text-muted-foreground">
              Solid line shows recorded/simulated daily rainfall; dashed line shows forecast lookahead.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <select
              aria-label="Select village"
              value={effectiveVillageId}
              onChange={(e) => setSelectedVillageId(e.target.value)}
              className="h-9 rounded-xl bg-input px-3 text-xs font-semibold"
            >
              {nonDepotVillages.map((v) => (
                <option key={v.properties.id} value={v.properties.id}>
                  {v.properties.name}
                </option>
              ))}
            </select>
            <Button
              size="sm"
              variant="flat"
              disabled={syncMut.isPending}
              onClick={() => syncMut.mutate()}
            >
              <RefreshCw className={`h-3.5 w-3.5 mr-1 ${syncMut.isPending ? 'animate-spin' : ''}`} />
              Sync Open-Meteo
            </Button>
          </div>
        </div>
      </Card>

      <div className="grid grid-cols-1 xl:grid-cols-12 gap-5">
        {/* Chart */}
        <Card variant="flat" className="xl:col-span-8 rounded-[24px] border border-border/60">
          <CardHeader className="pb-2">
            <CardTitle className="text-base">Daily Rainfall (mm)</CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            {rainfallQ.isLoading ? (
              <TableSkeleton rows={4} />
            ) : (
              <div className="h-[270px] w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={chartSeries} margin={{ top: 10, right: 12, left: 0, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="rgba(128,128,128,0.2)" />
                    <XAxis dataKey="date" tick={{ fontSize: 10 }} />
                    <YAxis tick={{ fontSize: 11 }} unit=" mm" />
                    <RechartsTooltip />
                    <Legend wrapperStyle={{ fontSize: 11 }} />
                    <Line
                      type="monotone"
                      dataKey="observed_mm"
                      name="Observed (mm)"
                      stroke="#2d5e3a"
                      strokeWidth={2.5}
                      dot={{ r: 3 }}
                    />
                    <Line
                      type="monotone"
                      dataKey="forecast_mm"
                      name="Forecast (mm)"
                      stroke="#c47e18"
                      strokeWidth={2.5}
                      strokeDasharray="5 5"
                      dot={{ r: 3 }}
                    />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            )}
          </CardContent>
        </Card>

        {/* Manual Gauge Entry */}
        <Card variant="flat" className="xl:col-span-4 rounded-[24px] border border-border/60 h-fit">
          <CardHeader className="pb-2">
            <CardTitle className="text-base">Log Manual Gauge Reading</CardTitle>
          </CardHeader>
          <CardContent className="space-y-3 text-xs">
            <label className="block space-y-1">
              <span className="font-semibold">Observation Date</span>
              <Input type="date" value={gaugeDate} onChange={(e) => setGaugeDate(e.target.value)} />
            </label>
            <label className="block space-y-1">
              <span className="font-semibold">Rainfall (mm)</span>
              <Input type="number" step="0.1" min="0" value={gaugeMm} onChange={(e) => setGaugeMm(e.target.value)} />
            </label>
            <Button
              variant="primary"
              size="sm"
              className="w-full"
              disabled={!effectiveVillageId || logGaugeMut.isPending}
              onClick={() => logGaugeMut.mutate()}
            >
              Record Gauge Reading (Manual)
            </Button>
          </CardContent>
        </Card>
      </div>

      {/* Observation Table */}
      <Card variant="flat" className="rounded-[24px] border border-border/60 overflow-hidden">
        <CardContent className="p-0">
          <div className="overflow-x-auto">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Date</TableHead>
                  <TableHead className="text-right">Observed (mm)</TableHead>
                  <TableHead className="text-right">Forecast (mm)</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {chartSeries.map((row) => (
                  <TableRow key={row.date}>
                    <TableCell className="tabular-nums font-medium">{row.date}</TableCell>
                    <TableCell className="text-right tabular-nums">
                      {row.observed_mm != null ? row.observed_mm.toFixed(1) : '—'}
                    </TableCell>
                    <TableCell className="text-right tabular-nums">
                      {row.forecast_mm != null ? row.forecast_mm.toFixed(1) : '—'}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
