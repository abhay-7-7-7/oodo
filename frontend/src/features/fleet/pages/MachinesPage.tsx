import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import { AlertTriangle, Fuel, LayoutGrid, List, Plus, Wrench } from 'lucide-react';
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
import type { Machine, SparePart } from '@/lib/api/types';
import { PageHeader, TableSkeleton } from '@/components/shared/LayoutHelpers';

export function MachinesPage() {
  const navigate = useNavigate();
  const qc = useQueryClient();
  const [view, setView] = useState<'cards' | 'table'>('cards');
  const [typeFilter, setTypeFilter] = useState('');
  const [addOpen, setAddOpen] = useState(false);
  const [breakdownMachine, setBreakdownMachine] = useState<Machine | null>(null);
  const [breakdownDesc, setBreakdownDesc] = useState('');
  const [serviceMachine, setServiceMachine] = useState<Machine | null>(null);
  const [svcForm, setSvcForm] = useState({ kind: 'service' as 'service' | 'repair', cost: '2500', notes: '', partId: '', partQty: '1' });
  const [fuelMachine, setFuelMachine] = useState<Machine | null>(null);
  const [fuelForm, setFuelForm] = useState({ litres: '20', amount: '1900' });
  const [newMachine, setNewMachine] = useState({ code: '', type: 'tractor' as Machine['type'], engine_hours: '0', service_interval_hours: '250' });

  const machinesQ = useQuery({
    queryKey: ['machines', typeFilter],
    queryFn: () =>
      request<Paginated<Machine>>('/machines', { query: { type: typeFilter || undefined, limit: 50 } }),
  });

  const partsQ = useQuery({
    queryKey: ['spare-parts'],
    queryFn: () => request<Paginated<SparePart>>('/spare-parts?limit=50'),
  });

  const addMut = useMutation({
    mutationFn: () => mutate('/machines', 'POST', newMachine),
    onSuccess: () => {
      toast.success('Machine added');
      void qc.invalidateQueries({ queryKey: ['machines'] });
      setAddOpen(false);
      setNewMachine({ code: '', type: 'tractor', engine_hours: '0', service_interval_hours: '250' });
    },
  });

  const breakdownMut = useMutation({
    mutationFn: () =>
      mutate<{ breakdown: unknown; released_booking_ids: string[] }>(
        `/machines/${breakdownMachine!.id}/breakdowns`,
        'POST',
        { description: breakdownDesc },
      ),
    onSuccess: (res) => {
      const count = res.released_booking_ids.length;
      toast.warning(`Breakdown reported for ${breakdownMachine?.code}. ${count} booking(s) returned to queue.`);
      void qc.invalidateQueries({ queryKey: ['machines'] });
      void qc.invalidateQueries({ queryKey: ['breakdowns'] });
      void qc.invalidateQueries({ queryKey: ['bookings'] });
      setBreakdownMachine(null);
      setBreakdownDesc('');
    },
  });

  const serviceMut = useMutation({
    mutationFn: () =>
      mutate(`/machines/${serviceMachine!.id}/service-logs`, 'POST', {
        kind: svcForm.kind,
        at_engine_hours: serviceMachine!.engine_hours,
        cost: svcForm.cost,
        notes: svcForm.notes,
        parts: svcForm.partId ? [{ spare_part_id: svcForm.partId, qty_used: Number(svcForm.partQty || 1) }] : [],
      }),
    onSuccess: () => {
      toast.success('Service / repair logged');
      void qc.invalidateQueries({ queryKey: ['machines'] });
      void qc.invalidateQueries({ queryKey: ['spare-parts'] });
      setServiceMachine(null);
    },
  });

  const fuelMut = useMutation({
    mutationFn: () =>
      mutate('/fuel-logs', 'POST', {
        machine_id: fuelMachine!.id,
        litres: fuelForm.litres,
        amount: fuelForm.amount,
        meter_reading: fuelMachine!.engine_hours,
      }),
    onSuccess: () => {
      toast.success('Fuel fill logged');
      void qc.invalidateQueries({ queryKey: ['fuel-logs'] });
      setFuelMachine(null);
    },
  });

  const getServiceMeta = (m: Machine) => {
    const used = Math.max(0, Number(m.engine_hours) - Number(m.last_service_at_hours));
    const interval = Math.max(1, Number(m.service_interval_hours));
    const remaining = interval - used;
    const pct = Math.min(100, Math.round((used / interval) * 100));
    return { remaining: Math.round(remaining), overdue: remaining <= 0, pct };
  };

  if (machinesQ.isLoading) return <TableSkeleton rows={6} />;

  return (
    <div className="space-y-5">
      <PageHeader
        title="Fleet Machines"
        subtitle={`${machinesQ.data?.total ?? 0} machines · Service intervals, breakdowns & fuel`}
        actions={
          <>
            <select
              value={typeFilter}
              onChange={(e) => setTypeFilter(e.target.value)}
              aria-label="Filter machine type"
              className="h-10 rounded-xl bg-input px-3 text-sm font-medium"
            >
              <option value="">All types</option>
              <option value="tractor">Tractor</option>
              <option value="rotavator">Rotavator</option>
              <option value="seed_drill">Seed Drill</option>
              <option value="combine_harvester">Combine Harvester</option>
              <option value="straw_reaper">Straw Reaper</option>
            </select>
            <SegmentedControl
              value={view}
              onChange={setView}
              options={[
                { value: 'cards', label: 'Cards', icon: <LayoutGrid className="h-3.5 w-3.5" /> },
                { value: 'table', label: 'Table', icon: <List className="h-3.5 w-3.5" /> },
              ]}
            />
            <Button variant="primary" className="gap-1.5" onClick={() => setAddOpen(true)}>
              <Plus className="h-4 w-4" /> Add machine
            </Button>
          </>
        }
      />

      {view === 'cards' ? (
        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
          {(machinesQ.data?.items ?? []).map((m) => {
            const meta = getServiceMeta(m);
            return (
              <Card key={m.id} variant="flat" className="rounded-[22px] border border-border/60 p-5 space-y-4">
                <div className="flex items-start justify-between gap-2">
                  <button
                    type="button"
                    onClick={() => navigate(`/fleet/machines/${m.id}`)}
                    className="text-left"
                  >
                    <p className="text-xl font-extrabold text-foreground hover:text-primary">{m.code}</p>
                    <p className="text-xs capitalize text-muted-foreground">{m.type.replace(/_/g, ' ')}</p>
                  </button>
                  <StatusBadge status={m.status} />
                </div>

                <div className="space-y-1.5">
                  <div className="flex items-center justify-between text-xs">
                    <span className="text-muted-foreground tabular-nums">Engine: <strong>{Number(m.engine_hours).toFixed(0)} h</strong></span>
                    <span className={`font-bold tabular-nums ${meta.overdue ? 'text-destructive' : 'text-foreground'}`}>
                      {meta.overdue ? `${Math.abs(meta.remaining)} h overdue` : `${meta.remaining} h to service`}
                    </span>
                  </div>
                  <Progress
                    value={meta.pct}
                    aria-label={`${m.code} service interval progress`}
                    indicatorVariant={meta.overdue ? 'destructive' : meta.pct > 80 ? 'warning' : 'success'}
                    className="h-2.5"
                  />
                </div>

                <div className="flex flex-wrap gap-2 pt-1">
                  <Button size="sm" variant="flat" className="gap-1 flex-1" onClick={() => setServiceMachine(m)}>
                    <Wrench className="h-3.5 w-3.5 text-primary" /> Service
                  </Button>
                  <Button size="sm" variant="flat" className="gap-1 flex-1" onClick={() => setFuelMachine(m)}>
                    <Fuel className="h-3.5 w-3.5 text-info" /> Fuel
                  </Button>
                  <Button size="sm" variant="destructive" className="gap-1" onClick={() => setBreakdownMachine(m)}>
                    <AlertTriangle className="h-3.5 w-3.5" />
                  </Button>
                </div>
              </Card>
            );
          })}
        </div>
      ) : (
        <Card variant="flat" className="rounded-[24px] p-4 border border-border/60 overflow-x-auto">
          <Table variant="minimal">
            <TableHeader>
              <TableRow>
                <TableHead>Code</TableHead>
                <TableHead>Type</TableHead>
                <TableHead>Status</TableHead>
                <TableHead className="text-right">Engine Hours</TableHead>
                <TableHead>Service Due</TableHead>
                <TableHead className="text-right">Actions</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {(machinesQ.data?.items ?? []).map((m) => {
                const meta = getServiceMeta(m);
                return (
                  <TableRow key={m.id} variant="clickable" onClick={() => navigate(`/fleet/machines/${m.id}`)}>
                    <TableCell className="font-bold">{m.code}</TableCell>
                    <TableCell className="capitalize">{m.type.replace(/_/g, ' ')}</TableCell>
                    <TableCell><StatusBadge status={m.status} /></TableCell>
                    <TableCell className="text-right tabular-nums">{Number(m.engine_hours).toFixed(1)} h</TableCell>
                    <TableCell className={`text-xs font-bold ${meta.overdue ? 'text-destructive' : ''}`}>
                      {meta.overdue ? `${Math.abs(meta.remaining)} h overdue` : `${meta.remaining} h left`}
                    </TableCell>
                    <TableCell className="text-right" onClick={(e) => e.stopPropagation()}>
                      <Button size="sm" variant="flat" onClick={() => setBreakdownMachine(m)}>Breakdown</Button>
                    </TableCell>
                  </TableRow>
                );
              })}
            </TableBody>
          </Table>
        </Card>
      )}

      {/* Add Machine Dialog */}
      <Dialog open={addOpen} onOpenChange={setAddOpen}>
        <DialogContent>
          <DialogHeader><DialogTitle>Add Machine</DialogTitle></DialogHeader>
          <div className="space-y-3">
            <FormField label="Code" required>
              <Input value={newMachine.code} onChange={(e) => setNewMachine((s) => ({ ...s, code: e.target.value }))} placeholder="TR-09" />
            </FormField>
            <FormField label="Type">
              <select
                value={newMachine.type}
                onChange={(e) => setNewMachine((s) => ({ ...s, type: e.target.value as Machine['type'] }))}
                className="h-10 w-full rounded-xl bg-input px-3 text-sm"
              >
                <option value="tractor">Tractor</option>
                <option value="rotavator">Rotavator</option>
                <option value="seed_drill">Seed Drill</option>
                <option value="combine_harvester">Combine Harvester</option>
                <option value="straw_reaper">Straw Reaper</option>
              </select>
            </FormField>
            <div className="grid grid-cols-2 gap-3">
              <FormField label="Engine Hours">
                <Input type="number" value={newMachine.engine_hours} onChange={(e) => setNewMachine((s) => ({ ...s, engine_hours: e.target.value }))} />
              </FormField>
              <FormField label="Service Interval (h)">
                <Input type="number" value={newMachine.service_interval_hours} onChange={(e) => setNewMachine((s) => ({ ...s, service_interval_hours: e.target.value }))} />
              </FormField>
            </div>
          </div>
          <DialogFooter>
            <Button variant="flat" onClick={() => setAddOpen(false)}>Cancel</Button>
            <Button variant="primary" disabled={!newMachine.code.trim()} onClick={() => addMut.mutate()}>Save</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {/* Report Breakdown Dialog */}
      <Dialog open={Boolean(breakdownMachine)} onOpenChange={(o) => !o && setBreakdownMachine(null)}>
        <DialogContent>
          <DialogHeader><DialogTitle>Report Breakdown — {breakdownMachine?.code}</DialogTitle></DialogHeader>
          <FormField label="Issue Description" required>
            <Textarea value={breakdownDesc} onChange={(e) => setBreakdownDesc(e.target.value)} placeholder="Describe the mechanical issue..." />
          </FormField>
          <DialogFooter>
            <Button variant="flat" onClick={() => setBreakdownMachine(null)}>Cancel</Button>
            <Button variant="destructive" disabled={!breakdownDesc.trim() || breakdownMut.isPending} onClick={() => breakdownMut.mutate()}>
              Report Breakdown
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {/* Service / Repair Dialog */}
      <Dialog open={Boolean(serviceMachine)} onOpenChange={(o) => !o && setServiceMachine(null)}>
        <DialogContent>
          <DialogHeader><DialogTitle>Log Service / Repair — {serviceMachine?.code}</DialogTitle></DialogHeader>
          <div className="space-y-3">
            <FormField label="Kind">
              <select value={svcForm.kind} onChange={(e) => setSvcForm((s) => ({ ...s, kind: e.target.value as 'service' | 'repair' }))} className="h-10 w-full rounded-xl bg-input px-3 text-sm">
                <option value="service">Routine Service</option>
                <option value="repair">Repair</option>
              </select>
            </FormField>
            <FormField label="Cost (₹)">
              <Input type="number" value={svcForm.cost} onChange={(e) => setSvcForm((s) => ({ ...s, cost: e.target.value }))} />
            </FormField>
            <FormField label="Spare Part Used (optional)">
              <select value={svcForm.partId} onChange={(e) => setSvcForm((s) => ({ ...s, partId: e.target.value }))} className="h-10 w-full rounded-xl bg-input px-3 text-sm">
                <option value="">None</option>
                {(partsQ.data?.items ?? []).map((p) => (
                  <option key={p.id} value={p.id}>{p.name} ({p.qty_on_hand} left)</option>
                ))}
              </select>
            </FormField>
            <FormField label="Notes">
              <Textarea value={svcForm.notes} onChange={(e) => setSvcForm((s) => ({ ...s, notes: e.target.value }))} />
            </FormField>
          </div>
          <DialogFooter>
            <Button variant="flat" onClick={() => setServiceMachine(null)}>Cancel</Button>
            <Button variant="primary" onClick={() => serviceMut.mutate()}>Save Log</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {/* Fuel Dialog */}
      <Dialog open={Boolean(fuelMachine)} onOpenChange={(o) => !o && setFuelMachine(null)}>
        <DialogContent>
          <DialogHeader><DialogTitle>Log Fuel — {fuelMachine?.code}</DialogTitle></DialogHeader>
          <div className="grid grid-cols-2 gap-3">
            <FormField label="Litres">
              <Input type="number" value={fuelForm.litres} onChange={(e) => setFuelForm((s) => ({ ...s, litres: e.target.value }))} />
            </FormField>
            <FormField label="Amount (₹)">
              <Input type="number" value={fuelForm.amount} onChange={(e) => setFuelForm((s) => ({ ...s, amount: e.target.value }))} />
            </FormField>
          </div>
          <DialogFooter>
            <Button variant="flat" onClick={() => setFuelMachine(null)}>Cancel</Button>
            <Button variant="primary" onClick={() => fuelMut.mutate()}>Save Fuel Log</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
