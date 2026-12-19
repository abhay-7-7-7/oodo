import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { toast } from 'sonner';
import {
  AlertOctagon,
  CheckCircle2,
  Download,
  ExternalLink,
  GitCompare,
  Lock,
  Printer,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
  TreePine,
} from 'lucide-react';
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
  StatusBadge,
} from '@/components/ui';
import { request } from '@/lib/api/client';
import type {
  FieldProofDiffResponse,
  FieldProofEvent,
  FieldProofJobDetail,
  FieldProofProofResponse,
  Job,
} from '@/lib/api/types';
import { shortHash, verifyMerkleProofSync, type LatLngPoint } from '@/lib/fieldproof';
import { formatDateTimeIST } from '@/lib/dates';
import { formatAcres, formatHours, formatINR } from '@/lib/money';
import { downloadBlob } from '@/lib/format';
import { FlagBannerList } from './OperatorJobFlowSection';
import { EvidenceMiniMap } from './FarmerConfirmCard';

export function StaffEvidenceTab({ job }: { job: Job }) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const qc = useQueryClient();

  const [fromVer, setFromVer] = useState<string>('1');
  const [toVer, setToVer] = useState<string>('');
  const [proofOpen, setProofOpen] = useState(false);

  const fpQ = useQuery({
    queryKey: ['fieldproof-job', job.id],
    queryFn: () => request<FieldProofJobDetail>(`/fieldproof/jobs/${job.id}`),
  });

  const timelineQ = useQuery({
    queryKey: ['fieldproof-timeline', job.id],
    queryFn: () => request<FieldProofEvent[]>(`/fieldproof/jobs/${job.id}/timeline`),
  });

  const versions = fpQ.data?.versions ?? [];
  const effectiveTo = toVer || String(versions[versions.length - 1]?.version ?? 1);
  const diffQ = useQuery({
    queryKey: ['fieldproof-diff', job.id, fromVer, effectiveTo],
    queryFn: () =>
      request<FieldProofDiffResponse>(
        `/fieldproof/jobs/${job.id}/diff?from=${fromVer}&to=${effectiveTo}`,
      ),
    enabled: versions.length >= 2 && fromVer !== effectiveTo,
  });

  const verifyMut = useMutation({
    mutationFn: () =>
      request<{ valid: boolean; length: number; head_hash: string; broken_at_seq?: number | null }>(
        `/fieldproof/jobs/${job.id}/verify-chain`,
      ),
    onSuccess: (res) => {
      if (res.valid) {
        toast.success(t('fieldproof.chainIntact', { count: res.length }));
      } else {
        toast.error(t('fieldproof.chainTampered', { seq: res.broken_at_seq ?? '?' }));
      }
      void qc.invalidateQueries({ queryKey: ['fieldproof-job', job.id] });
    },
  });

  const proofQ = useQuery({
    queryKey: ['fieldproof-proof', job.id],
    queryFn: () => request<FieldProofProofResponse>(`/fieldproof/jobs/${job.id}/proof`),
    enabled: proofOpen,
  });

  const handleDownloadPack = async () => {
    try {
      const pack = await request<Record<string, unknown>>(`/fieldproof/jobs/${job.id}/evidence-pack`);
      const blob = new Blob([JSON.stringify(pack, null, 2)], { type: 'application/json' });
      downloadBlob(blob, `evidence-pack-${job.id}.json`);
      toast.success('Evidence pack JSON downloaded');
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Failed to download evidence pack');
    }
  };

  if (fpQ.isLoading) {
    return (
      <Card variant="flat" className="rounded-[22px] p-6 text-sm text-muted-foreground">
        Loading FieldProof evidence chain...
      </Card>
    );
  }

  const fp = fpQ.data;
  if (!fp) {
    return (
      <Card variant="flat" className="rounded-[22px] p-6 text-sm text-muted-foreground">
        No FieldProof record exists yet for this job.
      </Card>
    );
  }

  const rec = fp.current_record;
  const evFiles = fp.evidence_files ?? [];
  const timeline = timelineQ.data ?? [];
  const chainValid = fp.chain.valid;
  const localProofValid = proofQ.data
    ? verifyMerkleProofSync(proofQ.data.leaf_hash, proofQ.data.proof, proofQ.data.merkle_root)
    : false;
  const derivedHours =
    rec?.derived && typeof rec.derived.hours_meter === 'number'
      ? rec.derived.hours_meter
      : rec
        ? Math.max(0, Number(rec.end_meter) - Number(rec.start_meter))
        : null;
  const derivedDistKm =
    rec?.derived && typeof rec.derived.gps_distance_km === 'number'
      ? rec.derived.gps_distance_km
      : undefined;

  return (
    <div className="space-y-5 print:space-y-4">
      {/* Chain Status & Action Toolbar */}
      <Card
        variant="flat"
        className={`rounded-[22px] border p-4 flex flex-wrap items-center justify-between gap-3 ${
          chainValid ? 'border-success/50 bg-success/10' : 'border-destructive bg-destructive/10'
        }`}
      >
        <div className="flex items-center gap-3">
          {chainValid ? (
            <ShieldCheck className="h-6 w-6 text-success shrink-0" />
          ) : (
            <ShieldAlert className="h-6 w-6 text-destructive shrink-0" />
          )}
          <div>
            <p className={`text-sm font-extrabold ${chainValid ? 'text-success-dark dark:text-success-light' : 'text-destructive'}`}>
              {chainValid
                ? t('fieldproof.chainIntact', { count: fp.chain.length })
                : t('fieldproof.chainTampered', { seq: fp.chain.broken_at_seq ?? '?' })}
            </p>
            <p className="text-xs font-mono text-muted-foreground">
              Head hash: {shortHash(fp.chain.head_hash)} · Verification: {fp.verification.status} · Confirm:{' '}
              {fp.confirmation.state}
            </p>
          </div>
        </div>
        <div className="flex flex-wrap gap-2 print:hidden">
          <Button
            size="sm"
            variant={chainValid ? 'outline' : 'destructive'}
            className="gap-1.5"
            disabled={verifyMut.isPending}
            onClick={() => verifyMut.mutate()}
          >
            <RefreshCw className={`h-3.5 w-3.5 ${verifyMut.isPending ? 'animate-spin' : ''}`} />
            {t('fieldproof.verifyNow')}
          </Button>
          <Button size="sm" variant="flat" className="gap-1.5" onClick={() => void handleDownloadPack()}>
            <Download className="h-3.5 w-3.5" />
            {t('fieldproof.evidencePackJson')}
          </Button>
          <Button size="sm" variant="flat" className="gap-1.5" onClick={() => window.print()}>
            <Printer className="h-3.5 w-3.5" />
            {t('fieldproof.evidencePackPrint')}
          </Button>
          <Button size="sm" variant="primary" className="gap-1.5" onClick={() => setProofOpen(true)}>
            <TreePine className="h-3.5 w-3.5" />
            {t('fieldproof.merkleProof')}
          </Button>
        </div>
      </Card>

      {/* Flags */}
      {rec && rec.flags.length > 0 && (
        <Card variant="flat" className="rounded-[22px] border border-border/60 p-4 space-y-2">
          <h3 className="text-sm font-bold flex items-center gap-2">
            <AlertOctagon className="h-4 w-4 text-warning" />
            Integrity Flags ({rec.flags.length})
          </h3>
          <FlagBannerList flags={rec.flags} />
        </Card>
      )}

      {/* Current Record & Billing Calculation */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <Card variant="flat" className="rounded-[22px] border border-border/60">
          <CardHeader className="pb-2">
            <CardTitle className="text-base flex items-center justify-between">
              <span>Current Record {rec ? `(v${rec.version} · ${rec.kind})` : ''}</span>
              {rec && <StatusBadge status={fp.verification.status} />}
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-3 text-sm">
            {rec ? (
              <>
                <div className="grid grid-cols-2 gap-2.5 text-xs">
                  <div className="rounded-xl bg-muted/50 p-2.5">
                    <span className="text-muted-foreground block">Meter Start → End</span>
                    <strong className="tabular-nums text-sm">
                      {rec.start_meter} → {rec.end_meter}
                    </strong>
                  </div>
                  <div className="rounded-xl bg-muted/50 p-2.5">
                    <span className="text-muted-foreground block">Meter Hours</span>
                    <strong className="tabular-nums text-sm">
                      {derivedHours != null ? formatHours(derivedHours) : '—'}
                    </strong>
                  </div>
                  <div className="rounded-xl bg-muted/50 p-2.5">
                    <span className="text-muted-foreground block">Reported Area</span>
                    <strong className="tabular-nums text-sm">{formatAcres(rec.area_acres)}</strong>
                  </div>
                  <div className="rounded-xl bg-muted/50 p-2.5">
                    <span className="text-muted-foreground block">Record Hash</span>
                    <strong className="font-mono text-xs">{shortHash(rec.hash)}</strong>
                  </div>
                </div>
                {rec.reason && (
                  <p className="text-xs rounded-xl bg-muted/40 p-2.5">
                    <strong>Reason:</strong> {rec.reason}
                  </p>
                )}
                {rec.notes && (
                  <p className="text-xs text-muted-foreground">
                    <strong>Notes:</strong> {rec.notes}
                  </p>
                )}
              </>
            ) : (
              <p className="text-muted-foreground">No completion record submitted yet.</p>
            )}
          </CardContent>
        </Card>

        {fp.calc && (
          <Card variant="flat" className="rounded-[22px] border border-border/60">
            <CardHeader className="pb-2">
              <CardTitle className="text-base flex items-center justify-between">
                <span>Calculation Breakdown</span>
                <Badge variant={fp.calc.is_preview ? 'warning' : 'success'}>
                  {fp.calc.is_preview ? 'Preview' : 'Final Verified'}
                </Badge>
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-2.5 text-xs">
              {fp.calc.lines.map((line, i) => (
                <div key={i} className="rounded-xl bg-muted/40 p-2.5 space-y-1">
                  <div className="flex justify-between font-bold text-sm">
                    <span>{line.description}</span>
                    <span className="tabular-nums">{formatINR(line.amount)}</span>
                  </div>
                  <p className="font-mono text-[11px] text-muted-foreground">{line.formula}</p>
                </div>
              ))}
              <div className="flex justify-between border-t border-border pt-2 font-extrabold text-base">
                <span>Total ({t('common.noGstNote')})</span>
                <span className="tabular-nums text-primary">{formatINR(fp.calc.total)}</span>
              </div>
              {fp.invoice && (
                <Button
                  size="sm"
                  variant="outline"
                  className="gap-1.5"
                  onClick={() => navigate(`/billing/invoices/${fp.invoice!.id}`)}
                >
                  Open Invoice {fp.invoice.number} <ExternalLink className="h-3.5 w-3.5" />
                </Button>
              )}
            </CardContent>
          </Card>
        )}
      </div>

      {/* Evidence Gallery & Map */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <Card variant="flat" className="rounded-[22px] border border-border/60">
          <CardHeader className="pb-2">
            <CardTitle className="text-base">Evidence Photos ({evFiles.length})</CardTitle>
          </CardHeader>
          <CardContent>
            {evFiles.length === 0 ? (
              <p className="text-sm text-muted-foreground">No evidence files uploaded yet.</p>
            ) : (
              <div className="grid grid-cols-2 gap-3">
                {evFiles.map((ev) => (
                  <div
                    key={ev.id}
                    className={`rounded-xl overflow-hidden border ${
                      ev.duplicate_of_job_id ? 'border-destructive' : 'border-border'
                    }`}
                  >
                    <img src={ev.url} alt={ev.category} className="w-full h-32 object-cover" />
                    <div className="p-2 text-[11px] space-y-1">
                      <div className="flex items-center justify-between gap-1 font-semibold">
                        <span>{ev.category}</span>
                        <span className="font-mono text-muted-foreground">{shortHash(ev.sha256)}</span>
                      </div>
                      {ev.duplicate_of_job_id && (
                        <button
                          type="button"
                          onClick={() => navigate(`/jobs/${ev.duplicate_of_job_id}?tab=evidence`)}
                          className="inline-flex items-center gap-1 rounded-full bg-destructive text-destructive-foreground px-2 py-0.5 text-[10px] font-bold"
                        >
                          DUPLICATE ({ev.duplicate_of_job_id})
                          <ExternalLink className="h-2.5 w-2.5" />
                        </button>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </CardContent>
        </Card>

        <Card variant="flat" className="rounded-[22px] border border-border/60">
          <CardHeader className="pb-2">
            <CardTitle className="text-base">Field Location & Boundary Map</CardTitle>
          </CardHeader>
          <CardContent>
            <EvidenceMiniMap
              villageLat={job.village_lat}
              villageLng={job.village_lng}
              gpsStart={rec?.gps_start}
              gpsEnd={rec?.gps_end}
              boundaryPoints={rec?.boundary_points as LatLngPoint[] | null}
              distanceKm={derivedDistKm}
              heightClass="h-56"
            />
          </CardContent>
        </Card>
      </div>

      {/* Version Diff + Timeline */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <Card variant="flat" className="rounded-[22px] border border-border/60">
          <CardHeader className="pb-2">
            <CardTitle className="text-base flex items-center gap-2">
              <GitCompare className="h-4 w-4 text-primary" />
              Version History & Diff ({versions.length})
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-3 text-xs">
            {versions.length >= 2 ? (
              <>
                <div className="flex items-center gap-2 print:hidden">
                  <select
                    aria-label="From version"
                    value={fromVer}
                    onChange={(e) => setFromVer(e.target.value)}
                    className="h-9 rounded-xl border border-border bg-background px-2.5 text-xs font-semibold"
                  >
                    {versions.map((v) => (
                      <option key={v.id} value={String(v.version)}>
                        v{v.version} ({v.kind})
                      </option>
                    ))}
                  </select>
                  <span>→</span>
                  <select
                    aria-label="To version"
                    value={effectiveTo}
                    onChange={(e) => setToVer(e.target.value)}
                    className="h-9 rounded-xl border border-border bg-background px-2.5 text-xs font-semibold"
                  >
                    {versions.map((v) => (
                      <option key={v.id} value={String(v.version)}>
                        v{v.version} ({v.kind})
                      </option>
                    ))}
                  </select>
                </div>
                {diffQ.data && Object.keys(diffQ.data.changes).length > 0 ? (
                  <div className="rounded-xl border border-border divide-y divide-border">
                    {Object.entries(diffQ.data.changes).map(([field, delta]) => (
                      <div key={field} className="grid grid-cols-3 gap-2 p-2.5 font-mono">
                        <span className="font-semibold text-foreground">{field}</span>
                        <span className="bg-destructive/10 text-destructive px-1.5 py-0.5 rounded line-through">
                          {String(delta.old)}
                        </span>
                        <span className="bg-success/10 text-success px-1.5 py-0.5 rounded font-bold">
                          {String(delta.new)}
                        </span>
                      </div>
                    ))}
                  </div>
                ) : (
                  <p className="text-muted-foreground">Select two different versions to compare.</p>
                )}
              </>
            ) : (
              <p className="text-muted-foreground">Single version recorded (v1).</p>
            )}
          </CardContent>
        </Card>

        <Card variant="flat" className="rounded-[22px] border border-border/60">
          <CardHeader className="pb-2">
            <CardTitle className="text-base flex items-center gap-2">
              <Lock className="h-4 w-4 text-primary" />
              Immutable Event Chain ({timeline.length})
            </CardTitle>
          </CardHeader>
          <CardContent>
            <div className="space-y-3 border-l-2 border-primary/40 pl-4 text-xs">
              {timeline.map((ev) => (
                <div key={ev.id} className="relative space-y-0.5">
                  <span className="absolute -left-[21px] top-1 h-2.5 w-2.5 rounded-full bg-primary" />
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-bold text-foreground">
                      #{ev.seq} {ev.event_type} ({ev.actor_role})
                    </span>
                    <span className="text-muted-foreground tabular-nums">{formatDateTimeIST(ev.at)}</span>
                  </div>
                  <p className="font-mono text-[10px] text-muted-foreground">
                    hash: {shortHash(ev.hash)} · prev: {shortHash(ev.prev_hash)}
                  </p>
                </div>
              ))}
            </div>
          </CardContent>
        </Card>
      </div>

      {/* Merkle Proof Modal */}
      <Dialog open={proofOpen} onOpenChange={setProofOpen}>
        <DialogContent className="max-w-lg">
          <DialogHeader>
            <DialogTitle>{t('fieldproof.merkleProof')}</DialogTitle>
            <DialogDescription>
              Locally verified using SHA-256 Merkle inclusion proof against the daily anchor root.
            </DialogDescription>
          </DialogHeader>
          {proofQ.isLoading ? (
            <p className="text-sm text-muted-foreground">{t('common.loading')}</p>
          ) : proofQ.data ? (
            <div className="space-y-3 text-xs">
              <div
                className={`rounded-xl border p-3 flex items-center gap-2 font-bold ${
                  localProofValid
                    ? 'border-success/50 bg-success/10 text-success'
                    : 'border-destructive bg-destructive/10 text-destructive'
                }`}
              >
                {localProofValid ? (
                  <CheckCircle2 className="h-5 w-5 shrink-0" />
                ) : (
                  <ShieldAlert className="h-5 w-5 shrink-0" />
                )}
                <span>
                  {localProofValid
                    ? 'Verified locally in browser (Merkle root matches)'
                    : 'Local Merkle proof verification failed'}
                </span>
              </div>

              <div className="rounded-xl bg-muted/50 p-3 space-y-1 font-mono text-[11px] break-all">
                <p><strong>Anchor Date:</strong> {proofQ.data.date}</p>
                <p><strong>Leaf Hash:</strong> {proofQ.data.leaf_hash}</p>
                <p><strong>Merkle Root:</strong> {proofQ.data.merkle_root}</p>
              </div>

              <div className="space-y-1">
                <p className="font-bold">Proof Path ({proofQ.data.proof.length} steps)</p>
                <div className="max-h-40 overflow-y-auto space-y-1 font-mono text-[10px]">
                  {proofQ.data.proof.map(([sib, side], idx) => (
                    <div key={idx} className="rounded bg-muted/40 px-2 py-1 flex justify-between gap-2">
                      <span className="uppercase font-bold text-primary">{side}</span>
                      <span className="truncate">{sib}</span>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          ) : (
            <p className="text-sm text-muted-foreground">No anchor computed yet for this job.</p>
          )}
        </DialogContent>
      </Dialog>
    </div>
  );
}
