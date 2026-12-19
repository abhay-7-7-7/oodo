import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import { Bell, Play, RefreshCw, Route as RouteIcon, Trash2 } from 'lucide-react';
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  FormField,
  Input,
  Slider,
  StatusBadge,
  Switch,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui';
import { mutate, request, type Paginated } from '@/lib/api/client';
import type {
  AuditLogItem,
  GeoSettings,
  NotificationItem,
  RoadAdmin,
  Service,
  SpeedProfile,
} from '@/lib/api/types';
import { formatDateTimeIST } from '@/lib/dates';
import { formatINR } from '@/lib/money';
import { GeoMap } from '@/features/map/components/GeoMap';
import { PageHeader, TableSkeleton } from '@/components/shared/LayoutHelpers';
import { FieldProofSettingsSection } from '@/features/fieldproof/FieldProofWidgets';

export function NotificationsPage() {
  const qc = useQueryClient();
  const notifQ = useQuery({
    queryKey: ['notifications'],
    queryFn: () => request<Paginated<NotificationItem>>('/notifications?limit=50'),
  });

  const runDailyMut = useMutation({
    mutationFn: () =>
      mutate<{
        day_before_job_reminders: number;
        overdue_payment_reminders: number;
        overdue_tool_alerts: number;
        service_due_alerts: number;
      }>('/admin/run-daily-tasks', 'POST'),
    onSuccess: (res) => {
      toast.success(
        `Daily tasks complete: ${res.overdue_payment_reminders} payment, ${res.overdue_tool_alerts} tool, ${res.service_due_alerts} service alerts`,
      );
      void qc.invalidateQueries({ queryKey: ['notifications'] });
    },
  });

  return (
    <div className="space-y-5">
      <PageHeader
        title="Notifications Outbox"
        subtitle="Hindi WhatsApp/SMS/in-app messages sent to farmers and staff"
        actions={
          <Button variant="primary" className="gap-1.5" onClick={() => runDailyMut.mutate()} disabled={runDailyMut.isPending}>
            <Play className="h-4 w-4" /> Run daily tasks
          </Button>
        }
      />
      <Card variant="flat" className="rounded-[24px] p-4 border border-border/60 space-y-2.5">
        {notifQ.isLoading ? <TableSkeleton rows={5} /> : (notifQ.data?.items ?? []).map((n) => (
          <div key={n.id} className="rounded-2xl border border-border bg-background/60 p-4 space-y-1">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <Bell className="h-4 w-4 text-primary" />
                <span className="text-xs font-bold uppercase">{n.channel}</span>
                {n.farmer_name && <span className="text-xs text-muted-foreground">· {n.farmer_name}</span>}
              </div>
              <div className="flex items-center gap-2">
                <StatusBadge status={n.status} />
                <span className="text-xs text-muted-foreground tabular-nums">{formatDateTimeIST(n.created_at)}</span>
              </div>
            </div>
            <p className="text-sm font-medium">{n.body}</p>
          </div>
        ))}
      </Card>
    </div>
  );
}

