import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import {
  CalendarClock,
  ChevronDown,
  ChevronUp,
  CloudRain,
  ExternalLink,
  HelpCircle,
  PlayCircle,
  SlidersHorizontal,
} from 'lucide-react';
import { Badge, Button, Card, EmptyState, Progress } from '@/components/ui';
import { mutate, request, type Paginated } from '@/lib/api/client';
import type { Booking, FairQueueExplainResponse } from '@/lib/api/types';
import { formatAcres } from '@/lib/money';
import { formatDateTimeIST } from '@/lib/dates';
import { useAuthStore } from '@/lib/stores/authStore';
import { PageHeader, TableSkeleton } from '@/components/shared/LayoutHelpers';
import { ScheduleDialog } from '../components/ScheduleDialog';

const FACTOR_LABELS: Record<string, string> = {
  U: 'Urgency (crop window)',
  W: 'Waiting time',
  F: 'Farmer fairness',
  G: 'Group batch',
  D: 'Distance suitability',
};

function ExplainPanel({ bookingId }: { bookingId: string }) {
  const explainQ = useQuery({
    queryKey: ['fairqueue-explain', bookingId],
    queryFn: () => request<FairQueueExplainResponse>(`/fairqueue/bookings/${bookingId}/explain`),
  });

  if (explainQ.isLoading) {
    return <p className="text-xs text-muted-foreground pt-2">Loading factor breakdown...</p>;
  }
  if (explainQ.isError || !explainQ.data?.entry) {
    return (
      <p className="text-xs text-muted-foreground pt-2">
        Priority explanation unavailable (FIFO mode or unranked booking).
      </p>
    );
  }

  const { entry, above } = explainQ.data;
  const factors = Object.entries(entry.factors ?? {});

  return (
    <div className="rounded-xl border border-border/70 bg-muted/40 p-3 space-y-2.5 text-xs">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="font-semibold text-foreground">{entry.explanation}</p>
        <div className="flex items-center gap-1.5">
          {(entry.urgency_source || entry.factors?.U?.source) && (
            <Badge variant={(entry.urgency_source ?? entry.factors?.U?.source) === 'rainfall_trigger' ? 'warning' : 'secondary'}>
              {(entry.urgency_source ?? entry.factors?.U?.source) === 'rainfall_trigger'
                ? 'Rainfall trigger'
                : 'Crop calendar'}
            </Badge>
          )}
          <Badge variant="primary">Score {entry.score.toFixed(3)}</Badge>
        </div>
      </div>
      {entry.explanation_hi && (
        <p className="text-muted-foreground">{entry.explanation_hi}</p>
      )}
      <div className="space-y-1.5">
        {factors.map(([key, f]) => (
          <div key={key} className="grid grid-cols-12 items-center gap-2">
            <span className="col-span-4 font-medium truncate">{FACTOR_LABELS[key] ?? key}</span>
            <div className="col-span-5">
              <Progress value={Math.round((f.normalised ?? 0) * 100)} className="h-2" />
            </div>
            <span className="col-span-3 text-right tabular-nums text-muted-foreground">
              {(f.contribution ?? 0).toFixed(3)} ({Math.round((f.weight ?? 0) * 100)}%)
            </span>
          </div>
        ))}
      </div>
      {above && (
        <div className="border-t border-border/60 pt-2 text-[11px] text-muted-foreground">
          Why not higher? Rank #{above.rank} scored <strong>{above.score.toFixed(3)}</strong> (
          {Object.entries(above.factor_diffs ?? {})
            .filter(([, d]) => Math.abs(d) > 0.001)
            .map(([k, d]) => `${k}: ${d > 0 ? '+' : ''}${d.toFixed(3)}`)
            .join(', ') || 'tie-break'}
          ).
        </div>
      )}
    </div>
  );
}

