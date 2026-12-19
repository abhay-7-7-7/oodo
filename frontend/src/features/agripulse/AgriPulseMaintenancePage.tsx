import { useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  ExternalLink,
  Info,
  ShieldAlert,
  Wrench,
} from 'lucide-react';
import {
  CartesianGrid,
  Line,
  LineChart,
  ReferenceLine,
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
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  StatusBadge,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
  Tooltip,
  TooltipContent,
  TooltipTrigger,
} from '@/components/ui';
import { TableSkeleton } from '@/components/shared/LayoutHelpers';
import { mutate, request, type Paginated } from '@/lib/api/client';
import type {
  AgriPulseMaintenanceMachine,
  AgriPulseMaintenanceOutlook,
  Breakdown,
} from '@/lib/api/types';

function shiftDaysIso(baseIso: string, days: number): string {
  const [y, m, d] = baseIso.split('-').map(Number);
  const dt = new Date(Date.UTC(y || 2026, (m || 6) - 1, (d || 15) + days));
  return dt.toISOString().slice(0, 10);
}

function RiskChip({ risk, rationale }: { risk: string; rationale: string }) {
  const norm = risk.toLowerCase();
  const content =
    norm === 'high' ? (
      <Badge variant="destructive">
        <ShieldAlert className="h-3 w-3 mr-1" />
        High risk
      </Badge>
    ) : norm === 'medium' ? (
      <Badge variant="warning">
        <AlertTriangle className="h-3 w-3 mr-1" />
        Medium risk
      </Badge>
    ) : (
      <Badge variant="success">
        <CheckCircle2 className="h-3 w-3 mr-1" />
        Low risk
      </Badge>
    );

  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <span className="inline-flex cursor-help items-center gap-1">{content}</span>
      </TooltipTrigger>
      <TooltipContent className="max-w-xs text-xs">{rationale}</TooltipContent>
    </Tooltip>
  );
}

