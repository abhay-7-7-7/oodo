import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import { CalendarClock, Plus, UsersRound } from 'lucide-react';
import {
  Button,
  Card,
  ConfirmDialog,
  DatePicker,
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  EmptyState,
  ErrorState,
  FormField,
  Input,
  Pagination,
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
import type { Booking, BookingStatus, Farmer, FarmerGroup, Field, Service, Village } from '@/lib/api/types';
import { formatAcres, formatINR } from '@/lib/money';
import { formatDateIST, todayIST } from '@/lib/dates';
import { PageHeader, TableSkeleton } from '@/components/shared/LayoutHelpers';
import { ScheduleDialog } from '../components/ScheduleDialog';

const STATUSES: Array<{ value: '' | BookingStatus; label: string }> = [
  { value: '', label: 'All' },
  { value: 'requested', label: 'Requested' },
  { value: 'scheduled', label: 'Scheduled' },
  { value: 'in_progress', label: 'In Progress' },
  { value: 'completed', label: 'Completed' },
  { value: 'verified', label: 'Verified' },
  { value: 'cancelled', label: 'Cancelled' },
];

export function BookingsPage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const qc = useQueryClient();
  const [status, setStatus] = useState<'' | BookingStatus>('');
  const [villageId, setVillageId] = useState('');
  const [offset, setOffset] = useState(0);
  const limit = 15;

  const [scheduling, setScheduling] = useState<Booking | null>(null);
  const [cancelling, setCancelling] = useState<Booking | null>(null);
  const [cancelReason, setCancelReason] = useState('');
  const [bulkOpen, setBulkOpen] = useState(false);
  const [bulkGroupId, setBulkGroupId] = useState('');
  const [bulkServiceId, setBulkServiceId] = useState('');
  const [bulkDate, setBulkDate] = useState(todayIST());
  const [bulkSelectedFarmerIds, setBulkSelectedFarmerIds] = useState<string[]>([]);

  const bookingsQ = useQuery({
    queryKey: ['bookings', status, villageId, offset],
    queryFn: () =>
      request<Paginated<Booking>>('/bookings', {
        query: { status: status || undefined, village: villageId || undefined, limit, offset },
      }),
  });
  const villagesQ = useQuery({ queryKey: ['villages-all'], queryFn: () => request<Paginated<Village>>('/villages?limit=100') });
  const groupsQ = useQuery({ queryKey: ['groups-all'], queryFn: () => request<Paginated<FarmerGroup>>('/farmer-groups?limit=50') });
  const servicesQ = useQuery({ queryKey: ['services-active'], queryFn: () => request<Paginated<Service>>('/services?active_only=true&limit=20') });
  const groupFarmersQ = useQuery({
    queryKey: ['group-farmers', bulkGroupId],
    queryFn: () => request<Paginated<Farmer>>(`/farmers?group_id=${bulkGroupId}&limit=30`),
    enabled: bulkOpen && Boolean(bulkGroupId),
  });
  const allFieldsQ = useQuery({
    queryKey: ['fields-bulk'],
    queryFn: () => request<Paginated<Field>>('/fields?limit=100'),
    enabled: bulkOpen,
  });

  const cancelMut = useMutation({
    mutationFn: () => mutate(`/bookings/${cancelling!.id}/cancel`, 'POST', { reason: cancelReason }),
    onSuccess: () => {
      toast.success('Booking cancelled');
      void qc.invalidateQueries({ queryKey: ['bookings'] });
      setCancelling(null);
      setCancelReason('');
    },
  });

  const bulkMut = useMutation({
    mutationFn: async () => {
      const items = bulkSelectedFarmerIds
        .map((fid) => {
          const fld = allFieldsQ.data?.items.find((f) => f.farmer_id === fid);
          return fld ? { farmer_id: fid, field_id: fld.id } : null;
        })
        .filter((x): x is { farmer_id: string; field_id: string } => Boolean(x));
      return mutate<Booking[]>('/bookings/bulk', 'POST', {
        group_id: bulkGroupId || groupsQ.data?.items[0]?.id,
        service_id: bulkServiceId || servicesQ.data?.items[0]?.id,
        requested_date: bulkDate,
        items,
      });
    },
    onSuccess: (created) => {
      toast.success(`Created ${created.length} group bookings!`);
      void qc.invalidateQueries({ queryKey: ['bookings'] });
      setBulkOpen(false);
      setBulkSelectedFarmerIds([]);
    },
  });

  return (
    <div className="space-y-5">
      <PageHeader
        title={t('bookings.title')}
        subtitle={`${bookingsQ.data?.total ?? 0} bookings across all statuses`}
        actions={
          <>
            <Button variant="flat" className="gap-1.5" onClick={() => setBulkOpen(true)}>
              <UsersRound className="h-4 w-4 text-primary" /> {t('bookings.groupBooking')}
            </Button>
            <Button variant="primary" className="gap-1.5" onClick={() => navigate('/bookings/new')}>
              <Plus className="h-4 w-4" /> {t('bookings.newBooking')}
            </Button>
          </>
        }
      />

      <Card variant="flat" className="rounded-[24px] p-4 border border-border/60 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap gap-1.5">
            {STATUSES.map((st) => (
              <button
                key={st.value || 'all'}
                type="button"
                onClick={() => {
                  setStatus(st.value);
                  setOffset(0);
                }}
                className={`rounded-full px-3 py-1 text-xs font-semibold border transition-all ${
                  status === st.value
                    ? 'border-primary bg-primary text-primary-foreground shadow-neu-raised-sm'
                    : 'border-border bg-background text-muted-foreground hover:text-foreground'
                }`}
              >
                {st.label}
              </button>
            ))}
          </div>
          <select
            value={villageId}
            onChange={(e) => {
              setVillageId(e.target.value);
              setOffset(0);
            }}
            aria-label="Filter by village"
            className="h-9 rounded-xl bg-input px-3 text-xs font-semibold"
          >
            <option value="">All villages</option>
            {(villagesQ.data?.items ?? []).map((v) => (
              <option key={v.id} value={v.id}>{v.name}</option>
            ))}
          </select>
        </div>

        {bookingsQ.isLoading ? (
          <TableSkeleton rows={6} />
        ) : bookingsQ.isError ? (
          <ErrorState onRetry={() => void bookingsQ.refetch()} />
        ) : (bookingsQ.data?.items.length ?? 0) === 0 ? (
          <EmptyState
            title="No bookings match this filter"
            action={<Button variant="primary" size="sm" onClick={() => navigate('/bookings/new')}>New booking</Button>}
          />
        ) : (
          <div className="overflow-x-auto">
            <Table variant="minimal">
              <TableHeader>
                <TableRow>
                  <TableHead>Farmer</TableHead>
                  <TableHead>Village</TableHead>
                  <TableHead>Service</TableHead>
                  <TableHead>Date</TableHead>
                  <TableHead className="text-right">Area</TableHead>
                  <TableHead className="text-right">Est.</TableHead>
                  <TableHead>Status</TableHead>
                  <TableHead className="text-right">Actions</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {bookingsQ.data!.items.map((b) => (
                  <TableRow key={b.id} variant="clickable" onClick={() => navigate(`/bookings/${b.id}`)}>
                    <TableCell className="font-bold">{b.farmer_name}</TableCell>
                    <TableCell>{b.village_name}</TableCell>
                    <TableCell>{b.service_name}</TableCell>
                    <TableCell className="tabular-nums text-xs">{formatDateIST(b.requested_date)}</TableCell>
                    <TableCell className="text-right tabular-nums text-xs">{formatAcres(b.area_acres)}</TableCell>
                    <TableCell className="text-right tabular-nums font-semibold">{formatINR(b.estimated_amount ?? '0', { stripZeroDecimals: true })}</TableCell>
                    <TableCell><StatusBadge status={b.status} /></TableCell>
                    <TableCell className="text-right" onClick={(e) => e.stopPropagation()}>
                      <div className="flex justify-end gap-1.5">
                        {b.status === 'requested' && (
                          <Button size="sm" variant="primary" className="h-7 px-2.5 gap-1 text-xs" onClick={() => setScheduling(b)}>
                            <CalendarClock className="h-3.5 w-3.5" /> Schedule
                          </Button>
                        )}
                        {['requested', 'scheduled'].includes(b.status) && (
                          <Button size="sm" variant="ghost" className="h-7 px-2 text-xs text-destructive" onClick={() => setCancelling(b)}>
                            Cancel
                          </Button>
                        )}
                      </div>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
            <Pagination total={bookingsQ.data?.total ?? 0} limit={limit} offset={offset} onPageChange={setOffset} />
          </div>
        )}
      </Card>

      <ScheduleDialog
        open={Boolean(scheduling)}
        onOpenChange={(o) => !o && setScheduling(null)}
        booking={scheduling}
      />

      <ConfirmDialog
        open={Boolean(cancelling)}
        onOpenChange={(o) => !o && setCancelling(null)}
        title="Cancel Booking"
        description={t('bookings.cancelReasonPrompt')}
        destructive
        onConfirm={() => cancelMut.mutate()}
      >
        <Textarea value={cancelReason} onChange={(e) => setCancelReason(e.target.value)} placeholder="Reason..." />
      </ConfirmDialog>

      <Dialog open={bulkOpen} onOpenChange={setBulkOpen}>
        <DialogContent>
          <DialogHeader><DialogTitle>{t('bookings.groupBooking')}</DialogTitle></DialogHeader>
          <div className="space-y-3">
            <FormField label="Farmer Group">
              <select
                value={bulkGroupId}
                onChange={(e) => {
                  setBulkGroupId(e.target.value);
                  setBulkSelectedFarmerIds([]);
                }}
                className="h-10 w-full rounded-xl bg-input px-3 text-sm"
              >
                <option value="">Choose group...</option>
                {(groupsQ.data?.items ?? []).map((g) => <option key={g.id} value={g.id}>{g.name}</option>)}
              </select>
            </FormField>
            <div className="grid grid-cols-2 gap-3">
              <FormField label="Service">
                <select value={bulkServiceId || servicesQ.data?.items[0]?.id || ''} onChange={(e) => setBulkServiceId(e.target.value)} className="h-10 w-full rounded-xl bg-input px-3 text-sm">
                  {(servicesQ.data?.items ?? []).filter((s) => s.code !== 'small_tools').map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
                </select>
              </FormField>
              <FormField label="Date">
                <DatePicker value={bulkDate} onChange={setBulkDate} />
              </FormField>
            </div>
            {bulkGroupId && (
              <div className="space-y-1.5 max-h-48 overflow-y-auto rounded-xl border border-border p-3 bg-muted/30">
                {(groupFarmersQ.data?.items ?? []).map((f) => {
                  const checked = bulkSelectedFarmerIds.includes(f.id);
                  return (
                    <label key={f.id} className="flex items-center gap-2 text-sm cursor-pointer">
                      <Input
                        type="checkbox"
                        className="h-4 w-4"
                        checked={checked}
                        onChange={() =>
                          setBulkSelectedFarmerIds((prev) =>
                            checked ? prev.filter((x) => x !== f.id) : [...prev, f.id],
                          )
                        }
                      />
                      <span className="font-medium">{f.name}</span>
                    </label>
                  );
                })}
              </div>
            )}
          </div>
          <DialogFooter>
            <Button variant="flat" onClick={() => setBulkOpen(false)}>Cancel</Button>
            <Button
              variant="primary"
              disabled={bulkSelectedFarmerIds.length === 0 || bulkMut.isPending}
              onClick={() => bulkMut.mutate()}
            >
              Create {bulkSelectedFarmerIds.length} Bookings
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
