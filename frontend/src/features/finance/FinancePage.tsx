import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import { Plus, Trash2 } from 'lucide-react';
import {
  Button,
  Card,
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  FormField,
  Input,
  Progress,
  StatusBadge,
  Stepper,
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
import type { Expense, Loan, Subsidy, SubsidyStatus } from '@/lib/api/types';
import { addMoney, formatINR } from '@/lib/money';
import { formatDateIST, todayIST } from '@/lib/dates';
import { PageHeader } from '@/components/shared/LayoutHelpers';

const SUBSIDY_STEPS: SubsidyStatus[] = ['not_filed', 'filed', 'approved', 'received'];

export function FinancePage() {
  const qc = useQueryClient();
  const [expOpen, setExpOpen] = useState(false);
  const [expForm, setExpForm] = useState({ category: 'other', amount: '', description: '', date: todayIST() });

  const expQ = useQuery({ queryKey: ['expenses'], queryFn: () => request<Paginated<Expense>>('/expenses?limit=100') });
  const loansQ = useQuery({ queryKey: ['loans'], queryFn: () => request<Paginated<Loan>>('/loans?limit=50') });
  const subQ = useQuery({ queryKey: ['subsidies'], queryFn: () => request<Paginated<Subsidy>>('/subsidies?limit=50') });

  const addExpMut = useMutation({
    mutationFn: () => mutate('/expenses', 'POST', expForm),
    onSuccess: () => {
      toast.success('Expense recorded');
      void qc.invalidateQueries({ queryKey: ['expenses'] });
      setExpOpen(false);
      setExpForm({ category: 'other', amount: '', description: '', date: todayIST() });
    },
  });

  const delExpMut = useMutation({
    mutationFn: (id: string) => mutate(`/expenses/${id}`, 'DELETE'),
    onSuccess: () => {
      toast.success('Expense removed');
      void qc.invalidateQueries({ queryKey: ['expenses'] });
    },
  });

  const payEmiMut = useMutation({
    mutationFn: (id: string) => mutate(`/loans/${id}/pay`, 'POST', {}),
    onSuccess: () => {
      toast.success('EMI payment recorded');
      void qc.invalidateQueries({ queryKey: ['loans'] });
    },
  });

  const advanceSubMut = useMutation({
    mutationFn: (vars: { id: string; next: SubsidyStatus }) =>
      mutate(`/subsidies/${vars.id}`, 'PATCH', { status: vars.next }),
    onSuccess: () => {
      toast.success('Subsidy status updated');
      void qc.invalidateQueries({ queryKey: ['subsidies'] });
    },
  });

  const totalExp = (expQ.data?.items ?? []).reduce((s, e) => addMoney(s, e.amount), '0.00');

  return (
    <div className="space-y-5">
      <PageHeader title="Finance" subtitle="Operating expenses, equipment loans & EMIs, and government subsidies (40% claim)" />

      <Tabs defaultValue="expenses">
        <TabsList>
          <TabsTrigger value="expenses">Expenses ({formatINR(totalExp, { stripZeroDecimals: true })})</TabsTrigger>
          <TabsTrigger value="loans">Loans &amp; EMI ({loansQ.data?.total ?? 0})</TabsTrigger>
          <TabsTrigger value="subsidies">Subsidies ({subQ.data?.total ?? 0})</TabsTrigger>
        </TabsList>

        <TabsContent value="expenses" className="space-y-4">
          <div className="flex justify-end">
            <Button variant="primary" size="sm" className="gap-1.5" onClick={() => setExpOpen(true)}>
              <Plus className="h-4 w-4" /> Add expense
            </Button>
          </div>
          <Card variant="flat" className="rounded-[24px] p-4 border border-border/60 overflow-x-auto">
            <Table variant="minimal">
              <TableHeader>
                <TableRow>
                  <TableHead>Date</TableHead>
                  <TableHead>Category</TableHead>
                  <TableHead>Description</TableHead>
                  <TableHead className="text-right">Amount</TableHead>
                  <TableHead className="text-right">Action</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {(expQ.data?.items ?? []).map((e) => (
                  <TableRow key={e.id}>
                    <TableCell className="tabular-nums text-xs">{formatDateIST(e.date)}</TableCell>
                    <TableCell className="capitalize font-semibold">{e.category.replace(/_/g, ' ')}</TableCell>
                    <TableCell>{e.description}</TableCell>
                    <TableCell className="text-right tabular-nums font-bold">{formatINR(e.amount)}</TableCell>
                    <TableCell className="text-right">
                      <Button size="icon-sm" variant="ghost" onClick={() => delExpMut.mutate(e.id)} aria-label="Delete expense">
                        <Trash2 className="h-4 w-4 text-destructive" />
                      </Button>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </Card>
        </TabsContent>

        <TabsContent value="loans" className="space-y-4">
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {(loansQ.data?.items ?? []).map((loan) => {
              const pct = Math.round((loan.paid_emis / Math.max(1, loan.total_emis)) * 100);
              return (
                <Card key={loan.id} variant="flat" className="rounded-[24px] p-5 border border-border/60 space-y-3">
                  <div className="flex justify-between items-start">
                    <div>
                      <p className="font-bold text-lg">{loan.lender}</p>
                      <p className="text-xs text-muted-foreground">{loan.machine_code ?? 'Fleet'} · Next due: {formatDateIST(loan.next_due_date)}</p>
                    </div>
                    <p className="font-extrabold text-primary tabular-nums">{formatINR(loan.emi_amount, { stripZeroDecimals: true })}/mo</p>
                  </div>
                  <div className="space-y-1">
                    <div className="flex justify-between text-xs tabular-nums">
                      <span>{loan.paid_emis} / {loan.total_emis} EMIs paid</span>
                      <span>Bal: {formatINR(loan.outstanding_balance, { stripZeroDecimals: true })}</span>
                    </div>
                    <Progress
                      value={pct}
                      aria-label="Loan EMIs paid progress"
                      indicatorVariant="success"
                      className="h-2.5"
                    />
                  </div>
                  <Button variant="primary" size="sm" onClick={() => payEmiMut.mutate(loan.id)}>
                    Pay Next EMI
                  </Button>
                </Card>
              );
            })}
          </div>
        </TabsContent>

        <TabsContent value="subsidies" className="space-y-4">
          {(subQ.data?.items ?? []).map((sub) => {
            const idx = SUBSIDY_STEPS.indexOf(sub.status);
            const nextStatus = idx < SUBSIDY_STEPS.length - 1 ? SUBSIDY_STEPS[idx + 1] : null;
            return (
              <Card key={sub.id} variant="flat" className="rounded-[24px] p-5 border border-border/60 space-y-4">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <p className="font-bold text-lg">{sub.scheme_name}</p>
                    <p className="text-xs text-muted-foreground">
                      Eligible: {formatINR(sub.eligible_amount, { stripZeroDecimals: true })} · Claim (40%):{' '}
                      <strong className="text-success">{formatINR(sub.claim_amount, { stripZeroDecimals: true })}</strong>
                    </p>
                  </div>
                  <div className="flex items-center gap-2">
                    <StatusBadge status={sub.status} />
                    {nextStatus && (
                      <Button size="sm" variant="primary" onClick={() => advanceSubMut.mutate({ id: sub.id, next: nextStatus })}>
                        Mark {nextStatus.replace(/_/g, ' ')}
                      </Button>
                    )}
                  </div>
                </div>
                <Stepper
                  steps={SUBSIDY_STEPS.map((s) => ({ label: s.replace(/_/g, ' ') }))}
                  current={idx}
                />
              </Card>
            );
          })}
        </TabsContent>
      </Tabs>

      <Dialog open={expOpen} onOpenChange={setExpOpen}>
        <DialogContent>
          <DialogHeader><DialogTitle>Add Expense</DialogTitle></DialogHeader>
          <div className="space-y-3">
            <FormField label="Category">
              <select value={expForm.category} onChange={(e) => setExpForm((s) => ({ ...s, category: e.target.value }))} className="h-10 w-full rounded-xl bg-input px-3 text-sm">
                <option value="fuel">Fuel</option>
                <option value="repair">Repair</option>
                <option value="operator_pay">Operator Pay</option>
                <option value="spare_part">Spare Part</option>
                <option value="insurance">Insurance</option>
                <option value="rent">Rent</option>
                <option value="other">Other</option>
              </select>
            </FormField>
            <FormField label="Amount (₹)" required><Input type="number" value={expForm.amount} onChange={(e) => setExpForm((s) => ({ ...s, amount: e.target.value }))} /></FormField>
            <FormField label="Description" required><Input value={expForm.description} onChange={(e) => setExpForm((s) => ({ ...s, description: e.target.value }))} /></FormField>
            <FormField label="Date"><Input type="date" value={expForm.date} onChange={(e) => setExpForm((s) => ({ ...s, date: e.target.value }))} /></FormField>
          </div>
          <DialogFooter>
            <Button variant="flat" onClick={() => setExpOpen(false)}>Cancel</Button>
            <Button variant="primary" disabled={!expForm.amount || !expForm.description} onClick={() => addExpMut.mutate()}>Save</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
