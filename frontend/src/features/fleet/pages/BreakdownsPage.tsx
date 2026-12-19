import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import { CheckCircle2 } from 'lucide-react';
import {
  Button,
  Card,
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  EmptyState,
  FormField,
  StatusBadge,
  Tabs,
  TabsContent,
  TabsList,
  TabsTrigger,
  Textarea,
} from '@/components/ui';
import { mutate, request, type Paginated } from '@/lib/api/client';
import type { Breakdown } from '@/lib/api/types';
import { formatDateTimeIST } from '@/lib/dates';
import { PageHeader, TableSkeleton } from '@/components/shared/LayoutHelpers';

export function BreakdownsPage() {
  const qc = useQueryClient();
  const [resolving, setResolving] = useState<Breakdown | null>(null);
  const [notes, setNotes] = useState('');

  const bdQ = useQuery({
    queryKey: ['breakdowns'],
    queryFn: () => request<Paginated<Breakdown>>('/breakdowns?limit=100'),
  });

  const resolveMut = useMutation({
    mutationFn: () => mutate(`/breakdowns/${resolving!.id}/resolve`, 'POST', { notes }),
    onSuccess: () => {
      toast.success(`Resolved breakdown on ${resolving?.machine_code}`);
      void qc.invalidateQueries({ queryKey: ['breakdowns'] });
      void qc.invalidateQueries({ queryKey: ['machines'] });
      setResolving(null);
      setNotes('');
    },
  });

  if (bdQ.isLoading) return <TableSkeleton rows={5} />;
  const open = (bdQ.data?.items ?? []).filter((b) => b.status === 'open');
  const resolved = (bdQ.data?.items ?? []).filter((b) => b.status === 'resolved');

  return (
    <div className="space-y-5">
      <PageHeader title="Breakdowns" subtitle="Track open mechanical issues and return machines to service" />

      <Tabs defaultValue="open">
        <TabsList>
          <TabsTrigger value="open">Open ({open.length})</TabsTrigger>
          <TabsTrigger value="resolved">Resolved ({resolved.length})</TabsTrigger>
        </TabsList>
        <TabsContent value="open" className="space-y-3">
          {open.length === 0 ? <EmptyState title="No open breakdowns" description="All machines are running smoothly." /> : open.map((b) => (
            <Card key={b.id} variant="flat" className="rounded-[22px] p-5 border border-destructive/30 flex flex-wrap items-center justify-between gap-4">
              <div className="space-y-1">
                <div className="flex items-center gap-2">
                  <span className="font-extrabold text-lg">{b.machine_code}</span>
                  <StatusBadge status="broken" />
                </div>
                <p className="text-sm font-medium">{b.description}</p>
                <p className="text-xs text-muted-foreground">
                  Reported {formatDateTimeIST(b.reported_at)}
                  {b.released_booking_ids?.length ? ` · ${b.released_booking_ids.length} booking(s) released` : ''}
                </p>
              </div>
              <Button variant="success" className="gap-1.5" onClick={() => setResolving(b)}>
                <CheckCircle2 className="h-4 w-4" /> Mark Resolved
              </Button>
            </Card>
          ))}
        </TabsContent>
        <TabsContent value="resolved" className="space-y-3">
          {resolved.map((b) => (
            <Card key={b.id} variant="flat" className="rounded-[22px] p-5 border border-border/60 flex flex-wrap items-center justify-between gap-4">
              <div className="space-y-1">
                <div className="flex items-center gap-2">
                  <span className="font-bold">{b.machine_code}</span>
                  <StatusBadge status="resolved" />
                </div>
                <p className="text-sm">{b.description}</p>
                <p className="text-xs text-muted-foreground">{b.notes} · {b.resolved_by}</p>
              </div>
              <span className="text-xs text-muted-foreground tabular-nums">{formatDateTimeIST(b.resolved_at)}</span>
            </Card>
          ))}
        </TabsContent>
      </Tabs>

      <Dialog open={Boolean(resolving)} onOpenChange={(o) => !o && setResolving(null)}>
        <DialogContent>
          <DialogHeader><DialogTitle>Resolve Breakdown — {resolving?.machine_code}</DialogTitle></DialogHeader>
          <FormField label="Resolution Notes" required>
            <Textarea value={notes} onChange={(e) => setNotes(e.target.value)} placeholder="Replaced hose, pressure tested..." />
          </FormField>
          <DialogFooter>
            <Button variant="flat" onClick={() => setResolving(null)}>Cancel</Button>
            <Button variant="success" disabled={!notes.trim()} onClick={() => resolveMut.mutate()}>Resolve</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
