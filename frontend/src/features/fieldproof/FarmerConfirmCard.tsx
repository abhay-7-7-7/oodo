import { useEffect, useRef, useState } from 'react';
import L from 'leaflet';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { toast } from 'sonner';
import {
  AlertTriangle,
  ChevronDown,
  ChevronUp,
  Eye,
  FileCheck2,
  MapPin,
  ShieldCheck,
  ThumbsDown,
  ThumbsUp,
} from 'lucide-react';
import {
  Badge,
  Button,
  Card,
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  StatusBadge,
  Textarea,
} from '@/components/ui';
import { mutate, request } from '@/lib/api/client';
import { ApiError } from '@/lib/api/errors';
import type {
  FieldProofDiffResponse,
  FieldProofJobDetail,
  Invoice,
  Job,
} from '@/lib/api/types';
import { shortHash, type LatLngPoint } from '@/lib/fieldproof';
import { INDORE_CENTER, toLeafletLatLng, toLeafletPath } from '@/lib/geo';
import { formatAcres, formatHours, formatINR } from '@/lib/money';
import { formatDateTimeIST } from '@/lib/dates';
import { FlagBannerList } from './OperatorJobFlowSection';

const DISPUTE_REASONS: Array<{ key: string; en: string; hi: string }> = [
  { key: 'area_wrong', en: 'Area wrong', hi: 'क्षेत्रफल गलत है' },
  { key: 'hours_wrong', en: 'Hours wrong', hi: 'घंटे गलत हैं' },
  { key: 'work_not_done', en: 'Work not complete', hi: 'काम अधूरा है' },
  { key: 'other', en: 'Other', hi: 'अन्य कारण' },
];

export function EvidenceMiniMap({
  villageLat,
  villageLng,
  gpsStart,
  gpsEnd,
  boundaryPoints,
  distanceKm,
  heightClass = 'h-44',
}: {
  villageLat?: number;
  villageLng?: number;
  gpsStart?: { lat?: number; lng?: number } | null;
  gpsEnd?: { lat?: number; lng?: number } | null;
  boundaryPoints?: LatLngPoint[] | null;
  distanceKm?: number;
  heightClass?: string;
}) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const centerLat = gpsEnd?.lat ?? gpsStart?.lat ?? villageLat ?? INDORE_CENTER[0];
  const centerLng = gpsEnd?.lng ?? gpsStart?.lng ?? villageLng ?? INDORE_CENTER[1];

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;
    let map: L.Map | null = null;
    try {
      map = L.map(el, {
        center: [centerLat, centerLng],
        zoom: 14,
        zoomControl: false,
        attributionControl: false,
      });
      L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', { maxZoom: 18 }).addTo(map);
      const layer = L.layerGroup().addTo(map);
      const boundsPoints: L.LatLngExpression[] = [];

      if (villageLat != null && villageLng != null) {
        const pt = toLeafletLatLng([villageLng, villageLat]);
        boundsPoints.push(pt);
        L.circleMarker(pt, {
          radius: 7,
          color: '#2563eb',
          fillColor: '#3b82f6',
          fillOpacity: 0.7,
        })
          .bindTooltip('Field / Village')
          .addTo(layer);
      }

      if (gpsStart?.lat != null && gpsStart?.lng != null) {
        const pt = toLeafletLatLng([gpsStart.lng, gpsStart.lat]);
        boundsPoints.push(pt);
        L.circleMarker(pt, {
          radius: 6,
          color: '#16a34a',
          fillColor: '#22c55e',
          fillOpacity: 0.9,
        })
          .bindTooltip('Start GPS')
          .addTo(layer);
      }

      if (gpsEnd?.lat != null && gpsEnd?.lng != null) {
        const pt = toLeafletLatLng([gpsEnd.lng, gpsEnd.lat]);
        boundsPoints.push(pt);
        L.circleMarker(pt, {
          radius: 7,
          color: '#ea580c',
          fillColor: '#f97316',
          fillOpacity: 0.9,
        })
          .bindTooltip('End GPS')
          .addTo(layer);
      }

      if (boundaryPoints && boundaryPoints.length >= 3) {
        const ring = toLeafletPath(boundaryPoints.map((p) => [p.lng, p.lat] as [number, number]));
        boundsPoints.push(...ring);
        L.polygon(ring, {
          color: '#15803d',
          weight: 2,
          fillColor: '#22c55e',
          fillOpacity: 0.25,
        }).addTo(layer);
      }

      if (boundsPoints.length > 1) {
        map.fitBounds(L.latLngBounds(boundsPoints), { padding: [18, 18], maxZoom: 16 });
      }
    } catch {
      // Non-browser test environments may not implement full canvas/SVG layout
    }
    return () => {
      try {
        map?.remove();
      } catch {
        // Ignore cleanup errors
      }
    };
  }, [boundaryPoints, centerLat, centerLng, gpsEnd?.lat, gpsEnd?.lng, gpsStart?.lat, gpsStart?.lng, villageLat, villageLng]);

  return (
    <div className="space-y-1">
      <div
        ref={containerRef}
        className={`w-full ${heightClass} rounded-xl border border-border/70 bg-muted/40 overflow-hidden z-0`}
      />
      <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-muted-foreground">
        <span className="inline-flex items-center gap-1">
          <MapPin className="h-3 w-3 text-primary" />
          Field (blue) · Work GPS (orange)
          {boundaryPoints && boundaryPoints.length >= 3 ? ` · Polygon (${boundaryPoints.length} pts)` : ''}
        </span>
        {distanceKm != null && (
          <span className="font-mono">{distanceKm.toFixed(2)} km from village/field</span>
        )}
      </div>
    </div>
  );
}