export function AuditLogPage() {
  const [entityFilter, setEntityFilter] = useState('');
  const auditQ = useQuery({
    queryKey: ['audit-log', entityFilter],
    queryFn: () =>
      request<Paginated<AuditLogItem>>('/audit-log', {
        query: { entity: entityFilter || undefined, limit: 50 },
      }),
  });

  return (
    <div className="space-y-5">
      <PageHeader
        title="Audit Log"
        subtitle="Immutable record of rate changes, breakdowns, and geo rebuilds"
        actions={
          <select
            value={entityFilter}
            onChange={(e) => setEntityFilter(e.target.value)}
            className="h-10 rounded-xl bg-input px-3 text-sm font-medium"
          >
            <option value="">All entities</option>
            <option value="service">service</option>
            <option value="machine">machine</option>
            <option value="geo_settings">geo_settings</option>
          </select>
        }
      />
      <Card variant="flat" className="rounded-[24px] p-4 border border-border/60 space-y-3">
        {auditQ.isLoading ? <TableSkeleton rows={5} /> : (auditQ.data?.items ?? []).map((a) => (
          <div key={a.id} className="rounded-2xl border border-border bg-background/60 p-4 space-y-2">
            <div className="flex flex-wrap items-center justify-between gap-2 text-sm">
              <div className="flex items-center gap-2">
                <Badge variant="secondary" className="font-mono text-xs">{a.entity}</Badge>
                <span className="font-bold">{a.action}</span>
                <span className="text-muted-foreground">by {a.actor_name}</span>
              </div>
              <span className="text-xs text-muted-foreground tabular-nums">{formatDateTimeIST(a.created_at)}</span>
            </div>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-2 text-[11px] font-mono">
              <pre className="rounded-xl bg-destructive/8 border border-destructive/20 p-2 overflow-x-auto">
                - {JSON.stringify(a.before ?? {}, null, 2)}
              </pre>
              <pre className="rounded-xl bg-success/8 border border-success/20 p-2 overflow-x-auto">
                + {JSON.stringify(a.after ?? {}, null, 2)}
              </pre>
            </div>
          </div>
        ))}
      </Card>
    </div>
  );
}

