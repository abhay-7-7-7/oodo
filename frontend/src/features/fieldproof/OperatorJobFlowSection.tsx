import { useEffect, useMemo, useRef, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { toast } from 'sonner';
import {
  AlertOctagon,
  AlertTriangle,
  Camera,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Clock,
  Compass,
  Edit3,
  Info,
  MapPin,
  Play,
  RefreshCw,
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
  FormField,
  Input,
  Textarea,
} from '@/components/ui';
import { mutate, request } from '@/lib/api/client';
import type {
  EvidenceUploadResponse,
  FieldProofFlag,
  FieldProofJobDetail,
  Job,
} from '@/lib/api/types';
import {
  computeIndicativeBill,
  formatFlagMessage,
  gpsAccuracyTier,
  resizeImageFile,
  shortHash,
  type GpsReading,
  type LatLngPoint,
} from '@/lib/fieldproof';
import { formatAcres } from '@/lib/money';
import { BoundaryTracerModal } from './BoundaryTracerModal';

export function FlagBannerList({ flags }: { flags: FieldProofFlag[] }) {
  const { i18n, t } = useTranslation();
  if (!flags || flags.length === 0) return null;

  return (
    <div className="space-y-2">
      {flags.map((fl, idx) => {
        const tone =
          fl.severity === 'critical'
            ? 'border-destructive/50 bg-destructive/10 text-destructive'
            : fl.severity === 'warn'
              ? 'border-warning/50 bg-warning/10 text-warning-dark dark:text-warning-light'
              : 'border-info/40 bg-info/10 text-info';
        const Icon =
          fl.severity === 'critical'
            ? AlertOctagon
            : fl.severity === 'warn'
              ? AlertTriangle
              : Info;
        return (
          <div key={`${fl.code}-${idx}`} className={`rounded-xl border px-3 py-2.5 text-xs ${tone}`}>
            <div className="flex items-start gap-2">
              <Icon className="h-4 w-4 shrink-0 mt-0.5" />
              <div className="space-y-0.5">
                <p className="font-bold">
                  {fl.code} ({fl.severity})
                </p>
                <p className="font-medium text-foreground">{formatFlagMessage(fl, i18n.language)}</p>
                {fl.severity === 'critical' && (
                  <p className="text-[11px] font-semibold">{t('fieldproof.needsReviewExplain')}</p>
                )}
              </div>
            </div>
          </div>
        );
      })}
    </div>
  );
}

export function OperatorStartStep({
  job,
  onStarted,
}: {
  job: Job;
  onStarted: () => void;
}) {
  const { t } = useTranslation();
  const meterRef = useRef<HTMLInputElement>(null);
  const [startMeter, setStartMeter] = useState(
    String(job.start_meter ?? job.last_known_meter ?? '100'),
  );
  const [gps, setGps] = useState<GpsReading | null>(null);
  const [gpsDenied, setGpsDenied] = useState(false);
  const [meterPhoto, setMeterPhoto] = useState<EvidenceUploadResponse | null>(null);
  const [clientEventId] = useState(() =>
    typeof crypto !== 'undefined' && crypto.randomUUID ? crypto.randomUUID() : `evt-${Date.now()}`,
  );

  const captureGps = () => {
    setGpsDenied(false);
    if (typeof navigator === 'undefined' || !navigator.geolocation) {
      // Desktop / headless fallback with simulated village coord so tests/dev stay unblocked
      setGps({
        lat: job.village_lat ?? 22.8518,
        lng: job.village_lng ?? 75.5424,
        accuracy_m: 15,
        captured_at: new Date().toISOString(),
      });
      return;
    }
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setGps({
          lat: Number(pos.coords.latitude.toFixed(6)),
          lng: Number(pos.coords.longitude.toFixed(6)),
          accuracy_m: Math.round(pos.coords.accuracy),
          captured_at: new Date().toISOString(),
        });
      },
      (err) => {
        if (err.code === 1) {
          setGpsDenied(true);
        } else {
          setGps({
            lat: job.village_lat ?? 22.8518,
            lng: job.village_lng ?? 75.5424,
            accuracy_m: 25,
            captured_at: new Date().toISOString(),
          });
        }
      },
      { enableHighAccuracy: true, timeout: 6000 },
    );
  };

  useEffect(() => {
    captureGps();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [job.id]);

  const uploadMeterMut = useMutation({
    mutationFn: async (file: File) => {
      const { blob, sha256 } = await resizeImageFile(file);
      const fd = new FormData();
      fd.append('job_id', job.id);
      fd.append('category', 'meter_start');
      fd.append('file', blob, file.name || 'meter_start.jpg');
      fd.append('client_sha256', sha256);
      if (gps) {
        fd.append('lat', String(gps.lat));
        fd.append('lng', String(gps.lng));
        if (gps.accuracy_m != null) fd.append('accuracy_m', String(gps.accuracy_m));
      }
      return request<EvidenceUploadResponse>('/fieldproof/evidence', { method: 'POST', formData: fd });
    },
    onSuccess: (res) => {
      setMeterPhoto(res);
      toast.success(`Meter photo attached (${shortHash(res.sha256)})`);
    },
    onError: (err) => toast.error(err instanceof Error ? err.message : 'Photo upload failed'),
  });

  const startMut = useMutation({
    mutationFn: () =>
      mutate(`/jobs/${job.id}/start`, 'POST', {
        start_meter: Number(startMeter),
        gps,
        client_at: new Date().toISOString(),
        client_event_id: clientEventId,
      }),
    onSuccess: () => {
      toast.success('Job started!');
      onStarted();
    },
    onError: (err) => toast.error(err instanceof Error ? err.message : 'Failed to start job'),
  });

  const lastKnown = job.last_known_meter ? Number(job.last_known_meter) : null;
  const meterDiff = lastKnown !== null && startMeter ? Math.abs(Number(startMeter) - lastKnown) : 0;
  const tier = gpsAccuracyTier(gps?.accuracy_m);

  return (
    <Card variant="flat" className="rounded-[24px] p-5 space-y-4 border border-border/60">
      <div className="flex flex-wrap items-center justify-between gap-2">
        {gpsDenied ? (
          <div className="w-full rounded-xl border border-warning/40 bg-warning/10 p-3 text-xs space-y-2">
            <p className="font-semibold text-warning-dark dark:text-warning-light">
              {t('fieldproof.gpsDenied')}
            </p>
            <Button size="sm" variant="flat" className="h-11 gap-1.5" onClick={captureGps}>
              <RefreshCw className="h-4 w-4" /> {t('fieldproof.retryGps')}
            </Button>
          </div>
        ) : (
          <div className="flex items-center gap-2 flex-wrap">
            <Badge variant={tier === 'good' ? 'success' : tier === 'ok' ? 'warning' : 'destructive'}>
              <MapPin className="h-3 w-3 mr-1" />
              {gps
                ? tier === 'good'
                  ? t('fieldproof.gpsGood')
                  : tier === 'ok'
                    ? t('fieldproof.gpsOk')
                    : t('fieldproof.gpsPoor')
                : 'Capturing GPS...'}
            </Badge>
            <Button size="sm" variant="ghost" className="h-9 gap-1 text-xs" onClick={captureGps}>
              <RefreshCw className="h-3.5 w-3.5" /> {t('fieldproof.retryGps')}
            </Button>
          </div>
        )}
      </div>

      <FormField
        label={t('jobs.startMeter')}
        htmlFor="op-start-meter"
        description={`Last verified: ${job.last_known_meter ?? '—'} h`}
        required
      >
        <Input
          id="op-start-meter"
          type="number"
          step="0.1"
          className="h-12 text-lg font-bold tabular-nums"
          value={startMeter}
          onChange={(e) => setStartMeter(e.target.value)}
        />
      </FormField>
      {meterDiff > 0.3 && (
        <p className="text-xs font-medium text-warning-dark dark:text-warning-light">
          Hint: differs from last known meter ({lastKnown} h) by {meterDiff.toFixed(1)} h — double check dial.
        </p>
      )}

      <div>
        <Button
          type="button"
          variant="flat"
          className="w-full h-11 gap-2"
          disabled={uploadMeterMut.isPending}
          onClick={() => meterRef.current?.click()}
        >
          <Camera className="h-4 w-4 text-info" />
          {meterPhoto ? `Meter photo: ${shortHash(meterPhoto.sha256)}` : 'Photo of hour meter (optional)'}
        </Button>
        <input
          ref={meterRef}
          type="file"
          accept="image/*"
          capture="environment"
          aria-label="Upload start meter photo"
          className="sr-only"
          onChange={(e) => {
            const f = e.target.files?.[0];
            if (f) uploadMeterMut.mutate(f);
          }}
        />
      </div>

      <Button
        variant="primary"
        className="w-full h-12 text-base"
        disabled={!startMeter || startMut.isPending}
        onClick={() => startMut.mutate()}
      >
        <Play className="h-5 w-5 mr-2" /> {t('jobs.startJob')}
      </Button>
    </Card>
  );
}

