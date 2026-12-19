import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import { Badge, Button, Card, CardContent, CardHeader, CardTitle, FormField } from '@/components/ui';
import { mutate, request, type Paginated } from '@/lib/api/client';
import type { FairQueueConfig } from '@/lib/api/types';
import { PageHeader } from '@/components/shared/LayoutHelpers';

const WEIGHT_KEYS = ['U', 'W', 'F', 'G', 'D'] as const;
const LABELS: Record<string, string> = {
  U: 'Urgency (U)',
  W: 'Waiting time (W)',
  F: 'Farmer fairness (F)',
  G: 'Group batch (G)',
  D: 'Distance suitability (D)',
};

export function FairQueueConfigPage() {
  const qc = useQueryClient();
  const cfgQ = useQuery({
    queryKey: ['fairqueue-config'],
    queryFn: () => request<FairQueueConfig>('/fairqueue/config'),
  });
  const overridesQ = useQuery({
    queryKey: ['fairqueue-overrides'],
    queryFn: () =>
      request<
        Paginated<{
          id: string;
          booking_id: string;
          action: string;
          reason: string;
          created_at: string;
          revoked_at?: string | null;
        }>
      >('/fairqueue/overrides'),
  });

  const [weightsDraft, setWeightsDraft] = useState<Record<string, number> | null>(null);
  const [note, setNote] = useState('');
  const [ovBookingId, setOvBookingId] = useState('');
  const [ovAction, setOvAction] = useState<'pin_top' | 'demote'>('pin_top');
  const [ovReason, setOvReason] = useState('');

  const activeWeights = weightsDraft ?? cfgQ.data?.weights ?? { U: 0.3, W: 0.25, F: 0.2, G: 0.15, D: 0.1 };
  const sum = WEIGHT_KEYS.reduce((acc, k) => acc + Number(activeWeights[k] ?? 0), 0);

  const saveCfgMut = useMutation({
    mutationFn: () =>
      mutate<FairQueueConfig>('/fairqueue/config', 'PUT', {
        weights: activeWeights,
        note: note || 'Updated weights from UI',
      }),
    onSuccess: (res) => {
      toast.success(`Saved FairQueue config v${res.version}`);
      setWeightsDraft(null);
      setNote('');
      void qc.invalidateQueries({ queryKey: ['fairqueue-config'] });
      void qc.invalidateQueries({ queryKey: ['bookings-queue'] });
    },
    onError: (err) => toast.error(err instanceof Error ? err.message : 'Failed to save config'),
  });

  const addOverrideMut = useMutation({
    mutationFn: () =>
      mutate('/fairqueue/overrides', 'POST', {
        booking_id: ovBookingId.trim(),
        action: ovAction,
        reason: ovReason.trim(),
      }),
    onSuccess: () => {
      toast.success('Manual override recorded');
      setOvBookingId('');
      setOvReason('');
      void qc.invalidateQueries({ queryKey: ['fairqueue-overrides'] });
      void qc.invalidateQueries({ queryKey: ['bookings-queue'] });
    },
    onError: (err) => toast.error(err instanceof Error ? err.message : 'Override failed'),
  });

  const revokeMut = useMutation({
    mutationFn: (id: string) =>
      mutate(`/fairqueue/overrides/${id}`, 'DELETE', { reason: 'Revoked by owner from UI' }),
    onSuccess: () => {
      toast.success('Override revoked');
      void qc.invalidateQueries({ queryKey: ['fairqueue-overrides'] });
      void qc.invalidateQueries({ queryKey: ['bookings-queue'] });
    },
  });

  return (
    <div className="space-y-6">
      <PageHeader
        title="FairQueue Configuration & Overrides"
        subtitle={`Active version: v${cfgQ.data?.version ?? 1} · Owner-only controls`}
      />

      <Card variant="flat" className="rounded-[24px] border border-border/60">
        <CardHeader>
          <div className="flex items-center justify-between">
            <CardTitle className="text-lg">Scoring Weights</CardTitle>
            <Badge variant={Math.abs(sum - 1) < 1e-6 ? 'success' : 'destructive'}>
              Sum: {sum.toFixed(2)}
            </Badge>
          </div>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
            {WEIGHT_KEYS.map((k) => (
              <FormField key={k} label={LABELS[k]}>
                <input
                  type="number"
                  step={0.05}
                  min={0}
                  max={1}
                  value={activeWeights[k] ?? 0}
                  onChange={(e) =>
                    setWeightsDraft({ ...activeWeights, [k]: Number(e.target.value) })
                  }
                  className="h-10 w-full rounded-xl bg-input px-3 text-sm tabular-nums"
                />
              </FormField>
            ))}
          </div>
          <FormField label="Version note">
            <input
              type="text"
              placeholder="e.g. Boost urgency during peak sowing"
              value={note}
              onChange={(e) => setNote(e.target.value)}
              className="h-10 w-full rounded-xl bg-input px-3 text-sm"
            />
          </FormField>
          <Button
            variant="primary"
            disabled={saveCfgMut.isPending || Math.abs(sum - 1) > 1e-6}
            onClick={() => saveCfgMut.mutate()}
          >
            Save new config version
          </Button>
        </CardContent>
      </Card>

      <Card variant="flat" className="rounded-[24px] border border-border/60">
        <CardHeader>
          <CardTitle className="text-lg">Manual Overrides</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-4 gap-3">
            <input
              placeholder="Booking ID (UUID)"
              value={ovBookingId}
              onChange={(e) => setOvBookingId(e.target.value)}
              className="h-10 rounded-xl bg-input px-3 text-sm font-mono sm:col-span-2"
            />
            <select
              value={ovAction}
              onChange={(e) => setOvAction(e.target.value as 'pin_top' | 'demote')}
              className="h-10 rounded-xl bg-input px-3 text-sm"
            >
              <option value="pin_top">Pin to top</option>
              <option value="demote">Demote</option>
            </select>
            <Button
              variant="primary"
              disabled={!ovBookingId || ovReason.trim().length < 10 || addOverrideMut.isPending}
              onClick={() => addOverrideMut.mutate()}
            >
              Apply override
            </Button>
          </div>
          <input
            placeholder="Required reason (min 10 characters)"
            value={ovReason}
            onChange={(e) => setOvReason(e.target.value)}
            className="h-10 w-full rounded-xl bg-input px-3 text-sm"
          />

          <div className="space-y-2 pt-2">
            {(overridesQ.data?.items ?? []).map((ov) => (
              <div
                key={ov.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-border/60 bg-background/60 px-3 py-2 text-xs"
              >
                <div>
                  <span className="font-mono font-semibold">{ov.booking_id.slice(0, 8)}</span> ·{' '}
                  <Badge variant="secondary">{ov.action}</Badge> · {ov.reason}
                </div>
                {ov.revoked_at ? (
                  <Badge variant="default">Revoked</Badge>
                ) : (
                  <Button size="sm" variant="flat" className="h-7 px-2" onClick={() => revokeMut.mutate(ov.id)}>
                    Revoke
                  </Button>
                )}
              </div>
            ))}
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
