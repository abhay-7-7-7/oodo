import { useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import { CheckCircle2, IndianRupee } from 'lucide-react';
import {
  Badge,
  Button,
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  FormField,
  Input,
  RadioGroup,
  RadioGroupItem,
} from '@/components/ui';
import { mutate, request, type Paginated } from '@/lib/api/client';
import type { Invoice, PaymentMethod } from '@/lib/api/types';
import { formatINR, previewFifoAllocation, toBig } from '@/lib/money';

export interface FifoPaymentDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  farmerId: string;
  farmerName: string;
  defaultAmount?: string;
  invoicesOverride?: Invoice[];
  onSuccess?: () => void;
}

export function FifoPaymentDialog({
  open,
  onOpenChange,
  farmerId,
  farmerName,
  defaultAmount = '',
  invoicesOverride,
  onSuccess,
}: FifoPaymentDialogProps) {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const [amount, setAmount] = useState(defaultAmount);
  const [method, setMethod] = useState<PaymentMethod>('upi');
  const [reference, setReference] = useState('');

  const invQ = useQuery({
    queryKey: ['farmer-open-invoices', farmerId],
    queryFn: () => request<Paginated<Invoice>>(`/invoices?farmer_id=${farmerId}&limit=50`),
    enabled: open && !invoicesOverride && Boolean(farmerId),
  });

  const openInvoices = useMemo(() => {
    const src = invoicesOverride ?? invQ.data?.items ?? [];
    return src.filter((i) => i.status !== 'void' && toBig(i.balance).gt(0));
  }, [invoicesOverride, invQ.data]);

  const preview = useMemo(
    () => previewFifoAllocation(amount || '0', openInvoices),
    [amount, openInvoices],
  );

  const payMut = useMutation({
    mutationFn: () =>
      mutate(`/farmers/${farmerId}/payments`, 'POST', {
        amount: toBig(amount).toFixed(2),
        method,
        reference: reference.trim() || undefined,
      }),
    onSuccess: () => {
      toast.success(`Payment of ${formatINR(amount)} recorded for ${farmerName}`);
      void qc.invalidateQueries({ queryKey: ['farmer-ledger', farmerId] });
      void qc.invalidateQueries({ queryKey: ['farmer-open-invoices', farmerId] });
      void qc.invalidateQueries({ queryKey: ['invoices'] });
      void qc.invalidateQueries({ queryKey: ['dues'] });
      void qc.invalidateQueries({ queryKey: ['farmers'] });
      void qc.invalidateQueries({ queryKey: ['dashboard-summary'] });
      setAmount('');
      setReference('');
      onOpenChange(false);
      onSuccess?.();
    },
    onError: () => toast.error('Could not record payment'),
  });

  const isValid = amount.trim() !== '' && toBig(amount).gt(0);

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent size="md">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <IndianRupee className="h-5 w-5 text-success" />
            {t('billing.recordPayment')}
          </DialogTitle>
          <DialogDescription>
            {farmerName} · {t('billing.fifoPreview')}
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-4">
          <FormField label="Amount (₹)" htmlFor="fifo-amount" required>
            <Input
              id="fifo-amount"
              type="number"
              min="1"
              step="0.01"
              value={amount}
              onChange={(e) => setAmount(e.target.value)}
              placeholder="e.g. 2500"
              className="tabular-nums text-lg font-bold"
            />
          </FormField>

          <FormField label="Payment Method">
            <RadioGroup
              value={method}
              onValueChange={(v) => setMethod(v as PaymentMethod)}
              orientation="horizontal"
              className="gap-5"
            >
              <label className="flex items-center gap-2 text-sm font-medium cursor-pointer">
                <RadioGroupItem value="upi" /> UPI
              </label>
              <label className="flex items-center gap-2 text-sm font-medium cursor-pointer">
                <RadioGroupItem value="cash" /> Cash
              </label>
              <label className="flex items-center gap-2 text-sm font-medium cursor-pointer">
                <RadioGroupItem value="bank" /> Bank
              </label>
            </RadioGroup>
          </FormField>

          <FormField label="Reference / UTR (optional)" htmlFor="fifo-ref">
            <Input
              id="fifo-ref"
              value={reference}
              onChange={(e) => setReference(e.target.value)}
              placeholder="UTR / receipt number"
            />
          </FormField>

          {isValid && openInvoices.length > 0 && (
            <div className="rounded-2xl border border-border bg-muted/40 p-3.5 space-y-2">
              <p className="text-xs font-bold uppercase tracking-wide text-muted-foreground">
                {t('billing.fifoPreview')}
              </p>
              <div className="space-y-1.5">
                {preview.allocations.map((row) => (
                  <div
                    key={row.invoice_id}
                    className="flex items-center justify-between gap-2 text-xs"
                  >
                    <span className="font-mono font-semibold">{row.invoice_number}</span>
                    <div className="flex items-center gap-2">
                      <span className="tabular-nums font-bold">{formatINR(row.applied)}</span>
                      <Badge variant={row.clears ? 'success' : 'warning'} className="text-[10px]">
                        {row.clears ? (
                          <span className="flex items-center gap-1">
                            <CheckCircle2 className="h-3 w-3" /> {t('billing.clearsInvoice')}
                          </span>
                        ) : (
                          `${t('billing.partialInvoice')} (${formatINR(row.remaining_after)} left)`
                        )}
                      </Badge>
                    </div>
                  </div>
                ))}
                {toBig(preview.unallocated).gt(0) && (
                  <div className="flex items-center justify-between text-xs pt-1 border-t border-border text-info font-semibold">
                    <span>{t('billing.unallocatedAdvance')}</span>
                    <span className="tabular-nums">{formatINR(preview.unallocated)}</span>
                  </div>
                )}
              </div>
            </div>
          )}
        </div>

        <DialogFooter>
          <Button variant="flat" onClick={() => onOpenChange(false)}>
            {t('common.cancel')}
          </Button>
          <Button
            variant="primary"
            disabled={!isValid || payMut.isPending}
            onClick={() => payMut.mutate()}
          >
            {payMut.isPending ? t('common.loading') : t('billing.recordPayment')}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
