import { useTranslation } from 'react-i18next';
import { AlertTriangle, Clock, RefreshCw, Tractor } from 'lucide-react';
import {
  Button,
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui';
import type { ApiError, TravelAlternative } from '@/lib/api/errors';
import { formatTimeIST } from '@/lib/dates';

export interface ScheduleConflictDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  error: ApiError | null;
  onPickAlternative: (alt: TravelAlternative) => void;
  loading?: boolean;
}

export function ScheduleConflictDialog({
  open,
  onOpenChange,
  error,
  onPickAlternative,
  loading = false,
}: ScheduleConflictDialogProps) {
  const { t } = useTranslation();

  if (!error) return null;
  const travel = error.getTravelDetails();
  const isTravel = error.code === 'TRAVEL_INFEASIBLE' && travel !== null;
  const alternatives = (travel?.alternatives ?? []).slice(0, 3);

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent size="md">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2 text-destructive">
            <AlertTriangle className="h-5 w-5 shrink-0" />
            {isTravel ? t('scheduler.travelConflictTitle') : t('scheduler.conflictTitle')}
          </DialogTitle>
          <DialogDescription>{error.message}</DialogDescription>
        </DialogHeader>

        {isTravel && travel && (
          <div className="space-y-4">
            <div className="grid grid-cols-3 gap-2 text-center">
              <div className="rounded-2xl border border-destructive/30 bg-destructive/10 p-3">
                <p className="text-[11px] font-semibold text-muted-foreground uppercase">
                  {t('scheduler.neededMinutes')}
                </p>
                <p className="text-lg font-extrabold text-destructive tabular-nums">
                  {Math.round(travel.needed_minutes ?? 0)} min
                </p>
              </div>
              <div className="rounded-2xl border border-warning/30 bg-warning/10 p-3">
                <p className="text-[11px] font-semibold text-muted-foreground uppercase">
                  {t('scheduler.availableMinutes')}
                </p>
                <p className="text-lg font-extrabold text-warning-dark dark:text-warning-light tabular-nums">
                  {Math.round(travel.available_minutes ?? 0)} min
                </p>
              </div>
              <div className="rounded-2xl border border-primary/30 bg-primary/10 p-3">
                <p className="text-[11px] font-semibold text-muted-foreground uppercase">Earliest</p>
                <p className="text-sm font-extrabold text-primary tabular-nums mt-1">
                  {travel.earliest_feasible_start
                    ? formatTimeIST(travel.earliest_feasible_start)
                    : '—'}
                </p>
              </div>
            </div>

            {travel.previous_village && (
              <p className="text-xs text-muted-foreground">
                Previous stop for <strong>{travel.resource?.label}</strong>:{' '}
                <strong className="text-foreground">{travel.previous_village.name}</strong>
                {travel.previous_job?.end ? ` (ends ${formatTimeIST(travel.previous_job.end)})` : ''}
              </p>
            )}

            {alternatives.length > 0 && (
              <div className="space-y-2">
                <p className="text-xs font-bold uppercase tracking-wide text-muted-foreground">
                  {t('scheduler.alternativesTitle')}
                </p>
                <div className="space-y-2">
                  {alternatives.map((alt, idx) => {
                    const isAltMachine =
                      alt.kind === 'alternate_machine' ||
                      alt.kind === 'alternate_resources' ||
                      alt.kind === 'alternate_operator';
                    const label = isAltMachine
                      ? t('scheduler.useResource', {
                          label: alt.label || alt.machine_codes?.[0] || 'Alternate resource set',
                        })
                      : t('scheduler.useTime', { time: formatTimeIST(alt.start) });

                    return (
                      <Button
                        key={`${alt.kind}-${alt.start}-${idx}`}
                        type="button"
                        variant={idx === 0 ? 'primary' : 'flat'}
                        disabled={loading}
                        className="w-full justify-between h-11"
                        onClick={() => onPickAlternative(alt)}
                      >
                        <span className="flex items-center gap-2">
                          {isAltMachine ? (
                            <Tractor className="h-4 w-4" />
                          ) : (
                            <Clock className="h-4 w-4" />
                          )}
                          <span>{label}</span>
                        </span>
                        <RefreshCw className="h-3.5 w-3.5 opacity-75" />
                      </Button>
                    );
                  })}
                </div>
              </div>
            )}
          </div>
        )}

        <DialogFooter>
          <Button variant="flat" onClick={() => onOpenChange(false)}>
            {t('common.close')}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
