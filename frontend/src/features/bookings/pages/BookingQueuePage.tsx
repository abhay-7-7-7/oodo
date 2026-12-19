import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useQuery } from '@tanstack/react-query';
import { CalendarClock, ChevronDown, HelpCircle } from 'lucide-react';
import { Badge, Button, Card, EmptyState } from '@/components/ui';
import { request, type Paginated } from '@/lib/api/client';
import type { Booking } from '@/lib/api/types';
import { formatAcres } from '@/lib/money';
import { formatDateTimeIST } from '@/lib/dates';
import { PageHeader, TableSkeleton } from '@/components/shared/LayoutHelpers';
import { ScheduleDialog } from '../components/ScheduleDialog';

export function BookingQueuePage() {
  const { t } = useTranslation();
  const [scheduling, setScheduling] = useState<Booking | null>(null);

  const queueQ = useQuery({
    queryKey: ['bookings-queue'],
    queryFn: () => request<Paginated<Booking>>('/bookings/queue?limit=50'),
  });

  if (queueQ.isLoading) return <TableSkeleton rows={6} />;

  return (
    <div className="space-y-5">
      <PageHeader
        title={t('bookings.queueTitle')}
        subtitle="Oldest-first dispatch queue waiting for machine & operator assignment"
        actions={<Badge variant="primary">{t('bookings.queueOrderLabel')}</Badge>}
      />

      {(queueQ.data?.items.length ?? 0) === 0 ? (
        <EmptyState title="Queue is empty" description="All booking requests have been scheduled." />
      ) : (
        <div className="space-y-3">
          {queueQ.data!.items.map((b, idx) => (
            <Card key={b.id} variant="flat" className="rounded-[22px] p-4 sm:p-5 border border-border/60 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="flex items-center gap-3 min-w-0">
                  <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-primary/12 text-primary font-bold text-sm tabular-nums">
                    #{idx + 1}
                  </span>
                  <div className="min-w-0">
                    <p className="font-bold text-foreground truncate">
                      {b.service_name} — {b.farmer_name}
                    </p>
                    <p className="text-xs text-muted-foreground">
                      {b.village_name} · {b.field_name} ({formatAcres(b.area_acres)}) · Requested {formatDateTimeIST(b.created_at)}
                    </p>
                  </div>
                </div>
                <Button variant="primary" size="sm" className="gap-1.5" onClick={() => setScheduling(b)}>
                  <CalendarClock className="h-4 w-4" /> {t('bookings.schedule')}
                </Button>
              </div>

              {/* Seam slot: reserved for future priority scoring explanation */}
              <button
                type="button"
                disabled
                aria-disabled="true"
                className="flex items-center gap-1.5 text-xs font-medium text-muted-foreground/70 cursor-not-allowed"
                title={t('bookings.whyThisOrderSoon')}
              >
                <HelpCircle className="h-3.5 w-3.5" />
                <span>{t('bookings.whyThisOrder')}</span>
                <ChevronDown className="h-3 w-3" />
              </button>
            </Card>
          ))}
        </div>
      )}

      <ScheduleDialog
        open={Boolean(scheduling)}
        onOpenChange={(o) => !o && setScheduling(null)}
        booking={scheduling}
      />
    </div>
  );
}
