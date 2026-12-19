import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import { ArrowDownLeft, ArrowUpRight, Cog } from 'lucide-react';
import {
  Badge,
  Button,
  Card,
  Combobox,
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  EmptyState,
  FormField,
  Input,
  StatTile,
  StatusBadge,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
  Tabs,
  TabsContent,
  TabsList,
  TabsTrigger,
} from '@/components/ui';
import { mutate, request, type Paginated } from '@/lib/api/client';
import type { Farmer, ToolItem, ToolRental } from '@/lib/api/types';
import { calculateLateDays, formatDateIST } from '@/lib/dates';
import { formatINR, mulMoney, subMoney, toBig } from '@/lib/money';
import { PageHeader, TableSkeleton } from '@/components/shared/LayoutHelpers';

export function ToolsPage() {
  const { t } = useTranslation();
  const qc = useQueryClient();

  const [checkoutOpen, setCheckoutOpen] = useState(false);
  const [chkFarmerId, setChkFarmerId] = useState('');
  const [chkToolId, setChkToolId] = useState('');
  const [chkDays, setChkDays] = useState('3');

  const [returning, setReturning] = useState<ToolRental | null>(null);
  const [inCond, setInCond] = useState('good');
  const [damage, setDamage] = useState('0');

  const itemsQ = useQuery({ queryKey: ['tool-items'], queryFn: () => request<Paginated<ToolItem>>('/tool-items?limit=100') });
  const availQ = useQuery({ queryKey: ['tool-items-avail'], queryFn: () => request<ToolItem[]>('/tool-items/availability') });
  const rentalsQ = useQuery({ queryKey: ['tool-rentals'], queryFn: () => request<Paginated<ToolRental>>('/tool-rentals?limit=100') });
  const farmersQ = useQuery({ queryKey: ['farmers-all'], queryFn: () => request<Paginated<Farmer>>('/farmers?limit=100') });

  const checkoutMut = useMutation({
    mutationFn: () => {
      const due = new Date(Date.now() + Number(chkDays || 3) * 86400000).toISOString();
      return mutate('/tool-rentals/checkout', 'POST', {
        tool_item_id: chkToolId || availQ.data?.[0]?.id,
        farmer_id: chkFarmerId,
        due_at: due,
        out_condition: 'good',
      });
    },
    onSuccess: () => {
      toast.success('Tool checked out (₹1,000 deposit noted)');
      void qc.invalidateQueries({ queryKey: ['tool-rentals'] });
      void qc.invalidateQueries({ queryKey: ['tool-items'] });
      void qc.invalidateQueries({ queryKey: ['tool-items-avail'] });
      setCheckoutOpen(false);
    },
  });

  const returnMut = useMutation({
    mutationFn: () =>
      mutate<{ rental: ToolRental; late_fee_invoice_number?: string | null }>(
        `/tool-rentals/${returning!.id}/return`,
        'POST',
        { in_condition: inCond, damage_deduction: toBig(damage || '0').toFixed(2) },
      ),
    onSuccess: (res) => {
      toast.success(
        `Returned! Refund: ${formatINR(res.rental.deposit_refunded ?? '0')}${
          res.late_fee_invoice_number ? ` · Late fee invoice: ${res.late_fee_invoice_number}` : ''
        }`,
      );
      void qc.invalidateQueries({ queryKey: ['tool-rentals'] });
      void qc.invalidateQueries({ queryKey: ['tool-items'] });
      void qc.invalidateQueries({ queryKey: ['tool-items-avail'] });
      void qc.invalidateQueries({ queryKey: ['invoices'] });
      setReturning(null);
      setDamage('0');
    },
  });

  if (itemsQ.isLoading || rentalsQ.isLoading) return <TableSkeleton rows={6} />;

  const items = itemsQ.data?.items ?? [];
  const rentals = rentalsQ.data?.items ?? [];
  const outRentals = rentals.filter((r) => r.status === 'out');
  const overdueRentals = rentals.filter((r) => r.status === 'overdue');
  const historyRentals = rentals.filter((r) => r.status === 'returned');

  const sprayersAvail = items.filter((i) => i.type === 'sprayer' && i.status === 'in_store').length;
  const pumpsAvail = items.filter((i) => i.type === 'pump' && i.status === 'in_store').length;

  const previewLateDays = returning ? calculateLateDays(returning.due_at) : 0;
  const previewLateFee = mulMoney(previewLateDays, '300.00');
  const cappedDmg = toBig(damage || '0').gt(1000) ? '1000.00' : toBig(damage || '0').toFixed(2);
  const previewRefund = subMoney('1000.00', cappedDmg);

  const renderRentalTable = (rows: ToolRental[], showReturn: boolean) =>
    rows.length === 0 ? (
      <EmptyState title="No rentals in this tab" />
    ) : (
      <Table variant="minimal">
        <TableHeader>
          <TableRow>
            <TableHead>Tool</TableHead>
            <TableHead>Farmer</TableHead>
            <TableHead>Due Date</TableHead>
            <TableHead>Status</TableHead>
            <TableHead className="text-right">Action</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {rows.map((r) => {
            const late = r.status === 'overdue' ? calculateLateDays(r.due_at) : 0;
            return (
              <TableRow key={r.id}>
                <TableCell className="font-bold">{r.tool_code} <span className="text-xs text-muted-foreground capitalize">({r.tool_type})</span></TableCell>
                <TableCell>
                  <p className="font-semibold">{r.farmer_name}</p>
                  <p className="text-xs text-muted-foreground">{r.village_name}</p>
                </TableCell>
                <TableCell className="tabular-nums text-sm">
                  {formatDateIST(r.due_at)}
                  {late > 0 && (
                    <Badge variant="destructive" className="ml-2 text-[10px]">
                      {t('tools.daysLate', { days: late })}
                    </Badge>
                  )}
                </TableCell>
                <TableCell><StatusBadge status={r.status} /></TableCell>
                <TableCell className="text-right">
                  {showReturn ? (
                    <Button size="sm" variant="primary" className="gap-1" onClick={() => setReturning(r)}>
                      <ArrowDownLeft className="h-3.5 w-3.5" /> Return
                    </Button>
                  ) : (
                    <span className="text-xs tabular-nums text-muted-foreground">
                      Refund: {formatINR(r.deposit_refunded ?? '0')}
                    </span>
                  )}
                </TableCell>
              </TableRow>
            );
          })}
        </TableBody>
      </Table>
    );

  return (
    <div className="space-y-5">
      <PageHeader
        title={t('tools.title')}
        subtitle={`${t('tools.depositNote')} · ${t('tools.lateFeeRate')}`}
        actions={
          <Button variant="primary" className="gap-1.5" onClick={() => setCheckoutOpen(true)}>
            <ArrowUpRight className="h-4 w-4" /> {t('tools.checkout')}
          </Button>
        }
      />

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <StatTile label="Sprayers Available" value={`${sprayersAvail} / 30`} icon={<Cog className="h-5 w-5" />} tone="success" />
        <StatTile label="Pumps Available" value={`${pumpsAvail} / 10`} icon={<Cog className="h-5 w-5" />} tone="info" />
        <StatTile label="Out Now" value={outRentals.length} tone="primary" />
        <StatTile label="Overdue" value={overdueRentals.length} tone="destructive" />
      </div>

      <Tabs defaultValue="overdue">
        <TabsList>
          <TabsTrigger value="overdue">{t('tools.overdue')} ({overdueRentals.length})</TabsTrigger>
          <TabsTrigger value="out">{t('tools.outNow')} ({outRentals.length})</TabsTrigger>
          <TabsTrigger value="history">{t('tools.history')} ({historyRentals.length})</TabsTrigger>
        </TabsList>
        <TabsContent value="overdue">
          <Card variant="flat" className="rounded-[24px] p-4 border border-border/60 overflow-x-auto">
            {renderRentalTable(overdueRentals, true)}
          </Card>
        </TabsContent>
        <TabsContent value="out">
          <Card variant="flat" className="rounded-[24px] p-4 border border-border/60 overflow-x-auto">
            {renderRentalTable(outRentals, true)}
          </Card>
        </TabsContent>
        <TabsContent value="history">
          <Card variant="flat" className="rounded-[24px] p-4 border border-border/60 overflow-x-auto">
            {renderRentalTable(historyRentals, false)}
          </Card>
        </TabsContent>
      </Tabs>

      {/* Checkout Dialog */}
      <Dialog open={checkoutOpen} onOpenChange={setCheckoutOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{t('tools.checkout')}</DialogTitle>
            <DialogDescription>{t('tools.depositNote')}</DialogDescription>
          </DialogHeader>
          <div className="space-y-3">
            <FormField label="Farmer" required>
              <Combobox
                value={chkFarmerId}
                onChange={setChkFarmerId}
                placeholder="Search farmer..."
                options={(farmersQ.data?.items ?? []).map((f) => ({ value: f.id, label: f.name, sublabel: f.village_name ?? '' }))}
              />
            </FormField>
            <FormField label="Available Tool">
              <select value={chkToolId || availQ.data?.[0]?.id || ''} onChange={(e) => setChkToolId(e.target.value)} className="h-10 w-full rounded-xl bg-input px-3 text-sm">
                {(availQ.data ?? []).map((ti) => (
                  <option key={ti.id} value={ti.id}>{ti.code} ({ti.type})</option>
                ))}
              </select>
            </FormField>
            <FormField label="Rental Days">
              <Input type="number" min="1" value={chkDays} onChange={(e) => setChkDays(e.target.value)} />
            </FormField>
          </div>
          <DialogFooter>
            <Button variant="flat" onClick={() => setCheckoutOpen(false)}>Cancel</Button>
            <Button variant="primary" disabled={!chkFarmerId} onClick={() => checkoutMut.mutate()}>Checkout</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {/* Return Dialog with Live Refund & Late Fee Preview */}
      <Dialog open={Boolean(returning)} onOpenChange={(o) => !o && setReturning(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Return Tool — {returning?.tool_code}</DialogTitle>
            <DialogDescription>{returning?.farmer_name}</DialogDescription>
          </DialogHeader>
          <div className="space-y-3">
            <FormField label={t('tools.inCondition')}>
              <select value={inCond} onChange={(e) => setInCond(e.target.value)} className="h-10 w-full rounded-xl bg-input px-3 text-sm">
                <option value="good">Good</option>
                <option value="fair">Fair</option>
                <option value="damaged">Damaged (moves to repair)</option>
                <option value="broken">Broken (moves to repair)</option>
              </select>
            </FormField>
            <FormField label={t('tools.damageDeduction')}>
              <Input type="number" min="0" max="1000" value={damage} onChange={(e) => setDamage(e.target.value)} />
            </FormField>
            <div className="rounded-2xl border border-border bg-muted/40 p-3.5 text-sm space-y-1.5 tabular-nums">
              <div className="flex justify-between">
                <span>Late days ({previewLateDays} × ₹300)</span>
                <strong className={previewLateDays > 0 ? 'text-destructive' : ''}>{formatINR(previewLateFee)}</strong>
              </div>
              <div className="flex justify-between">
                <span>Damage deduction</span>
                <strong>−{formatINR(cappedDmg)}</strong>
              </div>
              <div className="flex justify-between border-t border-border pt-1.5">
                <span className="font-bold">{t('tools.refundPreview')}</span>
                <strong className="text-success text-base">{formatINR(previewRefund)}</strong>
              </div>
            </div>
          </div>
          <DialogFooter>
            <Button variant="flat" onClick={() => setReturning(null)}>Cancel</Button>
            <Button variant="success" onClick={() => returnMut.mutate()}>Confirm Return</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