export function AgriPulseMaintenancePage() {
  const qc = useQueryClient();
  const [windowStart, setWindowStart] = useState(() => new Date().toISOString().slice(0, 10));
  const [windowDays, setWindowDays] = useState(7);
  const [riskFilter, setRiskFilter] = useState<string>('all');
  const [typeFilter, setTypeFilter] = useState<string>('all');
  const [selectedMachine, setSelectedMachine] = useState<AgriPulseMaintenanceMachine | null>(null);

  const windowEnd = useMemo(() => shiftDaysIso(windowStart, windowDays), [windowStart, windowDays]);

  const outlookQ = useQuery({
    queryKey: ['agripulse', 'maintenance', windowStart, windowEnd],
    queryFn: () =>
      request<AgriPulseMaintenanceOutlook>(
        `/agripulse/maintenance/outlook?window_start=${encodeURIComponent(windowStart)}&window_end=${encodeURIComponent(windowEnd)}`,
      ),
  });

  const breakdownsQ = useQuery({
    queryKey: ['breakdowns', 'for-maintenance', selectedMachine?.machine_id],
    queryFn: () => request<Paginated<Breakdown>>('/breakdowns?limit=100'),
    enabled: Boolean(selectedMachine),
  });

  const scheduleServiceMut = useMutation({
    mutationFn: (m: AgriPulseMaintenanceMachine) =>
      mutate(`/machines/${m.machine_id}`, 'PATCH', {
        status: 'in_service',
        notes: `Scheduled preventive service via AgriPulse Maintenance Outlook (${m.rationale})`,
      }),
    onSuccess: (_res, m) => {
      toast.success(`Marked ${m.code} as in_service for preventive maintenance`);
      qc.invalidateQueries({ queryKey: ['agripulse', 'maintenance'] });
      qc.invalidateQueries({ queryKey: ['machines'] });
      qc.invalidateQueries({ queryKey: ['geo'] });
      setSelectedMachine(null);
    },
  });

  const machines = useMemo(() => outlookQ.data?.machines ?? [], [outlookQ.data?.machines]);

  const machineTypes = useMemo(
    () => Array.from(new Set(machines.map((m) => m.type))).sort(),
    [machines],
  );

  const filtered = useMemo(
    () =>
      machines.filter((m) => {
        if (riskFilter !== 'all' && m.risk_level !== riskFilter) return false;
        if (typeFilter !== 'all' && m.type !== typeFilter) return false;
        return true;
      }),
    [machines, riskFilter, typeFilter],
  );

  const machineBreakdowns = useMemo(() => {
    if (!selectedMachine) return [];
    return (breakdownsQ.data?.items ?? []).filter(
      (b) => b.machine_id === selectedMachine.machine_id,
    );
  }, [breakdownsQ.data?.items, selectedMachine]);

  const projectionSeries = useMemo(() => {
    if (!selectedMachine) return [];
    const startHours = Number(selectedMachine.engine_hours || 0);
    const daily = Math.max(0.5, Number(selectedMachine.projected_daily_hours || 4));
    const dueAt =
      Number(selectedMachine.last_service_at_hours || 0) +
      Number(selectedMachine.service_interval_hours || 250);
    return Array.from({ length: 15 }, (_, d) => ({
      day: `D+${d}`,
      projected_hours: Math.round((startHours + d * daily) * 10) / 10,
      service_due: Math.round(dueAt),
    }));
  }, [selectedMachine]);

  if (outlookQ.isLoading) return <TableSkeleton rows={6} />;

  return (
    <div className="space-y-5 pb-10">
      {/* Permanent Honesty Disclaimer Banner */}
      <div
        role="note"
        className="flex items-start gap-2.5 rounded-2xl border border-info/40 bg-info/10 px-4 py-3 text-xs text-foreground"
      >
        <Info className="h-4 w-4 shrink-0 text-info mt-0.5" />
        <div>
          <p className="font-bold">
            Rule-based indicators from your own records, not a validated failure prediction
          </p>
          <p className="text-muted-foreground mt-0.5">
            MTBF requires at least 3 recorded breakdowns; machines below that threshold show &ldquo;Insufficient data&rdquo;.
          </p>
        </div>
      </div>

      {/* Header & Filters */}
      <Card variant="flat" className="rounded-[24px] p-5 border border-border/60">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="font-display text-2xl font-bold text-foreground flex items-center gap-2">
              <Wrench className="h-6 w-6 text-primary" />
              AgriPulse Maintenance Outlook
            </h1>
            <p className="text-xs text-muted-foreground mt-0.5">
              Window: <strong className="text-foreground">{windowStart}</strong> → <strong className="text-foreground">{windowEnd}</strong> · Confidence:{' '}
              <Badge variant="secondary">Rule-based</Badge>
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2 text-xs">
            <label className="flex items-center gap-1.5">
              <span className="text-muted-foreground font-semibold">Start:</span>
              <input
                type="date"
                value={windowStart}
                onChange={(e) => setWindowStart(e.target.value)}
                className="h-9 rounded-xl bg-input px-2.5 text-xs font-semibold"
              />
            </label>
            <select
              aria-label="Outlook window length"
              value={String(windowDays)}
              onChange={(e) => setWindowDays(Number(e.target.value))}
              className="h-9 rounded-xl bg-input px-2.5 text-xs font-semibold"
            >
              <option value="7">7 days</option>
              <option value="14">14 days</option>
              <option value="30">30 days</option>
            </select>
            <select
              aria-label="Filter by risk"
              value={riskFilter}
              onChange={(e) => setRiskFilter(e.target.value)}
              className="h-9 rounded-xl bg-input px-2.5 text-xs font-semibold"
            >
              <option value="all">All risk levels</option>
              <option value="high">High risk</option>
              <option value="medium">Medium risk</option>
              <option value="low">Low risk</option>
            </select>
            <select
              aria-label="Filter by machine type"
              value={typeFilter}
              onChange={(e) => setTypeFilter(e.target.value)}
              className="h-9 rounded-xl bg-input px-2.5 text-xs font-semibold"
            >
              <option value="all">All types</option>
              {machineTypes.map((mt) => (
                <option key={mt} value={mt}>
                  {mt}
                </option>
              ))}
            </select>
          </div>
        </div>
      </Card>

      {/* Main Maintenance Table */}
      <Card variant="flat" className="rounded-[24px] border border-border/60 overflow-hidden">
        <CardContent className="p-0">
          <div className="overflow-x-auto">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Machine</TableHead>
                  <TableHead>Type</TableHead>
                  <TableHead>Hours to Service</TableHead>
                  <TableHead>Projected Crossing Date</TableHead>
                  <TableHead className="text-right">90d Breakdowns</TableHead>
                  <TableHead className="text-right">MTBF</TableHead>
                  <TableHead>Risk &amp; Rationale</TableHead>
                  <TableHead>Confidence</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {filtered.map((m) => {
                  const interval = Math.max(1, Number(m.service_interval_hours || 250));
                  const rem = Number(m.hours_remaining || 0);
                  const usedPct = Math.max(0, Math.min(100, Math.round(((interval - rem) / interval) * 100)));
                  const crossesInWindow =
                    Boolean(m.projected_crossing_date) &&
                    m.projected_crossing_date! >= windowStart &&
                    m.projected_crossing_date! <= windowEnd;

                  return (
                    <TableRow
                      key={m.machine_id}
                      className="cursor-pointer hover:bg-muted/40"
                      onClick={() => setSelectedMachine(m)}
                    >
                      <TableCell className="font-bold">
                        <div className="flex items-center gap-2">
                          <span>{m.code}</span>
                          <StatusBadge status={m.status} />
                        </div>
                      </TableCell>
                      <TableCell className="capitalize text-xs">{m.type.replace('_', ' ')}</TableCell>
                      <TableCell>
                        <div className="w-36 space-y-1">
                          <div className="flex items-center justify-between text-[11px] tabular-nums">
                            <span className={rem <= 25 ? 'font-bold text-destructive' : 'font-semibold'}>
                              {rem.toFixed(1)} h left
                            </span>
                            <span className="text-muted-foreground">{usedPct}%</span>
                          </div>
                          <div className="h-2 w-full rounded-full bg-muted overflow-hidden">
                            <div
                              className={`h-full rounded-full ${
                                rem <= 25 ? 'bg-destructive' : rem <= 60 ? 'bg-warning' : 'bg-primary'
                              }`}
                              style={{ width: `${usedPct}%` }}
                            />
                          </div>
                        </div>
                      </TableCell>
                      <TableCell>
                        {m.projected_crossing_date ? (
                          <span
                            className={`inline-flex items-center gap-1 text-xs tabular-nums ${
                              crossesInWindow
                                ? 'rounded-full bg-destructive/15 px-2 py-0.5 font-bold text-destructive'
                                : 'text-foreground'
                            }`}
                          >
                            <Clock className="h-3 w-3" />
                            {m.projected_crossing_date}
                          </span>
                        ) : (
                          <span className="text-xs text-muted-foreground">—</span>
                        )}
                      </TableCell>
                      <TableCell className="text-right tabular-nums font-semibold">
                        {m.breakdowns_90d}
                      </TableCell>
                      <TableCell className="text-right text-xs">
                        {m.insufficient_data || m.mtbf_hours == null ? (
                          <Badge variant="secondary">Insufficient data</Badge>
                        ) : (
                          <span className="tabular-nums font-semibold">{Number(m.mtbf_hours).toFixed(1)} h</span>
                        )}
                      </TableCell>
                      <TableCell>
                        <div className="space-y-0.5">
                          <RiskChip risk={m.risk_level} rationale={m.rationale} />
                          <p className="text-[11px] text-muted-foreground max-w-[260px] truncate">
                            {m.rationale}
                          </p>
                        </div>
                      </TableCell>
                      <TableCell>
                        <Badge variant="secondary">Rule-based</Badge>
                      </TableCell>
                    </TableRow>
                  );
                })}
              </TableBody>
            </Table>
          </div>
        </CardContent>
      </Card>

      {/* Machine Detail Drawer / Modal */}
      <Dialog open={Boolean(selectedMachine)} onOpenChange={(o) => !o && setSelectedMachine(null)}>
        <DialogContent className="max-w-2xl">
          <DialogHeader>
            <DialogTitle className="flex items-center gap-2">
              <span>{selectedMachine?.code}</span>
              {selectedMachine && <RiskChip risk={selectedMachine.risk_level} rationale={selectedMachine.rationale} />}
            </DialogTitle>
          </DialogHeader>
          {selectedMachine && (
            <div className="space-y-4 text-xs">
              <div className="rounded-xl bg-muted/40 p-3 space-y-1">
                <p className="font-semibold text-foreground">{selectedMachine.rationale}</p>
                <p className="text-muted-foreground">
                  Engine hours: <strong>{selectedMachine.engine_hours} h</strong> · Last service:{' '}
                  <strong>{selectedMachine.last_service_at_hours} h</strong> · Interval:{' '}
                  <strong>{selectedMachine.service_interval_hours} h</strong> · Confidence:{' '}
                  <strong>Rule-based</strong>
                </p>
              </div>

              {/* Engine Hours Projection vs Service Threshold */}
              <div className="space-y-1">
                <p className="font-semibold text-foreground">Engine Hours Projection vs Service Threshold (14 days)</p>
                <div className="h-[190px] w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={projectionSeries} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="rgba(128,128,128,0.2)" />
                      <XAxis dataKey="day" tick={{ fontSize: 10 }} />
                      <YAxis domain={['auto', 'auto']} tick={{ fontSize: 10 }} unit="h" />
                      <RechartsTooltip />
                      <ReferenceLine
                        y={projectionSeries[0]?.service_due}
                        stroke="#b84a39"
                        strokeDasharray="4 4"
                        label={{ value: 'Service due', fill: '#b84a39', fontSize: 10 }}
                      />
                      <Line
                        type="monotone"
                        dataKey="projected_hours"
                        name="Projected engine hours"
                        stroke="#2d5e3a"
                        strokeWidth={2.5}
                        dot={false}
                      />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              </div>

              {/* Breakdown History */}
              <div className="space-y-1.5">
                <p className="font-semibold text-foreground">Recorded Breakdowns ({machineBreakdowns.length})</p>
                {machineBreakdowns.length === 0 ? (
                  <p className="text-muted-foreground">No historical breakdowns recorded for this machine.</p>
                ) : (
                  <div className="max-h-36 overflow-y-auto space-y-1.5">
                    {machineBreakdowns.map((b) => (
                      <div key={b.id} className="rounded-xl border border-border/70 px-3 py-2 flex items-center justify-between">
                        <div>
                          <p className="font-medium text-foreground">{b.description}</p>
                          <p className="text-muted-foreground">{b.reported_at.slice(0, 10)}</p>
                        </div>
                        <Badge variant={b.resolved_at ? 'success' : 'destructive'}>
                          {b.resolved_at ? 'Resolved' : 'Open'}
                        </Badge>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          )}
          <DialogFooter className="flex-wrap gap-2">
            {selectedMachine && (
              <Link
                to={`/fleet/machines/${selectedMachine.machine_id}`}
                className="inline-flex items-center gap-1 rounded-xl border border-border px-3 py-2 text-xs font-semibold hover:bg-muted"
              >
                <ExternalLink className="h-3.5 w-3.5" />
                Open machine
              </Link>
            )}
            <Button
              variant="primary"
              size="sm"
              disabled={!selectedMachine || scheduleServiceMut.isPending}
              onClick={() => selectedMachine && scheduleServiceMut.mutate(selectedMachine)}
            >
              <Wrench className="h-3.5 w-3.5 mr-1" />
              Schedule service
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
