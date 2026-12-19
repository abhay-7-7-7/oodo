import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { toast } from 'sonner';
import { AlertOctagon, CheckCircle2, ExternalLink, Scale, XCircle } from 'lucide-react';
import {
  Badge,
  Button,
  Card,
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  EmptyState,
  FormField,
  Input,
  SegmentedControl,
  StatusBadge,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
  Textarea,
} from '@/components/ui';
import { mutate, request, type Paginated } from '@/lib/api/client';
import type { FieldProofReviewItem } from '@/lib/api/types';
import { formatDateTimeIST } from '@/lib/dates';
import { formatINR } from '@/lib/money';
import { PageHeader, TableSkeleton } from '@/components/shared/LayoutHelpers';
import { FlagBannerList } from './OperatorJobFlowSection';

export function ReviewPanelDialog({
  item,
  onClose,
}: {
  item: FieldProofReviewItem | null;
  onClose: () => void;
}) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const qc = useQueryClient();

  const [decision, setDecision] = useState<'approve' | 'adjust' | 'reject'>('approve');
  const [areaAcres, setAreaAcres] = useState('');
  const [endMeter, setEndMeter] = useState('');
  const [reason, setReason] = useState('');
  const [confirmOpen, setConfirmOpen] = useState(false);

  const reviewMut = useMutation({
    mutationFn: () => {
      if (!item?.record_id) throw new Error('No FieldProof record to review');
      const adjusted: Record<string, number> = {};
      if (decision === 'adjust') {
        if (areaAcres.trim()) adjusted.area_acres = Number(areaAcres);
        if (endMeter.trim()) adjusted.end_meter = Number(endMeter);
      }
      return mutate(`/fieldproof/records/${item.record_id}/review`, 'POST', {
        decision,
        adjusted: decision === 'adjust' ? adjusted : undefined,
        reason: reason.trim(),
      });
    },
    onSuccess: () => {
      toast.success(`Review decision "${decision}" recorded`);
      setConfirmOpen(false);
      setReason('');
      setAreaAcres('');
      setEndMeter('');
      onClose();
      void qc.invalidateQueries({ queryKey: ['fieldproof-review-queue'] });
      void qc.invalidateQueries({ queryKey: ['fieldproof-stats'] });
      void qc.invalidateQueries({ queryKey: ['jobs'] });
      void qc.invalidateQueries({ queryKey: ['invoices'] });
    },
    onError: (err) => {
      toast.error(err instanceof Error ? err.message : 'Review submission failed');
    },
  });

  if (!item) return null;
  const reasonValid = reason.trim().length >= 10;
  const consequenceText =
    decision === 'reject'
      ? 'Rejecting will return the job to the operator to amend evidence. No invoice will be issued yet.'
      : decision === 'adjust'
        ? 'Adjusting will create a staff review record with your edited values, verify the job, and generate the invoice.'
        : 'Approving will immediately verify this record and generate an invoice to the farmer.';

  return (
    <>
      <Dialog open={Boolean(item)} onOpenChange={(o) => !o && onClose()}>
        <DialogContent className="max-w-lg max-h-[90vh] overflow-y-auto">
          <DialogHeader>
            <DialogTitle>Review Job — {item.farmer_name}</DialogTitle>
            <DialogDescription>
              {item.service_name} · {item.village_name} · Record v{item.record_version ?? 1}
              {item.amount_at_stake ? ` · Est. ${formatINR(item.amount_at_stake)}` : ''}
            </DialogDescription>
          </DialogHeader>

          <div className="space-y-4">
            <FlagBannerList flags={item.flags} />

            <div className="flex justify-end">
              <Button
                size="sm"
                variant="outline"
                className="gap-1.5"
                onClick={() => {
                  onClose();
                  navigate(`/jobs/${item.job_id}?tab=evidence`);
                }}
              >
                Open full evidence <ExternalLink className="h-3.5 w-3.5" />
              </Button>
            </div>

            <div className="space-y-1.5">
              <span className="text-xs font-semibold text-muted-foreground">Decision</span>
              <SegmentedControl
                value={decision}
                onChange={(v) => setDecision(v as 'approve' | 'adjust' | 'reject')}
                options={[
                  { value: 'approve', label: 'Approve' },
                  { value: 'adjust', label: 'Adjust' },
                  { value: 'reject', label: 'Reject' },
                ]}
              />
            </div>

            {decision === 'adjust' && (
              <div className="grid grid-cols-2 gap-3">
                <FormField label="Adjusted Area (acres)">
                  <Input
                    type="number"
                    step="0.01"
                    value={areaAcres}
                    onChange={(e) => setAreaAcres(e.target.value)}
                    placeholder="e.g. 4.50"
                  />
                </FormField>
                <FormField label="Adjusted End Meter (h)">
                  <Input
                    type="number"
                    step="0.1"
                    value={endMeter}
                    onChange={(e) => setEndMeter(e.target.value)}
                    placeholder="e.g. 1254.0"
                  />
                </FormField>
              </div>
            )}

            <FormField
              label={t('common.reason')}
              required
              error={!reasonValid && reason.length > 0 ? 'Reason must be at least 10 characters' : undefined}
            >
              <Textarea
                value={reason}
                onChange={(e) => setReason(e.target.value)}
                placeholder="Explain your review decision (min 10 characters)..."
              />
              <p className="text-[11px] text-muted-foreground mt-1">
                Minimum 10 characters required for audit log.
              </p>
            </FormField>
          </div>

          <DialogFooter>
            <Button variant="outline" onClick={onClose}>
              {t('common.cancel')}
            </Button>
            <Button
              variant={decision === 'reject' ? 'destructive' : 'primary'}
              disabled={!reasonValid || !item.record_id}
              onClick={() => setConfirmOpen(true)}
            >
              {decision === 'approve' && <CheckCircle2 className="h-4 w-4 mr-1.5" />}
              {decision === 'adjust' && <Scale className="h-4 w-4 mr-1.5" />}
              {decision === 'reject' && <XCircle className="h-4 w-4 mr-1.5" />}
              Review & Confirm
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <Dialog open={confirmOpen} onOpenChange={setConfirmOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Confirm Billing Consequence</DialogTitle>
            <DialogDescription>{consequenceText}</DialogDescription>
          </DialogHeader>
          <div className="rounded-xl bg-muted/50 p-3 text-xs space-y-1">
            <p><strong>Decision:</strong> {decision.toUpperCase()}</p>
            <p><strong>Reason:</strong> {reason.trim()}</p>
            {item.amount_at_stake && (
              <p><strong>Indicative Amount:</strong> {formatINR(item.amount_at_stake)}</p>
            )}
          </div>
          <DialogFooter>
            <Button variant="outline" onClick={() => setConfirmOpen(false)}>
              Back
            </Button>
            <Button
              variant={decision === 'reject' ? 'destructive' : 'primary'}
              disabled={reviewMut.isPending}
              onClick={() => reviewMut.mutate()}
            >
              {reviewMut.isPending ? 'Saving...' : 'Confirm Decision'}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  );
}

