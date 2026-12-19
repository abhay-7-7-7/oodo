import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import { Fuel } from 'lucide-react';
import {
  Button,
  Card,
  FormField,
  Input,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui';
import { mutate, request, type Paginated } from '@/lib/api/client';
import type { FuelLog, Machine } from '@/lib/api/types';
import { formatINR } from '@/lib/money';
import { formatDateTimeIST } from '@/lib/dates';
import { PageHeader, TableSkeleton } from '@/components/shared/LayoutHelpers';

export function FuelPage() {
  const qc = useQueryClient();
  const [filterMachine, setFilterMachine] = useState('');
  const [form, setForm] = useState({ machine_id: '', litres: '20', amount: '1900', meter_reading: '250' });

  const machinesQ = useQuery({ queryKey: ['machines-all'], queryFn: () => request<Paginated<Machine>>('/machines?limit=50') });
  const logsQ = useQuery({
    queryKey: ['fuel-logs', filterMachine],
    queryFn: () => request<Paginated<FuelLog>>('/fuel-logs', { query: { machine_id: filterMachine || undefined, limit: 50 } }),
  });

  const addMut = useMutation({
    mutationFn: () =>
      mutate('/fuel-logs', 'POST', {
        ...form,
        machine_id: form.machine_id || machinesQ.data?.items[0]?.id,
      }),
    onSuccess: () => {
      toast.success('Fuel log recorded');
      void qc.invalidateQueries({ queryKey: ['fuel-logs'] });
    },
  });

  return (
    <div className="space-y-5">
      <PageHeader title="Fuel Logs" subtitle="Track diesel fills per machine and meter reading" />

      <Card variant="flat" className="rounded-[24px] p-5 border border-border/60">
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3 items-end">
          <FormField label="Machine">
            <select
              value={form.machine_id || machinesQ.data?.items[0]?.id || ''}
              onChange={(e) => setForm((s) => ({ ...s, machine_id: e.target.value }))}
              className="h-10 w-full rounded-xl bg-input px-3 text-sm"
            >
              {(machinesQ.data?.items ?? []).map((m) => (
                <option key={m.id} value={m.id}>{m.code}</option>
              ))}
            </select>
          </FormField>
          <FormField label="Litres">
            <Input type="number" value={form.litres} onChange={(e) => setForm((s) => ({ ...s, litres: e.target.value }))} />
          </FormField>
          <FormField label="Amount (₹)">
            <Input type="number" value={form.amount} onChange={(e) => setForm((s) => ({ ...s, amount: e.target.value }))} />
          </FormField>
          <FormField label="Meter (h)">
            <Input type="number" value={form.meter_reading} onChange={(e) => setForm((s) => ({ ...s, meter_reading: e.target.value }))} />
          </FormField>
          <Button variant="primary" className="gap-1.5 h-10" onClick={() => addMut.mutate()} disabled={addMut.isPending}>
            <Fuel className="h-4 w-4" /> Log fuel
          </Button>
        </div>
      </Card>

      <Card variant="flat" className="rounded-[24px] p-4 border border-border/60 space-y-3 overflow-x-auto">
        <div className="flex justify-end">
          <select value={filterMachine} onChange={(e) => setFilterMachine(e.target.value)} className="h-9 rounded-xl bg-input px-3 text-xs font-semibold">
            <option value="">All machines</option>
            {(machinesQ.data?.items ?? []).map((m) => (
              <option key={m.id} value={m.id}>{m.code}</option>
            ))}
          </select>
        </div>
        {logsQ.isLoading ? <TableSkeleton rows={5} /> : (
          <Table variant="minimal">
            <TableHeader>
              <TableRow>
                <TableHead>Date</TableHead>
                <TableHead>Machine</TableHead>
                <TableHead className="text-right">Litres</TableHead>
                <TableHead className="text-right">Amount</TableHead>
                <TableHead className="text-right">Meter</TableHead>
                <TableHead>Logged By</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {(logsQ.data?.items ?? []).map((l) => (
                <TableRow key={l.id}>
                  <TableCell className="tabular-nums text-xs">{formatDateTimeIST(l.logged_at)}</TableCell>
                  <TableCell className="font-bold">{l.machine_code}</TableCell>
                  <TableCell className="text-right tabular-nums">{l.litres} L</TableCell>
                  <TableCell className="text-right tabular-nums font-bold">{formatINR(l.amount)}</TableCell>
                  <TableCell className="text-right tabular-nums">{l.meter_reading} h</TableCell>
                  <TableCell className="text-muted-foreground text-xs">{l.logged_by_name}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        )}
      </Card>
    </div>
  );
}