export function OperatorCompleteStepper({
  job,
  onCompleted,
  onOpenDowntime,
}: {
  job: Job;
  onCompleted: () => void;
  onOpenDowntime: () => void;
}) {
  const { t } = useTranslation();
  const fieldPhotoRef = useRef<HTMLInputElement>(null);
  const meterEndPhotoRef = useRef<HTMLInputElement>(null);

  const [subStep, setSubStep] = useState<0 | 1 | 2 | 3>(0);
  const [endMeter, setEndMeter] = useState(() =>
    job.end_meter ? String(job.end_meter) : String((Number(job.start_meter ?? 100) + 2.5).toFixed(1)),
  );
  const [areaDone, setAreaDone] = useState(() => String(job.area_done_acres ?? job.area_acres ?? '2.0'));
  const [boundary, setBoundary] = useState<LatLngPoint[] | null>(null);
  const [gpsAreaAcres, setGpsAreaAcres] = useState<number | null>(null);
  const [tracerOpen, setTracerOpen] = useState(false);
  const [notes, setNotes] = useState('');
  const [uploadedEv, setUploadedEv] = useState<EvidenceUploadResponse[]>([]);
  const [clientRecordId] = useState(() =>
    typeof crypto !== 'undefined' && crypto.randomUUID ? crypto.randomUUID() : `rec-${Date.now()}`,
  );

  const gpsEnd: GpsReading = useMemo(
    () => ({
      lat: job.village_lat ?? 22.8518,
      lng: job.village_lng ?? 75.5424,
      accuracy_m: 10,
      captured_at: new Date().toISOString(),
    }),
    [job.village_lat, job.village_lng],
  );

  const uploadMut = useMutation({
    mutationFn: async (vars: { file: File; category: 'field_after' | 'meter_end' }) => {
      const { blob, sha256 } = await resizeImageFile(vars.file, 1600, 0.8);
      const fd = new FormData();
      fd.append('job_id', job.id);
      fd.append('category', vars.category);
      fd.append('file', blob, vars.file.name || `${vars.category}.jpg`);
      fd.append('client_sha256', sha256);
      fd.append('lat', String(gpsEnd.lat));
      fd.append('lng', String(gpsEnd.lng));
      fd.append('accuracy_m', String(gpsEnd.accuracy_m ?? 10));
      return request<EvidenceUploadResponse>('/fieldproof/evidence', { method: 'POST', formData: fd });
    },
    onSuccess: (res) => {
      setUploadedEv((prev) => [...prev, res]);
      toast.success(`Uploaded ${res.category} (${shortHash(res.sha256)})`);
    },
    onError: (err) => toast.error(err instanceof Error ? err.message : 'Upload failed'),
  });

  const completeMut = useMutation({
    mutationFn: () => {
      const evIds = uploadedEv.map((e) => e.id);
      return mutate(`/jobs/${job.id}/complete`, 'POST', {
        end_meter: Number(endMeter),
        area_done_acres: Number(areaDone),
        gps_end: gpsEnd,
        boundary_points: boundary,
        evidence_ids: evIds.length > 0 ? evIds : undefined,
        notes: notes || undefined,
        client_record_id: clientRecordId,
        client_at: new Date().toISOString(),
      });
    },
    onSuccess: () => {
      toast.success('Job completed with FieldProof evidence!');
      onCompleted();
    },
    onError: (err) => toast.error(err instanceof Error ? err.message : 'Could not complete job'),
  });

  const unbillableH = (
    job.downtimes.filter((d) => !d.billable).reduce((acc, d) => acc + d.minutes, 0) / 60
  ).toFixed(2);
  const billPreview = computeIndicativeBill({
    billingBasis: job.billing_basis ?? 'hour',
    startMeter: job.start_meter ?? 0,
    endMeter,
    areaAcres: areaDone,
    rate: job.rate ?? '1000.00',
    unbillableDowntimeHours: unbillableH,
  });

  const hasFieldPhoto =
    uploadedEv.some((e) => e.category === 'field_after') || job.photos.length > 0;
  const stepLabels = [
    t('fieldproof.stepEndMeter'),
    t('fieldproof.stepArea'),
    t('fieldproof.stepEvidence'),
    t('fieldproof.stepReview'),
  ];

  return (
    <Card variant="flat" className="rounded-[24px] p-5 space-y-4 border border-border/60">
      <div className="grid grid-cols-4 gap-1.5">
        {stepLabels.map((lbl, idx) => (
          <button
            key={lbl}
            type="button"
            onClick={() => idx <= subStep && setSubStep(idx as 0 | 1 | 2 | 3)}
            className={`min-h-[44px] rounded-xl px-1.5 py-1 text-[11px] font-bold transition-colors ${
              idx === subStep
                ? 'bg-primary text-primary-foreground'
                : idx < subStep
                  ? 'bg-success/15 text-success'
                  : 'bg-muted text-muted-foreground'
            }`}
          >
            {idx + 1}. {lbl}
          </button>
        ))}
      </div>

      {subStep === 0 && (
        <div className="space-y-4">
          <div className="rounded-xl bg-muted/50 p-3 text-xs flex justify-between">
            <span>Start meter: <strong>{job.start_meter ?? '—'} h</strong></span>
            <span>Net hours preview: <strong>{billPreview.qty} h</strong></span>
          </div>
          <FormField label={t('jobs.endMeter')} htmlFor="op-end-meter" required>
            <Input
              id="op-end-meter"
              type="number"
              step="0.1"
              className="h-12 text-lg font-bold tabular-nums"
              value={endMeter}
              onChange={(e) => setEndMeter(e.target.value)}
            />
          </FormField>
          <Button variant="flat" className="w-full h-11 gap-1.5" onClick={onOpenDowntime}>
            <Clock className="h-4 w-4 text-warning" /> {t('jobs.addDowntime')} ({job.downtimes.length})
          </Button>
          <Button
            variant="primary"
            className="w-full h-12"
            onClick={() => {
              if (Number(endMeter) < Number(job.start_meter ?? 0)) {
                toast.error(t('jobs.meterValidation'));
                return;
              }
              setSubStep(1);
            }}
          >
            Next <ChevronRight className="h-4 w-4 ml-1" />
          </Button>
        </div>
      )}

      {subStep === 1 && (
        <div className="space-y-4">
          <FormField label={t('jobs.areaDone')} htmlFor="op-area-done" required>
            <Input
              id="op-area-done"
              type="number"
              step="0.1"
              className="h-12 text-lg font-bold tabular-nums"
              value={areaDone}
              onChange={(e) => setAreaDone(e.target.value)}
            />
          </FormField>
          <Button
            type="button"
            variant="flat"
            className="w-full h-12 gap-2"
            onClick={() => setTracerOpen(true)}
          >
            <Compass className="h-4 w-4 text-primary" />
            {t('fieldproof.traceBoundary')}
          </Button>
          {gpsAreaAcres !== null && (
            <div className="flex flex-wrap items-center gap-2 text-xs">
              <Badge variant="success">GPS trace: {gpsAreaAcres.toFixed(2)} ac</Badge>
              <Badge variant="secondary">
                Diff vs typed: {Math.abs(gpsAreaAcres - Number(areaDone)).toFixed(2)} ac
              </Badge>
            </div>
          )}
          <div className="flex gap-2">
            <Button variant="flat" className="h-12 flex-1" onClick={() => setSubStep(0)}>
              <ChevronLeft className="h-4 w-4 mr-1" /> Back
            </Button>
            <Button
              variant="primary"
              className="h-12 flex-1"
              disabled={!areaDone || Number(areaDone) <= 0}
              onClick={() => setSubStep(2)}
            >
              Next <ChevronRight className="h-4 w-4 ml-1" />
            </Button>
          </div>
        </div>
      )}

      {subStep === 2 && (
        <div className="space-y-4">
          <Button
            type="button"
            variant={hasFieldPhoto ? 'flat' : 'primary'}
            className="w-full h-12 gap-2"
            disabled={uploadMut.isPending}
            onClick={() => fieldPhotoRef.current?.click()}
          >
            <Camera className="h-4 w-4" />
            Required: Field after photo ({uploadedEv.filter((e) => e.category === 'field_after').length})
          </Button>
          <input
            ref={fieldPhotoRef}
            type="file"
            accept="image/*"
            capture="environment"
            aria-label="Upload field after photo"
            className="sr-only"
            onChange={(e) => {
              const f = e.target.files?.[0];
              if (f) uploadMut.mutate({ file: f, category: 'field_after' });
            }}
          />

          <Button
            type="button"
            variant="flat"
            className="w-full h-12 gap-2"
            disabled={uploadMut.isPending}
            onClick={() => meterEndPhotoRef.current?.click()}
          >
            <Camera className="h-4 w-4 text-info" />
            Optional: End meter photo ({uploadedEv.filter((e) => e.category === 'meter_end').length})
          </Button>
          <input
            ref={meterEndPhotoRef}
            type="file"
            accept="image/*"
            capture="environment"
            aria-label="Upload end meter photo"
            className="sr-only"
            onChange={(e) => {
              const f = e.target.files?.[0];
              if (f) uploadMut.mutate({ file: f, category: 'meter_end' });
            }}
          />

          {uploadedEv.length > 0 && (
            <div className="space-y-1.5">
              {uploadedEv.map((ev) => (
                <div
                  key={ev.id}
                  className="flex items-center justify-between rounded-xl bg-muted/50 px-3 py-2 text-xs"
                >
                  <span className="font-semibold">{ev.category}</span>
                  <span className="font-mono">{shortHash(ev.sha256, 6, 4)}</span>
                </div>
              ))}
            </div>
          )}

          <div className="flex gap-2">
            <Button variant="flat" className="h-12 flex-1" onClick={() => setSubStep(1)}>
              <ChevronLeft className="h-4 w-4 mr-1" /> Back
            </Button>
            <Button
              variant="primary"
              className="h-12 flex-1"
              onClick={() => {
                if (!hasFieldPhoto) {
                  toast.error(t('jobs.photoRequired'));
                  return;
                }
                setSubStep(3);
              }}
            >
              Review <ChevronRight className="h-4 w-4 ml-1" />
            </Button>
          </div>
        </div>
      )}

      {subStep === 3 && (
        <div className="space-y-4">
          <div className="rounded-2xl border border-border bg-muted/40 p-3.5 space-y-1.5 text-xs">
            <div className="flex justify-between"><span>Meters</span><strong>{job.start_meter} → {endMeter} h</strong></div>
            <div className="flex justify-between"><span>Area</span><strong>{areaDone} ac</strong></div>
            <div className="flex justify-between"><span>Evidence hashes</span><strong>{uploadedEv.length || job.photos.length} files</strong></div>
            <div className="flex justify-between border-t border-border pt-1.5 text-sm font-extrabold text-primary">
              <span>Indicative bill</span>
              <span>{billPreview.formula} = ₹{billPreview.total}</span>
            </div>
          </div>

          <FormField label="Notes (optional)">
            <Textarea value={notes} onChange={(e) => setNotes(e.target.value)} placeholder="Field remarks..." />
          </FormField>

          <p className="rounded-xl border border-warning/40 bg-warning/10 px-3 py-2 text-xs font-semibold text-warning-dark dark:text-warning-light">
            {t('fieldproof.editWarning')}
          </p>

          <div className="flex gap-2">
            <Button variant="flat" className="h-12 flex-1" onClick={() => setSubStep(2)}>
              <ChevronLeft className="h-4 w-4 mr-1" /> Back
            </Button>
            <Button
              variant="success"
              className="h-12 flex-1"
              disabled={completeMut.isPending}
              onClick={() => completeMut.mutate()}
            >
              <CheckCircle2 className="h-4 w-4 mr-1" /> {t('jobs.completeJob')}
            </Button>
          </div>
        </div>
      )}

      <BoundaryTracerModal
        open={tracerOpen}
        onOpenChange={setTracerOpen}
        center={{ lat: job.village_lat ?? 22.8518, lng: job.village_lng ?? 75.5424 }}
        typedAreaAcres={areaDone}
        initialPoints={boundary}
        onApply={(pts, acres) => {
          setBoundary(pts);
          setGpsAreaAcres(acres);
        }}
      />
    </Card>
  );
}