export function EvidenceReviewPage() {
  const { t } = useTranslation();
  const [selected, setSelected] = useState<FieldProofReviewItem | null>(null);

  const q = useQuery({
    queryKey: ['fieldproof-review-queue'],
    queryFn: () => request<Paginated<FieldProofReviewItem>>('/fieldproof/review-queue'),
  });

  if (q.isLoading) return <TableSkeleton rows={5} />;
  const items = q.data?.items ?? [];

  return (
    <div className="space-y-5">
      <PageHeader
        title={t('fieldproof.reviewQueue')}
        subtitle="Jobs flagged with critical FieldProof alerts or disputed by farmers"
      />

      {items.length === 0 ? (
        <EmptyState
          title="Review queue is empty"
          description="No flagged or disputed FieldProof jobs await staff resolution."
        />
      ) : (
        <Card variant="flat" className="rounded-[24px] border border-border/60 overflow-hidden">
          <Table variant="minimal">
            <TableHeader>
              <TableRow>
                <TableHead>Farmer & Village</TableHead>
                <TableHead>Service</TableHead>
                <TableHead>Status</TableHead>
                <TableHead>Flags</TableHead>
                <TableHead>Updated</TableHead>
                <TableHead className="text-right">Amount at Stake</TableHead>
                <TableHead className="text-right">Action</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {items.map((item) => (
                <TableRow
                  key={item.job_id}
                  variant="clickable"
                  onClick={() => setSelected(item)}
                >
                  <TableCell>
                    <p className="font-bold">{item.farmer_name}</p>
                    <p className="text-xs text-muted-foreground">{item.village_name}</p>
                  </TableCell>
                  <TableCell className="text-sm">{item.service_name}</TableCell>
                  <TableCell>
                    <StatusBadge status={item.status} />
                  </TableCell>
                  <TableCell>
                    <div className="flex flex-wrap gap-1">
                      {item.flags.slice(0, 3).map((fl, i) => (
                        <Badge
                          key={i}
                          variant={
                            fl.severity === 'critical'
                              ? 'destructive'
                              : fl.severity === 'warn'
                                ? 'warning'
                                : 'secondary'
                          }
                          className="gap-1 text-[10px]"
                        >
                          <AlertOctagon className="h-2.5 w-2.5" />
                          {fl.code}
                        </Badge>
                      ))}
                    </div>
                  </TableCell>
                  <TableCell className="text-xs text-muted-foreground tabular-nums">
                    {formatDateTimeIST(item.updated_at)}
                  </TableCell>
                  <TableCell className="text-right font-bold tabular-nums">
                    {item.amount_at_stake ? formatINR(item.amount_at_stake) : '—'}
                  </TableCell>
                  <TableCell className="text-right">
                    <Button
                      size="sm"
                      variant="primary"
                      onClick={(e) => {
                        e.stopPropagation();
                        setSelected(item);
                      }}
                    >
                      Review
                    </Button>
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </Card>
      )}

      <ReviewPanelDialog item={selected} onClose={() => setSelected(null)} />
    </div>
  );
}
