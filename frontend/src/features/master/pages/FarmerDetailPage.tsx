import { useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import { ArrowLeft, IndianRupee, Plus } from 'lucide-react';
import {
  Button,
  Card,
  CardContent,
  Dialog,
  DialogContent,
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
import type {
  Booking,
  Farmer,
  FarmerLedger,
  Field,
  NotificationItem,
  ToolRental,
  Village,
} from '@/lib/api/types';
import { formatAcres, formatINR } from '@/lib/money';
import { formatDateIST } from '@/lib/dates';
import { formatPhone } from '@/lib/format';
import { AreaInput } from '@/components/shared/AreaInput';
import { PageHeader, TableSkeleton } from '@/components/shared/LayoutHelpers';
import { FifoPaymentDialog } from '@/features/billing/components/FifoPaymentDialog';

export function FarmerDetailPage() {
  const { id = '' } = useParams();
  const navigate = useNavigate();
  const qc = useQueryClient();

  const [payOpen, setPayOpen] = useState(false);
  const [fieldOpen, setFieldOpen] = useState(false);
  const [fieldForm, setFieldForm] = useState({ name: '', value: '4', unit: 'bigha' as 'acre' | 'bigha', crop: 'soybean' });

  const farmerQ = useQuery({
    queryKey: ['farmer', id],
    queryFn: () => request<Farmer>(`/farmers/${id}`),
  });
  const fieldsQ = useQuery({
    queryKey: ['farmer-fields', id],
    queryFn: () => request<Field[]>(`/farmers/${id}/fields`),
  });
  const historyQ = useQuery({
    queryKey: ['farmer-history', id],
    queryFn: () => request<Booking[]>(`/farmers/${id}/history`),
  });
  const ledgerQ = useQuery({
    queryKey: ['farmer-ledger', id],
    queryFn: () => request<FarmerLedger>(`/farmers/${id}/ledger`),
  });
  const toolsQ = useQuery({
    queryKey: ['farmer-tools', id],
    queryFn: () => request<Paginated<ToolRental>>('/tool-rentals?limit=50'),
  });
  const notifQ = useQuery({
    queryKey: ['farmer-notifications', id],
    queryFn: () => request<Paginated<NotificationItem>>(`/notifications?farmer_id=${id}`),
  });
  const villagesQ = useQuery({
    queryKey: ['villages-all'],
    queryFn: () => request<Paginated<Village>>('/villages?limit=100'),
  });

  const addFieldMut = useMutation({
    mutationFn: () =>
      mutate<Field>('/fields', 'POST', {
        farmer_id: id,
        village_id: farmerQ.data?.village_id,
        name: fieldForm.name || 'New Plot',
        entered_value: Number(fieldForm.value),
        entered_unit: fieldForm.unit,
        crop: fieldForm.crop,
      }),
    onSuccess: () => {
      toast.success('Field added');
      void qc.invalidateQueries({ queryKey: ['farmer-fields', id] });
      setFieldOpen(false);
      setFieldForm({ name: '', value: '4', unit: 'bigha', crop: 'soybean' });
    },
  });

  if (farmerQ.isLoading) return <TableSkeleton rows={6} />;
  const farmer = farmerQ.data;
  if (!farmer) return <EmptyState title="Farmer not found" />;

  const villageFactor =
    villagesQ.data?.items.find((v) => v.id === farmer.village_id)?.bigha_to_acre ?? '0.6250';
  const myRentals = (toolsQ.data?.items ?? []).filter((r) => r.farmer_id === id);

  return (
    <div className="space-y-5">
      <Button variant="ghost" size="sm" className="gap-1.5" onClick={() => navigate('/farmers')}>
        <ArrowLeft className="h-4 w-4" /> Back to Farmers
      </Button>

      <PageHeader
        title={farmer.name}
        subtitle={`${formatPhone(farmer.phone)} · ${farmer.village_name ?? ''} ${farmer.group_name ? `· ${farmer.group_name}` : ''}`}
        actions={
          <Button variant="primary" className="gap-1.5" onClick={() => setPayOpen(true)}>
            <IndianRupee className="h-4 w-4" /> Record payment
          </Button>
        }
      />

      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <StatTile label="Total Billed" value={formatINR(ledgerQ.data?.total_billed ?? '0.00')} />
        <StatTile label="Total Paid" value={formatINR(ledgerQ.data?.total_paid ?? '0.00')} tone="success" />
        <StatTile label="Balance Due" value={formatINR(ledgerQ.data?.balance ?? farmer.outstanding_balance ?? '0.00')} tone="warning" />
      </div>

      <Tabs defaultValue="ledger">
        <TabsList>
          <TabsTrigger value="ledger">Ledger</TabsTrigger>
          <TabsTrigger value="fields">Fields ({fieldsQ.data?.length ?? 0})</TabsTrigger>
          <TabsTrigger value="bookings">Bookings ({historyQ.data?.length ?? 0})</TabsTrigger>
          <TabsTrigger value="tools">Tool Rentals ({myRentals.length})</TabsTrigger>
          <TabsTrigger value="notifications">Notifications</TabsTrigger>
        </TabsList>

        <TabsContent value="ledger">
          <Card variant="flat" className="rounded-[24px] p-4 border border-border/60 overflow-x-auto">
            {(ledgerQ.data?.entries.length ?? 0) === 0 ? (
              <EmptyState title="No ledger entries yet" />
            ) : (
              <Table variant="minimal">
                <TableHeader>
                  <TableRow>
                    <TableHead>Date</TableHead>
                    <TableHead>Ref</TableHead>
                    <TableHead>Description</TableHead>
                    <TableHead className="text-right">Debit</TableHead>
                    <TableHead className="text-right">Credit</TableHead>
                    <TableHead className="text-right">Balance</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {ledgerQ.data!.entries.map((e) => (
                    <TableRow key={e.id}>
                      <TableCell className="tabular-nums">{formatDateIST(e.date)}</TableCell>
                      <TableCell className="font-mono text-xs font-semibold">{e.reference}</TableCell>
                      <TableCell>{e.description}</TableCell>
                      <TableCell className="text-right tabular-nums">{Number(e.debit) > 0 ? formatINR(e.debit) : '—'}</TableCell>
                      <TableCell className="text-right tabular-nums text-success">{Number(e.credit) > 0 ? formatINR(e.credit) : '—'}</TableCell>
                      <TableCell className="text-right tabular-nums font-bold">{formatINR(e.running_balance)}</TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            )}
          </Card>
        </TabsContent>

        <TabsContent value="fields">
          <Card variant="flat" className="rounded-[24px] p-4 border border-border/60 space-y-4">
            <div className="flex justify-end">
              <Button size="sm" variant="primary" className="gap-1.5" onClick={() => setFieldOpen(true)}>
                <Plus className="h-4 w-4" /> Add field
              </Button>
            </div>
            <Table variant="minimal">
              <TableHeader>
                <TableRow>
                  <TableHead>Field</TableHead>
                  <TableHead>Crop</TableHead>
                  <TableHead>Entered</TableHead>
                  <TableHead className="text-right">Acres</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {(fieldsQ.data ?? []).map((fld) => (
                  <TableRow key={fld.id}>
                    <TableCell className="font-bold">{fld.name}</TableCell>
                    <TableCell className="capitalize">{fld.crop ?? '—'}</TableCell>
                    <TableCell className="tabular-nums">
                      {fld.entered_value} {fld.entered_unit}
                    </TableCell>
                    <TableCell className="text-right tabular-nums font-semibold">
                      {formatAcres(fld.area_acres)}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </Card>
        </TabsContent>

        <TabsContent value="bookings">
          <Card variant="flat" className="rounded-[24px] p-4 border border-border/60 overflow-x-auto">
            <Table variant="minimal">
              <TableHeader>
                <TableRow>
                  <TableHead>Date</TableHead>
                  <TableHead>Service</TableHead>
                  <TableHead>Field</TableHead>
                  <TableHead>Status</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {(historyQ.data ?? []).map((b) => (
                  <TableRow key={b.id} variant="clickable" onClick={() => navigate(`/bookings/${b.id}`)}>
                    <TableCell className="tabular-nums">{formatDateIST(b.requested_date)}</TableCell>
                    <TableCell className="font-semibold">{b.service_name}</TableCell>
                    <TableCell>{b.field_name} ({formatAcres(b.area_acres)})</TableCell>
                    <TableCell><StatusBadge status={b.status} /></TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </Card>
        </TabsContent>

        <TabsContent value="tools">
          <Card variant="flat" className="rounded-[24px] p-4 border border-border/60">
            {myRentals.length === 0 ? (
              <EmptyState title="No tool rentals" />
            ) : (
              <Table variant="minimal">
                <TableHeader>
                  <TableRow>
                    <TableHead>Tool</TableHead>
                    <TableHead>Due</TableHead>
                    <TableHead>Status</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {myRentals.map((r) => (
                    <TableRow key={r.id}>
                      <TableCell className="font-bold">{r.tool_code} ({r.tool_type})</TableCell>
                      <TableCell className="tabular-nums">{formatDateIST(r.due_at)}</TableCell>
                      <TableCell><StatusBadge status={r.status} /></TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            )}
          </Card>
        </TabsContent>

        <TabsContent value="notifications">
          <Card variant="flat" className="rounded-[24px] p-4 border border-border/60 space-y-2">
            {(notifQ.data?.items ?? []).length === 0 ? (
              <EmptyState title="No notifications" />
            ) : (
              notifQ.data!.items.map((n) => (
                <CardContent key={n.id} className="rounded-xl border border-border bg-background/60 p-3 text-sm">
                  <div className="flex justify-between text-xs text-muted-foreground mb-1">
                    <span className="uppercase font-bold">{n.channel}</span>
                    <span>{formatDateIST(n.created_at)}</span>
                  </div>
                  <p>{n.body}</p>
                </CardContent>
              ))
            )}
          </Card>
        </TabsContent>
      </Tabs>

      <FifoPaymentDialog
        open={payOpen}
        onOpenChange={setPayOpen}
        farmerId={farmer.id}
        farmerName={farmer.name}
      />

      <Dialog open={fieldOpen} onOpenChange={setFieldOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Add Field for {farmer.name}</DialogTitle>
          </DialogHeader>
          <div className="space-y-4">
            <FormField label="Field Name" required>
              <Input
                value={fieldForm.name}
                onChange={(e) => setFieldForm((s) => ({ ...s, name: e.target.value }))}
                placeholder="East Plot"
              />
            </FormField>
            <FormField label="Area" required>
              <AreaInput
                value={fieldForm.value}
                unit={fieldForm.unit}
                bighaToAcreFactor={villageFactor}
                onChangeValue={(v) => setFieldForm((s) => ({ ...s, value: v }))}
                onChangeUnit={(u) => setFieldForm((s) => ({ ...s, unit: u }))}
              />
            </FormField>
            <FormField label="Crop">
              <Input
                value={fieldForm.crop}
                onChange={(e) => setFieldForm((s) => ({ ...s, crop: e.target.value }))}
                placeholder="wheat / soybean"
              />
            </FormField>
          </div>
          <DialogFooter>
            <Button variant="flat" onClick={() => setFieldOpen(false)}>Cancel</Button>
            <Button variant="primary" onClick={() => addFieldMut.mutate()} disabled={addFieldMut.isPending}>
              Save Field
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
