import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import {
  Bell,
  CalendarPlus,
  CheckCircle2,
  ExternalLink,
  IndianRupee,
  Languages,
  LogOut,
  Moon,
  Plus,
  Sun,
  ThumbsDown,
  ThumbsUp,
} from 'lucide-react';
import {
  Badge,
  Button,
  Card,
  ConfirmDialog,
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  EmptyState,
  FormField,
  Input,
  StatTile,
  StatusBadge,
  Textarea,
} from '@/components/ui';
import { mutate, request, type Paginated } from '@/lib/api/client';
import type {
  Booking,
  FairQueueEntry,
  Farmer,
  Field,
  Invoice,
  Job,
  NotificationItem,
  ToolRental,
} from '@/lib/api/types';
import { formatAcres, formatHours, formatINR, isPositiveMoney } from '@/lib/money';
import { calculateLateDays, formatDateIST } from '@/lib/dates';
import { buildUpiLink } from '@/lib/format';
import { useAuthStore } from '@/lib/stores/authStore';
import { useUiStore } from '@/lib/stores/uiStore';
import { AreaInput } from '@/components/shared/AreaInput';
import { BookingWizard } from '@/features/bookings/components/BookingWizard';
import { TableSkeleton } from '@/components/shared/LayoutHelpers';

export function FarmerHomePage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const qc = useQueryClient();
  const user = useAuthStore((s) => s.user);
  const farmerId = user?.farmer_id ?? '';

  const [disputeJob, setDisputeJob] = useState<Job | null>(null);
  const [disputeNote, setDisputeNote] = useState('');

  const farmerQ = useQuery({
    queryKey: ['farmer-me', farmerId],
    queryFn: () => request<Farmer>(`/farmers/${farmerId}`),
    enabled: Boolean(farmerId),
  });
  const bookingsQ = useQuery({
    queryKey: ['farmer-bookings', farmerId],
    queryFn: () => request<Paginated<Booking>>(`/bookings?farmer=${farmerId}&limit=10`),
    enabled: Boolean(farmerId),
  });
  const jobsQ = useQuery({
    queryKey: ['farmer-jobs', farmerId],
    queryFn: () => request<Paginated<Job>>(`/jobs?farmer_id=${farmerId}&status=completed&limit=10`),
    enabled: Boolean(farmerId),
  });
  const myPosQ = useQuery({
    queryKey: ['fairqueue-my-position'],
    queryFn: () => request<FairQueueEntry[]>('/fairqueue/my-position'),
  });

  const confirmMut = useMutation({
    mutationFn: (vars: { jobId: string; accept: boolean; note?: string }) =>
      mutate<{ invoice_number?: string }>(`/jobs/${vars.jobId}/confirm`, 'POST', {
        accept: vars.accept,
        farmer_note: vars.note ?? '',
      }),
    onSuccess: (res, vars) => {
      if (vars.accept) {
        toast.success(`काम पुष्ट हुआ! बिल ${res.invoice_number ?? ''} तैयार है।`);
      } else {
        toast.warning('आपत्ति दर्ज की गई। स्टाफ़ शीघ्र संपर्क करेगा।');
      }
      void qc.invalidateQueries({ queryKey: ['farmer-jobs', farmerId] });
      void qc.invalidateQueries({ queryKey: ['farmer-me', farmerId] });
      void qc.invalidateQueries({ queryKey: ['farmer-invoices', farmerId] });
      void qc.invalidateQueries({ queryKey: ['farmer-bookings', farmerId] });
      setDisputeJob(null);
      setDisputeNote('');
    },
  });

  if (bookingsQ.isLoading) return <TableSkeleton rows={4} />;

  const nextBk = (bookingsQ.data?.items ?? []).find((b) =>
    ['requested', 'scheduled', 'in_progress'].includes(b.status),
  );
  const completedJobs = jobsQ.data?.items ?? [];
  const dues = farmerQ.data?.outstanding_balance ?? '0.00';

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-extrabold">{t('farmer.greeting', { name: user?.name })}</h1>
        <p className="text-xs text-muted-foreground">{farmerQ.data?.village_name ?? 'Indore'}</p>
      </div>

      {/* Pending Job Confirmation Cards */}
      {completedJobs.map((job) => (
        <Card key={job.id} variant="flat" className="rounded-[24px] p-5 border-2 border-primary/50 space-y-3">
          <div className="flex items-start justify-between gap-2">
            <div>
              <p className="text-xs font-bold uppercase text-primary">{t('farmer.confirmJobTitle')}</p>
              <p className="text-lg font-extrabold">{job.service_name}</p>
              <p className="text-xs text-muted-foreground">
                {job.field_name} · {formatAcres(job.area_done_acres ?? job.area_acres)} · {job.billable_hours ? formatHours(job.billable_hours) : '—'}
              </p>
            </div>
            <StatusBadge status="completed" />
          </div>
          {job.photos.length > 0 && (
            <img src={job.photos[0]!.url} alt="Completed work" className="w-full h-36 object-cover rounded-2xl border border-border" />
          )}
          <div className="grid grid-cols-2 gap-2.5">
            <Button
              variant="success"
              className="h-12 gap-1.5"
              disabled={confirmMut.isPending}
              onClick={() => confirmMut.mutate({ jobId: job.id, accept: true })}
            >
              <ThumbsUp className="h-4 w-4" /> {t('farmer.confirmBtn')}
            </Button>
            <Button
              variant="destructive"
              className="h-12 gap-1.5"
              onClick={() => setDisputeJob(job)}
            >
              <ThumbsDown className="h-4 w-4" /> {t('farmer.disputeBtn')}
            </Button>
          </div>
        </Card>
      ))}

      <div className="grid grid-cols-1 gap-3">
        <StatTile
          label={t('farmer.outstandingDues')}
          value={formatINR(dues)}
          subtext={isPositiveMoney(dues) ? 'Tap to view bills & pay via UPI' : t('farmer.allClear')}
          icon={<IndianRupee className="h-5 w-5" />}
          tone={isPositiveMoney(dues) ? 'warning' : 'success'}
          onClick={() => navigate('/farmer/bills')}
        />
      </div>

      {/* FairQueue My Position Card */}
      {(myPosQ.data?.length ?? 0) > 0 && (
        <Card variant="flat" className="rounded-[24px] p-5 border border-primary/30 space-y-2.5">
          <div className="flex items-center justify-between gap-2">
            <p className="text-sm font-bold text-foreground">My Queue Position</p>
            <Badge variant="primary">FairQueue</Badge>
          </div>
          {myPosQ.data!.map((pos) => (
            <div
              key={pos.booking_id}
              className="rounded-xl bg-muted/50 px-3 py-2 text-xs space-y-1"
            >
              <div className="flex items-center justify-between gap-2">
                <span className="font-bold text-primary tabular-nums">
                  Rank #{pos.rank}
                  {pos.queue_size ? ` of ${pos.queue_size}` : ''}
                </span>
                <div className="flex gap-1">
                  {pos.flags?.starvation_guard && <Badge variant="warning">Priority boost</Badge>}
                  {pos.flags?.at_risk && <Badge variant="destructive">Urgent</Badge>}
                </div>
              </div>
              <p className="text-muted-foreground">{pos.explanation_hi || pos.explanation}</p>
            </div>
          ))}
        </Card>
      )}

      <Card variant="flat" className="rounded-[24px] p-5 border border-border/60 space-y-2">
        <p className="text-xs font-bold uppercase text-muted-foreground">{t('farmer.nextBooking')}</p>
        {nextBk ? (
          <div className="flex items-center justify-between gap-2">
            <div>
              <p className="text-base font-extrabold">{nextBk.service_name}</p>
              <p className="text-xs text-muted-foreground">
                {formatDateIST(nextBk.requested_date)} · {nextBk.field_name}
              </p>
            </div>
            <StatusBadge status={nextBk.status} />
          </div>
        ) : (
          <p className="text-sm text-muted-foreground">{t('farmer.noNextBooking')}</p>
        )}
      </Card>

      <Button
        variant="primary"
        className="w-full h-14 text-base font-bold gap-2 rounded-[20px]"
        onClick={() => navigate('/farmer/book')}
      >
        <CalendarPlus className="h-5 w-5" /> {t('farmer.bookMachine')}
      </Button>

      <Dialog open={Boolean(disputeJob)} onOpenChange={(o) => !o && setDisputeJob(null)}>
        <DialogContent>
          <DialogHeader><DialogTitle>{t('farmer.disputeBtn')}</DialogTitle></DialogHeader>
          <FormField label={t('common.reason')} required>
            <Textarea
              value={disputeNote}
              onChange={(e) => setDisputeNote(e.target.value)}
              placeholder={t('farmer.disputeNotePlaceholder')}
            />
          </FormField>
          <DialogFooter>
            <Button variant="flat" onClick={() => setDisputeJob(null)}>{t('common.cancel')}</Button>
            <Button
              variant="destructive"
              disabled={!disputeNote.trim()}
              onClick={() => confirmMut.mutate({ jobId: disputeJob!.id, accept: false, note: disputeNote })}
            >
              {t('common.submit')}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}

