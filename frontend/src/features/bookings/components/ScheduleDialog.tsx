import { useEffect, useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import { CheckCircle2, ShieldAlert, XCircle } from 'lucide-react';
import {
  Badge,
  Button,
  DatePicker,
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  FormField,
  TimePicker,
} from '@/components/ui';
import { mutate, request } from '@/lib/api/client';
import type {
  AvailabilityResponse,
  Booking,
  FeasibilityCheckResponse,
  NearestMachinesResponse,
} from '@/lib/api/types';
import { ApiError, type TravelAlternative } from '@/lib/api/errors';
import { istLocalToIsoWithOffset, formatTimeIST } from '@/lib/dates';
import { ScheduleConflictDialog } from './ScheduleConflictDialog';

export interface ScheduleDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  booking: Booking | null;
  initialDate?: string;
  initialTime?: string;
  initialMachineId?: string;
  mode?: 'schedule' | 'reschedule';
  onScheduled?: () => void;
}

export function ScheduleDialog({
  open,
  onOpenChange,
  booking,
  initialDate,
  initialTime = '10:15',
  initialMachineId,
  mode = 'schedule',
  onScheduled,
}: ScheduleDialogProps) {
  const { t } = useTranslation();
  const qc = useQueryClient();

  const [date, setDate] = useState(initialDate ?? booking?.requested_date ?? '');
  const [time, setTime] = useState(initialTime);
  const [selectedMachines, setSelectedMachines] = useState<string[]>(initialMachineId ? [initialMachineId] : []);
  const [selectedOperator, setSelectedOperator] = useState<string>('');
  const [feasibility, setFeasibility] = useState<FeasibilityCheckResponse | null>(null);
  const [conflictError, setConflictError] = useState<ApiError | null>(null);

  useEffect(() => {
    if (booking && open) {
      setDate(initialDate ?? booking.requested_date);
      setTime(initialTime);
      setSelectedMachines(initialMachineId ? [initialMachineId] : []);
      setSelectedOperator('');
      setFeasibility(null);
      setConflictError(null);
    }
  }, [booking, open, initialDate, initialTime, initialMachineId]);

  const startIso = useMemo(() => {
    if (!date || !time) return '';
    return istLocalToIsoWithOffset(date, time);
  }, [date, time]);

  const endIso = useMemo(() => {
    if (!startIso || !booking) return '';
    const mins = booking.est_duration_minutes ?? booking.estimated_minutes ?? 60;
    return new Date(new Date(startIso).getTime() + mins * 60000).toISOString();
  }, [startIso, booking]);

  const nearestQ = useQuery({
    queryKey: ['geo-nearest-machines', booking?.village_id, booking?.service_id, startIso],
    queryFn: () =>
      request<NearestMachinesResponse>('/geo/nearest-machines', {
        query: {
          village_id: booking!.village_id,
          service_id: booking!.service_id,
          start: startIso,
        },
      }),
    enabled: open && Boolean(booking?.village_id && booking?.service_id && startIso),
  });

  const nearestById = useMemo(() => {
    const map = new Map<string, { village: string | null; travel: number; isNearest: boolean }>();
    for (const item of nearestQ.data?.items ?? []) {
      map.set(item.machine_id, {
        village: item.current_village_name ?? item.origin_village_name ?? null,
        travel: item.travel_minutes,
        isNearest: item.is_nearest,
      });
    }
    return map;
  }, [nearestQ.data]);

  const availQ = useQuery({
    queryKey: ['availability', booking?.service_id, startIso, endIso, booking?.village_id],
    queryFn: () =>
      request<AvailabilityResponse>('/availability', {
        query: {
          service_id: booking!.service_id,
          start: startIso,
          end: endIso,
          village_id: booking!.village_id,
        },
      }),
    enabled: open && Boolean(booking && startIso && endIso),
  });

  const machineGroups = useMemo(() => {
    if (!availQ.data) return [];
    return Object.entries(availQ.data.free_machines);
  }, [availQ.data]);

  const effectiveMachineIds = useMemo(() => {
    if (selectedMachines.length > 0) return selectedMachines;
    return machineGroups.map(([, list]) => list[0]?.id).filter((id): id is string => Boolean(id));
  }, [selectedMachines, machineGroups]);

  const effectiveOperatorId = selectedOperator || availQ.data?.free_operators[0]?.id || null;

  const checkFeasMut = useMutation({
    mutationFn: () =>
      mutate<FeasibilityCheckResponse>('/geo/check-feasibility', 'POST', {
        village_id: booking!.village_id,
        service_id: booking!.service_id,
        start: startIso,
        end: endIso,
        resource_ids: [...effectiveMachineIds, ...(effectiveOperatorId ? [effectiveOperatorId] : [])],
      }),
    onSuccess: (res) => {
      setFeasibility(res);
      if (res.feasible) {
        toast.success('All selected resources are travel-feasible!');
      } else {
        toast.warning('Travel gap issue detected — check details below.');
      }
    },
  });

  const scheduleMut = useMutation({
    mutationFn: (payload: { start: string; machine_ids?: string[] | null; operator_id?: string | null }) =>
      mutate(
        `/bookings/${booking!.id}/${mode === 'reschedule' ? 'reschedule' : 'schedule'}`,
        'POST',
        payload,
      ),
    onSuccess: () => {
      toast.success(mode === 'reschedule' ? t('scheduler.rescheduledToast') : t('scheduler.scheduledToast'));
      setConflictError(null);
      void qc.invalidateQueries({ queryKey: ['bookings'] });
      void qc.invalidateQueries({ queryKey: ['bookings-queue'] });
      void qc.invalidateQueries({ queryKey: ['schedule-board'] });
      void qc.invalidateQueries({ queryKey: ['geo-villages'] });
      void qc.invalidateQueries({ queryKey: ['jobs'] });
      onOpenChange(false);
      onScheduled?.();
    },
    onError: (err) => {
      if (err instanceof ApiError && (err.code === 'TRAVEL_INFEASIBLE' || err.code === 'RESOURCE_CONFLICT')) {
        setConflictError(err);
      } else {
        toast.error(err instanceof Error ? err.message : 'Scheduling failed');
      }
    },
  });

  const handleConfirm = () => {
    scheduleMut.mutate({
      start: startIso,
      machine_ids: effectiveMachineIds,
      operator_id: effectiveOperatorId,
    });
  };

  const handlePickAlt = (alt: TravelAlternative) => {
    scheduleMut.mutate({
      start: alt.start,
      machine_ids: alt.machine_ids ?? effectiveMachineIds,
      operator_id: alt.operator_id ?? effectiveOperatorId,
    });
  };

  if (!booking) return null;

  return (
    <>
      <Dialog open={open} onOpenChange={onOpenChange}>
        <DialogContent size="lg">
          <DialogHeader>
            <DialogTitle>{t('scheduler.scheduleDialogTitle')}</DialogTitle>
            <DialogDescription>
              {booking.service_name} · <strong>{booking.farmer_name}</strong> ({booking.village_name}, {booking.area_acres} ac)
            </DialogDescription>
          </DialogHeader>

          <div className="space-y-4">
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <FormField label={t('common.date')}>
                <DatePicker value={date} onChange={setDate} />
              </FormField>
              <FormField label={t('scheduler.startTime')}>
                <TimePicker value={time} onChange={setTime} stepMinutes={15} />
              </FormField>
            </div>

            {machineGroups.map(([type, list]) => (
              <FormField key={type} label={`Select ${type.replace(/_/g, ' ')}`}>
                <select
                  aria-label={`Select ${type}`}
                  value={effectiveMachineIds.find((id) => list.some((m) => m.id === id)) ?? list[0]?.id ?? ''}
                  onChange={(e) => {
                    const picked = e.target.value;
                    setSelectedMachines((prev) => {
                      const others = prev.filter((id) => !list.some((m) => m.id === id));
                      return [...others, picked];
                    });
                    setFeasibility(null);
                  }}
                  className="h-10 w-full rounded-xl bg-input px-3 text-sm font-medium"
                >
                  {list.map((m) => {
                    const near = nearestById.get(m.id);
                    const travelVal = near?.travel ?? m.travel_minutes_from_previous;
                    return (
                      <option key={m.id} value={m.id}>
                        {m.code}
                        {near?.village ? ` · at ${near.village}` : ''}
                        {travelVal !== null && travelVal !== undefined
                          ? ` · ${Math.round(travelVal)} min away`
                          : ''}
                        {near?.isNearest ? ' ★ Nearest' : ''}
                        {m.earliest_feasible_start
                          ? ` · earliest ${formatTimeIST(m.earliest_feasible_start)}`
                          : ''}
                      </option>
                    );
                  })}
                </select>
              </FormField>
            ))}

            {(availQ.data?.free_operators.length ?? 0) > 0 && (
              <FormField label={t('common.operator')}>
                <select
                  aria-label="Select operator"
                  value={effectiveOperatorId ?? ''}
                  onChange={(e) => {
                    setSelectedOperator(e.target.value);
                    setFeasibility(null);
                  }}
                  className="h-10 w-full rounded-xl bg-input px-3 text-sm font-medium"
                >
                  {availQ.data!.free_operators.map((op) => (
                    <option key={op.id} value={op.id}>
                      {op.name}
                    </option>
                  ))}
                </select>
              </FormField>
            )}

            {feasibility && (
              <div
                className={`rounded-2xl border p-3.5 space-y-2 ${
                  feasibility.feasible
                    ? 'border-success/40 bg-success/10'
                    : 'border-destructive/40 bg-destructive/10'
                }`}
              >
                <div className="flex items-center gap-2 text-sm font-bold">
                  {feasibility.feasible ? (
                    <>
                      <CheckCircle2 className="h-4 w-4 text-success" />
                      <span className="text-success">{t('scheduler.feasible')}</span>
                    </>
                  ) : (
                    <>
                      <XCircle className="h-4 w-4 text-destructive" />
                      <span className="text-destructive">{t('scheduler.infeasible')}</span>
                    </>
                  )}
                </div>
                {feasibility.results.map((r) => (
                  <div key={r.resource_id} className="flex items-center justify-between text-xs gap-2">
                    <span className="font-semibold">{r.resource_label}</span>
                    {r.feasible ? (
                      <Badge variant="success">OK ({Math.round(r.travel_minutes_from_previous ?? 0)} min travel)</Badge>
                    ) : (
                      <span className="text-destructive font-medium text-right">{r.reason}</span>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>

          <DialogFooter className="gap-2">
            <Button
              type="button"
              variant="flat"
              className="gap-1.5 mr-auto"
              onClick={() => checkFeasMut.mutate()}
              disabled={checkFeasMut.isPending}
            >
              <ShieldAlert className="h-4 w-4 text-info" />
              {t('scheduler.checkFeasibility')}
            </Button>
            <Button variant="flat" onClick={() => onOpenChange(false)}>
              {t('common.cancel')}
            </Button>
            <Button variant="primary" disabled={scheduleMut.isPending} onClick={handleConfirm}>
              {scheduleMut.isPending ? t('common.loading') : t('common.confirm')}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <ScheduleConflictDialog
        open={Boolean(conflictError)}
        onOpenChange={(o) => !o && setConflictError(null)}
        error={conflictError}
        onPickAlternative={handlePickAlt}
        loading={scheduleMut.isPending}
      />
    </>
  );
}