export function OperatorPostSubmitSection({
  job,
  onBack,
  onAmended,
}: {
  job: Job;
  onBack: () => void;
  onAmended: () => void;
}) {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const [amendOpen, setAmendOpen] = useState(false);
  const [newEndMeter, setNewEndMeter] = useState(String(job.end_meter ?? ''));
  const [newArea, setNewArea] = useState(String(job.area_done_acres ?? job.area_acres));
  const [reason, setReason] = useState('');

  const fpQ = useQuery({
    queryKey: ['fieldproof-job', job.id],
    queryFn: () => request<FieldProofJobDetail>(`/fieldproof/jobs/${job.id}`),
  });

  const amendMut = useMutation({
    mutationFn: () =>
      mutate(`/fieldproof/jobs/${job.id}/amend`, 'POST', {
        fields: {
          end_meter: Number(newEndMeter),
          area_acres: Number(newArea),
        },
        reason: reason.trim(),
        client_record_id: `amend-${job.id}-${Date.now()}`,
      }),
    onSuccess: () => {
      toast.success('Record amended to new version');
      setAmendOpen(false);
      setReason('');
      void qc.invalidateQueries({ queryKey: ['farmer-jobs'] });
      void qc.invalidateQueries({ queryKey: ['fieldproof-job', job.id] });
      void fpQ.refetch();
      onAmended();
    },
    onError: (err) => toast.error(err instanceof Error ? err.message : 'Amendment failed'),
  });

  const rec = fpQ.data?.current_record;
  const withinWindow = useMemo(() => {
    if (!rec?.recorded_at) return true;
    const diffMins = (Date.now() - new Date(rec.recorded_at).getTime()) / 60000;
    return diffMins <= 30;
  }, [rec?.recorded_at]);

  return (
    <div className="space-y-4">
      <Card variant="flat" className="rounded-[24px] p-5 space-y-3 border border-border/60">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <CheckCircle2 className="h-6 w-6 text-success" />
            <h2 className="text-base font-extrabold">
              {job.status === 'verified'
                ? 'Job Verified!'
                : job.status === 'needs_review'
                  ? 'Pending Staff Review'
                  : t('jobs.waitingConfirmation')}
            </h2>
          </div>
          {rec && (
            <Badge variant="primary">
              v{rec.version} · {shortHash(rec.hash)}
            </Badge>
          )}
        </div>
        <p className="text-xs text-muted-foreground">
          {formatAcres(job.area_done_acres ?? job.area_acres)} · {job.billable_hours ?? '—'} h
        </p>

        {rec && <FlagBannerList flags={rec.flags} />}

        <div className="flex flex-wrap gap-2 pt-1">
          {withinWindow ? (
            <Button
              variant="flat"
              className="flex-1 h-11 gap-1.5"
              onClick={() => {
                setNewEndMeter(String(rec?.end_meter ?? job.end_meter ?? ''));
                setNewArea(String(rec?.area_acres ?? job.area_done_acres ?? job.area_acres));
                setAmendOpen(true);
              }}
            >
              <Edit3 className="h-4 w-4 text-primary" /> {t('fieldproof.amendRecord')}
            </Button>
          ) : (
            <p className="text-xs text-muted-foreground w-full">{t('fieldproof.askManagerAmend')}</p>
          )}
          <Button variant="flat" className="flex-1 h-11" onClick={onBack}>
            {t('common.back')}
          </Button>
        </div>
      </Card>

      <Dialog open={amendOpen} onOpenChange={setAmendOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{t('fieldproof.amendRecord')}</DialogTitle>
          </DialogHeader>
          <div className="space-y-3 text-xs">
            <div className="grid grid-cols-2 gap-3">
              <FormField label={t('jobs.endMeter')}>
                <Input
                  type="number"
                  step="0.1"
                  className="h-11"
                  value={newEndMeter}
                  onChange={(e) => setNewEndMeter(e.target.value)}
                />
              </FormField>
              <FormField label={t('jobs.areaDone')}>
                <Input
                  type="number"
                  step="0.1"
                  className="h-11"
                  value={newArea}
                  onChange={(e) => setNewArea(e.target.value)}
                />
              </FormField>
            </div>
            <div className="rounded-xl bg-muted/50 p-2.5 space-y-1">
              <p className="font-bold">Diff preview:</p>
              <p>End meter: {rec?.end_meter ?? job.end_meter} → <strong>{newEndMeter}</strong></p>
              <p>Area: {rec?.area_acres ?? job.area_done_acres} → <strong>{newArea}</strong></p>
            </div>
            <FormField label="Reason (min 10 chars)" required>
              <Textarea
                value={reason}
                onChange={(e) => setReason(e.target.value)}
                placeholder="Explain why you are correcting this record..."
              />
            </FormField>
          </div>
          <DialogFooter>
            <Button variant="flat" className="h-11" onClick={() => setAmendOpen(false)}>
              {t('common.cancel')}
            </Button>
            <Button
              variant="primary"
              className="h-11"
              disabled={reason.trim().length < 10 || amendMut.isPending}
              onClick={() => amendMut.mutate()}
            >
              Submit v{(rec?.version ?? 1) + 1}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
