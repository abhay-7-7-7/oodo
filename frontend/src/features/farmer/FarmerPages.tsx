import { useEffect, useMemo, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import {
  Activity,
  Bell,
  CalendarPlus,
  CheckCircle2,
  CloudRain,
  ExternalLink,
  IndianRupee,
  Languages,
  LogOut,
  Moon,
  Pencil,
  Plus,
  Sun,
  Trash2,
  User as UserIcon,
  X,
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
  ErrorState,
  FormField,
  Input,
  StatTile,
  StatusBadge,
  Textarea,
} from '@/components/ui';
import { mutate, request, type Paginated } from '@/lib/api/client';
import { ApiError } from '@/lib/api/errors';
import type {
  AgriPulseFarmerAlert,
  Booking,
  FairQueueEntry,
  Farmer,
  FarmerActivityFeedResponse,
  Field,
  Invoice,
  Job,
  NotificationItem,
  ToolRental,
  Village,
} from '@/lib/api/types';
import { DataSourceChip } from '@/features/agripulse/DataSourceBanner';
import { formatAcres, formatINR, isPositiveMoney } from '@/lib/money';
import { calculateLateDays, formatDateIST, formatRelativeTime } from '@/lib/dates';
import { buildUpiLink } from '@/lib/format';
import { useAuthStore } from '@/lib/stores/authStore';
import { useUiStore } from '@/lib/stores/uiStore';
import { AreaInput } from '@/components/shared/AreaInput';
import { BookingWizard } from '@/features/bookings/components/BookingWizard';
import { TableSkeleton } from '@/components/shared/LayoutHelpers';
import { FarmerBillCalcAccordion, FarmerConfirmCard } from '@/features/fieldproof/FarmerConfirmCard';

const STATUS_TIMELINE = ['requested', 'scheduled', 'in_progress', 'completed', 'verified'] as const;

function BookingStatusTimeline({ status }: { status: string }) {
  const { t } = useTranslation();
  if (status === 'cancelled') {
    return (
      <div className="pt-1">
        <StatusBadge status="cancelled" />
      </div>
    );
  }
  const activeIdx = Math.max(0, STATUS_TIMELINE.indexOf(status as (typeof STATUS_TIMELINE)[number]));
  const labels: Record<(typeof STATUS_TIMELINE)[number], string> = {
    requested: t('farmerExt.stepRequested'),
    scheduled: t('farmerExt.stepScheduled'),
    in_progress: t('farmerExt.stepInProgress'),
    completed: t('farmerExt.stepCompleted'),
    verified: t('farmerExt.stepVerified'),
  };

  return (
    <ol className="grid grid-cols-5 gap-1 pt-2" aria-label="Booking progress">
      {STATUS_TIMELINE.map((st, idx) => {
        const done = idx <= activeIdx;
        return (
          <li key={st} className="flex flex-col items-center text-center gap-1">
            <div
              className={`h-1.5 w-full rounded-full transition-colors ${
                done ? 'bg-primary' : 'bg-muted'
              }`}
            />
            <span
              className={`text-[10px] leading-tight truncate max-w-full ${
                done ? 'font-bold text-foreground' : 'text-muted-foreground'
              }`}
            >
              {labels[st]}
            </span>
          </li>
        );
      })}
    </ol>
  );
}

function AgriPulseFarmerBanner({
  alerts,
  onDismiss,
}: {
  alerts: AgriPulseFarmerAlert[];
  onDismiss: (id: number) => void;
}) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  if (alerts.length === 0) return null;

  return (
    <div className="space-y-2.5">
      {alerts.map((alert) => (
        <Card
          key={alert.trigger_id}
          variant="flat"
          className="rounded-[24px] border border-warning/60 bg-warning/10 p-4 space-y-2.5"
        >
          <div className="flex items-start justify-between gap-2">
            <div className="flex items-center gap-2">
              <CloudRain className="h-5 w-5 text-warning-dark dark:text-warning-light shrink-0" />
              <div className="flex flex-wrap items-center gap-1.5">
                <span className="text-xs font-extrabold text-foreground">
                  {alert.village_name} · {alert.service_name}
                </span>
                <DataSourceChip source={alert.data_source} showAttribution={false} />
              </div>
            </div>
            <button
              type="button"
              aria-label="Dismiss weather alert"
              onClick={() => onDismiss(alert.trigger_id)}
              className="text-muted-foreground hover:text-foreground min-h-[28px] min-w-[28px] flex items-center justify-center"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
          <p className="text-sm font-semibold text-foreground leading-relaxed">
            {alert.message_hi}
          </p>
          <div className="flex items-center justify-between gap-2 pt-1">
            <span className="text-[11px] text-muted-foreground tabular-nums">
              Rain: {alert.cumulative_mm} / {alert.threshold_mm} mm
            </span>
            <Button
              size="sm"
              variant="primary"
              onClick={() =>
                navigate(
                  `/farmer/book?service_id=${encodeURIComponent(alert.service_id)}&requested_date=${encodeURIComponent(alert.window_start)}`,
                )
              }
            >
              {t('agripulse.farmerBookNow')}
            </Button>
          </div>
        </Card>
      ))}
    </div>
  );
}