export function GeoSettingsPage() {
  const qc = useQueryClient();
  const [rainSlider, setRainSlider] = useState<number | null>(null);
  const [pickedVillages, setPickedVillages] = useState<Array<{ id: string; name: string }>>([]);

  const settingsQ = useQuery({ queryKey: ['geo-settings'], queryFn: () => request<GeoSettings>('/geo/settings') });
  const speedsQ = useQuery({ queryKey: ['geo-speeds'], queryFn: () => request<SpeedProfile[]>('/geo/speed-profiles') });
  const roadsQ = useQuery({ queryKey: ['geo-roads-admin'], queryFn: () => request<RoadAdmin[]>('/geo/roads/admin') });

  const saveRainMut = useMutation({
    mutationFn: (rain_multiplier: number) => mutate('/geo/settings', 'PUT', { rain_multiplier }),
    onSuccess: () => {
      toast.success('Rain multiplier updated & matrix rebuilt');
      void qc.invalidateQueries({ queryKey: ['geo-settings'] });
      void qc.invalidateQueries({ queryKey: ['geo-matrix'] });
    },
  });

  const rebuildMut = useMutation({
    mutationFn: () => mutate<{ version: number; pairs: number; elapsed_ms: number }>('/geo/rebuild-matrix', 'POST'),
    onSuccess: (res) => {
      toast.success(`Matrix v${res.version} rebuilt (${res.pairs} pairs in ${res.elapsed_ms} ms)`);
    },
  });

  const addRoadMut = useMutation({
    mutationFn: () =>
      mutate('/geo/roads/admin', 'POST', {
        village_a_id: pickedVillages[0]!.id,
        village_b_id: pickedVillages[1]!.id,
        distance_km: 8.5,
        road_type: 'village_road',
        is_active: true,
      }),
    onSuccess: () => {
      toast.success('Road added & matrix rebuilt');
      void qc.invalidateQueries({ queryKey: ['geo-roads-admin'] });
      void qc.invalidateQueries({ queryKey: ['geo-roads'] });
      setPickedVillages([]);
    },
  });

  const delRoadMut = useMutation({
    mutationFn: (id: string) => mutate(`/geo/roads/admin/${id}`, 'DELETE'),
    onSuccess: () => {
      toast.success('Road removed');
      void qc.invalidateQueries({ queryKey: ['geo-roads-admin'] });
      void qc.invalidateQueries({ queryKey: ['geo-roads'] });
    },
  });

  const currentRain = rainSlider ?? settingsQ.data?.rain_multiplier ?? 1.0;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Geo Settings & Roads"
        subtitle="Speed profiles, rain multiplier, road graph CRUD, and matrix rebuild"
        actions={
          <Button variant="primary" className="gap-1.5" onClick={() => rebuildMut.mutate()} disabled={rebuildMut.isPending}>
            <RefreshCw className="h-4 w-4" /> Rebuild travel matrix
          </Button>
        }
      />

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <Card variant="flat" className="rounded-[24px] p-5 border border-border/60 space-y-4">
          <CardTitle className="text-lg">Rain Multiplier</CardTitle>
          <p className="text-xs text-warning-dark dark:text-warning-light font-semibold">
            Warning: changing this recomputes all travel times across 40 villages.
          </p>
          <div className="space-y-2">
            <div className="flex justify-between text-sm font-bold tabular-nums">
              <span>Current multiplier</span>
              <span>{currentRain.toFixed(1)}×</span>
            </div>
            <Slider min={1} max={2.5} step={0.1} value={currentRain} onValueChange={setRainSlider} />
          </div>
          <Button variant="warning" size="sm" onClick={() => saveRainMut.mutate(currentRain)}>
            Save &amp; Recompute
          </Button>
        </Card>

        <Card variant="flat" className="rounded-[24px] p-5 border border-border/60 space-y-3">
          <CardTitle className="text-lg">Speed Profiles</CardTitle>
          {(speedsQ.data ?? []).map((sp) => (
            <div key={sp.machine_type} className="flex items-center justify-between text-sm border-b border-border/50 pb-2">
              <span className="capitalize font-semibold">{sp.machine_type.replace(/_/g, ' ')}</span>
              <span className="font-mono font-bold tabular-nums">{sp.speed_kmph} km/h</span>
            </div>
          ))}
        </Card>
      </div>

      <Card variant="flat" className="rounded-[24px] p-5 border border-border/60 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-lg font-bold">Add Road via Map</h2>
            <p className="text-xs text-muted-foreground">
              Click two villages on the map to link them ({pickedVillages.map((v) => v.name).join(' ↔ ') || 'none selected'})
            </p>
          </div>
          {pickedVillages.length === 2 && (
            <Button variant="primary" size="sm" className="gap-1.5" onClick={() => addRoadMut.mutate()}>
              <RouteIcon className="h-4 w-4" /> Connect Road
            </Button>
          )}
        </div>
        <GeoMap
          height={320}
          initialLayer="roads"
          roadPickMode
          showControls={false}
          selectedRoadVillageIds={pickedVillages.map((v) => v.id)}
          onRoadVillagePick={(id, name) => {
            setPickedVillages((prev) => {
              if (prev.some((x) => x.id === id)) return prev.filter((x) => x.id !== id);
              if (prev.length >= 2) return [{ id, name }];
              return [...prev, { id, name }];
            });
          }}
        />
      </Card>

      <Card variant="flat" className="rounded-[24px] p-4 border border-border/60 overflow-x-auto">
        <CardHeader className="px-2 pt-1"><CardTitle className="text-lg">Roads ({roadsQ.data?.length ?? 0})</CardTitle></CardHeader>
        <CardContent className="p-0">
          <Table variant="minimal">
            <TableHeader>
              <TableRow>
                <TableHead>From ↔ To</TableHead>
                <TableHead>Type</TableHead>
                <TableHead className="text-right">Distance</TableHead>
                <TableHead className="text-right">Base Time</TableHead>
                <TableHead className="text-right">Action</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {(roadsQ.data ?? []).slice(0, 15).map((r) => (
                <TableRow key={r.id}>
                  <TableCell className="font-semibold">{r.village_a_name ?? r.village_a_id.slice(0, 6)} ↔ {r.village_b_name ?? r.village_b_id.slice(0, 6)}</TableCell>
                  <TableCell className="capitalize text-xs">{r.road_type.replace(/_/g, ' ')}</TableCell>
                  <TableCell className="text-right tabular-nums">{r.distance_km} km</TableCell>
                  <TableCell className="text-right tabular-nums">{r.base_minutes} min</TableCell>
                  <TableCell className="text-right">
                    <Button size="icon-sm" variant="ghost" onClick={() => delRoadMut.mutate(r.id)} aria-label="Remove road">
                      <Trash2 className="h-4 w-4 text-destructive" />
                    </Button>
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </CardContent>
      </Card>
    </div>
  );
}

export function ServicesPage() {
  const qc = useQueryClient();
  const [rateEdits, setRateEdits] = useState<Record<string, string>>({});
  const servicesQ = useQuery({ queryKey: ['services'], queryFn: () => request<Paginated<Service>>('/services?limit=20') });

  const saveMut = useMutation({
    mutationFn: (vars: { id: string; rate?: string; active?: boolean }) =>
      mutate(`/services/${vars.id}`, 'PATCH', vars),
    onSuccess: () => {
      toast.success('Service updated (recorded in Audit Log)');
      void qc.invalidateQueries({ queryKey: ['services'] });
    },
  });

  return (
    <div className="space-y-5">
      <PageHeader title="Services & Rates" subtitle="All rate updates are automatically logged in the audit trail" />
      <Card variant="flat" className="rounded-[24px] p-4 border border-border/60 overflow-x-auto">
        <Table variant="minimal">
          <TableHeader>
            <TableRow>
              <TableHead>Service</TableHead>
              <TableHead>Basis</TableHead>
              <TableHead>Throughput</TableHead>
              <TableHead className="text-right">Rate (₹)</TableHead>
              <TableHead>Active</TableHead>
              <TableHead className="text-right">Save</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {(servicesQ.data?.items ?? []).map((svc) => {
              const val = rateEdits[svc.id] ?? svc.rate;
              return (
                <TableRow key={svc.id}>
                  <TableCell className="font-bold">{svc.name}</TableCell>
                  <TableCell className="capitalize">{svc.billing_basis}</TableCell>
                  <TableCell className="tabular-nums text-xs">{svc.throughput_acres_per_hour} ac/h</TableCell>
                  <TableCell className="text-right">
                    <Input
                      type="number"
                      className="w-28 ml-auto h-9 text-right tabular-nums"
                      value={val}
                      onChange={(e) => setRateEdits((s) => ({ ...s, [svc.id]: e.target.value }))}
                    />
                  </TableCell>
                  <TableCell>
                    <Switch
                      checked={svc.active}
                      onCheckedChange={(checked) => saveMut.mutate({ id: svc.id, active: checked })}
                    />
                  </TableCell>
                  <TableCell className="text-right">
                    <Button size="sm" variant="primary" onClick={() => saveMut.mutate({ id: svc.id, rate: val })}>
                      Save ({formatINR(val, { stripZeroDecimals: true })})
                    </Button>
                  </TableCell>
                </TableRow>
              );
            })}
          </TableBody>
        </Table>
      </Card>
    </div>
  );
}

export function SettingsPage() {
  const apiUrl = import.meta.env.VITE_API_URL || 'http://localhost:8000/api/v1';
  const isMock = import.meta.env.VITE_USE_MOCKS === 'true';

  return (
    <div className="space-y-5 max-w-2xl">
      <PageHeader title="System Settings" subtitle="Environment configuration and backend connectivity" />
      <Card variant="flat" className="rounded-[24px] p-6 border border-border/60 space-y-4 text-sm">
        <FormField label="Backend Mode">
          <Input readOnly value={isMock ? 'MSW Mock API (VITE_USE_MOCKS=true)' : 'Live Backend API'} />
        </FormField>
        <FormField label="API Base URL">
          <Input readOnly value={apiUrl} />
        </FormField>
        <FormField label="Business Timezone">
          <Input readOnly value="Asia/Kolkata (IST, UTC+05:30)" />
        </FormField>
        <FormField label="UPI VPA for Farmer Payments">
          <Input readOnly value={import.meta.env.VITE_UPI_VPA || 'dhartiagri@upi'} />
        </FormField>
      </Card>
      <FieldProofSettingsSection />
    </div>
  );
}