export function FarmerBookPage() {
  const user = useAuthStore((s) => s.user);
  return <BookingWizard preselectedFarmerId={user?.farmer_id ?? undefined} redirectAfter="/farmer/bookings" />;
}

export function FarmerBookingsPage() {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const user = useAuthStore((s) => s.user);
  const farmerId = user?.farmer_id ?? '';
  const [cancelling, setCancelling] = useState<Booking | null>(null);
  const [reason, setReason] = useState('');

  const bookingsQ = useQuery({
    queryKey: ['farmer-bookings', farmerId],
    queryFn: () => request<Paginated<Booking>>(`/bookings?farmer=${farmerId}&limit=30`),
    enabled: Boolean(farmerId),
  });

  const cancelMut = useMutation({
    mutationFn: () => mutate(`/bookings/${cancelling!.id}/cancel`, 'POST', { reason }),
    onSuccess: () => {
      toast.success('Booking cancelled');
      void qc.invalidateQueries({ queryKey: ['farmer-bookings', farmerId] });
      setCancelling(null);
      setReason('');
    },
  });

  if (bookingsQ.isLoading) return <TableSkeleton rows={4} />;
  const items = bookingsQ.data?.items ?? [];

  return (
    <div className="space-y-4">
      <h1 className="text-xl font-extrabold">{t('nav.farmerBookings')}</h1>
      {items.length === 0 ? (
        <EmptyState title={t('farmer.noNextBooking')} />
      ) : (
        <div className="space-y-3">
          {items.map((b) => (
            <Card key={b.id} variant="flat" className="rounded-[22px] p-4 border border-border/60 space-y-2">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <p className="font-bold">{b.service_name}</p>
                  <p className="text-xs text-muted-foreground">
                    {formatDateIST(b.requested_date)} · {b.field_name} ({formatAcres(b.area_acres)})
                  </p>
                </div>
                <StatusBadge status={b.status} />
              </div>
              {['requested', 'scheduled'].includes(b.status) && (
                <Button size="sm" variant="ghost" className="text-destructive px-0 h-8" onClick={() => setCancelling(b)}>
                  {t('bookings.cancelBooking')}
                </Button>
              )}
            </Card>
          ))}
        </div>
      )}
      <ConfirmDialog
        open={Boolean(cancelling)}
        onOpenChange={(o) => !o && setCancelling(null)}
        title={t('bookings.cancelBooking')}
        description={t('bookings.cancelReasonPrompt')}
        destructive
        onConfirm={() => cancelMut.mutate()}
      >
        <Textarea value={reason} onChange={(e) => setReason(e.target.value)} placeholder="Reason..." />
      </ConfirmDialog>
    </div>
  );
}

