import { useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import { ArrowLeft, CalendarClock, FileText, Sparkles, Undo2, Wrench } from 'lucide-react';
import {
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  ConfirmDialog,
  EmptyState,
  StatusBadge,
  Tabs,
  TabsContent,
  TabsList,
  TabsTrigger,
  Textarea,
  Timeline,
} from '@/components/ui';
import { mutate, request } from '@/lib/api/client';
import type { Booking } from '@/lib/api/types';
import { formatAcres, formatINR } from '@/lib/money';
import { formatDateIST, formatDateTimeIST } from '@/lib/dates';
import { formatPhone } from '@/lib/format';
import { PageHeader, TableSkeleton } from '@/components/shared/LayoutHelpers';
import { ScheduleDialog } from '../components/ScheduleDialog';
import { BookingImpactView } from '../components/BookingImpactView';

const ORDER: Array<Booking['status']> = ['requested', 'scheduled', 'in_progress', 'completed', 'verified'];

export function BookingDetailPage() {
  const { id = '' } = useParams();
  const navigate = useNavigate();
  const qc = useQueryClient();
  const [schedOpen, setSchedOpen] = useState(false);
  const [cancelOpen, setCancelOpen] = useState(false);
  const [cancelReason, setCancelReason] = useState('');

  const bookingQ = useQuery({
    queryKey: ['booking', id],
    queryFn: () => request<Booking>(`/bookings/${id}`),
  });

  const unschedMut = useMutation({
    mutationFn: () => mutate(`/bookings/${id}/unschedule`, 'POST'),
    onSuccess: () => {
      toast.success('Booking moved back to queue');
      void qc.invalidateQueries({ queryKey: ['booking', id] });
      void qc.invalidateQueries({ queryKey: ['bookings'] });
    },
  });

  const cancelMut = useMutation({
    mutationFn: () => mutate(`/bookings/${id}/cancel`, 'POST', { reason: cancelReason }),
    onSuccess: () => {
      toast.success('Booking cancelled');
      void qc.invalidateQueries({ queryKey: ['booking', id] });
      setCancelOpen(false);
    },
  });

  if (bookingQ.isLoading) return <TableSkeleton rows={6} />;
  const b = bookingQ.data;
  if (!b) return <EmptyState title="Booking not found" />;

  const currentIdx = ORDER.indexOf(b.status);
  const timelineEvents = ORDER.map((st, idx) => ({
    id: st,
    label: st.replace(/_/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase()),
    state:
      b.status === 'cancelled'
        ? 'pending' as const
        : idx < currentIdx
          ? 'done' as const
          : idx === currentIdx
            ? 'current' as const
            : 'pending' as const,
  }));

  return (
    <div className="space-y-5">
      <Button variant="ghost" size="sm" className="gap-1.5" onClick={() => navigate('/bookings')}>
        <ArrowLeft className="h-4 w-4" /> Back to Bookings
      </Button>

      <PageHeader
        title={`${b.service_name} — ${b.farmer_name}`}
        subtitle={`${b.village_name} · ${b.field_name} (${formatAcres(b.area_acres)}) · ${formatDateIST(b.requested_date)}`}
        actions={
          <>
            <StatusBadge status={b.status} />
            {b.status === 'requested' && (
              <Button variant="primary" className="gap-1.5" onClick={() => setSchedOpen(true)}>
                <CalendarClock className="h-4 w-4" /> Schedule
              </Button>
            )}
            {b.status === 'scheduled' && (
              <>
                <Button variant="flat" className="gap-1.5" onClick={() => setSchedOpen(true)}>
                  <CalendarClock className="h-4 w-4" /> Reschedule
                </Button>
                <Button variant="flat" className="gap-1.5" onClick={() => unschedMut.mutate()}>
                  <Undo2 className="h-4 w-4" /> Unschedule
                </Button>
              </>
            )}
            {b.job_id && (
              <Button variant="flat" className="gap-1.5" onClick={() => navigate(`/jobs/${b.job_id}`)}>
                <Wrench className="h-4 w-4" /> View Job
              </Button>
            )}
            {b.invoice_id && (
              <Button variant="flat" className="gap-1.5" onClick={() => navigate(`/billing/invoices/${b.invoice_id}`)}>
                <FileText className="h-4 w-4" /> View Invoice
              </Button>
            )}
            {['requested', 'scheduled'].includes(b.status) && (
              <Button variant="destructive" onClick={() => setCancelOpen(true)}>Cancel</Button>
            )}
          </>
        }
      />

      <Tabs defaultValue="overview" className="space-y-4">
        <TabsList>
          <TabsTrigger value="overview">Overview</TabsTrigger>
          <TabsTrigger value="impact" className="gap-1.5">
            <Sparkles className="h-3.5 w-3.5 text-primary" /> Impact
          </TabsTrigger>
        </TabsList>

        <TabsContent value="overview">
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <Card variant="flat" className="lg:col-span-2 rounded-[24px] p-6 border border-border/60 space-y-5">
          <div className="grid grid-cols-2 sm:grid-cols-3 gap-4 text-sm">
            <div>
              <p className="text-xs text-muted-foreground">Farmer</p>
              <button type="button" onClick={() => navigate(`/farmers/${b.farmer_id}`)} className="font-bold text-primary hover:underline">
                {b.farmer_name}
              </button>
              <p className="text-xs text-muted-foreground">{formatPhone(b.farmer_phone)}</p>
            </div>
            <div>
              <p className="text-xs text-muted-foreground">Field &amp; Area</p>
              <p className="font-bold">{b.field_name}</p>
              <p className="text-xs text-muted-foreground tabular-nums">{formatAcres(b.area_acres)}</p>
            </div>
            <div>
              <p className="text-xs text-muted-foreground">Estimated Amount</p>
              <p className="font-extrabold text-primary tabular-nums text-lg">
                {formatINR(b.estimated_amount ?? '0.00')}
              </p>
            </div>
          </div>

          {b.scheduled_start && (
            <div className="rounded-2xl border border-primary/25 bg-primary/8 p-4 space-y-2">
              <p className="text-xs font-bold uppercase text-primary">Scheduled Window</p>
              <p className="text-sm font-bold tabular-nums">
                {formatDateTimeIST(b.scheduled_start)} → {formatDateTimeIST(b.scheduled_end)}
              </p>
              <div className="flex flex-wrap gap-2">
                {(b.allocations ?? []).map((a) => (
                  <span key={a.id} className="rounded-full bg-card border border-border px-3 py-1 text-xs font-semibold">
                    {a.resource_type === 'machine' ? '🚜' : '👤'} {a.resource_label}
                  </span>
                ))}
              </div>
            </div>
          )}

          {b.notes && (
            <div className="rounded-2xl border border-border bg-muted/30 p-4 text-sm">
              <p className="text-xs font-bold text-muted-foreground mb-1">Notes</p>
              <p>{b.notes}</p>
            </div>
          )}
        </Card>

        <Card variant="flat" className="rounded-[24px] border border-border/60">
          <CardHeader><CardTitle className="text-lg">Status Timeline</CardTitle></CardHeader>
          <CardContent>
            {b.status === 'cancelled' ? (
              <div className="rounded-xl border border-destructive/40 bg-destructive/10 p-3 text-sm text-destructive font-medium">
                Cancelled{b.cancel_reason ? `: ${b.cancel_reason}` : ''}
              </div>
            ) : (
              <Timeline events={timelineEvents} />
            )}
          </CardContent>
        </Card>
          </div>
        </TabsContent>

        <TabsContent value="impact">
          <BookingImpactView bookingId={b.id} />
        </TabsContent>
      </Tabs>

      <ScheduleDialog
        open={schedOpen}
        onOpenChange={setSchedOpen}
        booking={b}
        mode={b.status === 'scheduled' ? 'reschedule' : 'schedule'}
        onScheduled={() => void bookingQ.refetch()}
      />

      <ConfirmDialog
        open={cancelOpen}
        onOpenChange={setCancelOpen}
        title="Cancel Booking"
        description="Provide a cancellation reason:"
        destructive
        onConfirm={() => cancelMut.mutate()}
      >
        <Textarea value={cancelReason} onChange={(e) => setCancelReason(e.target.value)} placeholder="Reason..." />
      </ConfirmDialog>
    </div>
  );
}
