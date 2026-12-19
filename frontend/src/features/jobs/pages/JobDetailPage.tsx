import { useState } from 'react';
import { useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import { ArrowLeft, CheckCircle2, FileText, Plus, Scale } from 'lucide-react';
import {
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  Checkbox,
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  EmptyState,
  FormField,
  Input,
  SegmentedControl,
  StatTile,
  StatusBadge,
  Textarea,
} from '@/components/ui';
import { mutate, request } from '@/lib/api/client';
import type { Job } from '@/lib/api/types';
import { formatAcres, formatHours } from '@/lib/money';
import { PageHeader, TableSkeleton } from '@/components/shared/LayoutHelpers';
import { StaffEvidenceTab } from '@/features/fieldproof/StaffEvidenceTab';

export function JobDetailPage() {
  const { id = '' } = useParams();
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();
  const activeTab = searchParams.get('tab') === 'evidence' ? 'evidence' : 'overview';
  const qc = useQueryClient();

  const [dtOpen, setDtOpen] = useState(false);
  const [dtForm, setDtForm] = useState({ minutes: '20', reason: 'stuck', note: '', billable: false });
  const [resolveOpen, setResolveOpen] = useState(false);
  const [resolveForm, setResolveForm] = useState({ area: '', hours: '', reason: '' });
  const [lightboxUrl, setLightboxUrl] = useState<string | null>(null);

  const jobQ = useQuery({
    queryKey: ['job', id],
    queryFn: () => request<Job>(`/jobs/${id}`),
  });

  const addDtMut = useMutation({
    mutationFn: () =>
      mutate(`/jobs/${id}/downtime`, 'POST', {
        minutes: Number(dtForm.minutes),
        reason: dtForm.reason,
        note: dtForm.note,
        billable: dtForm.billable,
      }),
    onSuccess: () => {
      toast.success('Downtime logged');
      void qc.invalidateQueries({ queryKey: ['job', id] });
      setDtOpen(false);
    },
  });

  const confirmMut = useMutation({
    mutationFn: () =>
      mutate<{ invoice_id?: string; invoice_number?: string }>(`/jobs/${id}/confirm`, 'POST', {
        accept: true,
        farmer_note: 'Confirmed on behalf by staff',
      }),
    onSuccess: (res) => {
      toast.success(`Job verified! Invoice ${res.invoice_number ?? ''} generated.`);
      void qc.invalidateQueries({ queryKey: ['job', id] });
      void qc.invalidateQueries({ queryKey: ['invoices'] });
    },
  });

  const resolveMut = useMutation({
    mutationFn: () =>
      mutate<{ invoice_number?: string }>(`/jobs/${id}/resolve`, 'POST', {
        verified_area_acres: Number(resolveForm.area),
        billable_hours: Number(resolveForm.hours),
        reason: resolveForm.reason,
      }),
    onSuccess: (res) => {
      toast.success(`Dispute resolved! Invoice ${res.invoice_number ?? ''} issued.`);
      void qc.invalidateQueries({ queryKey: ['job', id] });
      setResolveOpen(false);
    },
  });

  if (jobQ.isLoading) return <TableSkeleton rows={6} />;
  const job = jobQ.data;
  if (!job) return <EmptyState title="Job not found" />;

  return (
    <div className="space-y-5">
      <Button variant="ghost" size="sm" className="gap-1.5" onClick={() => navigate('/jobs')}>
        <ArrowLeft className="h-4 w-4" /> Back to Jobs
      </Button>

      <PageHeader
        title={`${job.service_name} — ${job.farmer_name}`}
        subtitle={`${job.village_name} · ${job.field_name} · Operator: ${job.operator_name ?? '—'}`}
        actions={
          <>
            <StatusBadge status={job.status} />
            {job.status === 'completed' && (
              <Button variant="success" className="gap-1.5" onClick={() => confirmMut.mutate()}>
                <CheckCircle2 className="h-4 w-4" /> Confirm on behalf
              </Button>
            )}
            {job.status === 'disputed' && (
              <Button
                variant="warning"
                className="gap-1.5"
                onClick={() => {
                  setResolveForm({
                    area: String(job.area_done_acres ?? job.area_acres),
                    hours: String(job.billable_hours ?? '2.00'),
                    reason: '',
                  });
                  setResolveOpen(true);
                }}
              >
                <Scale className="h-4 w-4" /> Resolve dispute
              </Button>
            )}
            {job.invoice_id && (
              <Button variant="primary" className="gap-1.5" onClick={() => navigate(`/billing/invoices/${job.invoice_id}`)}>
                <FileText className="h-4 w-4" /> {job.invoice_number ?? 'View invoice'}
              </Button>
            )}
          </>
        }
      />

      <div className="flex flex-wrap items-center justify-between gap-3">
        <SegmentedControl
          value={activeTab}
          onChange={(v) => setSearchParams(v === 'evidence' ? { tab: 'evidence' } : {})}
          options={[
            { value: 'overview', label: 'Overview' },
            { value: 'evidence', label: 'Evidence (FieldProof)' },
          ]}
        />
      </div>

      {activeTab === 'evidence' ? (
        <StaffEvidenceTab job={job} />
      ) : (
        <>
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <StatTile label="Start Meter" value={job.start_meter ? `${job.start_meter} h` : '—'} />
        <StatTile label="End Meter" value={job.end_meter ? `${job.end_meter} h` : '—'} />
        <StatTile label="Area Done" value={formatAcres(job.verified_area_acres ?? job.area_done_acres ?? job.area_acres)} />
        <StatTile label="Billable Hours" value={job.billable_hours ? formatHours(job.billable_hours) : '—'} tone="primary" />
      </div>

      {job.dispute_reason && (
        <Card variant="flat" className="rounded-[22px] border border-destructive/40 bg-destructive/8 p-4">
          <p className="text-xs font-bold uppercase text-destructive">Farmer Dispute Note</p>
          <p className="text-sm font-medium mt-1">{job.dispute_reason}</p>
        </Card>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <Card variant="flat" className="rounded-[24px] border border-border/60">
          <CardHeader className="flex-row items-center justify-between space-y-0">
            <CardTitle className="text-lg">Downtime Log</CardTitle>
            <Button size="sm" variant="flat" className="gap-1" onClick={() => setDtOpen(true)}>
              <Plus className="h-3.5 w-3.5" /> Add downtime
            </Button>
          </CardHeader>
          <CardContent className="space-y-2">
            {job.downtimes.length === 0 ? (
              <p className="text-sm text-muted-foreground">No downtime recorded.</p>
            ) : (
              job.downtimes.map((dt) => (
                <div key={dt.id} className="rounded-xl border border-border bg-background/60 p-3 flex items-center justify-between gap-2 text-sm">
                  <div>
                    <p className="font-bold capitalize">{dt.reason} ({dt.minutes} min)</p>
                    {dt.note && <p className="text-xs text-muted-foreground">{dt.note}</p>}
                  </div>
                  <span className={`text-xs font-bold ${dt.billable ? 'text-warning' : 'text-muted-foreground'}`}>
                    {dt.billable ? 'Billable' : 'Non-billable'}
                  </span>
                </div>
              ))
            )}
          </CardContent>
        </Card>

        <Card variant="flat" className="rounded-[24px] border border-border/60">
          <CardHeader><CardTitle className="text-lg">Field Photos ({job.photos.length})</CardTitle></CardHeader>
          <CardContent>
            {job.photos.length === 0 ? (
              <p className="text-sm text-muted-foreground">No photos uploaded yet.</p>
            ) : (
              <div className="grid grid-cols-2 gap-3">
                {job.photos.map((ph) => (
                  <button key={ph.id} type="button" onClick={() => setLightboxUrl(ph.url)} className="rounded-2xl overflow-hidden border border-border hover:opacity-90 transition-opacity">
                    <img src={ph.url} alt={ph.caption ?? 'Field proof'} className="w-full h-36 object-cover" />
                  </button>
                ))}
              </div>
            )}
          </CardContent>
        </Card>
      </div>

      <Dialog open={dtOpen} onOpenChange={setDtOpen}>
        <DialogContent>
          <DialogHeader><DialogTitle>Add Downtime</DialogTitle></DialogHeader>
          <div className="space-y-3">
            <FormField label="Minutes" required><Input type="number" value={dtForm.minutes} onChange={(e) => setDtForm((s) => ({ ...s, minutes: e.target.value }))} /></FormField>
            <FormField label="Reason" required><Input value={dtForm.reason} onChange={(e) => setDtForm((s) => ({ ...s, reason: e.target.value }))} /></FormField>
            <FormField label="Note"><Textarea value={dtForm.note} onChange={(e) => setDtForm((s) => ({ ...s, note: e.target.value }))} /></FormField>
            <label className="flex items-center gap-2 text-sm font-medium">
              <Checkbox checked={dtForm.billable} onCheckedChange={(c) => setDtForm((s) => ({ ...s, billable: c }))} />
              Billable downtime
            </label>
          </div>
          <DialogFooter>
            <Button variant="flat" onClick={() => setDtOpen(false)}>Cancel</Button>
            <Button variant="primary" onClick={() => addDtMut.mutate()}>Save</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <Dialog open={resolveOpen} onOpenChange={setResolveOpen}>
        <DialogContent>
          <DialogHeader><DialogTitle>Resolve Dispute</DialogTitle></DialogHeader>
          <div className="space-y-3">
            <div className="grid grid-cols-2 gap-3">
              <FormField label="Verified Area (acres)" required><Input type="number" step="0.1" value={resolveForm.area} onChange={(e) => setResolveForm((s) => ({ ...s, area: e.target.value }))} /></FormField>
              <FormField label="Billable Hours" required><Input type="number" step="0.1" value={resolveForm.hours} onChange={(e) => setResolveForm((s) => ({ ...s, hours: e.target.value }))} /></FormField>
            </div>
            <FormField label="Resolution Reason" required><Textarea value={resolveForm.reason} onChange={(e) => setResolveForm((s) => ({ ...s, reason: e.target.value }))} placeholder="Field measured and agreed with farmer" /></FormField>
          </div>
          <DialogFooter>
            <Button variant="flat" onClick={() => setResolveOpen(false)}>Cancel</Button>
            <Button variant="success" disabled={!resolveForm.reason.trim()} onClick={() => resolveMut.mutate()}>Verify &amp; Issue Invoice</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <Dialog open={Boolean(lightboxUrl)} onOpenChange={(o) => !o && setLightboxUrl(null)}>
        <DialogContent size="lg" className="p-2">
          {lightboxUrl && <img src={lightboxUrl} alt="Job photo full size" className="w-full rounded-2xl" />}
        </DialogContent>
      </Dialog>
        </>
      )}
    </div>
  );
}
