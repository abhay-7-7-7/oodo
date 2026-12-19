import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import { Plus, SlidersHorizontal } from 'lucide-react';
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
} from '@/components/ui';
import { mutate, request, type Paginated } from '@/lib/api/client';
import type { SparePart } from '@/lib/api/types';
import { PageHeader, TableSkeleton } from '@/components/shared/LayoutHelpers';

export function SparePartsPage() {
  const qc = useQueryClient();
  const [adjustPart, setAdjustPart] = useState<SparePart | null>(null);
  const [delta, setDelta] = useState('5');
  const [reason, setReason] = useState('Restock');
  const [addOpen, setAddOpen] = useState(false);
  const [newPart, setNewPart] = useState({ name: '', sku: '', qty_on_hand: '10', reorder_level: '4' });

  const partsQ = useQuery({
    queryKey: ['spare-parts'],
    queryFn: () => request<Paginated<SparePart>>('/spare-parts?limit=100'),
  });

  const adjustMut = useMutation({
    mutationFn: () =>
      mutate(`/spare-parts/${adjustPart!.id}/adjust`, 'POST', {
        delta: Number(delta),
        reason,
      }),
    onSuccess: () => {
      toast.success('Stock adjusted');
      void qc.invalidateQueries({ queryKey: ['spare-parts'] });
      setAdjustPart(null);
    },
  });

  const addMut = useMutation({
    mutationFn: () =>
      mutate('/spare-parts', 'POST', {
        name: newPart.name,
        sku: newPart.sku,
        qty_on_hand: Number(newPart.qty_on_hand),
        reorder_level: Number(newPart.reorder_level),
      }),
    onSuccess: () => {
      toast.success('Spare part added');
      void qc.invalidateQueries({ queryKey: ['spare-parts'] });
      setAddOpen(false);
    },
  });

  if (partsQ.isLoading) return <TableSkeleton rows={5} />;

  return (
    <div className="space-y-5">
      <PageHeader
        title="Spare Parts"
        subtitle="Inventory levels with low-stock alerts"
        actions={
          <Button variant="primary" className="gap-1.5" onClick={() => setAddOpen(true)}>
            <Plus className="h-4 w-4" /> Add part
          </Button>
        }
      />

      <Card variant="flat" className="rounded-[24px] p-4 border border-border/60 overflow-x-auto">
        <Table variant="minimal">
          <TableHeader>
            <TableRow>
              <TableHead>Part Name</TableHead>
              <TableHead>SKU</TableHead>
              <TableHead className="text-right">In Stock</TableHead>
              <TableHead className="text-right">Reorder At</TableHead>
              <TableHead>Status</TableHead>
              <TableHead className="text-right">Action</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {(partsQ.data?.items ?? []).map((p) => {
              const low = p.qty_on_hand <= p.reorder_level;
              return (
                <TableRow key={p.id}>
                  <TableCell className="font-bold">{p.name}</TableCell>
                  <TableCell className="font-mono text-xs text-muted-foreground">{p.sku}</TableCell>
                  <TableCell className="text-right tabular-nums font-bold">{p.qty_on_hand}</TableCell>
                  <TableCell className="text-right tabular-nums text-muted-foreground">{p.reorder_level}</TableCell>
                  <TableCell>
                    {low ? <Badge variant="destructive">Low stock</Badge> : <Badge variant="success">Healthy</Badge>}
                  </TableCell>
                  <TableCell className="text-right">
                    <Button size="sm" variant="flat" className="gap-1" onClick={() => { setAdjustPart(p); setDelta('5'); }}>
                      <SlidersHorizontal className="h-3.5 w-3.5" /> Adjust
                    </Button>
                  </TableCell>
                </TableRow>
              );
            })}
          </TableBody>
        </Table>
      </Card>

      <Dialog open={Boolean(adjustPart)} onOpenChange={(o) => !o && setAdjustPart(null)}>
        <DialogContent>
          <DialogHeader><DialogTitle>Adjust Stock — {adjustPart?.name}</DialogTitle></DialogHeader>
          <div className="space-y-3">
            <FormField label="Quantity Delta (+/-)" description="Use negative number to deduct">
              <Input type="number" value={delta} onChange={(e) => setDelta(e.target.value)} />
            </FormField>
            <FormField label="Reason">
              <Input value={reason} onChange={(e) => setReason(e.target.value)} />
            </FormField>
          </div>
          <DialogFooter>
            <Button variant="flat" onClick={() => setAdjustPart(null)}>Cancel</Button>
            <Button variant="primary" onClick={() => adjustMut.mutate()}>Apply</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <Dialog open={addOpen} onOpenChange={setAddOpen}>
        <DialogContent>
          <DialogHeader><DialogTitle>Add Spare Part</DialogTitle></DialogHeader>
          <div className="space-y-3">
            <FormField label="Name" required><Input value={newPart.name} onChange={(e) => setNewPart((s) => ({ ...s, name: e.target.value }))} /></FormField>
            <FormField label="SKU" required><Input value={newPart.sku} onChange={(e) => setNewPart((s) => ({ ...s, sku: e.target.value }))} /></FormField>
            <div className="grid grid-cols-2 gap-3">
              <FormField label="Initial Qty"><Input type="number" value={newPart.qty_on_hand} onChange={(e) => setNewPart((s) => ({ ...s, qty_on_hand: e.target.value }))} /></FormField>
              <FormField label="Reorder Level"><Input type="number" value={newPart.reorder_level} onChange={(e) => setNewPart((s) => ({ ...s, reorder_level: e.target.value }))} /></FormField>
            </div>
          </div>
          <DialogFooter>
            <Button variant="flat" onClick={() => setAddOpen(false)}>Cancel</Button>
            <Button variant="primary" onClick={() => addMut.mutate()}>Save</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
