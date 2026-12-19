import { useEffect, useRef, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import {
  AlertTriangle,
  Camera,
  CheckCircle2,
  Clock,
  Fuel,
  Languages,
  LogOut,
  MapPin,
  Moon,
  Play,
  Sun,
} from 'lucide-react';
import {
  Button,
  Card,
  EmptyState,
  FormField,
  Input,
  Sheet,
  SheetContent,
  DialogHeader,
  DialogTitle,
  StatTile,
  StatusBadge,
  Stepper,
  Textarea,
} from '@/components/ui';
import { mutate, request, type Paginated } from '@/lib/api/client';
import type { FuelLog, Job, Machine, OperatorPayroll } from '@/lib/api/types';
import { formatAcres, formatINR } from '@/lib/money';
import { formatDateIST, formatTimeIST, shiftDateString, todayIST } from '@/lib/dates';
import { buildGeoMapsLink } from '@/lib/format';
import { useAuthStore } from '@/lib/stores/authStore';
import { useUiStore } from '@/lib/stores/uiStore';
import { TableSkeleton } from '@/components/shared/LayoutHelpers';

export function OperatorTodayPage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const user = useAuthStore((s) => s.user);
  const opId = user?.operator_id;

  const jobsQ = useQuery({
    queryKey: ['operator-jobs', opId],
    queryFn: () =>
      request<Paginated<Job>>('/jobs', {
        query: { operator_id: opId || undefined, limit: 30 },
      }),
  });

  if (jobsQ.isLoading) return <TableSkeleton rows={4} />;
  const items = jobsQ.data?.items ?? [];

  return (
    <div className="space-y-4">
      <div className="space-y-0.5">
        <h1 className="text-xl font-extrabold">{t('operator.todayJobs')}</h1>
        <p className="text-xs text-muted-foreground">{formatDateIST(todayIST())}</p>
      </div>

      {items.length === 0 ? (
        <EmptyState title={t('operator.noJobsToday')} />
      ) : (
        <div className="space-y-3">
          {items.map((job) => (
            <Card
              key={job.id}
              variant="flat"
              className="rounded-[22px] p-4 border border-border/60 space-y-3"
            >
              <div className="flex items-start justify-between gap-2">
                <div>
                  <p className="text-base font-extrabold text-foreground">{job.service_name}</p>
                  <p className="text-sm font-semibold text-muted-foreground">
                    {job.farmer_name} · {job.village_name}
                  </p>
                </div>
                <StatusBadge status={job.status} />
              </div>

              <div className="flex flex-wrap gap-3 text-xs text-muted-foreground">
                <span className="font-semibold text-foreground">{formatAcres(job.area_acres)}</span>
                {job.scheduled_start && (
                  <span className="inline-flex items-center gap-1 tabular-nums">
                    <Clock className="h-3.5 w-3.5 text-primary" />
                    {formatTimeIST(job.scheduled_start)}
                  </span>
                )}
                {job.travel_minutes_from_previous ? (
                  <span className="text-warning-dark dark:text-warning-light font-semibold">
                    {t('operator.travelHint', { min: Math.round(job.travel_minutes_from_previous) })}
                  </span>
                ) : null}
              </div>

              <div className="grid grid-cols-2 gap-2 pt-1">
                <a
                  href={buildGeoMapsLink(job.village_lat ?? 22.75, job.village_lng ?? 75.82, job.village_name)}
                  className="inline-flex h-11 items-center justify-center gap-1.5 rounded-xl border border-border bg-background px-3 text-sm font-semibold shadow-neu-raised-sm hover:bg-muted"
                >
                  <MapPin className="h-4 w-4 text-primary" />
                  {t('jobs.openInMaps')}
                </a>
                <Button
                  variant="primary"
                  className="h-11 gap-1.5"
                  onClick={() => navigate(`/operator/jobs/${job.id}`)}
                >
                  <Play className="h-4 w-4" />
                  {job.status === 'assigned'
                    ? t('jobs.startJob')
                    : job.status === 'started'
                      ? t('jobs.completeJob')
                      : t('common.view')}
                </Button>
              </div>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}

export function OperatorJobFlowPage() {
  const { id = '' } = useParams();
  const { t } = useTranslation();
  const navigate = useNavigate();
  const qc = useQueryClient();
  const fileRef = useRef<HTMLInputElement>(null);

  const [startMeter, setStartMeter] = useState('');
  const [endMeter, setEndMeter] = useState('');
  const [areaDone, setAreaDone] = useState('');
  const [dtOpen, setDtOpen] = useState(false);
  const [dtMinutes, setDtMinutes] = useState('20');
  const [dtReason, setDtReason] = useState('Blade cleaning');
  const [brkOpen, setBrkOpen] = useState(false);
  const [brkDesc, setBrkDesc] = useState('');
  const [elapsedSec, setElapsedSec] = useState(0);

  const jobQ = useQuery({
    queryKey: ['job', id],
    queryFn: () => request<Job>(`/jobs/${id}`),
    refetchInterval: (query) => (query.state.data?.status === 'completed' ? 8000 : false),
  });

  const job = jobQ.data;

  useEffect(() => {
    if (!job || job.status !== 'started') return;
    const tmr = window.setInterval(() => setElapsedSec((s) => s + 1), 1000);
    return () => window.clearInterval(tmr);
  }, [job]);

  useEffect(() => {
    if (job) {
      if (!startMeter) setStartMeter(String(job.start_meter ?? job.last_known_meter ?? '100'));
      if (!areaDone) setAreaDone(String(job.area_done_acres ?? job.area_acres));
      if (!endMeter && job.start_meter) {
        setEndMeter(String((Number(job.start_meter) + 2).toFixed(1)));
      }
    }
  }, [job, startMeter, areaDone, endMeter]);

  const startMut = useMutation({
    mutationFn: () => mutate(`/jobs/${id}/start`, 'POST', { start_meter: Number(startMeter) }),
    onSuccess: () => {
      toast.success('Job started!');
      void qc.invalidateQueries({ queryKey: ['job', id] });
      void qc.invalidateQueries({ queryKey: ['operator-jobs'] });
    },
    onError: (err) => toast.error(err instanceof Error ? err.message : 'Failed to start job'),
  });

  const photoMut = useMutation({
    mutationFn: (file: File) => {
      const fd = new FormData();
      fd.append('file', file);
      return request<Job>(`/jobs/${id}/photos`, { method: 'POST', formData: fd });
    },
    onSuccess: () => {
      toast.success('Photo uploaded!');
      void qc.invalidateQueries({ queryKey: ['job', id] });
    },
  });

  const dtMut = useMutation({
    mutationFn: () =>
      mutate(`/jobs/${id}/downtime`, 'POST', {
        minutes: Number(dtMinutes),
        reason: dtReason,
        billable: false,
      }),
    onSuccess: () => {
      toast.success('Downtime logged');
      void qc.invalidateQueries({ queryKey: ['job', id] });
      setDtOpen(false);
    },
  });

  const completeMut = useMutation({
    mutationFn: () =>
      mutate(`/jobs/${id}/complete`, 'POST', {
        end_meter: Number(endMeter),
        area_done_acres: Number(areaDone),
      }),
    onSuccess: () => {
      toast.success('Job marked completed! Waiting for farmer confirmation.');
      void qc.invalidateQueries({ queryKey: ['job', id] });
      void qc.invalidateQueries({ queryKey: ['operator-jobs'] });
    },
    onError: (err) => toast.error(err instanceof Error ? err.message : 'Could not complete job'),
  });

  const breakdownMut = useMutation({
    mutationFn: () =>
      mutate(`/machines/${job!.machine_ids[0]}/breakdowns`, 'POST', {
        description: brkDesc,
        job_id: job!.id,
      }),
    onSuccess: () => {
      toast.warning('Breakdown reported to staff');
      setBrkOpen(false);
      setBrkDesc('');
    },
  });

  if (jobQ.isLoading || !job) return <TableSkeleton rows={5} />;

  const stepIdx =
    job.status === 'assigned' ? 0 : job.status === 'started' ? 1 : 2;
  const hrsStr = `${String(Math.floor(elapsedSec / 3600)).padStart(2, '0')}:${String(Math.floor((elapsedSec % 3600) / 60)).padStart(2, '0')}:${String(elapsedSec % 60).padStart(2, '0')}`;

  return (
    <div className="space-y-4">
      <div className="flex items-start justify-between gap-2">
        <div>
          <h1 className="text-xl font-extrabold">{job.service_name}</h1>
          <p className="text-sm text-muted-foreground">
            {job.farmer_name} · {job.village_name} · {formatAcres(job.area_acres)}
          </p>
        </div>
        <StatusBadge status={job.status} />
      </div>

      <Stepper
        steps={[
          { label: t('jobs.startJob') },
          { label: t('jobs.completeJob') },
          { label: t('common.confirm') },
        ]}
        current={stepIdx}
      />

      {job.status === 'assigned' && (
        <Card variant="flat" className="rounded-[24px] p-5 space-y-4 border border-border/60">
          <FormField
            label={t('jobs.startMeter')}
            htmlFor="op-start-meter"
            description={`Last known: ${job.last_known_meter ?? '—'} h`}
            required
          >
            <Input
              id="op-start-meter"
              type="number"
              step="0.1"
              className="h-12 text-lg font-bold tabular-nums"
              value={startMeter}
              onChange={(e) => setStartMeter(e.target.value)}
            />
          </FormField>
          <Button
            variant="primary"
            className="w-full h-12 text-base"
            disabled={!startMeter || startMut.isPending}
            onClick={() => startMut.mutate()}
          >
            <Play className="h-5 w-5 mr-2" /> {t('jobs.startJob')}
          </Button>
        </Card>
      )}

      {job.status === 'started' && (
        <div className="space-y-4">
          <Card variant="pressed" className="rounded-[24px] p-4 text-center">
            <p className="text-xs font-bold uppercase text-muted-foreground">{t('operator.runningTimer')}</p>
            <p className="font-mono text-3xl font-extrabold text-primary tabular-nums mt-1">{hrsStr}</p>
          </Card>

          <div className="grid grid-cols-2 gap-2.5">
            <Button variant="flat" className="h-12 gap-1.5" onClick={() => setDtOpen(true)}>
              <Clock className="h-4 w-4 text-warning" /> {t('jobs.addDowntime')}
            </Button>
            <Button
              variant="flat"
              className="h-12 gap-1.5"
              onClick={() => fileRef.current?.click()}
            >
              <Camera className="h-4 w-4 text-info" /> {t('jobs.addPhoto')} ({job.photos.length})
            </Button>
            <input
              ref={fileRef}
              type="file"
              accept="image/*"
              capture="environment"
              aria-label="Upload job photo"
              className="sr-only"
              onChange={(e) => {
                const f = e.target.files?.[0];
                if (f) photoMut.mutate(f);
              }}
            />
          </div>

          <Card variant="flat" className="rounded-[24px] p-5 space-y-4 border border-border/60">
            <FormField label={t('jobs.endMeter')} htmlFor="op-end-meter" required>
              <Input
                id="op-end-meter"
                type="number"
                step="0.1"
                className="h-12 text-lg font-bold tabular-nums"
                value={endMeter}
                onChange={(e) => setEndMeter(e.target.value)}
              />
            </FormField>
            <FormField label={t('jobs.areaDone')} htmlFor="op-area-done" required>
              <Input
                id="op-area-done"
                type="number"
                step="0.1"
                className="h-12 text-lg font-bold tabular-nums"
                value={areaDone}
                onChange={(e) => setAreaDone(e.target.value)}
              />
            </FormField>
            {job.photos.length === 0 && (
              <p className="text-xs font-semibold text-warning-dark dark:text-warning-light">
                {t('jobs.photoRequired')}
              </p>
            )}
            <Button
              variant="success"
              className="w-full h-12 text-base"
              disabled={completeMut.isPending}
              onClick={() => {
                if (Number(endMeter) < Number(job.start_meter ?? 0)) {
                  toast.error(t('jobs.meterValidation'));
                  return;
                }
                if (job.photos.length === 0) {
                  toast.error(t('jobs.photoRequired'));
                  return;
                }
                completeMut.mutate();
              }}
            >
              <CheckCircle2 className="h-5 w-5 mr-2" /> {t('jobs.completeJob')}
            </Button>
          </Card>
        </div>
      )}

      {['completed', 'confirmed', 'verified', 'disputed'].includes(job.status) && (
        <Card variant="flat" className="rounded-[24px] p-6 text-center space-y-3 border border-border/60">
          <CheckCircle2 className="h-12 w-12 mx-auto text-success" />
          <h2 className="text-lg font-bold">
            {job.status === 'verified' ? 'Job Verified!' : t('jobs.waitingConfirmation')}
          </h2>
          <p className="text-sm text-muted-foreground">
            {formatAcres(job.area_done_acres ?? job.area_acres)} · {job.billable_hours ?? '—'} h
          </p>
          <Button variant="flat" className="w-full h-11" onClick={() => navigate('/operator/today')}>
            {t('common.back')}
          </Button>
        </Card>
      )}

      {/* Always visible breakdown + fuel shortcuts */}
      <div className="grid grid-cols-2 gap-2.5 pt-2">
        <Button variant="destructive" className="h-11 gap-1.5" onClick={() => setBrkOpen(true)}>
          <AlertTriangle className="h-4 w-4" /> {t('jobs.reportBreakdown')}
        </Button>
        <Button variant="flat" className="h-11 gap-1.5" onClick={() => navigate('/operator/fuel')}>
          <Fuel className="h-4 w-4 text-info" /> {t('jobs.logFuel')}
        </Button>
      </div>

      <Sheet open={dtOpen} onOpenChange={setDtOpen}>
        <SheetContent side="bottom" className="space-y-4">
          <DialogHeader><DialogTitle>{t('jobs.addDowntime')}</DialogTitle></DialogHeader>
          <FormField label={t('jobs.downtimeMinutes')}>
            <Input type="number" className="h-11" value={dtMinutes} onChange={(e) => setDtMinutes(e.target.value)} />
          </FormField>
          <FormField label={t('common.reason')}>
            <Input className="h-11" value={dtReason} onChange={(e) => setDtReason(e.target.value)} />
          </FormField>
          <Button variant="primary" className="w-full h-12" onClick={() => dtMut.mutate()}>
            {t('common.save')}
          </Button>
        </SheetContent>
      </Sheet>

      <Sheet open={brkOpen} onOpenChange={setBrkOpen}>
        <SheetContent side="bottom" className="space-y-4">
          <DialogHeader><DialogTitle>{t('jobs.reportBreakdown')}</DialogTitle></DialogHeader>
          <FormField label={t('common.description')}>
            <Textarea value={brkDesc} onChange={(e) => setBrkDesc(e.target.value)} placeholder="Describe issue..." />
          </FormField>
          <Button variant="destructive" className="w-full h-12" disabled={!brkDesc.trim()} onClick={() => breakdownMut.mutate()}>
            {t('jobs.reportBreakdown')}
          </Button>
        </SheetContent>
      </Sheet>
    </div>
  );
}

export function OperatorFuelPage() {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const [form, setForm] = useState({ machine_id: '', litres: '20', amount: '1900', meter_reading: '200' });

  const machinesQ = useQuery({ queryKey: ['machines-all'], queryFn: () => request<Paginated<Machine>>('/machines?limit=30') });
  const logsQ = useQuery({ queryKey: ['fuel-logs'], queryFn: () => request<Paginated<FuelLog>>('/fuel-logs?limit=20') });

  const addMut = useMutation({
    mutationFn: () =>
      mutate('/fuel-logs', 'POST', { ...form, machine_id: form.machine_id || machinesQ.data?.items[0]?.id }),
    onSuccess: () => {
      toast.success('Fuel logged');
      void qc.invalidateQueries({ queryKey: ['fuel-logs'] });
    },
  });

  return (
    <div className="space-y-4">
      <h1 className="text-xl font-extrabold">{t('jobs.logFuel')}</h1>
      <Card variant="flat" className="rounded-[22px] p-4 space-y-3 border border-border/60">
        <FormField label={t('common.machine')}>
          <select value={form.machine_id || machinesQ.data?.items[0]?.id || ''} onChange={(e) => setForm((s) => ({ ...s, machine_id: e.target.value }))} className="h-11 w-full rounded-xl bg-input px-3 text-sm">
            {(machinesQ.data?.items ?? []).map((m) => <option key={m.id} value={m.id}>{m.code}</option>)}
          </select>
        </FormField>
        <div className="grid grid-cols-2 gap-3">
          <FormField label="Litres"><Input type="number" className="h-11" value={form.litres} onChange={(e) => setForm((s) => ({ ...s, litres: e.target.value }))} /></FormField>
          <FormField label="₹"><Input type="number" className="h-11" value={form.amount} onChange={(e) => setForm((s) => ({ ...s, amount: e.target.value }))} /></FormField>
        </div>
        <Button variant="primary" className="w-full h-11" onClick={() => addMut.mutate()}>{t('common.save')}</Button>
      </Card>

      <h2 className="text-sm font-bold text-muted-foreground">{t('operator.recentFills')}</h2>
      <div className="space-y-2">
        {(logsQ.data?.items ?? []).slice(0, 6).map((l) => (
          <Card key={l.id} variant="flat" className="rounded-2xl p-3 flex justify-between items-center text-sm border border-border/50">
            <div>
              <p className="font-bold">{l.machine_code}</p>
              <p className="text-xs text-muted-foreground">{formatDateIST(l.logged_at)}</p>
            </div>
            <div className="text-right tabular-nums">
              <p className="font-bold">{l.litres} L</p>
              <p className="text-xs text-muted-foreground">{formatINR(l.amount)}</p>
            </div>
          </Card>
        ))}
      </div>
    </div>
  );
}

export function OperatorEarningsPage() {
  const { t } = useTranslation();
  const user = useAuthStore((s) => s.user);
  const opId = user?.operator_id ?? 'default';
  const from = shiftDateString(todayIST(), -30);
  const to = todayIST();

  const payrollQ = useQuery({
    queryKey: ['op-my-payroll', opId],
    queryFn: () => request<OperatorPayroll>(`/operators/${opId}/payroll?from=${from}&to=${to}`),
  });

  if (payrollQ.isLoading) return <TableSkeleton rows={4} />;
  const p = payrollQ.data;

  return (
    <div className="space-y-4">
      <h1 className="text-xl font-extrabold">{t('operator.earningsTitle')}</h1>
      <div className="grid grid-cols-2 gap-3">
        <StatTile label={t('operator.totalHours')} value={`${p?.total_hours ?? '0'} h`} />
        <StatTile label={t('operator.totalPay')} value={formatINR(p?.total_pay ?? '0.00')} tone="success" />
      </div>
      <div className="space-y-2">
        {(p?.jobs ?? []).map((r) => (
          <Card key={r.job_id} variant="flat" className="rounded-2xl p-3.5 flex justify-between items-center text-sm border border-border/60">
            <div>
              <p className="font-bold">{r.service_name}</p>
              <p className="text-xs text-muted-foreground">{r.farmer_name} · {formatDateIST(r.date)}</p>
            </div>
            <div className="text-right tabular-nums">
              <p className="font-bold text-success">{formatINR(r.amount)}</p>
              <p className="text-xs text-muted-foreground">{r.hours} h</p>
            </div>
          </Card>
        ))}
      </div>
    </div>
  );
}

export function OperatorProfilePage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const { user, clearSession } = useAuthStore();
  const { theme, toggleTheme, language, toggleLanguage } = useUiStore();

  return (
    <div className="space-y-4">
      <Card variant="flat" className="rounded-[24px] p-5 border border-border/60 space-y-1">
        <p className="text-xl font-extrabold">{user?.name}</p>
        <p className="text-sm text-muted-foreground">{user?.phone}</p>
      </Card>
      <div className="space-y-2.5">
        <Button variant="flat" className="w-full h-12 justify-between" onClick={toggleLanguage}>
          <span className="flex items-center gap-2"><Languages className="h-4 w-4 text-primary" /> Language</span>
          <strong>{language === 'hi' ? 'हिंदी' : 'English'}</strong>
        </Button>
        <Button variant="flat" className="w-full h-12 justify-between" onClick={toggleTheme}>
          <span className="flex items-center gap-2">{theme === 'dark' ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />} Theme</span>
          <strong className="capitalize">{theme}</strong>
        </Button>
        <Button
          variant="destructive"
          className="w-full h-12 gap-2"
          onClick={() => {
            clearSession();
            navigate('/login', { replace: true });
          }}
        >
          <LogOut className="h-4 w-4" /> {t('auth.signOut')}
        </Button>
      </div>
    </div>
  );
}