export function FarmerBillsPage() {
  const { t } = useTranslation();
  const user = useAuthStore((s) => s.user);
  const farmerId = user?.farmer_id ?? '';
  const upiVpa = import.meta.env.VITE_UPI_VPA || 'dhartiagri@upi';
  const upiName = import.meta.env.VITE_UPI_PAYEE_NAME || 'Dharti Agri Rentals';

  const invQ = useQuery({
    queryKey: ['farmer-invoices', farmerId],
    queryFn: () => request<Paginated<Invoice>>(`/invoices?farmer_id=${farmerId}&limit=30`),
    enabled: Boolean(farmerId),
  });

  if (invQ.isLoading) return <TableSkeleton rows={4} />;
  const items = invQ.data?.items ?? [];

  return (
    <div className="space-y-4">
      <h1 className="text-xl font-extrabold">{t('nav.farmerBills')}</h1>
      <p className="text-xs text-muted-foreground">{t('billing.upiManualNote')}</p>
      {items.length === 0 ? (
        <EmptyState title={t('farmer.allClear')} />
      ) : (
        <div className="space-y-3">
          {items.map((inv) => (
            <Card key={inv.id} variant="flat" className="rounded-[22px] p-4 border border-border/60 space-y-3">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <p className="font-mono text-xs font-bold text-muted-foreground">{inv.invoice_number}</p>
                  <p className="font-extrabold text-lg tabular-nums">{formatINR(inv.total)}</p>
                  <p className="text-xs text-muted-foreground">{formatDateIST(inv.issued_at)} · {t('common.noGstNote')}</p>
                </div>
                <StatusBadge status={inv.status} />
              </div>
              {isPositiveMoney(inv.balance) && inv.status !== 'void' && (
                <a
                  href={buildUpiLink({
                    vpa: upiVpa,
                    payeeName: upiName,
                    amount: inv.balance,
                    note: inv.invoice_number,
                  })}
                  className="inline-flex h-11 w-full items-center justify-center gap-2 rounded-xl bg-primary text-primary-foreground text-sm font-bold shadow-neu-raised-sm"
                >
                  <ExternalLink className="h-4 w-4" />
                  {t('billing.payViaUpi')} ({formatINR(inv.balance)})
                </a>
              )}
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}

export function FarmerToolsPage() {
  const { t } = useTranslation();
  const user = useAuthStore((s) => s.user);
  const farmerId = user?.farmer_id ?? '';

  const rentalsQ = useQuery({
    queryKey: ['farmer-tools', farmerId],
    queryFn: () => request<Paginated<ToolRental>>('/tool-rentals?limit=50'),
  });
  const mine = (rentalsQ.data?.items ?? []).filter((r) => r.farmer_id === farmerId);

  return (
    <div className="space-y-4">
      <h1 className="text-xl font-extrabold">{t('farmer.myRentals')}</h1>
      {mine.length === 0 ? (
        <EmptyState title="No tool rentals" />
      ) : (
        <div className="space-y-3">
          {mine.map((r) => {
            const late = r.status === 'overdue' ? calculateLateDays(r.due_at) : 0;
            return (
              <Card key={r.id} variant="flat" className="rounded-[22px] p-4 border border-border/60 flex items-center justify-between gap-2">
                <div>
                  <p className="font-bold">{r.tool_code} ({r.tool_type})</p>
                  <p className="text-xs text-muted-foreground">Due: {formatDateIST(r.due_at)}</p>
                  {late > 0 && <Badge variant="destructive" className="mt-1">{t('tools.daysLate', { days: late })}</Badge>}
                </div>
                <StatusBadge status={r.status} />
              </Card>
            );
          })}
        </div>
      )}
    </div>
  );
}

export function FarmerMorePage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const qc = useQueryClient();
  const { user, clearSession } = useAuthStore();
  const { theme, toggleTheme, language, toggleLanguage } = useUiStore();
  const farmerId = user?.farmer_id ?? '';

  const [addFieldOpen, setAddFieldOpen] = useState(false);
  const [fldForm, setFldForm] = useState({ name: '', value: '3', unit: 'bigha' as 'acre' | 'bigha', crop: 'soybean' });

  const fieldsQ = useQuery({
    queryKey: ['farmer-fields', farmerId],
    queryFn: () => request<Field[]>(`/farmers/${farmerId}/fields`),
    enabled: Boolean(farmerId),
  });
  const notifQ = useQuery({
    queryKey: ['farmer-notifications', farmerId],
    queryFn: () => request<Paginated<NotificationItem>>(`/notifications?farmer_id=${farmerId}`),
    enabled: Boolean(farmerId),
  });

  const addFldMut = useMutation({
    mutationFn: () =>
      mutate('/fields', 'POST', {
        farmer_id: farmerId,
        name: fldForm.name || 'New Plot',
        entered_value: Number(fldForm.value),
        entered_unit: fldForm.unit,
        crop: fldForm.crop,
      }),
    onSuccess: () => {
      toast.success('Field added');
      void qc.invalidateQueries({ queryKey: ['farmer-fields', farmerId] });
      setAddFieldOpen(false);
    },
  });

  return (
    <div className="space-y-5">
      <div className="space-y-2.5">
        <div className="flex items-center justify-between">
          <h2 className="text-lg font-extrabold">{t('farmer.myFields')}</h2>
          <Button size="sm" variant="flat" className="gap-1" onClick={() => setAddFieldOpen(true)}>
            <Plus className="h-4 w-4" /> {t('common.add')}
          </Button>
        </div>
        {(fieldsQ.data ?? []).map((f) => (
          <Card key={f.id} variant="flat" className="rounded-2xl p-3.5 border border-border/60 flex justify-between text-sm">
            <div>
              <p className="font-bold">{f.name}</p>
              <p className="text-xs text-muted-foreground capitalize">{f.crop}</p>
            </div>
            <span className="font-bold tabular-nums">{formatAcres(f.area_acres)}</span>
          </Card>
        ))}
      </div>

      <div className="space-y-2">
        <h2 className="text-lg font-extrabold flex items-center gap-2"><Bell className="h-4 w-4 text-primary" /> {t('nav.notifications')}</h2>
        {(notifQ.data?.items ?? []).slice(0, 5).map((n) => (
          <Card key={n.id} variant="flat" className="rounded-2xl p-3 text-xs border border-border/60 space-y-1">
            <p className="font-medium text-foreground">{n.body}</p>
            <p className="text-muted-foreground">{formatDateIST(n.created_at)}</p>
          </Card>
        ))}
      </div>

      <div className="space-y-2.5 pt-2">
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

      <Dialog open={addFieldOpen} onOpenChange={setAddFieldOpen}>
        <DialogContent>
          <DialogHeader><DialogTitle>{t('common.add')} {t('common.field')}</DialogTitle></DialogHeader>
          <div className="space-y-3">
            <FormField label="Field Name"><Input value={fldForm.name} onChange={(e) => setFldForm((s) => ({ ...s, name: e.target.value }))} placeholder="South Plot" /></FormField>
            <FormField label="Area"><AreaInput value={fldForm.value} unit={fldForm.unit} onChangeValue={(v) => setFldForm((s) => ({ ...s, value: v }))} onChangeUnit={(u) => setFldForm((s) => ({ ...s, unit: u }))} /></FormField>
            <FormField label="Crop"><Input value={fldForm.crop} onChange={(e) => setFldForm((s) => ({ ...s, crop: e.target.value }))} /></FormField>
          </div>
          <DialogFooter>
            <Button variant="flat" onClick={() => setAddFieldOpen(false)}>{t('common.cancel')}</Button>
            <Button variant="primary" onClick={() => addFldMut.mutate()}><CheckCircle2 className="h-4 w-4 mr-1" /> {t('common.save')}</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
