import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import { Plus, UsersRound } from 'lucide-react';
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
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
import type { FarmerGroup, Service, Village } from '@/lib/api/types';
import { formatINR } from '@/lib/money';
import { PageHeader, TableSkeleton } from '@/components/shared/LayoutHelpers';

export function GroupsPage() {
  const qc = useQueryClient();
  const [selectedGroupId, setSelectedGroupId] = useState<string | null>(null);
  const [createOpen, setCreateOpen] = useState(false);
  const [groupName, setGroupName] = useState('');
  const [villageId, setVillageId] = useState('');
  const [rateEdits, setRateEdits] = useState<Record<string, string>>({});

  const groupsQ = useQuery({
    queryKey: ['groups'],
    queryFn: () => request<Paginated<FarmerGroup>>('/farmer-groups?limit=100'),
  });
  const villagesQ = useQuery({
    queryKey: ['villages-all'],
    queryFn: () => request<Paginated<Village>>('/villages?limit=100'),
  });
  const servicesQ = useQuery({
    queryKey: ['services'],
    queryFn: () => request<Paginated<Service>>('/services?limit=20'),
  });

  const selectedGroup =
    groupsQ.data?.items.find((g) => g.id === selectedGroupId) ?? groupsQ.data?.items[0] ?? null;

  const createMut = useMutation({
    mutationFn: () =>
      mutate('/farmer-groups', 'POST', {
        name: groupName,
        village_id: villageId || villagesQ.data?.items[0]?.id,
      }),
    onSuccess: () => {
      toast.success('Farmer group created');
      void qc.invalidateQueries({ queryKey: ['groups'] });
      setCreateOpen(false);
      setGroupName('');
    },
  });

  const saveRateMut = useMutation({
    mutationFn: (vars: { groupId: string; serviceId: string; rate: string }) =>
      mutate(`/farmer-groups/${vars.groupId}/rates`, 'POST', {
        service_id: vars.serviceId,
        rate: vars.rate,
      }),
    onSuccess: () => {
      toast.success('Agreed group rate saved');
      void qc.invalidateQueries({ queryKey: ['groups'] });
    },
  });

  if (groupsQ.isLoading) return <TableSkeleton rows={6} />;

  return (
    <div className="space-y-5">
      <PageHeader
        title="Farmer Groups"
        subtitle="Manage village groups, sarpanch leaders, and agreed group rates"
        actions={
          <Button variant="primary" className="gap-1.5" onClick={() => setCreateOpen(true)}>
            <Plus className="h-4 w-4" /> New group
          </Button>
        }
      />

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="space-y-3">
          {(groupsQ.data?.items ?? []).map((g) => {
            const active = selectedGroup?.id === g.id;
            return (
              <Card
                key={g.id}
                variant={active ? 'pressed' : 'interactive'}
                className={`rounded-[20px] p-4 cursor-pointer border ${active ? 'border-primary/50' : 'border-border/60'}`}
                onClick={() => setSelectedGroupId(g.id)}
              >
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <p className="font-bold text-foreground">{g.name}</p>
                    <p className="text-xs text-muted-foreground">
                      {g.village_name ?? 'Indore'} · Sarpanch: {g.sarpanch_name ?? '—'}
                    </p>
                  </div>
                  <Badge variant="primary" className="shrink-0">
                    <UsersRound className="h-3 w-3 mr-1" /> {g.member_count ?? 0}
                  </Badge>
                </div>
              </Card>
            );
          })}
        </div>

        <Card variant="flat" className="lg:col-span-2 rounded-[24px] border border-border/60">
          <CardHeader>
            <CardTitle>{selectedGroup?.name ?? 'Select a group'} — Agreed Rates</CardTitle>
          </CardHeader>
          <CardContent className="overflow-x-auto">
            {selectedGroup && (
              <Table variant="minimal">
                <TableHeader>
                  <TableRow>
                    <TableHead>Service</TableHead>
                    <TableHead className="text-right">Standard</TableHead>
                    <TableHead className="text-right">Agreed Rate (₹)</TableHead>
                    <TableHead className="text-right">Action</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {(servicesQ.data?.items ?? []).map((svc) => {
                    const existing = selectedGroup.rates?.find((r) => r.service_id === svc.id);
                    const val = rateEdits[`${selectedGroup.id}:${svc.id}`] ?? existing?.rate ?? svc.rate;
                    return (
                      <TableRow key={svc.id}>
                        <TableCell className="font-semibold">{svc.name}</TableCell>
                        <TableCell className="text-right tabular-nums text-muted-foreground">
                          {formatINR(svc.rate)} / {svc.billing_basis}
                        </TableCell>
                        <TableCell className="text-right">
                          <Input
                            type="number"
                            className="w-28 ml-auto text-right tabular-nums h-9"
                            value={val}
                            onChange={(e) =>
                              setRateEdits((s) => ({
                                ...s,
                                [`${selectedGroup.id}:${svc.id}`]: e.target.value,
                              }))
                            }
                          />
                        </TableCell>
                        <TableCell className="text-right">
                          <Button
                            size="sm"
                            variant="flat"
                            onClick={() =>
                              saveRateMut.mutate({
                                groupId: selectedGroup.id,
                                serviceId: svc.id,
                                rate: val,
                              })
                            }
                          >
                            Save
                          </Button>
                        </TableCell>
                      </TableRow>
                    );
                  })}
                </TableBody>
              </Table>
            )}
          </CardContent>
        </Card>
      </div>

      <Dialog open={createOpen} onOpenChange={setCreateOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Create Farmer Group</DialogTitle>
          </DialogHeader>
          <div className="space-y-3">
            <FormField label="Group Name" required>
              <Input value={groupName} onChange={(e) => setGroupName(e.target.value)} placeholder="Sanwer Yuva Samooh" />
            </FormField>
            <FormField label="Primary Village">
              <select
                value={villageId || villagesQ.data?.items[0]?.id || ''}
                onChange={(e) => setVillageId(e.target.value)}
                className="h-10 w-full rounded-xl bg-input px-3 text-sm"
              >
                {(villagesQ.data?.items ?? []).map((v) => (
                  <option key={v.id} value={v.id}>{v.name}</option>
                ))}
              </select>
            </FormField>
          </div>
          <DialogFooter>
            <Button variant="flat" onClick={() => setCreateOpen(false)}>Cancel</Button>
            <Button variant="primary" disabled={!groupName.trim()} onClick={() => createMut.mutate()}>
              Create Group
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
