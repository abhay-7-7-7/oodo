import { useNavigate, useParams } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { ArrowLeft } from 'lucide-react';
import {
  Button,
  Card,
  EmptyState,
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
import { request, type Paginated } from '@/lib/api/client';
import type { Breakdown, FuelLog, Machine, ServiceLog } from '@/lib/api/types';
import { formatINR } from '@/lib/money';
import { formatDateIST } from '@/lib/dates';
import { PageHeader, TableSkeleton } from '@/components/shared/LayoutHelpers';

export function MachineDetailPage() {
  const { id = '' } = useParams();
  const navigate = useNavigate();

  const machineQ = useQuery({ queryKey: ['machine', id], queryFn: () => request<Machine>(`/machines/${id}`) });
  const fuelQ = useQuery({ queryKey: ['fuel-logs', id], queryFn: () => request<Paginated<FuelLog>>(`/fuel-logs?machine_id=${id}`) });
  const svcQ = useQuery({ queryKey: ['machine-services', id], queryFn: () => request<Paginated<ServiceLog>>(`/machines/${id}/service-logs`) });
  const bdQ = useQuery({ queryKey: ['breakdowns'], queryFn: () => request<Paginated<Breakdown>>('/breakdowns?limit=50') });

  if (machineQ.isLoading) return <TableSkeleton rows={6} />;
  const m = machineQ.data;
  if (!m) return <EmptyState title="Machine not found" />;
  const myBreakdowns = (bdQ.data?.items ?? []).filter((b) => b.machine_id === id);

  return (
    <div className="space-y-5">
      <Button variant="ghost" size="sm" className="gap-1.5" onClick={() => navigate('/fleet/machines')}>
        <ArrowLeft className="h-4 w-4" /> Back to Machines
      </Button>
      <PageHeader
        title={`${m.code} — ${m.type.replace(/_/g, ' ')}`}
        actions={<StatusBadge status={m.status} />}
      />

      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <StatTile label="Engine Hours" value={`${Number(m.engine_hours).toFixed(1)} h`} />
        <StatTile label="Last Service" value={`${Number(m.last_service_at_hours).toFixed(1)} h`} />
        <StatTile label="Interval" value={`${Number(m.service_interval_hours).toFixed(0)} h`} />
      </div>

      <Tabs defaultValue="fuel">
        <TabsList>
          <TabsTrigger value="fuel">Fuel ({fuelQ.data?.total ?? 0})</TabsTrigger>
          <TabsTrigger value="services">Services ({svcQ.data?.total ?? 0})</TabsTrigger>
          <TabsTrigger value="breakdowns">Breakdowns ({myBreakdowns.length})</TabsTrigger>
        </TabsList>

        <TabsContent value="fuel">
          <Card variant="flat" className="rounded-[24px] p-4 border border-border/60">
            <Table variant="minimal">
              <TableHeader><TableRow><TableHead>Date</TableHead><TableHead className="text-right">Litres</TableHead><TableHead className="text-right">Amount</TableHead><TableHead className="text-right">Meter</TableHead></TableRow></TableHeader>
              <TableBody>
                {(fuelQ.data?.items ?? []).map((f) => (
                  <TableRow key={f.id}>
                    <TableCell>{formatDateIST(f.logged_at)}</TableCell>
                    <TableCell className="text-right tabular-nums">{f.litres} L</TableCell>
                    <TableCell className="text-right tabular-nums font-bold">{formatINR(f.amount)}</TableCell>
                    <TableCell className="text-right tabular-nums">{f.meter_reading} h</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </Card>
        </TabsContent>

        <TabsContent value="services">
          <Card variant="flat" className="rounded-[24px] p-4 border border-border/60">
            <Table variant="minimal">
              <TableHeader><TableRow><TableHead>Date</TableHead><TableHead>Kind</TableHead><TableHead>Hours</TableHead><TableHead>Notes</TableHead><TableHead className="text-right">Cost</TableHead></TableRow></TableHeader>
              <TableBody>
                {(svcQ.data?.items ?? []).map((s) => (
                  <TableRow key={s.id}>
                    <TableCell>{formatDateIST(s.created_at)}</TableCell>
                    <TableCell className="capitalize font-semibold">{s.kind}</TableCell>
                    <TableCell className="tabular-nums">{s.at_engine_hours} h</TableCell>
                    <TableCell>{s.notes}</TableCell>
                    <TableCell className="text-right tabular-nums font-bold">{formatINR(s.cost)}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </Card>
        </TabsContent>

        <TabsContent value="breakdowns">
          <Card variant="flat" className="rounded-[24px] p-4 border border-border/60 space-y-2">
            {myBreakdowns.length === 0 ? <EmptyState title="No breakdowns logged" /> : myBreakdowns.map((b) => (
              <div key={b.id} className="rounded-xl border border-border bg-background/60 p-3 flex items-center justify-between gap-3">
                <div>
                  <p className="font-semibold text-sm">{b.description}</p>
                  <p className="text-xs text-muted-foreground">{formatDateIST(b.reported_at)} {b.notes ? `· ${b.notes}` : ''}</p>
                </div>
                <StatusBadge status={b.status} />
              </div>
            ))}
          </Card>
        </TabsContent>
      </Tabs>
    </div>
  );
}
