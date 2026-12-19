import { useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import { ArrowLeft, Calendar, ExternalLink, FileCheck2, IndianRupee, MessageCircle, Printer, Scale, XCircle } from 'lucide-react';
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  ConfirmDialog,
  DatePicker,
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  EmptyState,
  FormField,
  Pagination,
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
import type { DueGroupItem, Invoice, InvoiceStatus, ReminderDueItem } from '@/lib/api/types';
import { useAuthStore } from '@/lib/stores/authStore';
import { formatINR } from '@/lib/money';
import { formatDateIST, todayIST } from '@/lib/dates';
import { buildWhatsAppLink } from '@/lib/format';
import { PageHeader, TableSkeleton } from '@/components/shared/LayoutHelpers';
import { FifoPaymentDialog } from '../components/FifoPaymentDialog';

export function InvoicesPage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const [status, setStatus] = useState<'' | InvoiceStatus>('');
  const [offset, setOffset] = useState(0);
  const limit = 15;

  const invQ = useQuery({
    queryKey: ['invoices', status, offset],
    queryFn: () =>
      request<Paginated<Invoice>>('/invoices', {
        query: { status: status || undefined, limit, offset },
      }),
  });

  return (
    <div className="space-y-5">
      <PageHeader title={t('billing.invoices')} subtitle="GST-free agricultural machinery hire invoices" />

      <Card variant="flat" className="rounded-[24px] p-4 border border-border/60 space-y-4 overflow-x-auto">
        <div className="flex flex-wrap gap-1.5">
          {(['', 'issued', 'partially_paid', 'paid', 'void'] as const).map((st) => (
            <button
              key={st || 'all'}
              type="button"
              onClick={() => {
                setStatus(st);
                setOffset(0);
              }}
              className={`rounded-full px-3 py-1 text-xs font-semibold border capitalize ${
                status === st
                  ? 'border-primary bg-primary text-primary-foreground'
                  : 'border-border bg-background text-muted-foreground'
              }`}
            >
              {st ? st.replace(/_/g, ' ') : 'All'}
            </button>
          ))}
        </div>

        {invQ.isLoading ? (
          <TableSkeleton rows={6} />
        ) : (
          <>
            <Table variant="minimal">
              <TableHeader>
                <TableRow>
                  <TableHead>Invoice #</TableHead>
                  <TableHead>Farmer</TableHead>
                  <TableHead>Village</TableHead>
                  <TableHead>Issued</TableHead>
                  <TableHead className="text-right">Total</TableHead>
                  <TableHead className="text-right">Balance</TableHead>
                  <TableHead>Status</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {(invQ.data?.items ?? []).map((inv) => (
                  <TableRow
                    key={inv.id}
                    variant="clickable"
                    onClick={() => navigate(`/billing/invoices/${inv.id}`)}
                  >
                    <TableCell className="font-mono font-bold text-xs">{inv.invoice_number}</TableCell>
                    <TableCell className="font-semibold">{inv.farmer_name}</TableCell>
                    <TableCell>{inv.village_name}</TableCell>
                    <TableCell className="tabular-nums text-xs">{formatDateIST(inv.issued_at)}</TableCell>
                    <TableCell className="text-right tabular-nums">{formatINR(inv.total)}</TableCell>
                    <TableCell className="text-right tabular-nums font-bold">{formatINR(inv.balance)}</TableCell>
                    <TableCell><StatusBadge status={inv.status} /></TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
            <Pagination total={invQ.data?.total ?? 0} limit={limit} offset={offset} onPageChange={setOffset} />
          </>
        )}
      </Card>
    </div>
  );
}

export function InvoiceDetailPage() {
  const { id = '' } = useParams();
  const { t } = useTranslation();
  const navigate = useNavigate();
  const qc = useQueryClient();
  const user = useAuthStore((s) => s.user);

  const [payOpen, setPayOpen] = useState(false);
  const [voidOpen, setVoidOpen] = useState(false);
  const [voidReason, setVoidReason] = useState('');
  const [adjustOpen, setAdjustOpen] = useState(false);
  const [adjustReason, setAdjustReason] = useState('');
  const [promiseDate, setPromiseDate] = useState(todayIST());

  const invQ = useQuery({
    queryKey: ['invoice', id],
    queryFn: () => request<Invoice>(`/invoices/${id}`),
  });

  const adjustMut = useMutation({
    mutationFn: () =>
      mutate(`/fieldproof/jobs/${invQ.data!.job_id}/adjust-billing`, 'POST', {
        reason: adjustReason.trim(),
      }),
    onSuccess: () => {
      toast.success('Adjustment invoice created');
      setAdjustOpen(false);
      setAdjustReason('');
      void qc.invalidateQueries({ queryKey: ['invoice', id] });
      void qc.invalidateQueries({ queryKey: ['invoices'] });
    },
    onError: (err) => toast.error(err instanceof Error ? err.message : 'Adjustment failed'),
  });

  const promiseMut = useMutation({
    mutationFn: () => mutate(`/invoices/${id}/promise`, 'POST', { date: promiseDate }),
    onSuccess: () => {
      toast.success('Promised payment date saved');
      void qc.invalidateQueries({ queryKey: ['invoice', id] });
    },
  });

  const voidMut = useMutation({
    mutationFn: () => mutate(`/invoices/${id}/void`, 'POST', { reason: voidReason }),
    onSuccess: () => {
      toast.success('Invoice voided');
      void qc.invalidateQueries({ queryKey: ['invoice', id] });
      void qc.invalidateQueries({ queryKey: ['invoices'] });
      setVoidOpen(false);
    },
  });

  if (invQ.isLoading) return <TableSkeleton rows={6} />;
  const inv = invQ.data;
  if (!inv) return <EmptyState title="Invoice not found" />;

  const waMsg = `नमस्ते ${inv.farmer_name} जी, धरती कृषि यंत्र का बिल ${inv.invoice_number} राशि ${formatINR(inv.total)} (बकाया: ${formatINR(inv.balance)}) जारी है। धन्यवाद!`;

  return (
    <div className="space-y-5 max-w-4xl mx-auto">
      <div className="no-print flex flex-wrap items-center justify-between gap-2">
        <Button variant="ghost" size="sm" className="gap-1.5" onClick={() => navigate('/billing')}>
          <ArrowLeft className="h-4 w-4" /> Back to Billing
        </Button>
        <div className="flex flex-wrap gap-2">
          <Button variant="flat" size="sm" className="gap-1.5" onClick={() => window.print()}>
            <Printer className="h-4 w-4" /> {t('common.print')}
          </Button>
          <a
            href={buildWhatsAppLink(inv.farmer_phone, waMsg)}
            target="_blank"
            rel="noreferrer"
            className="inline-flex h-9 items-center gap-1.5 rounded-xl border border-success/40 bg-success/12 px-3 text-xs font-bold text-success hover:bg-success/20"
          >
            <MessageCircle className="h-4 w-4" /> {t('billing.shareWhatsApp')}
          </a>
          {inv.job_id && (
            <Button variant="flat" size="sm" className="gap-1.5" onClick={() => navigate(`/jobs/${inv.job_id}?tab=evidence`)}>
              <ExternalLink className="h-4 w-4" /> {t('fieldproof.viewEvidence')}
            </Button>
          )}
          {user?.role === 'owner' && inv.status === 'paid' && inv.job_id && !inv.replaced_by_invoice_id && (
            <Button variant="outline" size="sm" className="gap-1.5" onClick={() => setAdjustOpen(true)}>
              <Scale className="h-4 w-4" /> Adjust billing
            </Button>
          )}
          {inv.status !== 'paid' && inv.status !== 'void' && (
            <>
              <Button variant="primary" size="sm" className="gap-1.5" onClick={() => setPayOpen(true)}>
                <IndianRupee className="h-4 w-4" /> {t('billing.recordPayment')}
              </Button>
              <Button variant="destructive" size="sm" className="gap-1.5" onClick={() => setVoidOpen(true)}>
                <XCircle className="h-4 w-4" /> {t('billing.voidInvoice')}
              </Button>
            </>
          )}
        </div>
      </div>

      <Card variant="flat" className="rounded-[24px] p-6 sm:p-8 border border-border/70 space-y-6 print-flat">
        <div className="flex flex-wrap items-start justify-between gap-4 border-b border-border pb-4">
          <div>
            <h1 className="text-2xl font-extrabold">Dharti Agri Rentals</h1>
            <p className="text-xs text-muted-foreground">Indore, Madhya Pradesh</p>
            <p className="mt-2 font-mono text-sm font-bold">{inv.invoice_number}</p>
          </div>
          <div className="text-right space-y-1">
            <StatusBadge status={inv.status} />
            <p className="text-xs text-muted-foreground">Issued: {formatDateIST(inv.issued_at)}</p>
            {inv.promised_date && (
              <p className="text-xs font-semibold text-warning-dark dark:text-warning-light">
                Promised: {formatDateIST(inv.promised_date)}
              </p>
            )}
          </div>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 text-sm">
          <div>
            <p className="text-xs text-muted-foreground">Billed To</p>
            <p className="font-bold text-base">{inv.farmer_name}</p>
            <p className="text-muted-foreground">{inv.village_name}</p>
          </div>
          <div className="rounded-xl bg-muted/40 border border-border/60 p-3 text-xs font-semibold text-muted-foreground flex items-center">
            {t('common.noGstNote')}
          </div>
        </div>

        <Table variant="minimal">
          <TableHeader>
            <TableRow>
              <TableHead>Description</TableHead>
              <TableHead className="text-right">Qty</TableHead>
              <TableHead className="text-right">Rate</TableHead>
              <TableHead className="text-right">Amount</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {inv.lines.map((line, i) => (
              <TableRow key={i}>
                <TableCell className="font-medium">{line.description}</TableCell>
                <TableCell className="text-right tabular-nums">{line.qty} {line.unit}</TableCell>
                <TableCell className="text-right tabular-nums">{formatINR(line.rate)}</TableCell>
                <TableCell className="text-right tabular-nums font-bold">{formatINR(line.amount)}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>

        <div className="ml-auto max-w-xs space-y-1.5 text-sm tabular-nums">
          <div className="flex justify-between"><span>Subtotal</span><span>{formatINR(inv.subtotal)}</span></div>
          <div className="flex justify-between text-muted-foreground"><span>GST (0%)</span><span>₹0.00</span></div>
          <div className="flex justify-between font-bold text-base border-t border-border pt-1.5"><span>Total</span><span>{formatINR(inv.total)}</span></div>
          <div className="flex justify-between text-success"><span>Paid</span><span>{formatINR(inv.paid_amount)}</span></div>
          <div className="flex justify-between font-extrabold text-lg text-destructive border-t border-border pt-1.5"><span>Balance Due</span><span>{formatINR(inv.balance)}</span></div>
        </div>

        {inv.replaced_by_invoice_id && (
          <div className="rounded-xl border border-warning/50 bg-warning/10 p-3 text-xs flex items-center justify-between gap-2">
            <span className="font-semibold text-warning-dark dark:text-warning-light">
              This invoice was replaced by reissued invoice {inv.replaced_by_invoice_id}.
            </span>
            <Button size="sm" variant="outline" onClick={() => navigate(`/billing/invoices/${inv.replaced_by_invoice_id}`)}>
              Open replacement
            </Button>
          </div>
        )}

        {inv.calc_breakdown && (
          <div className="rounded-xl border border-border/70 bg-muted/40 p-4 space-y-2 text-xs">
            <div className="flex items-center justify-between">
              <span className="font-bold flex items-center gap-1.5 text-sm">
                <FileCheck2 className="h-4 w-4 text-primary" />
                {t('fieldproof.howCalculated')}
              </span>
              {inv.job_id && (
                <Button size="sm" variant="outline" onClick={() => navigate(`/jobs/${inv.job_id}?tab=evidence`)}>
                  {t('fieldproof.viewEvidence')}
                </Button>
              )}
            </div>
            {inv.calc_breakdown.formula && (
              <p className="font-mono text-xs text-foreground">{inv.calc_breakdown.formula}</p>
            )}
            {inv.calc_breakdown.inputs && (
              <div className="flex flex-wrap gap-1.5">
                {Object.entries(inv.calc_breakdown.inputs).map(([k, v]) => (
                  <Badge key={k} variant="outline" className="font-mono text-[10px]">
                    {k}: {String(v)}
                  </Badge>
                ))}
              </div>
            )}
          </div>
        )}

        {inv.status !== 'paid' && inv.status !== 'void' && (
          <div className="no-print border-t border-border pt-4 flex flex-wrap items-end gap-3">
            <FormField label={t('billing.promiseDate')}>
              <DatePicker value={promiseDate} onChange={setPromiseDate} />
            </FormField>
            <Button variant="flat" size="sm" className="gap-1.5 h-10" onClick={() => promiseMut.mutate()}>
              <Calendar className="h-4 w-4 text-primary" /> Save Promise Date
            </Button>
          </div>
        )}
      </Card>

      <FifoPaymentDialog
        open={payOpen}
        onOpenChange={setPayOpen}
        farmerId={inv.farmer_id}
        farmerName={inv.farmer_name}
        defaultAmount={inv.balance}
        onSuccess={() => void invQ.refetch()}
      />

      <ConfirmDialog
        open={voidOpen}
        onOpenChange={setVoidOpen}
        title={t('billing.voidInvoice')}
        description="Please give a reason to void this invoice."
        destructive
        onConfirm={() => voidMut.mutate()}
      >
        <Textarea value={voidReason} onChange={(e) => setVoidReason(e.target.value)} placeholder="Duplicate entry..." />
      </ConfirmDialog>

      <Dialog open={adjustOpen} onOpenChange={setAdjustOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Owner Billing Adjustment</DialogTitle>
          </DialogHeader>
          <FormField label="Adjustment Reason (min 10 chars)" required>
            <Textarea
              value={adjustReason}
              onChange={(e) => setAdjustReason(e.target.value)}
              placeholder="Explain why an adjustment invoice is being issued against this paid invoice..."
            />
          </FormField>
          <DialogFooter>
            <Button variant="outline" onClick={() => setAdjustOpen(false)}>Cancel</Button>
            <Button
              variant="primary"
              disabled={adjustReason.trim().length < 10 || adjustMut.isPending}
              onClick={() => adjustMut.mutate()}
            >
              Issue Adjustment Invoice
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}

export function DuesPage() {
  const { t } = useTranslation();
  const [groupBy, setGroupBy] = useState<'farmer' | 'village'>('farmer');
  const [payFarmer, setPayFarmer] = useState<{ id: string; name: string; amount: string } | null>(null);

  const duesQ = useQuery({
    queryKey: ['dues', groupBy],
    queryFn: () => request<DueGroupItem[]>(`/dues?group_by=${groupBy}`),
  });
  const remQ = useQuery({
    queryKey: ['reminders-due'],
    queryFn: () => request<ReminderDueItem[]>('/reminders/due'),
  });

  return (
    <div className="space-y-5">
      <PageHeader
        title={t('billing.dues')}
        subtitle="Ageing buckets (0–30, 31–90, 90+ days) and follow-up reminders"
        actions={
          <SegmentedControl
            value={groupBy}
            onChange={setGroupBy}
            options={[
              { value: 'farmer', label: t('billing.byFarmer') },
              { value: 'village', label: t('billing.byVillage') },
            ]}
          />
        }
      />

      <Card variant="flat" className="rounded-[24px] p-4 border border-border/60 overflow-x-auto">
        {duesQ.isLoading ? (
          <TableSkeleton rows={6} />
        ) : (
          <Table variant="minimal">
            <TableHeader>
              <TableRow>
                <TableHead>{groupBy === 'farmer' ? 'Farmer' : 'Village'}</TableHead>
                <TableHead className="text-right">0–30d</TableHead>
                <TableHead className="text-right">31–90d</TableHead>
                <TableHead className="text-right">90+d</TableHead>
                <TableHead className="text-right">Total Due</TableHead>
                {groupBy === 'farmer' && <TableHead className="text-right">Action</TableHead>}
              </TableRow>
            </TableHeader>
            <TableBody>
              {(duesQ.data ?? []).map((row) => (
                <TableRow key={row.id}>
                  <TableCell className="font-bold">
                    {row.name}
                    {groupBy === 'farmer' && row.village_name && (
                      <span className="block text-xs font-normal text-muted-foreground">{row.village_name}</span>
                    )}
                  </TableCell>
                  <TableCell className="text-right tabular-nums text-xs">{formatINR(row.ageing_0_30, { stripZeroDecimals: true })}</TableCell>
                  <TableCell className="text-right tabular-nums text-xs text-warning-dark dark:text-warning-light">{formatINR(row.ageing_31_90, { stripZeroDecimals: true })}</TableCell>
                  <TableCell className="text-right tabular-nums text-xs text-destructive font-semibold">{formatINR(row.ageing_90_plus, { stripZeroDecimals: true })}</TableCell>
                  <TableCell className="text-right tabular-nums font-extrabold">{formatINR(row.total_due)}</TableCell>
                  {groupBy === 'farmer' && (
                    <TableCell className="text-right">
                      <Button
                        size="sm"
                        variant="primary"
                        onClick={() => setPayFarmer({ id: row.id, name: row.name, amount: row.total_due })}
                      >
                        Pay
                      </Button>
                    </TableCell>
                  )}
                </TableRow>
              ))}
            </TableBody>
          </Table>
        )}
      </Card>

      <Card variant="flat" className="rounded-[24px] border border-border/60">
        <CardHeader><CardTitle className="text-lg">{t('billing.remindersDue')}</CardTitle></CardHeader>
        <CardContent className="space-y-2">
          {(remQ.data ?? []).slice(0, 6).map((r) => (
            <div key={r.invoice_id} className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-border bg-background/60 px-4 py-2.5 text-sm">
              <div>
                <p className="font-bold">{r.farmer_name} · <span className="text-xs font-mono text-muted-foreground">{r.invoice_number}</span></p>
                <p className="text-xs text-muted-foreground">{r.village_name} · {r.days_overdue} days old</p>
              </div>
              <div className="flex items-center gap-2">
                <Badge variant="destructive" className="tabular-nums">{formatINR(r.balance)}</Badge>
                <a
                  href={buildWhatsAppLink(r.farmer_phone, `नमस्ते ${r.farmer_name}, बिल ${r.invoice_number} राशि ${formatINR(r.balance)} बकाया है।`)}
                  target="_blank"
                  rel="noreferrer"
                  className="text-xs font-bold text-success hover:underline"
                >
                  WhatsApp
                </a>
              </div>
            </div>
          ))}
        </CardContent>
      </Card>

      {payFarmer && (
        <FifoPaymentDialog
          open={Boolean(payFarmer)}
          onOpenChange={(o) => !o && setPayFarmer(null)}
          farmerId={payFarmer.id}
          farmerName={payFarmer.name}
          defaultAmount={payFarmer.amount}
        />
      )}
    </div>
  );
}