export function FarmerHomePage() {
  const { t, i18n } = useTranslation();
  const navigate = useNavigate();
  const user = useAuthStore((s) => s.user);
  const farmerId = user?.farmer_id ?? '';
  const isHi = i18n.language === 'hi';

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
    refetchInterval: 10_000,
  });
  const myAlertsQ = useQuery({
    queryKey: ['agripulse', 'my-alerts'],
    queryFn: () => request<AgriPulseFarmerAlert[]>('/agripulse/my-alerts'),
  });
  const activityQ = useQuery({
    queryKey: ['farmer-activity', farmerId],
    queryFn: () => request<FarmerActivityFeedResponse>('/activity/farmer?limit=8'),
    enabled: Boolean(farmerId),
  });
  const [dismissedAlertIds, setDismissedAlertIds] = useState<number[]>([]);

  if (bookingsQ.isLoading) return <TableSkeleton rows={4} />;
  if (bookingsQ.isError) {
    return (
      <ErrorState
        title={t('common.errorTitle')}
        message={bookingsQ.error.message}
        retryLabel={t('common.retry')}
        onRetry={() => void bookingsQ.refetch()}
      />
    );
  }

  const nextBk = (bookingsQ.data?.items ?? []).find((b) =>
    ['requested', 'scheduled', 'in_progress'].includes(b.status),
  );
  const completedJobs = jobsQ.data?.items ?? [];
  const dues = farmerQ.data?.outstanding_balance ?? '0.00';
  const visibleAlerts = (myAlertsQ.data ?? []).filter(
    (a) => !dismissedAlertIds.includes(a.trigger_id),
  );
  const activityItems = activityQ.data?.items ?? [];

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-extrabold">{t('farmer.greeting', { name: user?.name })}</h1>
        <p className="text-xs text-muted-foreground">{farmerQ.data?.village_name ?? 'Indore'}</p>
      </div>

      <AgriPulseFarmerBanner
        alerts={visibleAlerts}
        onDismiss={(id) => setDismissedAlertIds((prev) => [...prev, id])}
      />

      {/* Pending Job Confirmation Cards */}
      {completedJobs.map((job) => (
        <FarmerConfirmCard key={job.id} job={job} />
      ))}

      <div className="grid grid-cols-1 gap-3">
        <StatTile
          label={t('farmer.outstandingDues')}
          value={formatINR(dues)}
          subtext={isPositiveMoney(dues) ? t('billing.upiManualNote') : t('farmer.allClear')}
          icon={<IndianRupee className="h-5 w-5" />}
          tone={isPositiveMoney(dues) ? 'warning' : 'success'}
          onClick={() => navigate('/farmer/bills')}
        />
      </div>

      {/* Live FairQueue Position Card (no raw numerical score) */}
      {(myPosQ.data?.length ?? 0) > 0 && (
        <Card variant="flat" className="rounded-[24px] p-5 border border-primary/30 space-y-2.5">
          <div className="flex items-center justify-between gap-2">
            <p className="text-sm font-bold text-foreground">{t('farmerExt.liveQueueTitle')}</p>
            <Badge variant="primary">FairQueue</Badge>
          </div>
          {myPosQ.data!.map((pos) => (
            <div
              key={pos.booking_id}
              className="rounded-xl bg-muted/50 px-3 py-2.5 text-xs space-y-1"
            >
              <div className="flex items-center justify-between gap-2">
                <span className="font-bold text-primary tabular-nums">
                  {t('farmerExt.queueRankBadge', {
                    rank: pos.rank,
                    total: pos.queue_size ?? '—',
                  })}
                </span>
                <div className="flex gap-1">
                  {pos.flags?.starvation_guard && <Badge variant="warning">Priority boost</Badge>}
                  {pos.flags?.at_risk && <Badge variant="destructive">Urgent</Badge>}
                </div>
              </div>
              <p className="text-muted-foreground leading-relaxed">
                {isHi ? pos.explanation_hi || pos.explanation : pos.explanation || pos.explanation_hi}
              </p>
            </div>
          ))}
        </Card>
      )}

      <Card variant="flat" className="rounded-[24px] p-5 border border-border/60 space-y-2">
        <p className="text-xs font-bold uppercase text-muted-foreground">{t('farmer.nextBooking')}</p>
        {nextBk ? (
          <>
            <div className="flex items-center justify-between gap-2">
              <div>
                <p className="text-base font-extrabold">{nextBk.service_name}</p>
                <p className="text-xs text-muted-foreground">
                  {formatDateIST(nextBk.requested_date)} · {nextBk.field_name}
                </p>
              </div>
              <StatusBadge status={nextBk.status} />
            </div>
            <BookingStatusTimeline status={nextBk.status} />
          </>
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

      {/* Farmer Recent Updates from GET /activity/farmer */}
      <Card variant="flat" className="rounded-[24px] p-4 border border-border/60 space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-extrabold flex items-center gap-1.5">
            <Activity className="h-4 w-4 text-primary" /> {t('farmerExt.recentUpdates')}
          </h2>
        </div>
        {activityItems.length === 0 ? (
          <p className="text-xs text-muted-foreground">{t('farmerExt.noUpdates')}</p>
        ) : (
          <ul className="space-y-2">
            {activityItems.slice(0, 5).map((ev) => (
              <li
                key={ev.id}
                className="rounded-xl bg-muted/40 px-3 py-2 text-xs space-y-0.5 border border-border/40"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="font-bold text-foreground">
                    {isHi ? ev.title_hi : ev.title_en}
                  </span>
                  <span className="text-[11px] text-muted-foreground shrink-0 tabular-nums">
                    {formatRelativeTime(ev.at, i18n.language)}
                  </span>
                </div>
                <p className="text-muted-foreground">{isHi ? ev.detail_hi : ev.detail_en}</p>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  );
}

export function FarmerBookPage() {
  const user = useAuthStore((s) => s.user);
  const [searchParams] = useSearchParams();
  return (
    <BookingWizard
      preselectedFarmerId={user?.farmer_id ?? undefined}
      preselectedServiceId={searchParams.get('service_id') ?? undefined}
      preselectedDate={searchParams.get('requested_date') ?? undefined}
      showSuccessChecklist
      redirectAfter="/farmer/bookings"
    />
  );
}

export function FarmerBookingsPage() {
  const { t, i18n } = useTranslation();
  const qc = useQueryClient();
  const user = useAuthStore((s) => s.user);
  const farmerId = user?.farmer_id ?? '';
  const isHi = i18n.language === 'hi';
  const [cancelling, setCancelling] = useState<Booking | null>(null);
  const [reason, setReason] = useState('');
  const [dismissedAlertIds, setDismissedAlertIds] = useState<number[]>([]);

  const bookingsQ = useQuery({
    queryKey: ['farmer-bookings', farmerId],
    queryFn: () => request<Paginated<Booking>>(`/bookings?farmer=${farmerId}&limit=30`),
    enabled: Boolean(farmerId),
  });
  const myPosQ = useQuery({
    queryKey: ['fairqueue-my-position'],
    queryFn: () => request<FairQueueEntry[]>('/fairqueue/my-position'),
    refetchInterval: 10_000,
  });
  const myAlertsQ = useQuery({
    queryKey: ['agripulse', 'my-alerts'],
    queryFn: () => request<AgriPulseFarmerAlert[]>('/agripulse/my-alerts'),
  });

  const cancelMut = useMutation({
    mutationFn: () => mutate(`/bookings/${cancelling!.id}/cancel`, 'POST', { reason }),
    onSuccess: () => {
      toast.success(t('bookings.cancelBooking'));
      void qc.invalidateQueries({ queryKey: ['farmer-bookings', farmerId] });
      void qc.invalidateQueries({ queryKey: ['fairqueue-my-position'] });
      void qc.invalidateQueries({ queryKey: ['farmer-activity', farmerId] });
      setCancelling(null);
      setReason('');
    },
    onError: (err) => toast.error(err instanceof Error ? err.message : t('common.errorTitle')),
  });

  const posMap = useMemo(() => {
    const map = new Map<string, FairQueueEntry>();
    for (const p of myPosQ.data ?? []) {
      map.set(p.booking_id, p);
    }
    return map;
  }, [myPosQ.data]);

  if (bookingsQ.isLoading) return <TableSkeleton rows={4} />;
  if (bookingsQ.isError) {
    return (
      <ErrorState
        title={t('common.errorTitle')}
        message={bookingsQ.error.message}
        retryLabel={t('common.retry')}
        onRetry={() => void bookingsQ.refetch()}
      />
    );
  }

  const items = bookingsQ.data?.items ?? [];
  const visibleAlerts = (myAlertsQ.data ?? []).filter(
    (a) => !dismissedAlertIds.includes(a.trigger_id),
  );

  return (
    <div className="space-y-4">
      <h1 className="text-xl font-extrabold">{t('nav.farmerBookings')}</h1>

      <AgriPulseFarmerBanner
        alerts={visibleAlerts}
        onDismiss={(id) => setDismissedAlertIds((prev) => [...prev, id])}
      />

      {items.length === 0 ? (
        <EmptyState title={t('farmer.noNextBooking')} />
      ) : (
        <div className="space-y-3">
          {items.map((b) => {
            const pos = posMap.get(b.id);
            return (
              <Card key={b.id} variant="flat" className="rounded-[22px] p-4 border border-border/60 space-y-2.5">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <p className="font-bold">{b.service_name}</p>
                    <p className="text-xs text-muted-foreground">
                      {formatDateIST(b.requested_date)} · {b.field_name} ({formatAcres(b.area_acres)})
                    </p>
                  </div>
                  <StatusBadge status={b.status} />
                </div>

                {pos && (
                  <div className="rounded-xl bg-primary/5 border border-primary/20 px-3 py-2 text-xs space-y-0.5">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-bold text-primary tabular-nums">
                        {t('farmerExt.queueRankBadge', {
                          rank: pos.rank,
                          total: pos.queue_size ?? '—',
                        })}
                      </span>
                      {pos.flags?.starvation_guard && <Badge variant="warning">Priority boost</Badge>}
                    </div>
                    <p className="text-muted-foreground">
                      {isHi
                        ? pos.explanation_hi || pos.explanation
                        : pos.explanation || pos.explanation_hi}
                    </p>
                  </div>
                )}

                <BookingStatusTimeline status={b.status} />

                {['requested', 'scheduled'].includes(b.status) && (
                  <Button
                    size="sm"
                    variant="ghost"
                    className="text-destructive px-0 h-9 min-h-[36px]"
                    onClick={() => setCancelling(b)}
                  >
                    {t('bookings.cancelBooking')}
                  </Button>
                )}
              </Card>
            );
          })}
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
  if (invQ.isError) {
    return (
      <ErrorState
        title={t('common.errorTitle')}
        message={invQ.error.message}
        retryLabel={t('common.retry')}
        onRetry={() => void invQ.refetch()}
      />
    );
  }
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
              <FarmerBillCalcAccordion invoice={inv} />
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
  const { t, i18n } = useTranslation();
  const navigate = useNavigate();
  const qc = useQueryClient();
  const { user, setUser, clearSession } = useAuthStore();
  const { theme, toggleTheme, language, setLanguage } = useUiStore();
  const farmerId = user?.farmer_id ?? '';
  const isHi = i18n.language === 'hi';

  const farmerQ = useQuery({
    queryKey: ['farmer-me', farmerId],
    queryFn: () => request<Farmer>(`/farmers/${farmerId}`),
    enabled: Boolean(farmerId),
  });
  const villagesQ = useQuery({
    queryKey: ['villages-all'],
    queryFn: () => request<Paginated<Village>>('/villages?limit=50'),
  });
  const fieldsQ = useQuery({
    queryKey: ['farmer-fields', farmerId],
    queryFn: () => request<Field[]>(`/farmers/${farmerId}/fields`),
    enabled: Boolean(farmerId),
  });
  const bookingsQ = useQuery({
    queryKey: ['farmer-bookings', farmerId],
    queryFn: () => request<Paginated<Booking>>(`/bookings?farmer=${farmerId}&limit=50`),
    enabled: Boolean(farmerId),
  });
  const activityQ = useQuery({
    queryKey: ['farmer-activity', farmerId],
    queryFn: () => request<FarmerActivityFeedResponse>('/activity/farmer?limit=15'),
    enabled: Boolean(farmerId),
  });
  const notifQ = useQuery({
    queryKey: ['farmer-notifications', farmerId],
    queryFn: () => request<Paginated<NotificationItem>>(`/notifications?farmer_id=${farmerId}`),
    enabled: Boolean(farmerId),
  });

  // Profile state synced when farmer loads
  const [profileForm, setProfileForm] = useState({
    name: user?.name ?? '',
    village_id: farmerQ.data?.village_id ?? '',
  });
  useEffect(() => {
    if (farmerQ.data) {
      setProfileForm({
        name: farmerQ.data.name,
        village_id: farmerQ.data.village_id,
      });
    }
  }, [farmerQ.data]);

  const villages = (villagesQ.data?.items ?? []).filter((v) => !(v as Village & { is_depot?: boolean }).is_depot);
  const activeVillage = villages.find((v) => v.id === (profileForm.village_id || farmerQ.data?.village_id));
  const bighaFactor = activeVillage?.bigha_to_acre ?? '0.6250';

  const saveProfileMut = useMutation({
    mutationFn: () =>
      mutate<Farmer>(`/farmers/${farmerId}`, 'PATCH', {
        name: profileForm.name.trim() || undefined,
        village_id: profileForm.village_id || undefined,
        language,
      }),
    onSuccess: (updated) => {
      if (user) {
        setUser({ ...user, name: updated.name, language });
      }
      void qc.invalidateQueries({ queryKey: ['farmer-me', farmerId] });
      toast.success(t('farmerExt.profileUpdated'));
    },
    onError: (err) => {
      if (err instanceof ApiError && err.status === 403) {
        toast.info(t('farmerExt.profileStaffHint'));
      } else {
        toast.error(err instanceof Error ? err.message : t('common.errorTitle'));
      }
    },
  });

  // Field create / edit / delete dialogs
  const [fieldModal, setFieldModal] = useState<{ mode: 'add' | 'edit'; field?: Field } | null>(null);
  const [fldForm, setFldForm] = useState({
    name: '',
    value: '3',
    unit: 'bigha' as 'acre' | 'bigha',
    crop: 'soybean',
  });
  const [deletingField, setDeletingField] = useState<Field | null>(null);

  const openAddField = () => {
    setFldForm({ name: '', value: '3', unit: 'bigha', crop: 'soybean' });
    setFieldModal({ mode: 'add' });
  };

  const openEditField = (f: Field) => {
    setFldForm({
      name: f.name,
      value: String(f.entered_value ?? f.area_acres),
      unit: f.entered_unit ?? 'bigha',
      crop: f.crop ?? 'soybean',
    });
    setFieldModal({ mode: 'edit', field: f });
  };

  const saveFieldMut = useMutation({
    mutationFn: () => {
      if (fieldModal?.mode === 'edit' && fieldModal.field) {
        return mutate<Field>(`/fields/${fieldModal.field.id}`, 'PATCH', {
          name: fldForm.name.trim() || fieldModal.field.name,
          entered_value: Number(fldForm.value),
          entered_unit: fldForm.unit,
          crop: fldForm.crop,
        });
      }
      return mutate<Field>('/fields', 'POST', {
        farmer_id: farmerId,
        village_id: farmerQ.data?.village_id,
        name: fldForm.name.trim() || 'New Plot',
        entered_value: Number(fldForm.value),
        entered_unit: fldForm.unit,
        crop: fldForm.crop,
      });
    },
    onSuccess: () => {
      toast.success(fieldModal?.mode === 'edit' ? t('farmerExt.fieldUpdated') : 'Field added');
      void qc.invalidateQueries({ queryKey: ['farmer-fields', farmerId] });
      setFieldModal(null);
    },
    onError: (err) => {
      if (err instanceof ApiError && err.status === 403) {
        toast.info(t('farmerExt.profileStaffHint'));
      } else {
        toast.error(err instanceof Error ? err.message : t('common.errorTitle'));
      }
    },
  });

  const deleteFieldMut = useMutation({
    mutationFn: async (f: Field) => {
      const hasOpenBooking = (bookingsQ.data?.items ?? []).some(
        (b) =>
          b.field_id === f.id &&
          ['requested', 'scheduled', 'in_progress'].includes(b.status),
      );
      if (hasOpenBooking) {
        throw new Error(t('farmerExt.deleteFieldBlocked'));
      }
      return mutate(`/fields/${f.id}`, 'DELETE');
    },
    onSuccess: () => {
      toast.success(t('farmerExt.fieldDeleted'));
      void qc.invalidateQueries({ queryKey: ['farmer-fields', farmerId] });
      setDeletingField(null);
    },
    onError: (err) => {
      if (err instanceof ApiError && (err.status === 403 || err.status === 404 || err.status === 405)) {
        toast.error(t('farmerExt.deleteFieldOfficeOnly'));
      } else {
        toast.error(err instanceof Error ? err.message : t('common.errorTitle'));
      }
      setDeletingField(null);
    },
  });

  return (
    <div className="space-y-5">
      {/* Farmer Profile Card */}
      <Card variant="flat" className="rounded-[24px] p-4 border border-border/60 space-y-3">
        <div className="flex items-center gap-2">
          <UserIcon className="h-4 w-4 text-primary" />
          <h1 className="text-lg font-extrabold">{t('farmerExt.profileTitle')}</h1>
        </div>
        <div className="grid grid-cols-1 gap-3">
          <FormField label={t('common.farmer')}>
            <Input
              value={profileForm.name}
              onChange={(e) => setProfileForm((s) => ({ ...s, name: e.target.value }))}
            />
          </FormField>
          <FormField label={t('farmerExt.phoneReadonly')}>
            <Input value={farmerQ.data?.phone ?? user?.phone ?? ''} readOnly disabled />
          </FormField>
          <FormField label={t('common.village')}>
            <select
              aria-label={t('common.village')}
              value={profileForm.village_id}
              onChange={(e) => setProfileForm((s) => ({ ...s, village_id: e.target.value }))}
              className="h-11 w-full rounded-xl bg-input px-3 text-sm"
            >
              {villages.map((v) => (
                <option key={v.id} value={v.id}>
                  {v.name} (1 {t('common.bigha')} = {Number(v.bigha_to_acre).toFixed(2)} ac)
                </option>
              ))}
            </select>
          </FormField>
          <div className="flex items-center justify-between gap-2 pt-1">
            <span className="text-xs font-semibold text-muted-foreground">
              {t('farmerExt.preferredLanguage')}
            </span>
            <div className="flex gap-1.5">
              <Button
                size="sm"
                variant={language === 'hi' ? 'primary' : 'flat'}
                onClick={() => setLanguage('hi')}
              >
                हिंदी
              </Button>
              <Button
                size="sm"
                variant={language === 'en' ? 'primary' : 'flat'}
                onClick={() => setLanguage('en')}
              >
                EN
              </Button>
            </div>
          </div>
          <Button
            variant="primary"
            className="w-full h-11 font-bold"
            disabled={saveProfileMut.isPending || !farmerId}
            onClick={() => saveProfileMut.mutate()}
          >
            {t('farmerExt.saveProfile')}
          </Button>
        </div>
      </Card>

      {/* Fields Management */}
      <div className="space-y-2.5">
        <div className="flex items-center justify-between">
          <h2 className="text-lg font-extrabold">{t('farmer.myFields')}</h2>
          <Button size="sm" variant="flat" className="gap-1 min-h-[40px]" onClick={openAddField}>
            <Plus className="h-4 w-4" /> {t('common.add')}
          </Button>
        </div>
        {(fieldsQ.data ?? []).length === 0 ? (
          <EmptyState title={t('common.noData')} />
        ) : (
          (fieldsQ.data ?? []).map((f) => (
            <Card
              key={f.id}
              variant="flat"
              className="rounded-2xl p-3.5 border border-border/60 flex items-center justify-between gap-2 text-sm"
            >
              <div className="min-w-0">
                <p className="font-bold truncate">{f.name}</p>
                <p className="text-xs text-muted-foreground capitalize tabular-nums">
                  {f.crop ?? '—'} ·{' '}
                  {f.entered_unit === 'bigha'
                    ? `${f.entered_value} ${t('common.bigha')} = ${formatAcres(f.area_acres)}`
                    : formatAcres(f.area_acres)}
                </p>
              </div>
              <div className="flex items-center gap-1 shrink-0">
                <Button
                  size="icon-sm"
                  variant="ghost"
                  aria-label={`${t('common.edit')} ${f.name}`}
                  onClick={() => openEditField(f)}
                >
                  <Pencil className="h-4 w-4" />
                </Button>
                <Button
                  size="icon-sm"
                  variant="ghost"
                  className="text-destructive"
                  aria-label={`${t('common.delete')} ${f.name}`}
                  onClick={() => setDeletingField(f)}
                >
                  <Trash2 className="h-4 w-4" />
                </Button>
              </div>
            </Card>
          ))
        )}
      </div>

      {/* Activity & Notifications */}
      <div className="space-y-2">
        <h2 className="text-lg font-extrabold flex items-center gap-2">
          <Activity className="h-4 w-4 text-primary" /> {t('farmerExt.recentUpdates')}
        </h2>
        {(activityQ.data?.items ?? []).slice(0, 5).map((ev) => (
          <Card key={ev.id} variant="flat" className="rounded-2xl p-3 text-xs border border-border/60 space-y-0.5">
            <div className="flex items-center justify-between gap-2">
              <span className="font-bold text-foreground">{isHi ? ev.title_hi : ev.title_en}</span>
              <span className="text-muted-foreground shrink-0">{formatRelativeTime(ev.at, i18n.language)}</span>
            </div>
            <p className="text-muted-foreground">{isHi ? ev.detail_hi : ev.detail_en}</p>
          </Card>
        ))}

        <h2 className="text-lg font-extrabold flex items-center gap-2 pt-2">
          <Bell className="h-4 w-4 text-primary" /> {t('nav.notifications')}
        </h2>
        {(notifQ.data?.items ?? []).slice(0, 5).map((n) => (
          <Card key={n.id} variant="flat" className="rounded-2xl p-3 text-xs border border-border/60 space-y-1">
            <p className="font-medium text-foreground">{n.body}</p>
            <p className="text-muted-foreground">{formatDateIST(n.created_at)}</p>
          </Card>
        ))}
      </div>

      {/* Preferences & Logout */}
      <div className="space-y-2.5 pt-2">
        <Button
          variant="flat"
          className="w-full h-12 justify-between"
          onClick={() => setLanguage(language === 'hi' ? 'en' : 'hi')}
        >
          <span className="flex items-center gap-2">
            <Languages className="h-4 w-4 text-primary" /> {t('farmerExt.preferredLanguage')}
          </span>
          <strong>{language === 'hi' ? 'हिंदी' : 'English'}</strong>
        </Button>
        <Button variant="flat" className="w-full h-12 justify-between" onClick={toggleTheme}>
          <span className="flex items-center gap-2">
            {theme === 'dark' ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />} Theme
          </span>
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

      {/* Add / Edit Field Dialog */}
      <Dialog open={Boolean(fieldModal)} onOpenChange={(o) => !o && setFieldModal(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>
              {fieldModal?.mode === 'edit' ? t('farmerExt.editField') : `${t('common.add')} ${t('common.field')}`}
            </DialogTitle>
          </DialogHeader>
          <div className="space-y-3">
            <FormField label={t('common.field')} required>
              <Input
                value={fldForm.name}
                onChange={(e) => setFldForm((s) => ({ ...s, name: e.target.value }))}
                placeholder="South Plot"
              />
            </FormField>
            <FormField label="Area" required>
              <AreaInput
                value={fldForm.value}
                unit={fldForm.unit}
                bighaToAcreFactor={bighaFactor}
                onChangeValue={(v) => setFldForm((s) => ({ ...s, value: v }))}
                onChangeUnit={(u) => setFldForm((s) => ({ ...s, unit: u }))}
              />
            </FormField>
            <FormField label={t('farmerExt.cropLabel')}>
              <select
                aria-label={t('farmerExt.cropLabel')}
                value={fldForm.crop}
                onChange={(e) => setFldForm((s) => ({ ...s, crop: e.target.value }))}
                className="h-10 w-full rounded-xl bg-input px-3 text-sm"
              >
                <option value="soybean">{t('farmerExt.crops.soybean')}</option>
                <option value="wheat">{t('farmerExt.crops.wheat')}</option>
                <option value="other">{t('farmerExt.crops.other')}</option>
              </select>
            </FormField>
          </div>
          <DialogFooter>
            <Button variant="flat" onClick={() => setFieldModal(null)}>
              {t('common.cancel')}
            </Button>
            <Button
              variant="primary"
              disabled={saveFieldMut.isPending}
              onClick={() => saveFieldMut.mutate()}
            >
              <CheckCircle2 className="h-4 w-4 mr-1" /> {t('common.save')}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {/* Delete Field Confirm Dialog */}
      <ConfirmDialog
        open={Boolean(deletingField)}
        onOpenChange={(o) => !o && setDeletingField(null)}
        title={t('farmerExt.deleteField')}
        description={t('farmerExt.deleteFieldConfirm', { name: deletingField?.name ?? '' })}
        destructive
        onConfirm={() => {
          if (deletingField) deleteFieldMut.mutate(deletingField);
        }}
      />
    </div>
  );
}
