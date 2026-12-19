import { useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import { CalendarClock, ChevronLeft, ChevronRight, Undo2 } from 'lucide-react';
import { Badge, Button, Card, DatePicker } from '@/components/ui';
import { mutate, request, type Paginated } from '@/lib/api/client';
import type { Booking, Machine, Operator, ScheduleBoardItem } from '@/lib/api/types';
import {
  formatTimeIST,
  minutesSinceMidnightIST,
  minutesToHHMM,
  shiftDateString,
  todayIST,
} from '@/lib/dates';
import { PageHeader, TableSkeleton } from '@/components/shared/LayoutHelpers';
import { ScheduleDialog } from '../components/ScheduleDialog';

const START_HOUR = 6;
const END_HOUR = 20;
const TOTAL_MIN = (END_HOUR - START_HOUR) * 60; // 840 min
const HOURS = Array.from({ length: END_HOUR - START_HOUR + 1 }, (_, i) => START_HOUR + i);

function serviceColor(code?: string) {
  switch (code) {
    case 'tractor_rotavator': return 'bg-primary text-primary-foreground border-primary-dark';
    case 'seed_drill': return 'bg-info text-info-foreground border-info';
    case 'combine_harvester': return 'bg-warning text-warning-foreground border-warning-dark';
    case 'straw_reaper': return 'bg-success text-success-foreground border-success-dark';
    default: return 'bg-accent text-accent-foreground border-accent';
  }
}

export function SchedulerPage() {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const [date, setDate] = useState(todayIST());
  const [resourceFilter, setResourceFilter] = useState<'all' | 'machine' | 'operator'>('all');
  const [schedulingBooking, setSchedulingBooking] = useState<Booking | null>(null);
  const [schedInitialTime, setSchedInitialTime] = useState('10:15');
  const [schedInitialMachineId, setSchedInitialMachineId] = useState<string | undefined>(undefined);
  const [dragBookingId, setDragBookingId] = useState<string | null>(null);

  const boardQ = useQuery({
    queryKey: ['schedule-board', date, resourceFilter],
    queryFn: () =>
      request<ScheduleBoardItem[]>('/schedule', {
        query: {
          from: date,
          to: date,
          resource_type: resourceFilter === 'all' ? undefined : resourceFilter,
        },
      }),
  });

  const queueQ = useQuery({
    queryKey: ['bookings-queue'],
    queryFn: () => request<Paginated<Booking>>('/bookings/queue?limit=30'),
  });

  const machinesQ = useQuery({
    queryKey: ['machines-all'],
    queryFn: () => request<Paginated<Machine>>('/machines?limit=30'),
  });

  const opsQ = useQuery({
    queryKey: ['operators-all'],
    queryFn: () => request<Paginated<Operator>>('/operators?limit=20'),
  });

  const unschedMut = useMutation({
    mutationFn: (bookingId: string) => mutate(`/bookings/${bookingId}/unschedule`, 'POST'),
    onSuccess: () => {
      toast.success(t('scheduler.unscheduledToast'));
      void qc.invalidateQueries({ queryKey: ['schedule-board'] });
      void qc.invalidateQueries({ queryKey: ['bookings-queue'] });
    },
  });

  const rows = useMemo(() => {
    const out: Array<{ id: string; label: string; sub: string; type: 'machine' | 'operator' }> = [];
    if (resourceFilter !== 'operator') {
      (machinesQ.data?.items ?? [])
        .filter((m) => m.type === 'tractor' || m.type === 'combine_harvester' || m.type === 'seed_drill')
        .slice(0, 12)
        .forEach((m) =>
          out.push({ id: m.id, label: m.code, sub: m.type.replace(/_/g, ' '), type: 'machine' }),
        );
    }
    if (resourceFilter !== 'machine') {
      (opsQ.data?.items ?? []).slice(0, 8).forEach((o) =>
        out.push({ id: o.id, label: o.name, sub: 'Operator', type: 'operator' }),
      );
    }
    return out;
  }, [machinesQ.data, opsQ.data, resourceFilter]);

  const nowMin = minutesSinceMidnightIST(new Date());
  const nowPct = ((nowMin - START_HOUR * 60) / TOTAL_MIN) * 100;
  const showNowLine = date === todayIST() && nowPct >= 0 && nowPct <= 100;

  return (
    <div className="space-y-4">
      <PageHeader
        title={t('scheduler.title')}
        subtitle="Drag a booking from the queue onto a lane or click Schedule to test travel feasibility"
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <Button variant="flat" size="icon-sm" aria-label="Previous day" onClick={() => setDate(shiftDateString(date, -1))}>
              <ChevronLeft className="h-4 w-4" />
            </Button>
            <div className="w-[155px]">
              <DatePicker value={date} onChange={setDate} />
            </div>
            <Button variant="flat" size="icon-sm" aria-label="Next day" onClick={() => setDate(shiftDateString(date, 1))}>
              <ChevronRight className="h-4 w-4" />
            </Button>
            <Button variant="flat" size="sm" onClick={() => setDate(todayIST())}>
              {t('scheduler.today')}
            </Button>
            <select
              value={resourceFilter}
              onChange={(e) => setResourceFilter(e.target.value as 'all' | 'machine' | 'operator')}
              aria-label="Filter resource type"
              className="h-9 rounded-xl bg-input px-3 text-xs font-semibold"
            >
              <option value="all">All resources</option>
              <option value="machine">Machines</option>
              <option value="operator">Operators</option>
            </select>
          </div>
        }
      />

      <div className="grid grid-cols-1 xl:grid-cols-4 gap-4">
        {/* Unscheduled Queue Panel */}
        <Card variant="flat" className="rounded-[24px] p-4 border border-border/60 space-y-3 xl:max-h-[700px] overflow-y-auto">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-bold">{t('scheduler.unscheduledQueue')}</h2>
            <Badge variant="warning">{queueQ.data?.total ?? 0}</Badge>
          </div>
          <p className="text-[11px] text-muted-foreground">{t('scheduler.dragHint')}</p>
          <div className="space-y-2.5">
            {(queueQ.data?.items ?? []).map((b) => (
              <div
                key={b.id}
                draggable
                onDragStart={() => setDragBookingId(b.id)}
                className="cursor-grab active:cursor-grabbing rounded-2xl border border-border bg-background/80 p-3 space-y-1.5 shadow-neu-raised-sm"
              >
                <p className="text-xs font-bold text-foreground">{b.service_name}</p>
                <p className="text-xs text-muted-foreground truncate">
                  {b.farmer_name} · <strong>{b.village_name}</strong>
                </p>
                <div className="flex items-center justify-between pt-1">
                  <span className="text-[11px] text-muted-foreground tabular-nums">
                    {b.area_acres} ac · ~{b.estimated_minutes}m
                  </span>
                  <Button
                    size="sm"
                    variant="primary"
                    className="h-7 px-2.5 text-[11px] gap-1"
                    onClick={() => {
                      setSchedulingBooking(b);
                      setSchedInitialTime('10:15');
                      setSchedInitialMachineId(machinesQ.data?.items.find((m) => m.code === 'TR-01')?.id);
                    }}
                  >
                    <CalendarClock className="h-3 w-3" /> {t('bookings.schedule')}
                  </Button>
                </div>
              </div>
            ))}
          </div>
        </Card>

        {/* Timeline Board */}
        <Card variant="flat" className="xl:col-span-3 rounded-[24px] p-4 border border-border/60 overflow-x-auto">
          {boardQ.isLoading ? (
            <TableSkeleton rows={8} />
          ) : (
            <div className="min-w-[820px] space-y-1">
              {/* Time header */}
              <div className="flex border-b border-border pb-2">
                <div className="w-36 shrink-0 text-xs font-bold text-muted-foreground px-2">
                  Resource
                </div>
                <div className="flex-1 relative grid grid-cols-14 text-[10px] font-semibold text-muted-foreground tabular-nums" style={{ gridTemplateColumns: `repeat(${HOURS.length - 1}, minmax(0, 1fr))` }}>
                  {HOURS.slice(0, -1).map((h) => (
                    <div key={h} className="border-l border-border/60 pl-1">
                      {String(h).padStart(2, '0')}:00
                    </div>
                  ))}
                </div>
              </div>

              {/* Resource lanes */}
              {rows.map((row) => {
                const items = (boardQ.data ?? [])
                  .filter((it) => it.resource_id === row.id)
                  .sort((a, b) => new Date(a.start).getTime() - new Date(b.start).getTime());

                return (
                  <div
                    key={row.id}
                    className="flex items-stretch border-b border-border/40 min-h-[54px] hover:bg-muted/20"
                    onDragOver={(e) => e.preventDefault()}
                    onDrop={(e) => {
                      e.preventDefault();
                      if (!dragBookingId) return;
                      const bk = queueQ.data?.items.find((b) => b.id === dragBookingId);
                      if (!bk) return;
                      const rect = e.currentTarget.querySelector('.lane-track')?.getBoundingClientRect();
                      if (rect) {
                        const rel = Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width));
                        const snappedMin = START_HOUR * 60 + Math.round((rel * TOTAL_MIN) / 15) * 15;
                        setSchedInitialTime(minutesToHHMM(snappedMin));
                      }
                      setSchedInitialMachineId(row.type === 'machine' ? row.id : undefined);
                      setSchedulingBooking(bk);
                      setDragBookingId(null);
                    }}
                  >
                    <div className="w-36 shrink-0 px-2 py-2 flex flex-col justify-center">
                      <span className="text-xs font-extrabold truncate">{row.label}</span>
                      <span className="text-[10px] capitalize text-muted-foreground truncate">{row.sub}</span>
                    </div>

                    <div className="lane-track flex-1 relative my-1">
                      {/* Now indicator */}
                      {showNowLine && (
                        <div
                          className="absolute inset-y-0 w-[2px] bg-destructive z-20 pointer-events-none"
                          style={{ left: `${nowPct}%` }}
                        />
                      )}

                      {/* Travel gap hatch between consecutive items */}
                      {items.slice(1).map((it, idx) => {
                        const prev = items[idx]!;
                        const prevEnd = minutesSinceMidnightIST(prev.end);
                        const curStart = minutesSinceMidnightIST(it.start);
                        if (curStart <= prevEnd) return null;
                        const left = ((prevEnd - START_HOUR * 60) / TOTAL_MIN) * 100;
                        const width = ((curStart - prevEnd) / TOTAL_MIN) * 100;
                        return (
                          <div
                            key={`gap-${it.booking_id}`}
                            className="absolute inset-y-1.5 travel-hatch rounded border border-warning/40 pointer-events-none"
                            style={{ left: `${left}%`, width: `${width}%` }}
                            title="Travel buffer window"
                          />
                        );
                      })}

                      {/* Allocation bars */}
                      {items.map((it) => {
                        const startM = minutesSinceMidnightIST(it.start);
                        const endM = minutesSinceMidnightIST(it.end);
                        const left = Math.max(0, ((startM - START_HOUR * 60) / TOTAL_MIN) * 100);
                        const width = Math.max(4, ((endM - startM) / TOTAL_MIN) * 100);
                        return (
                          <div
                            key={`${it.booking_id}-${it.resource_id}`}
                            className={`group absolute inset-y-1 z-10 flex items-center justify-between gap-1 rounded-xl border px-2 text-[11px] font-semibold shadow-sm overflow-hidden ${serviceColor(it.service_code)}`}
                            style={{ left: `${left}%`, width: `${width}%` }}
                            title={`${it.service_name} — ${it.farmer_name} (${it.village_name}) · ${formatTimeIST(it.start)}–${formatTimeIST(it.end)}`}
                          >
                            <span className="truncate">{it.village_name} · {it.farmer_name}</span>
                            <button
                              type="button"
                              aria-label="Unschedule"
                              onClick={() => unschedMut.mutate(it.booking_id)}
                              className="opacity-0 group-hover:opacity-100 transition-opacity shrink-0"
                            >
                              <Undo2 className="h-3 w-3" />
                            </button>
                          </div>
                        );
                      })}
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </Card>
      </div>

      <ScheduleDialog
        open={Boolean(schedulingBooking)}
        onOpenChange={(o) => !o && setSchedulingBooking(null)}
        booking={schedulingBooking}
        initialDate={date}
        initialTime={schedInitialTime}
        initialMachineId={schedInitialMachineId}
      />
    </div>
  );
}
