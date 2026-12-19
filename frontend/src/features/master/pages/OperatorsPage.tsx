import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import { CalendarOff, Plus, Trash2, Wallet } from 'lucide-react';
import {
  Badge,
  Button,
  Card,
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  FormField,
  Input,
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
import type { Operator, OperatorLeave, OperatorPayroll } from '@/lib/api/types';
import { formatINR } from '@/lib/money';
import { formatDateIST, shiftDateString, todayIST } from '@/lib/dates';
import { formatPhone } from '@/lib/format';
import { PageHeader, TableSkeleton } from '@/components/shared/LayoutHelpers';

export function OperatorsPage() {
  const qc = useQueryClient();
  const [selectedOpId, setSelectedOpId] = useState<string>('');
  const [leaveFrom, setLeaveFrom] = useState(todayIST());
  const [leaveTo, setLeaveTo] = useState(shiftDateString(todayIST(), 1));
  const [leaveReason, setLeaveReason] = useState('');
  const [payFrom, setPayFrom] = useState(shiftDateString(todayIST(), -30));
  const [payTo, setPayTo] = useState(todayIST());
  const [addOpen, setAddOpen] = useState(false);
  const [newOp, setNewOp] = useState({ name: '', phone: '', hourly_rate: '150' });

  const opsQ = useQuery({
    queryKey: ['operators'],
    queryFn: () => request<Paginated<Operator>>('/operators?limit=50'),
  });

  const activeOp = opsQ.data?.items.find((o) => o.id === selectedOpId) ?? opsQ.data?.items[0] ?? null;

  const leavesQ = useQuery({
    queryKey: ['operator-leaves', activeOp?.id],
    queryFn: () => request<OperatorLeave[]>(`/operators/${activeOp!.id}/leaves`),
    enabled: Boolean(activeOp?.id),
  });

  const payrollQ = useQuery({
    queryKey: ['operator-payroll', activeOp?.id, payFrom, payTo],
    queryFn: () =>
      request<OperatorPayroll>(`/operators/${activeOp!.id}/payroll?from=${payFrom}&to=${payTo}`),
    enabled: Boolean(activeOp?.id),
  });

  const addOpMut = useMutation({
    mutationFn: () => mutate('/operators', 'POST', { ...newOp, skills: ['tractor', 'rotavator'] }),
    onSuccess: () => {
      toast.success('Operator added');
      void qc.invalidateQueries({ queryKey: ['operators'] });
      setAddOpen(false);
      setNewOp({ name: '', phone: '', hourly_rate: '150' });
    },
  });

  const addLeaveMut = useMutation({
    mutationFn: () =>
      mutate(`/operators/${activeOp!.id}/leaves`, 'POST', {
        from_date: leaveFrom,
        to_date: leaveTo,
        reason: leaveReason,
      }),
    onSuccess: () => {
      toast.success('Leave recorded');
      void qc.invalidateQueries({ queryKey: ['operator-leaves', activeOp?.id] });
      setLeaveReason('');
    },
  });

  const removeLeaveMut = useMutation({
    mutationFn: (leaveId: string) =>
      mutate(`/operators/${activeOp!.id}/leaves/${leaveId}`, 'DELETE'),
    onSuccess: () => {
      toast.success('Leave removed');
      void qc.invalidateQueries({ queryKey: ['operator-leaves', activeOp?.id] });
    },
  });

  const markPaidMut = useMutation({
    mutationFn: () =>
      mutate(`/operators/${activeOp!.id}/payroll/pay`, 'POST', {
        from_date: payFrom,
        to_date: payTo,
        amount: payrollQ.data?.total_pay,
      }),
    onSuccess: () => {
      toast.success(`Payroll marked paid for ${activeOp?.name}`);
      void qc.invalidateQueries({ queryKey: ['expenses'] });
    },
  });

  if (opsQ.isLoading) return <TableSkeleton rows={6} />;

  return (
    <div className="space-y-5">
      <PageHeader
        title="Operators"
        subtitle="Manage drivers, machine skills, leaves, and payroll payouts"
        actions={
          <Button variant="primary" className="gap-1.5" onClick={() => setAddOpen(true)}>
            <Plus className="h-4 w-4" /> Add operator
          </Button>
        }
      />

      <Tabs defaultValue="roster">
        <TabsList>
          <TabsTrigger value="roster">Roster</TabsTrigger>
          <TabsTrigger value="leaves">Leaves</TabsTrigger>
          <TabsTrigger value="payroll">Payroll</TabsTrigger>
        </TabsList>

        <TabsContent value="roster">
          <Card variant="flat" className="rounded-[24px] p-4 border border-border/60 overflow-x-auto">
            <Table variant="minimal">
              <TableHeader>
                <TableRow>
                  <TableHead>Name</TableHead>
                  <TableHead>Phone</TableHead>
                  <TableHead>Skills</TableHead>
                  <TableHead>Shift</TableHead>
                  <TableHead className="text-right">Rate/hr</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {(opsQ.data?.items ?? []).map((op) => (
                  <TableRow
                    key={op.id}
                    variant="clickable"
                    onClick={() => setSelectedOpId(op.id)}
                  >
                    <TableCell className="font-bold">{op.name}</TableCell>
                    <TableCell className="tabular-nums text-muted-foreground">{formatPhone(op.phone)}</TableCell>
                    <TableCell>
                      <div className="flex flex-wrap gap-1">
                        {op.skills.map((sk) => (
                          <Badge key={sk} variant="secondary" className="text-[10px] capitalize">
                            {sk.replace(/_/g, ' ')}
                          </Badge>
                        ))}
                      </div>
                    </TableCell>
                    <TableCell className="tabular-nums text-xs">
                      {op.shift_start}–{op.shift_end}
                    </TableCell>
                    <TableCell className="text-right tabular-nums font-semibold">
                      {formatINR(op.hourly_rate)}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </Card>
        </TabsContent>

        <TabsContent value="leaves" className="space-y-4">
          <Card variant="flat" className="rounded-[24px] p-5 border border-border/60 space-y-4">
            <div className="flex flex-wrap items-end gap-3">
              <FormField label="Operator">
                <select
                  value={activeOp?.id ?? ''}
                  onChange={(e) => setSelectedOpId(e.target.value)}
                  className="h-10 rounded-xl bg-input px-3 text-sm"
                >
                  {(opsQ.data?.items ?? []).map((o) => (
                    <option key={o.id} value={o.id}>{o.name}</option>
                  ))}
                </select>
              </FormField>
              <FormField label="From">
                <Input type="date" value={leaveFrom} onChange={(e) => setLeaveFrom(e.target.value)} />
              </FormField>
              <FormField label="To">
                <Input type="date" value={leaveTo} onChange={(e) => setLeaveTo(e.target.value)} />
              </FormField>
              <FormField label="Reason" className="flex-1 min-w-[160px]">
                <Input value={leaveReason} onChange={(e) => setLeaveReason(e.target.value)} placeholder="Family event" />
              </FormField>
              <Button variant="primary" className="gap-1.5" onClick={() => addLeaveMut.mutate()}>
                <CalendarOff className="h-4 w-4" /> Add leave
              </Button>
            </div>

            <div className="space-y-2">
              {(leavesQ.data ?? []).map((lv) => (
                <div key={lv.id} className="flex items-center justify-between rounded-xl border border-border bg-background/60 px-4 py-2.5 text-sm">
                  <span>
                    <strong>{formatDateIST(lv.from_date)}</strong> → <strong>{formatDateIST(lv.to_date)}</strong>
                    {lv.reason ? ` · ${lv.reason}` : ''}
                  </span>
                  <Button size="icon-sm" variant="ghost" onClick={() => removeLeaveMut.mutate(lv.id)} aria-label="Remove leave">
                    <Trash2 className="h-4 w-4 text-destructive" />
                  </Button>
                </div>
              ))}
            </div>
          </Card>
        </TabsContent>

        <TabsContent value="payroll" className="space-y-4">
          <Card variant="flat" className="rounded-[24px] p-5 border border-border/60 space-y-4">
            <div className="flex flex-wrap items-end gap-3 justify-between">
              <div className="flex flex-wrap items-end gap-3">
                <FormField label="Operator">
                  <select
                    value={activeOp?.id ?? ''}
                    onChange={(e) => setSelectedOpId(e.target.value)}
                    className="h-10 rounded-xl bg-input px-3 text-sm"
                  >
                    {(opsQ.data?.items ?? []).map((o) => (
                      <option key={o.id} value={o.id}>{o.name}</option>
                    ))}
                  </select>
                </FormField>
                <FormField label="From">
                  <Input type="date" value={payFrom} onChange={(e) => setPayFrom(e.target.value)} />
                </FormField>
                <FormField label="To">
                  <Input type="date" value={payTo} onChange={(e) => setPayTo(e.target.value)} />
                </FormField>
              </div>
              <Button
                variant="success"
                className="gap-1.5"
                disabled={!payrollQ.data || Number(payrollQ.data.total_pay) <= 0 || markPaidMut.isPending}
                onClick={() => markPaidMut.mutate()}
              >
                <Wallet className="h-4 w-4" />
                Mark paid ({formatINR(payrollQ.data?.total_pay ?? '0.00')})
              </Button>
            </div>

            <Table variant="minimal">
              <TableHeader>
                <TableRow>
                  <TableHead>Date</TableHead>
                  <TableHead>Farmer</TableHead>
                  <TableHead>Service</TableHead>
                  <TableHead className="text-right">Hours</TableHead>
                  <TableHead className="text-right">Amount</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {(payrollQ.data?.jobs ?? []).map((row) => (
                  <TableRow key={row.job_id}>
                    <TableCell className="tabular-nums">{formatDateIST(row.date)}</TableCell>
                    <TableCell className="font-semibold">{row.farmer_name}</TableCell>
                    <TableCell>{row.service_name}</TableCell>
                    <TableCell className="text-right tabular-nums">{row.hours} h</TableCell>
                    <TableCell className="text-right tabular-nums font-bold">{formatINR(row.amount)}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </Card>
        </TabsContent>
      </Tabs>

      <Dialog open={addOpen} onOpenChange={setAddOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Add Operator</DialogTitle>
          </DialogHeader>
          <div className="space-y-3">
            <FormField label="Name" required>
              <Input value={newOp.name} onChange={(e) => setNewOp((s) => ({ ...s, name: e.target.value }))} />
            </FormField>
            <FormField label="Phone" required>
              <Input value={newOp.phone} onChange={(e) => setNewOp((s) => ({ ...s, phone: e.target.value }))} />
            </FormField>
            <FormField label="Hourly Rate (₹)">
              <Input type="number" value={newOp.hourly_rate} onChange={(e) => setNewOp((s) => ({ ...s, hourly_rate: e.target.value }))} />
            </FormField>
          </div>
          <DialogFooter>
            <Button variant="flat" onClick={() => setAddOpen(false)}>Cancel</Button>
            <Button variant="primary" onClick={() => addOpMut.mutate()} disabled={!newOp.name.trim()}>Save</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
