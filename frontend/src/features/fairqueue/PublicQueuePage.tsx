import { useQuery } from '@tanstack/react-query';
import { Badge, Card, EmptyState, Skeleton } from '@/components/ui';
import { request } from '@/lib/api/client';
import type { PublicQueueItem } from '@/lib/api/types';

/**
 * Public anonymised FairQueue board — NO auth required, NO PII (names/phones/amounts).
 */
export function PublicQueuePage() {
  const q = useQuery({
    queryKey: ['public-queue'],
    queryFn: () => request<{ items: PublicQueueItem[]; total: number }>('/public/queue', { skipAuth: true }),
    refetchInterval: 30_000,
  });

  return (
    <div className="min-h-screen bg-background px-4 py-8">
      <div className="mx-auto max-w-3xl space-y-6">
        <div className="space-y-1">
          <h1 className="text-2xl font-extrabold text-foreground">Dharti Agri Rentals — Public Queue</h1>
          <p className="text-sm text-muted-foreground">
            Live anonymised dispatch order across our 7 Indore villages. No personal details are shown.
          </p>
        </div>

        {q.isLoading ? (
          <div className="space-y-3">
            {Array.from({ length: 4 }).map((_, i) => (
              <Skeleton key={i} className="h-20 rounded-2xl" />
            ))}
          </div>
        ) : (q.data?.items.length ?? 0) === 0 ? (
          <EmptyState title="Queue is empty" description="No pending requests right now." />
        ) : (
          <div className="space-y-3">
            {q.data!.items.map((item) => (
              <Card key={`${item.rank}-${item.booking_code}`} variant="flat" className="rounded-2xl p-4 border border-border/60">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-3">
                    <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-primary/12 text-primary font-bold text-sm tabular-nums">
                      #{item.rank}
                    </span>
                    <div>
                      <p className="font-bold text-sm text-foreground">
                        {item.service_name} · {item.village_name}
                      </p>
                      <p className="text-xs text-muted-foreground font-mono">
                        Code {item.booking_code} · Requested {item.requested_date} · ~{Math.round(item.wait_hours)}h waiting
                      </p>
                    </div>
                  </div>
                  <div className="flex gap-1.5">
                    {item.flags?.starvation_guard && <Badge variant="warning">Starvation guard</Badge>}
                    {item.flags?.override && <Badge variant="secondary">Override</Badge>}
                    {item.flags?.at_risk && <Badge variant="destructive">At risk</Badge>}
                  </div>
                </div>
                <p className="mt-2 text-xs text-muted-foreground">{item.reason}</p>
              </Card>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
