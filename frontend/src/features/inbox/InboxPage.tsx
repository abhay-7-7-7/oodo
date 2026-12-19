import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import { ArrowRight, MessageSquare, Mic, PhoneCall, PhoneMissed, Plus, Trash2, UserCheck } from 'lucide-react';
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
  FormField,
  Input,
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
import type { InboundChannel, InboundRequest, Service, Village } from '@/lib/api/types';
import { formatDateTimeIST, todayIST } from '@/lib/dates';
import { formatPhone } from '@/lib/format';
import { AreaInput } from '@/components/shared/AreaInput';
import { PageHeader, TableSkeleton } from '@/components/shared/LayoutHelpers';

function channelIcon(ch: InboundChannel) {
  switch (ch) {
    case 'missed_call': return <PhoneMissed className="h-4 w-4 text-destructive" />;
    case 'call': return <PhoneCall className="h-4 w-4 text-primary" />;
    case 'whatsapp_voice': return <Mic className="h-4 w-4 text-info" />;
    case 'whatsapp_text': return <MessageSquare className="h-4 w-4 text-success" />;
    default: return <UserCheck className="h-4 w-4 text-warning" />;
  }
}

export function InboxPage() {
  const navigate = useNavigate();
  const qc = useQueryClient();
  const [logOpen, setLogOpen] = useState(false);
  const [logForm, setLogForm] = useState({ channel: 'call' as InboundChannel, phone: '', note: '' });
  const [converting, setConverting] = useState<InboundRequest | null>(null);
  const [dismissing, setDismissing] = useState<InboundRequest | null>(null);
  const [convForm, setConvForm] = useState({
    farmer_name: '',
    village_id: '',
    field_name: 'Main Plot',
    value: '3',
    unit: 'bigha' as 'acre' | 'bigha',
    service_id: '',
    requested_date: todayIST(),
  });

  const inboxQ = useQuery({
    queryKey: ['inbound-requests'],
    queryFn: () => request<Paginated<InboundRequest>>('/inbound-requests?limit=50'),
  });
  const villagesQ = useQuery({ queryKey: ['villages-all'], queryFn: () => request<Paginated<Village>>('/villages?limit=100') });
  const servicesQ = useQuery({ queryKey: ['services-active'], queryFn: () => request<Paginated<Service>>('/services?active_only=true&limit=20') });

  const logMut = useMutation({
    mutationFn: () => mutate('/inbound-requests', 'POST', logForm),
    onSuccess: () => {
      toast.success('Inbound request logged');
      void qc.invalidateQueries({ queryKey: ['inbound-requests'] });
      setLogOpen(false);
      setLogForm({ channel: 'call', phone: '', note: '' });
    },
  });

  const convertMut = useMutation({
    mutationFn: () =>
      mutate<{ booking_id: string }>(`/inbound-requests/${converting!.id}/convert`, 'POST', {
        farmer_name: convForm.farmer_name || 'Farmer',
        village_id: convForm.village_id || villagesQ.data?.items[0]?.id,
        field_name: convForm.field_name,
        entered_value: Number(convForm.value),
        entered_unit: convForm.unit,
        service_id: convForm.service_id || servicesQ.data?.items[0]?.id,
        requested_date: convForm.requested_date,
      }),
    onSuccess: (res) => {
      toast.success('Converted to booking!');
      void qc.invalidateQueries({ queryKey: ['inbound-requests'] });
      void qc.invalidateQueries({ queryKey: ['bookings'] });
      setConverting(null);
      navigate(`/bookings/${res.booking_id}`);
    },
  });

  const dismissMut = useMutation({
    mutationFn: () => mutate(`/inbound-requests/${dismissing!.id}/dismiss`, 'POST'),
    onSuccess: () => {
      toast.success('Request dismissed');
      void qc.invalidateQueries({ queryKey: ['inbound-requests'] });
      setDismissing(null);
    },
  });

  return (
    <div className="space-y-5">
      <PageHeader
        title="Intake Inbox"
        subtitle="Missed calls, WhatsApp voice/text, and walk-in requests"
        actions={
          <Button variant="primary" className="gap-1.5" onClick={() => setLogOpen(true)}>
            <Plus className="h-4 w-4" /> Log request
          </Button>
        }
      />

      <Card variant="flat" className="rounded-[24px] p-4 border border-border/60 overflow-x-auto">
        {inboxQ.isLoading ? (
          <TableSkeleton rows={5} />
        ) : (inboxQ.data?.items.length ?? 0) === 0 ? (
          <EmptyState title="Inbox is clear" />
        ) : (
          <Table variant="minimal">
            <TableHeader>
              <TableRow>
                <TableHead>Channel</TableHead>
                <TableHead>Phone / Farmer</TableHead>
                <TableHead>Note</TableHead>
                <TableHead>Status</TableHead>
                <TableHead>Received</TableHead>
                <TableHead className="text-right">Actions</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {inboxQ.data!.items.map((r) => (
                <TableRow key={r.id}>
                  <TableCell>
                    <span className="inline-flex items-center gap-1.5 text-xs font-semibold capitalize">
                      {channelIcon(r.channel)} {r.channel.replace(/_/g, ' ')}
                    </span>
                  </TableCell>
                  <TableCell>
                    <p className="font-bold text-sm">{r.farmer_name ?? formatPhone(r.phone)}</p>
                    {r.farmer_name && <p className="text-xs text-muted-foreground">{formatPhone(r.phone)}</p>}
                  </TableCell>
                  <TableCell className="max-w-xs truncate text-sm">{r.note}</TableCell>
                  <TableCell><StatusBadge status={r.status} /></TableCell>
                  <TableCell className="text-xs text-muted-foreground tabular-nums">{formatDateTimeIST(r.created_at)}</TableCell>
                  <TableCell className="text-right">
                    {(r.status === 'open' || r.status === 'new') && (
                      <div className="flex justify-end gap-1.5">
                        <Button
                          size="sm"
                          variant="primary"
                          className="gap-1 h-8"
                          onClick={() => {
                            setConverting(r);
                            setConvForm((s) => ({ ...s, farmer_name: r.farmer_name ?? '' }));
                          }}
                        >
                          Convert <ArrowRight className="h-3.5 w-3.5" />
                        </Button>
                        <Button size="icon-sm" variant="ghost" aria-label="Dismiss" onClick={() => setDismissing(r)}>
                          <Trash2 className="h-4 w-4 text-destructive" />
                        </Button>
                      </div>
                    )}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        )}
      </Card>

      <Dialog open={logOpen} onOpenChange={setLogOpen}>
        <DialogContent>
          <DialogHeader><DialogTitle>Log Inbound Request</DialogTitle></DialogHeader>
          <div className="space-y-3">
            <FormField label="Channel">
              <select
                value={logForm.channel}
                onChange={(e) => setLogForm((s) => ({ ...s, channel: e.target.value as InboundChannel }))}
                className="h-10 w-full rounded-xl bg-input px-3 text-sm"
              >
                <option value="call">Call</option>
                <option value="missed_call">Missed Call</option>
                <option value="whatsapp_text">WhatsApp Text</option>
                <option value="whatsapp_voice">WhatsApp Voice</option>
                <option value="walk_in">Walk-in</option>
              </select>
            </FormField>
            <FormField label="Phone" required>
              <Input value={logForm.phone} onChange={(e) => setLogForm((s) => ({ ...s, phone: e.target.value }))} placeholder="9826100001" />
            </FormField>
            <FormField label="Note" required>
              <Textarea value={logForm.note} onChange={(e) => setLogForm((s) => ({ ...s, note: e.target.value }))} placeholder="Needs rotavator tomorrow morning" />
            </FormField>
          </div>
          <DialogFooter>
            <Button variant="flat" onClick={() => setLogOpen(false)}>Cancel</Button>
            <Button variant="primary" disabled={!logForm.phone.trim()} onClick={() => logMut.mutate()}>Save</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <Dialog open={Boolean(converting)} onOpenChange={(o) => !o && setConverting(null)}>
        <DialogContent>
          <DialogHeader><DialogTitle>Convert to Booking</DialogTitle></DialogHeader>
          <div className="space-y-3">
            <FormField label="Farmer Name" required>
              <Input value={convForm.farmer_name} onChange={(e) => setConvForm((s) => ({ ...s, farmer_name: e.target.value }))} />
            </FormField>
            <FormField label="Village">
              <select value={convForm.village_id || villagesQ.data?.items[0]?.id || ''} onChange={(e) => setConvForm((s) => ({ ...s, village_id: e.target.value }))} className="h-10 w-full rounded-xl bg-input px-3 text-sm">
                {(villagesQ.data?.items ?? []).map((v) => <option key={v.id} value={v.id}>{v.name}</option>)}
              </select>
            </FormField>
            <FormField label="Field Area">
              <AreaInput value={convForm.value} unit={convForm.unit} onChangeValue={(v) => setConvForm((s) => ({ ...s, value: v }))} onChangeUnit={(u) => setConvForm((s) => ({ ...s, unit: u }))} />
            </FormField>
            <FormField label="Service">
              <select value={convForm.service_id || servicesQ.data?.items[0]?.id || ''} onChange={(e) => setConvForm((s) => ({ ...s, service_id: e.target.value }))} className="h-10 w-full rounded-xl bg-input px-3 text-sm">
                {(servicesQ.data?.items ?? []).filter((s) => s.code !== 'small_tools').map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
              </select>
            </FormField>
            <FormField label="Requested Date">
              <DatePicker value={convForm.requested_date} onChange={(d) => setConvForm((s) => ({ ...s, requested_date: d }))} />
            </FormField>
          </div>
          <DialogFooter>
            <Button variant="flat" onClick={() => setConverting(null)}>Cancel</Button>
            <Button variant="primary" onClick={() => convertMut.mutate()}>Create Booking</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <ConfirmDialog
        open={Boolean(dismissing)}
        onOpenChange={(o) => !o && setDismissing(null)}
        title="Dismiss Request"
        description="Are you sure you want to dismiss this inbound request?"
        destructive
        onConfirm={() => dismissMut.mutate()}
      />
    </div>
  );
}