export function BookingQueuePage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const qc = useQueryClient();
  const role = useAuthStore((s) => s.user?.role);
  const [scheduling, setScheduling] = useState<Booking | null>(null);
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const [dryRunResult, setDryRunResult] = useState<Array<{
    booking_id: string;
    rank?: number;
    outcome: string;
    reason?: string | null;
  }> | null>(null);

  const queueQ = useQuery({
    queryKey: ['bookings-queue'],
    queryFn: () => request<Paginated<Booking>>('/bookings/queue?limit=50'),
  });

  const allocateMut = useMutation({
    mutationFn: (dryRun: boolean) =>
      mutate<{
        dry_run: boolean;
        results?: Array<{
          booking_id: string;
          rank?: number;
          outcome: string;
          reason?: string | null;
        }>;
      }>('/fairqueue/allocate-next', 'POST', { max_bookings: 5, dry_run: dryRun }),
    onSuccess: (res) => {
      if (res.dry_run) {
        setDryRunResult(res.results ?? []);
        toast.success('Dry-run plan ready — review below before confirming');
      } else {
        setDryRunResult(null);
        const ok = (res.results ?? []).filter((r) => r.outcome === 'scheduled').length;
        toast.success(`Allocated ${ok} bookings`);
        void qc.invalidateQueries({ queryKey: ['bookings-queue'] });
        void qc.invalidateQueries({ queryKey: ['bookings'] });
        void qc.invalidateQueries({ queryKey: ['geo-fleet'] });
      }
    },
    onError: (err) => toast.error(err instanceof Error ? err.message : 'Allocation failed'),
  });

  if (queueQ.isLoading) return <TableSkeleton rows={6} />;

  return (
    <div className="space-y-5">
      <PageHeader
        title={t('bookings.queueTitle')}
        subtitle="FairQueue dispatch order with transparent factor scores & travel-aware allocation"
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <Button variant="flat" size="sm" className="gap-1.5" onClick={() => navigate('/queue')}>
              <ExternalLink className="h-3.5 w-3.5" />
              Public queue
            </Button>
            {role === 'owner' && (
              <Button
                variant="flat"
                size="sm"
                className="gap-1.5"
                onClick={() => navigate('/fairqueue/config')}
              >
                <SlidersHorizontal className="h-3.5 w-3.5" />
                Queue config
              </Button>
            )}
            <Button
              variant="primary"
              size="sm"
              className="gap-1.5"
              disabled={allocateMut.isPending}
              onClick={() => allocateMut.mutate(true)}
            >
              <PlayCircle className="h-4 w-4" />
              Allocate next (preview)
            </Button>
          </div>
        }
      />

      {dryRunResult && (
        <Card variant="flat" className="rounded-[22px] border border-primary/40 bg-primary/5 p-4 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="text-sm font-bold text-primary">
              Allocate Next — Dry-Run Preview ({dryRunResult.length} bookings)
            </p>
            <div className="flex gap-2">
              <Button size="sm" variant="flat" onClick={() => setDryRunResult(null)}>
                Dismiss
              </Button>
              <Button
                size="sm"
                variant="primary"
                disabled={allocateMut.isPending}
                onClick={() => allocateMut.mutate(false)}
              >
                Confirm &amp; Schedule
              </Button>
            </div>
          </div>
          <div className="space-y-1.5 text-xs">
            {dryRunResult.map((r, i) => (
              <div
                key={`${r.booking_id}-${i}`}
                className="flex items-center justify-between gap-2 rounded-lg bg-background/80 px-3 py-1.5"
              >
                <span className="font-mono">
                  #{r.rank ?? i + 1} · {r.booking_id.slice(0, 8)}
                </span>
                <Badge variant={r.outcome === 'scheduled' ? 'success' : 'warning'}>
                  {r.outcome}
                </Badge>
                {r.reason && <span className="text-muted-foreground truncate">{r.reason}</span>}
              </div>
            ))}
          </div>
        </Card>
      )}

      {(queueQ.data?.items.length ?? 0) === 0 ? (
        <EmptyState title="Queue is empty" description="All booking requests have been scheduled." />
      ) : (
        <div className="space-y-3">
          {queueQ.data!.items.map((b, idx) => {
            const expanded = expandedId === b.id;
            return (
              <Card key={b.id} variant="flat" className="rounded-[22px] p-4 sm:p-5 border border-border/60 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div className="flex items-center gap-3 min-w-0">
                    <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-primary/12 text-primary font-bold text-sm tabular-nums">
                      #{b.rank ?? idx + 1}
                    </span>
                    <div className="min-w-0">
                      <div className="flex flex-wrap items-center gap-2">
                        <p className="font-bold text-foreground truncate">
                          {b.service_name} — {b.farmer_name}
                        </p>
                        {typeof b.score === 'number' && (
                          <Badge variant="primary">P={b.score.toFixed(2)}</Badge>
                        )}
                        {b.flags?.at_risk && <Badge variant="destructive">At risk</Badge>}
                        {b.flags?.starvation_guard && (
                          <Badge variant="warning">Starvation guard</Badge>
                        )}
                        {b.flags?.override && <Badge variant="secondary">Pinned: {b.flags.override}</Badge>}
                        {b.urgency_source && (
                          <Badge variant={b.urgency_source === 'rainfall_trigger' ? 'warning' : 'secondary'}>
                            <CloudRain className="h-3 w-3 mr-1" />
                            {b.urgency_source === 'rainfall_trigger' ? 'Rainfall trigger' : 'Crop calendar'}
                          </Badge>
                        )}
                      </div>
                      <p className="text-xs text-muted-foreground">
                        {b.village_name} · {b.field_name} ({formatAcres(b.area_acres)}) · Requested{' '}
                        {formatDateTimeIST(b.created_at)}
                      </p>
                    </div>
                  </div>
                  <Button variant="primary" size="sm" className="gap-1.5" onClick={() => setScheduling(b)}>
                    <CalendarClock className="h-4 w-4" /> {t('bookings.schedule')}
                  </Button>
                </div>

                <button
                  type="button"
                  onClick={() => setExpandedId(expanded ? null : b.id)}
                  className="flex items-center gap-1.5 text-xs font-semibold text-primary hover:underline"
                >
                  <HelpCircle className="h-3.5 w-3.5" />
                  <span>{t('bookings.whyThisOrder')}</span>
                  {expanded ? <ChevronUp className="h-3 w-3" /> : <ChevronDown className="h-3 w-3" />}
                </button>

                {expanded && <ExplainPanel bookingId={b.id} />}
              </Card>
            );
          })}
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
