import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import { Plus, Search, Users } from 'lucide-react';
import {
  Button,
  Card,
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
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui';
import { mutate, request, type Paginated } from '@/lib/api/client';
import type { Farmer, FarmerGroup, Village } from '@/lib/api/types';
import { formatINR, isPositiveMoney } from '@/lib/money';
import { formatPhone } from '@/lib/format';
import { PageHeader, TableSkeleton } from '@/components/shared/LayoutHelpers';

export function FarmersPage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const qc = useQueryClient();
  const [search, setSearch] = useState('');
  const [villageId, setVillageId] = useState('');
  const [offset, setOffset] = useState(0);
  const limit = 15;

  const [addOpen, setAddOpen] = useState(false);
  const [form, setForm] = useState({ name: '', phone: '', village_id: '', group_id: '', address_note: '' });

  const farmersQ = useQuery({
    queryKey: ['farmers', search, villageId, offset],
    queryFn: () =>
      request<Paginated<Farmer>>('/farmers', {
        query: { search: search || undefined, village_id: villageId || undefined, limit, offset },
      }),
  });

  const villagesQ = useQuery({
    queryKey: ['villages-all'],
    queryFn: () => request<Paginated<Village>>('/villages?limit=100'),
  });

  const groupsQ = useQuery({
    queryKey: ['groups-all'],
    queryFn: () => request<Paginated<FarmerGroup>>('/farmer-groups?limit=100'),
  });

  const addMut = useMutation({
    mutationFn: () =>
      mutate<Farmer>('/farmers', 'POST', {
        ...form,
        group_id: form.group_id || null,
        village_id: form.village_id || villagesQ.data?.items[0]?.id,
      }),
    onSuccess: (farmer) => {
      if (farmer.is_existing) {
        toast.info(`Phone already registered — opened existing farmer: ${farmer.name}`);
      } else {
        toast.success(`Added farmer ${farmer.name}`);
      }
      void qc.invalidateQueries({ queryKey: ['farmers'] });
      setAddOpen(false);
      setForm({ name: '', phone: '', village_id: '', group_id: '', address_note: '' });
      navigate(`/farmers/${farmer.id}`);
    },
    onError: () => toast.error('Could not add farmer'),
  });

  return (
    <div className="space-y-5">
      <PageHeader
        title={t('nav.farmers')}
        subtitle={`${farmersQ.data?.total ?? 0} registered farmers across Indore villages`}
        actions={
          <Button variant="primary" className="gap-1.5" onClick={() => setAddOpen(true)}>
            <Plus className="h-4 w-4" />
            Add farmer
          </Button>
        }
      />

      <Card variant="flat" className="rounded-[24px] p-4 border border-border/60 space-y-4">
        <div className="flex flex-wrap items-center gap-3">
          <div className="relative flex-1 min-w-[220px]">
            <Search className="pointer-events-none absolute left-3 top-3 h-4 w-4 text-muted-foreground" />
            <Input
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setOffset(0);
              }}
              placeholder="Search by name, phone, or village..."
              className="pl-9"
            />
          </div>
          <select
            value={villageId}
            onChange={(e) => {
              setVillageId(e.target.value);
              setOffset(0);
            }}
            aria-label="Filter by village"
            className="h-10 rounded-xl bg-input px-3 text-sm font-medium min-w-[160px]"
          >
            <option value="">All villages</option>
            {(villagesQ.data?.items ?? []).map((v) => (
              <option key={v.id} value={v.id}>
                {v.name}
              </option>
            ))}
          </select>
        </div>

        {farmersQ.isLoading ? (
          <TableSkeleton rows={6} />
        ) : farmersQ.isError ? (
          <ErrorState onRetry={() => void farmersQ.refetch()} />
        ) : (farmersQ.data?.items.length ?? 0) === 0 ? (
          <EmptyState
            icon={<Users className="h-6 w-6" />}
            title="No farmers found"
            description="Try a different search or register a new farmer."
            action={<Button variant="primary" size="sm" onClick={() => setAddOpen(true)}>Add farmer</Button>}
          />
        ) : (
          <div className="overflow-x-auto">
            <Table variant="minimal">
              <TableHeader>
                <TableRow>
                  <TableHead>{t('common.farmer')}</TableHead>
                  <TableHead>{t('common.phone')}</TableHead>
                  <TableHead>{t('common.village')}</TableHead>
                  <TableHead>{t('nav.farmerGroups')}</TableHead>
                  <TableHead className="text-right">Outstanding</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {farmersQ.data!.items.map((f) => (
                  <TableRow
                    key={f.id}
                    variant="clickable"
                    onClick={() => navigate(`/farmers/${f.id}`)}
                  >
                    <TableCell className="font-bold">{f.name}</TableCell>
                    <TableCell className="tabular-nums text-muted-foreground">{formatPhone(f.phone)}</TableCell>
                    <TableCell>{f.village_name ?? '—'}</TableCell>
                    <TableCell className="text-muted-foreground">{f.group_name ?? '—'}</TableCell>
                    <TableCell
                      className={`text-right tabular-nums font-bold ${
                        isPositiveMoney(f.outstanding_balance) ? 'text-destructive' : 'text-success'
                      }`}
                    >
                      {formatINR(f.outstanding_balance ?? '0.00')}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
            <Pagination
              total={farmersQ.data?.total ?? 0}
              limit={limit}
              offset={offset}
              onPageChange={setOffset}
            />
          </div>
        )}
      </Card>

      <Dialog open={addOpen} onOpenChange={setAddOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Add Farmer</DialogTitle>
          </DialogHeader>
          <div className="space-y-3">
            <FormField label="Full Name" required>
              <Input
                value={form.name}
                onChange={(e) => setForm((s) => ({ ...s, name: e.target.value }))}
                placeholder="रामेश पटेल"
              />
            </FormField>
            <FormField label="Mobile Number" required description="Duplicate phone automatically opens existing record">
              <Input
                value={form.phone}
                onChange={(e) => setForm((s) => ({ ...s, phone: e.target.value }))}
                placeholder="9826100099"
              />
            </FormField>
            <FormField label="Village" required>
              <select
                value={form.village_id || villagesQ.data?.items[0]?.id || ''}
                onChange={(e) => setForm((s) => ({ ...s, village_id: e.target.value }))}
                className="h-10 w-full rounded-xl bg-input px-3 text-sm"
              >
                {(villagesQ.data?.items ?? []).map((v) => (
                  <option key={v.id} value={v.id}>{v.name}</option>
                ))}
              </select>
            </FormField>
            <FormField label="Farmer Group (optional)">
              <select
                value={form.group_id}
                onChange={(e) => setForm((s) => ({ ...s, group_id: e.target.value }))}
                className="h-10 w-full rounded-xl bg-input px-3 text-sm"
              >
                <option value="">None</option>
                {(groupsQ.data?.items ?? []).map((g) => (
                  <option key={g.id} value={g.id}>{g.name}</option>
                ))}
              </select>
            </FormField>
            <FormField label="Landmark / Note">
              <Input
                value={form.address_note}
                onChange={(e) => setForm((s) => ({ ...s, address_note: e.target.value }))}
                placeholder="मंदिर के पास"
              />
            </FormField>
          </div>
          <DialogFooter>
            <Button variant="flat" onClick={() => setAddOpen(false)}>Cancel</Button>
            <Button
              variant="primary"
              disabled={!form.name.trim() || !form.phone.trim() || addMut.isPending}
              onClick={() => addMut.mutate()}
            >
              Save Farmer
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