export function FarmerConfirmCard({ job }: { job: Job }) {
  const { t, i18n } = useTranslation();
  const qc = useQueryClient();
  const isHi = i18n.language === 'hi';

  const [disputeOpen, setDisputeOpen] = useState(false);
  const [selectedChip, setSelectedChip] = useState('area_wrong');
  const [disputeNote, setDisputeNote] = useState('');
  const [lightboxItem, setLightboxItem] = useState<{
    url: string;
    category: string;
    sha256: string;
  } | null>(null);
  const [staleTriggered, setStaleTriggered] = useState(false);

  const fpQ = useQuery({
    queryKey: ['fieldproof-job', job.id],
    queryFn: () => request<FieldProofJobDetail>(`/fieldproof/jobs/${job.id}`),
  });

  const fp = fpQ.data;
  const rec = fp?.current_record ?? null;
  const versions = fp?.versions ?? [];
  const currVersion = rec?.version ?? 1;
  const prevVersion = versions.length >= 2 ? versions[versions.length - 2]!.version : Math.max(1, currVersion - 1);
  const isStale = staleTriggered || fp?.confirmation?.state === 'stale';

  const diffQ = useQuery({
    queryKey: ['fieldproof-diff', job.id, prevVersion, currVersion],
    queryFn: () =>
      request<FieldProofDiffResponse>(
        `/fieldproof/jobs/${job.id}/diff?from=${prevVersion}&to=${currVersion}`,
      ),
    enabled: Boolean(isStale && currVersion > prevVersion),
  });

  const targetHash = rec?.hash ?? job.record_hash ?? '';
  const calc = fp?.calc ?? job.calc ?? null;
  const flags = rec?.flags ?? job.flags ?? [];
  const derivedHours =
    rec?.derived && typeof rec.derived.hours_meter === 'number'
      ? rec.derived.hours_meter
      : rec?.derived && typeof rec.derived.hours_meter === 'string'
        ? Number(rec.derived.hours_meter)
        : rec
          ? Math.max(0, Number(rec.end_meter) - Number(rec.start_meter))
          : null;

  const galleryItems: Array<{ id: string | number; url: string; category: string; sha256: string }> =
    fp?.evidence_files && fp.evidence_files.length > 0
      ? fp.evidence_files.map((ev) => ({
          id: ev.id,
          url: ev.url,
          category: ev.category,
          sha256: ev.sha256,
        }))
      : job.photos.map((p) => ({
          id: p.id,
          url: p.url,
          category: p.caption ?? 'field_after',
          sha256: 'legacy',
        }));

  const confirmMut = useMutation({
    mutationFn: (vars: { accept: boolean; note?: string }) =>
      mutate<{ invoice_number?: string }>(`/jobs/${job.id}/confirm`, 'POST', {
        accept: vars.accept,
        farmer_note: vars.note ?? '',
        record_hash: targetHash || undefined,
      }),
    onSuccess: (res, vars) => {
      setStaleTriggered(false);
      if (vars.accept) {
        toast.success(`काम पुष्ट हुआ! बिल ${res.invoice_number ?? ''} तैयार है।`);
      } else {
        toast.warning('आपत्ति दर्ज की गई। स्टाफ़ शीघ्र संपर्क करेगा।');
      }
      setDisputeOpen(false);
      setDisputeNote('');
      void qc.invalidateQueries({ queryKey: ['farmer-jobs', job.farmer_id] });
      void qc.invalidateQueries({ queryKey: ['farmer-me', job.farmer_id] });
      void qc.invalidateQueries({ queryKey: ['farmer-invoices', job.farmer_id] });
      void qc.invalidateQueries({ queryKey: ['farmer-bookings', job.farmer_id] });
      void qc.invalidateQueries({ queryKey: ['fieldproof-job', job.id] });
    },
    onError: (err) => {
      if (err instanceof ApiError && (err.status === 409 || err.code === 'STALE_RECORD')) {
        setStaleTriggered(true);
        toast.warning(t('fieldproof.staleBanner'));
        void fpQ.refetch();
        void qc.invalidateQueries({ queryKey: ['farmer-jobs', job.farmer_id] });
      }
    },
  });

  const gpsDistKm =
    typeof rec?.derived?.gps_distance_km === 'number' ? rec.derived.gps_distance_km : undefined;

  return (
    <Card variant="flat" className="rounded-[24px] p-4 sm:p-5 border-2 border-primary/50 space-y-3.5">
      <div className="flex items-start justify-between gap-2">
        <div>
          <p className="text-xs font-bold uppercase text-primary">{t('farmer.confirmJobTitle')}</p>
          <p className="text-lg font-extrabold">{job.service_name}</p>
          <p className="text-xs text-muted-foreground">
            {job.field_name} · {formatAcres(rec?.area_acres ?? job.area_done_acres ?? job.area_acres)} ·{' '}
            {derivedHours != null
              ? formatHours(derivedHours)
              : job.billable_hours
                ? formatHours(job.billable_hours)
                : '—'}
          </p>
        </div>
        <div className="flex flex-col items-end gap-1">
          <StatusBadge status={job.status} />
          {targetHash && (
            <span className="font-mono text-[10px] text-muted-foreground">
              v{currVersion} · {shortHash(targetHash)}
            </span>
          )}
        </div>
      </div>

      {/* Stale Record Banner */}
      {isStale && (
        <div
          role="alert"
          className="rounded-xl border border-warning/60 bg-warning/15 p-3 text-xs space-y-2"
        >
          <div className="flex items-start gap-2 font-bold text-warning-dark dark:text-warning-light">
            <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5" />
            <span>{t('fieldproof.staleBanner')}</span>
          </div>
          {diffQ.data && Object.keys(diffQ.data.changes).length > 0 && (
            <div className="rounded-lg bg-background/70 p-2 space-y-1 text-[11px]">
              <p className="font-semibold text-foreground">
                Changes (v{diffQ.data.from_version} → v{diffQ.data.to_version}):
              </p>
              {Object.entries(diffQ.data.changes).map(([field, delta]) => (
                <div key={field} className="flex items-center justify-between gap-2 font-mono">
                  <span className="text-muted-foreground">{field}</span>
                  <span>
                    <span className="line-through text-destructive mr-1.5">{String(delta.old)}</span>
                    <span className="font-bold text-success">{String(delta.new)}</span>
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Meters, hours & acres grid */}
      <div className="grid grid-cols-3 gap-2 rounded-xl bg-muted/40 p-2.5 text-center text-xs">
        <div>
          <p className="text-[10px] text-muted-foreground">Start → End</p>
          <p className="font-bold tabular-nums">
            {rec?.start_meter ?? job.start_meter ?? '—'} → {rec?.end_meter ?? job.end_meter ?? '—'}
          </p>
        </div>
        <div>
          <p className="text-[10px] text-muted-foreground">Hours</p>
          <p className="font-bold tabular-nums">
            {derivedHours != null ? formatHours(derivedHours) : job.billable_hours ? formatHours(job.billable_hours) : '—'}
          </p>
        </div>
        <div>
          <p className="text-[10px] text-muted-foreground">Area</p>
          <p className="font-bold tabular-nums">
            {formatAcres(rec?.area_acres ?? job.area_done_acres ?? job.area_acres)}
          </p>
        </div>
      </div>

      {/* Swipeable photo gallery */}
      {galleryItems.length > 0 && (
        <div className="flex gap-2.5 overflow-x-auto pb-1 snap-x">
          {galleryItems.map((item) => (
            <button
              key={item.id}
              type="button"
              onClick={() => setLightboxItem(item)}
              className="snap-start shrink-0 relative rounded-2xl overflow-hidden border border-border w-40 h-28 group text-left"
            >
              <img src={item.url} alt={item.category} className="w-full h-full object-cover" />
              <div className="absolute inset-x-0 bottom-0 bg-black/65 text-white px-2 py-1 text-[10px] flex items-center justify-between">
                <span>{item.category}</span>
                <span className="font-mono">{shortHash(item.sha256)}</span>
              </div>
            </button>
          ))}
        </div>
      )}

      {/* Map pin + optional boundary polygon */}
      {(rec?.gps_end || rec?.gps_start || rec?.boundary_points || job.village_lat != null) && (
        <EvidenceMiniMap
          villageLat={job.village_lat}
          villageLng={job.village_lng}
          gpsStart={rec?.gps_start}
          gpsEnd={rec?.gps_end}
          boundaryPoints={rec?.boundary_points}
          distanceKm={gpsDistKm}
          heightClass="h-36"
        />
      )}

      {/* Flags if any */}
      <FlagBannerList flags={flags} />

      {/* Bill preview with arithmetic */}
      {calc && (
        <div className="rounded-xl bg-muted/50 p-3 space-y-1.5 text-xs">
          <div className="flex items-center justify-between">
            <span className="font-bold text-foreground">Bill Estimate / बिल अनुमान</span>
            <Badge variant="outline">{t('common.noGstNote')}</Badge>
          </div>
          {calc.lines.map((line, i) => (
            <div key={i} className="space-y-0.5 border-t border-border/50 pt-1.5 first:border-0 first:pt-0">
              <div className="flex justify-between gap-2 font-semibold">
                <span>{line.description}</span>
                <span className="tabular-nums">{formatINR(line.amount)}</span>
              </div>
              <p className="font-mono text-[11px] text-muted-foreground">{line.formula}</p>
            </div>
          ))}
          <div className="flex justify-between border-t border-border pt-1.5 font-extrabold text-sm">
            <span>Total</span>
            <span className="tabular-nums text-primary">{formatINR(calc.total)}</span>
          </div>
        </div>
      )}

      {/* Hash binding notice */}
      {targetHash && (
        <p className="text-[11px] text-muted-foreground flex items-center gap-1.5 font-mono">
          <ShieldCheck className="h-3.5 w-3.5 text-primary shrink-0" />
          {t('fieldproof.confirmBinding', { version: currVersion, hash: shortHash(targetHash) })}
        </p>
      )}

      <div className="grid grid-cols-2 gap-2.5">
        <Button
          variant="success"
          className="h-12 gap-1.5"
          disabled={confirmMut.isPending}
          onClick={() => confirmMut.mutate({ accept: true })}
        >
          <ThumbsUp className="h-4 w-4" /> {t('farmer.confirmBtn')}
        </Button>
        <Button
          variant="destructive"
          className="h-12 gap-1.5"
          disabled={confirmMut.isPending}
          onClick={() => setDisputeOpen(true)}
        >
          <ThumbsDown className="h-4 w-4" /> {t('farmer.disputeBtn')}
        </Button>
      </div>

      {/* Lightbox dialog */}
      <Dialog open={Boolean(lightboxItem)} onOpenChange={(o) => !o && setLightboxItem(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{lightboxItem?.category ?? 'Evidence Photo'}</DialogTitle>
          </DialogHeader>
          {lightboxItem && (
            <div className="space-y-2">
              <img
                src={lightboxItem.url}
                alt={lightboxItem.category}
                className="w-full max-h-80 object-contain rounded-xl border border-border"
              />
              <p className="text-xs font-mono text-muted-foreground break-all">
                SHA-256: {lightboxItem.sha256}
              </p>
            </div>
          )}
        </DialogContent>
      </Dialog>

      {/* Dispute dialog with reason chips */}
      <Dialog open={disputeOpen} onOpenChange={(o) => !o && setDisputeOpen(false)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{t('farmer.disputeBtn')}</DialogTitle>
          </DialogHeader>
          <div className="space-y-3">
            <div className="flex flex-wrap gap-2">
              {DISPUTE_REASONS.map((chip) => {
                const active = selectedChip === chip.key;
                return (
                  <button
                    key={chip.key}
                    type="button"
                    onClick={() => setSelectedChip(chip.key)}
                    className={`min-h-[38px] rounded-full px-3 py-1 text-xs font-semibold border transition-colors ${
                      active
                        ? 'bg-destructive text-destructive-foreground border-destructive'
                        : 'bg-muted/60 text-foreground border-border'
                    }`}
                  >
                    {isHi ? chip.hi : chip.en}
                  </button>
                );
              })}
            </div>
            <Textarea
              value={disputeNote}
              onChange={(e) => setDisputeNote(e.target.value)}
              placeholder={t('farmer.disputeNotePlaceholder')}
            />
          </div>
          <DialogFooter>
            <Button variant="outline" onClick={() => setDisputeOpen(false)}>
              {t('common.cancel')}
            </Button>
            <Button
              variant="destructive"
              disabled={confirmMut.isPending}
              onClick={() => {
                const reasonObj = DISPUTE_REASONS.find((r) => r.key === selectedChip);
                const prefix = reasonObj ? (isHi ? reasonObj.hi : reasonObj.en) : selectedChip;
                const combined = disputeNote.trim() ? `${prefix}: ${disputeNote.trim()}` : prefix;
                confirmMut.mutate({ accept: false, note: combined });
              }}
            >
              {t('farmer.disputeBtn')}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </Card>
  );
}

export function FarmerBillCalcAccordion({ invoice }: { invoice: Invoice }) {
  const { t } = useTranslation();
  const [open, setOpen] = useState(false);
  const [evidenceOpen, setEvidenceOpen] = useState(false);

  const fpQ = useQuery({
    queryKey: ['fieldproof-job', invoice.job_id],
    queryFn: () => request<FieldProofJobDetail>(`/fieldproof/jobs/${invoice.job_id}`),
    enabled: Boolean(evidenceOpen && invoice.job_id),
  });

  const breakdown = invoice.calc_breakdown;
  if (!breakdown && !invoice.job_id && !invoice.replaced_by_invoice_id) return null;

  return (
    <div className="space-y-2 pt-1">
      {invoice.replaced_by_invoice_id && (
        <div className="rounded-lg border border-warning/40 bg-warning/10 px-2.5 py-1.5 text-[11px] font-semibold text-warning-dark dark:text-warning-light">
          Replaced by adjusted invoice ({invoice.replaced_by_invoice_id})
        </div>
      )}

      {breakdown && (
        <div className="rounded-xl border border-border/70 bg-muted/40 overflow-hidden">
          <button
            type="button"
            onClick={() => setOpen((o) => !o)}
            className="w-full min-h-[40px] px-3 py-2 flex items-center justify-between text-xs font-bold text-foreground"
          >
            <span className="inline-flex items-center gap-1.5">
              <FileCheck2 className="h-3.5 w-3.5 text-primary" />
              {t('fieldproof.howCalculated')}
            </span>
            {open ? <ChevronUp className="h-4 w-4" /> : <ChevronDown className="h-4 w-4" />}
          </button>
          {open && (
            <div className="px-3 pb-3 pt-1 border-t border-border/50 space-y-1.5 text-xs">
              {breakdown.formula && (
                <p className="font-mono text-[11px] text-foreground">{breakdown.formula}</p>
              )}
              {breakdown.inputs && (
                <div className="flex flex-wrap gap-1.5">
                  {Object.entries(breakdown.inputs).map(([k, v]) => (
                    <Badge key={k} variant="outline" className="font-mono text-[10px]">
                      {k}: {String(v)}
                    </Badge>
                  ))}
                </div>
              )}
              <p className="text-[11px] text-muted-foreground">
                Tax: {formatINR(breakdown.tax ?? invoice.tax)} · {breakdown.note ?? t('common.noGstNote')}
              </p>
              {invoice.job_id && (
                <Button
                  size="sm"
                  variant="outline"
                  className="mt-1 gap-1.5"
                  onClick={() => setEvidenceOpen(true)}
                >
                  <Eye className="h-3.5 w-3.5" /> {t('fieldproof.viewEvidence')}
                </Button>
              )}
            </div>
          )}
        </div>
      )}

      {!breakdown && invoice.job_id && (
        <Button size="sm" variant="outline" className="gap-1.5" onClick={() => setEvidenceOpen(true)}>
          <Eye className="h-3.5 w-3.5" /> {t('fieldproof.viewEvidence')}
        </Button>
      )}

      <Dialog open={evidenceOpen} onOpenChange={(o) => !o && setEvidenceOpen(false)}>
        <DialogContent className="max-w-lg max-h-[85vh] overflow-y-auto">
          <DialogHeader>
            <DialogTitle>{t('fieldproof.title')}</DialogTitle>
          </DialogHeader>
          {fpQ.isLoading ? (
            <p className="text-sm text-muted-foreground">{t('common.loading')}</p>
          ) : fpQ.data ? (
            <div className="space-y-3 text-xs">
              <div className="flex items-center justify-between rounded-xl bg-muted/50 px-3 py-2">
                <span className="font-semibold">
                  {fpQ.data.chain.valid
                    ? t('fieldproof.chainIntact', { count: fpQ.data.chain.length })
                    : t('fieldproof.chainTampered', { seq: fpQ.data.chain.broken_at_seq ?? '?' })}
                </span>
                <Badge variant={fpQ.data.chain.valid ? 'success' : 'destructive'}>
                  {shortHash(fpQ.data.chain.head_hash)}
                </Badge>
              </div>
              {fpQ.data.current_record && (
                <div className="space-y-2">
                  <p className="text-muted-foreground">
                    Verified at {formatDateTimeIST(fpQ.data.current_record.recorded_at)} · Record v
                    {fpQ.data.current_record.version}
                  </p>
                  {fpQ.data.evidence_files && fpQ.data.evidence_files.length > 0 && (
                    <div className="grid grid-cols-2 gap-2">
                      {fpQ.data.evidence_files.map((ev) => (
                        <div key={ev.id} className="rounded-xl overflow-hidden border border-border">
                          <img src={ev.url} alt={ev.category} className="w-full h-24 object-cover" />
                          <div className="px-2 py-1 text-[10px] font-mono text-muted-foreground">
                            {ev.category} · {shortHash(ev.sha256)}
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              )}
            </div>
          ) : (
            <p className="text-sm text-muted-foreground">No FieldProof record attached to this invoice.</p>
          )}
        </DialogContent>
      </Dialog>
    </div>
  );
}
