import { http, HttpResponse } from 'msw';
import {
  GENESIS_HASH,
  buildMerkleTreeSync,
  canonicalJson,
  chainHashSync,
  computeIndicativeBill,
  computePolygonAreaAcres,
  sha256Sync,
  verifyChainSync,
  verifyMerkleProofSync,
} from '@/lib/fieldproof';
import { haversineKm } from '@/lib/geo';
import { todayIST } from '@/lib/dates';
import type {
  EvidenceUploadResponse,
  FieldProofAnchor,
  FieldProofEvent,
  FieldProofFlag,
  FieldProofRecord,
  Invoice,
  Job,
} from '@/lib/api/types';
import type { MockDb } from './seedData';

const API = 'http://localhost:8000/api/v1';
const api = (path: string) => `${API}${path}`;

function makeSvgPlaceholderDataUrl(title: string, bg = '#2d5e3a'): string {
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="480" height="320" viewBox="0 0 480 320">
    <rect width="480" height="320" fill="${bg}"/>
    <rect x="16" y="16" width="448" height="288" fill="none" stroke="#f5f0e1" stroke-width="4" rx="14"/>
    <text x="240" y="145" text-anchor="middle" fill="#f5f0e1" font-family="sans-serif" font-size="22" font-weight="bold">Dharti FieldProof</text>
    <text x="240" y="182" text-anchor="middle" fill="#d9e4dc" font-family="monospace" font-size="16">${title}</text>
  </svg>`;
  return `data:image/svg+xml;utf8,${encodeURIComponent(svg)}`;
}

interface FieldProofMockStore {
  seeded: boolean;
  nextEvidenceId: number;
  evidences: Array<EvidenceUploadResponse & { job_id: string }>;
  records: FieldProofRecord[];
  events: FieldProofEvent[];
  anchors: FieldProofAnchor[];
  settings: Record<string, unknown>;
}

const fpStore: FieldProofMockStore = {
  seeded: false,
  nextEvidenceId: 100,
  evidences: [],
  records: [],
  events: [],
  anchors: [],
  settings: {
    area_vs_field_tolerance_pct: 15,
    area_vs_gps_tolerance_pct: 15,
    throughput_tolerance_pct: 50,
    meter_gap_tolerance_hours: 0.3,
    meter_clock_ratio_min: 0.5,
    meter_clock_ratio_max: 1.1,
    gps_radius_km: 3,
    gps_min_accuracy_m: 50,
    clock_skew_minutes: 10,
    amend_window_minutes: 30,
    required_photo_categories: ['field_after'],
  },
};

function eventHashPayload(ev: Omit<FieldProofEvent, 'hash'>) {
  return {
    job_id: ev.job_id,
    seq: ev.seq,
    event_type: ev.event_type,
    actor_id: ev.actor_id ?? null,
    actor_role: ev.actor_role,
    at: ev.at,
    client_at: ev.client_at ?? null,
    record_id: ev.record_id ?? null,
    payload: ev.payload,
  };
}

function appendMockEvent(
  jobId: string,
  eventType: string,
  actorId: string | null,
  actorRole: string,
  payload: Record<string, unknown>,
  opts?: { recordId?: string | null; clientAt?: string | null; at?: string },
): FieldProofEvent {
  const existing = fpStore.events.filter((e) => e.job_id === jobId).sort((a, b) => a.seq - b.seq);
  const last = existing[existing.length - 1];
  const seq = last ? last.seq + 1 : 1;
  const prevHash = last ? last.hash : GENESIS_HASH;
  const at = opts?.at ?? new Date().toISOString();
  const base: Omit<FieldProofEvent, 'hash'> = {
    id: `ev-${jobId}-${seq}-${Date.now()}`,
    job_id: jobId,
    seq,
    event_type: eventType,
    actor_id: actorId,
    actor_role: actorRole,
    at,
    client_at: opts?.clientAt ?? null,
    payload,
    record_id: opts?.recordId ?? null,
    prev_hash: prevHash,
  };
  const ev: FieldProofEvent = { ...base, hash: chainHashSync(prevHash, eventHashPayload(base)) };
  fpStore.events.push(ev);
  return ev;
}

function verifyJobChainMock(jobId: string) {
  const list = fpStore.events.filter((e) => e.job_id === jobId).sort((a, b) => a.seq - b.seq);
  const check = verifyChainSync(
    list.map((ev) => ({ prev_hash: ev.prev_hash, hash: ev.hash, payload: eventHashPayload(ev) })),
  );
  const brokenSeq =
    !check.valid && check.firstBrokenIndex !== null ? (list[check.firstBrokenIndex]?.seq ?? null) : null;
  return {
    valid: check.valid,
    length: list.length,
    head_hash: list[list.length - 1]?.hash ?? GENESIS_HASH,
    broken_at_seq: brokenSeq,
    checked_at: new Date().toISOString(),
  };
}

function evaluateFlagsMock(params: {
  job: Job;
  startMeter: number;
  endMeter: number;
  areaAcres: number;
  gpsAreaAcres: number | null;
  gpsEnd: { lat: number; lng: number; accuracy_m?: number } | null;
  evidences: Array<EvidenceUploadResponse>;
  clientAt?: string | null;
}): FieldProofFlag[] {
  const flags: FieldProofFlag[] = [];
  const cats = new Set(params.evidences.map((e) => e.category));
  const req = (fpStore.settings.required_photo_categories as string[]) ?? ['field_after'];
  const missing = req.filter((c) => !cats.has(c));
  if (missing.length > 0) {
    flags.push({
      code: 'MISSING_REQUIRED_PHOTO',
      severity: 'critical',
      message: `Missing required photo category: ${missing.join(', ')}`,
      message_hi: `आवश्यक फ़ोटो अनुपस्थित है: ${missing.join(', ')}`,
      details: { missing_categories: missing },
    });
  }
  if ((params.job.billing_basis ?? 'hour') === 'hour' && !cats.has('meter_start') && !cats.has('meter_end')) {
    flags.push({
      code: 'MISSING_METER_PHOTO',
      severity: 'info',
      message: 'No hour-meter photo uploaded for hourly service',
      message_hi: 'घंटे वाली सेवा के लिए मीटर फ़ोटो अपलोड नहीं की गई',
    });
  }
  const dups = params.evidences.filter((e) => e.duplicate_of_evidence_id);
  if (dups.length > 0) {
    flags.push({
      code: 'PHOTO_DUPLICATE',
      severity: 'critical',
      message: 'Uploaded photo matches a photo already used on another job',
      message_hi: 'अपलोड की गई फ़ोटो किसी अन्य काम की पुरानी फ़ोटो से मेल खाती है',
      details: { duplicate_count: dups.length },
    });
  }
  if (params.job.last_known_meter !== undefined && params.job.last_known_meter !== null) {
    const gap = Math.abs(params.startMeter - Number(params.job.last_known_meter));
    const tol = Number(fpStore.settings.meter_gap_tolerance_hours ?? 0.3);
    if (gap > tol) {
      flags.push({
        code: 'METER_GAP',
        severity: 'warn',
        message: `Start meter ${params.startMeter} differs from last verified meter ${params.job.last_known_meter} by ${gap.toFixed(2)}h`,
        message_hi: `शुरुआती मीटर पिछले सत्यापित मीटर से ${gap.toFixed(2)} घंटे अलग है`,
        details: { gap_hours: Number(gap.toFixed(2)) },
      });
    }
  }
  const fieldArea = Number(params.job.area_acres || 0);
  if (fieldArea > 0 && params.areaAcres > 0) {
    const pct = (Math.abs(params.areaAcres - fieldArea) / fieldArea) * 100;
    if (pct > Number(fpStore.settings.area_vs_field_tolerance_pct ?? 15)) {
      flags.push({
        code: 'AREA_VS_FIELD',
        severity: 'warn',
        message: `Reported ${params.areaAcres.toFixed(2)} ac differs ${pct.toFixed(1)}% from field record (${fieldArea.toFixed(2)} ac)`,
        message_hi: `दर्ज रकबा खेत के रिकॉर्ड से ${pct.toFixed(1)}% अलग है`,
      });
    }
  }
  if (params.gpsAreaAcres !== null && params.gpsAreaAcres > 0) {
    const gPct = (Math.abs(params.areaAcres - params.gpsAreaAcres) / params.gpsAreaAcres) * 100;
    if (gPct > Number(fpStore.settings.area_vs_gps_tolerance_pct ?? 15)) {
      flags.push({
        code: 'AREA_VS_GPS',
        severity: gPct > 30 ? 'critical' : 'warn',
        message: `Reported ${params.areaAcres.toFixed(2)} ac vs GPS trace ${params.gpsAreaAcres.toFixed(2)} ac (${gPct.toFixed(1)}% diff)`,
        message_hi: `दर्ज रकबा और GPS सीमा में ${gPct.toFixed(1)}% अंतर है`,
      });
    }
  }
  if (!params.gpsEnd) {
    flags.push({
      code: 'MISSING_GPS',
      severity: 'warn',
      message: 'No GPS coordinates captured at job completion',
      message_hi: 'कार्य समाप्ति पर GPS दर्ज नहीं किया गया',
    });
  } else {
    if (params.job.village_lat && params.job.village_lng) {
      const dist = haversineKm([params.gpsEnd.lat, params.gpsEnd.lng], [params.job.village_lat, params.job.village_lng]);
      const rad = Number(fpStore.settings.gps_radius_km ?? 3);
      if (dist > rad) {
        flags.push({
          code: 'GPS_OUTSIDE_FIELD',
          severity: dist > 6 ? 'critical' : 'warn',
          message: `Completion GPS is ${dist.toFixed(2)} km from field/village pin`,
          message_hi: `GPS स्थान खेत से ${dist.toFixed(2)} किमी दूर है`,
          details: { distance_km: Number(dist.toFixed(2)) },
        });
      }
    }
    if ((params.gpsEnd.accuracy_m ?? 0) > Number(fpStore.settings.gps_min_accuracy_m ?? 50)) {
      flags.push({
        code: 'GPS_LOW_ACCURACY',
        severity: 'warn',
        message: `GPS accuracy ${params.gpsEnd.accuracy_m}m exceeds threshold`,
        message_hi: 'GPS सटीकता कमजोर है',
      });
    }
  }
  return flags;
}

function buildRecord(params: {
  db: MockDb;
  job: Job;
  kind: string;
  actorId: string;
  actorRole: string;
  startMeter: number;
  endMeter: number;
  areaAcres: number;
  boundaryPoints?: Array<{ lat: number; lng: number }> | null;
  gpsStart?: { lat: number; lng: number; accuracy_m?: number } | null;
  gpsEnd?: { lat: number; lng: number; accuracy_m?: number } | null;
  evidenceIds: number[];
  notes?: string | null;
  reason?: string | null;
  clientRecordId?: string | null;
  clientRecordedAt?: string | null;
}): FieldProofRecord {
  const { job } = params;
  const prevRecs = fpStore.records.filter((r) => r.job_id === job.id).sort((a, b) => a.version - b.version);
  const prev = prevRecs[prevRecs.length - 1];
  const version = prev ? prev.version + 1 : 1;
  const prevHash = prev ? prev.hash : GENESIS_HASH;
  const recordedAt = new Date().toISOString();

  const evRows = fpStore.evidences.filter((e) => params.evidenceIds.includes(e.id));
  let gpsArea: number | null = null;
  if (params.boundaryPoints && params.boundaryPoints.length >= 4) {
    const poly = computePolygonAreaAcres(params.boundaryPoints);
    if (poly.valid) gpsArea = poly.acres;
  }

  const unbillableMins = job.downtimes
    .filter((d) => !d.billable)
    .reduce((acc, d) => acc + d.minutes, 0);
  const unbillableH = Number((unbillableMins / 60).toFixed(2));
  const meterH = Math.max(0, Number((params.endMeter - params.startMeter).toFixed(2)));
  const billableH = Math.max(0, Number((meterH - unbillableH).toFixed(2)));
  const distKm =
    params.gpsEnd && job.village_lat && job.village_lng
      ? Number(haversineKm([params.gpsEnd.lat, params.gpsEnd.lng], [job.village_lat, job.village_lng]).toFixed(2))
      : null;

  const flags = evaluateFlagsMock({
    job,
    startMeter: params.startMeter,
    endMeter: params.endMeter,
    areaAcres: params.areaAcres,
    gpsAreaAcres: gpsArea,
    gpsEnd: params.gpsEnd ?? null,
    evidences: evRows,
    clientAt: params.clientRecordedAt,
  });

  const derived = {
    meter_hours: meterH.toFixed(2),
    unbillable_downtime_hours: unbillableH.toFixed(2),
    billable_hours: billableH.toFixed(2),
    gps_area_acres: gpsArea,
    distance_to_field_km: distKm,
  };
  const contentPayload = {
    job_id: job.id,
    version,
    kind: params.kind,
    start_meter: params.startMeter.toFixed(2),
    end_meter: params.endMeter.toFixed(2),
    area_acres: params.areaAcres.toFixed(4),
    evidence_ids: [...params.evidenceIds].sort((a, b) => a - b),
    derived,
  };
  const contentHash = sha256Sync(canonicalJson(contentPayload));
  const hash = chainHashSync(prevHash, {
    job_id: job.id,
    version,
    kind: params.kind,
    recorded_at: recordedAt,
    content_hash: contentHash,
  });

  const rec: FieldProofRecord = {
    id: `rec-${job.id}-v${version}-${Date.now()}`,
    job_id: job.id,
    version,
    kind: params.kind,
    recorded_by: params.actorId,
    recorded_by_role: params.actorRole,
    recorded_at: recordedAt,
    client_recorded_at: params.clientRecordedAt ?? null,
    client_record_id: params.clientRecordId ?? null,
    start_meter: params.startMeter.toFixed(2),
    end_meter: params.endMeter.toFixed(2),
    area_acres: params.areaAcres.toFixed(4),
    boundary_points: params.boundaryPoints ?? null,
    gps_start: params.gpsStart ?? null,
    gps_end: params.gpsEnd ?? null,
    evidence_ids: params.evidenceIds,
    notes: params.notes ?? null,
    reason: params.reason ?? null,
    supersedes_id: prev?.id ?? null,
    flags,
    derived,
    content_hash: contentHash,
    prev_hash: prevHash,
    hash,
  };

  fpStore.records.push(rec);
  job.current_record_id = rec.id;
  job.record_hash = rec.hash;
  job.flags = flags;
  job.start_meter = rec.start_meter;
  job.end_meter = rec.end_meter;
  job.area_done_acres = rec.area_acres;
  job.billable_hours = billableH.toFixed(2);
  return rec;
}

function buildCalcForJob(job: Job, rec: FieldProofRecord | null, isPreview: boolean) {
  const startM = rec?.start_meter ?? job.start_meter ?? '0';
  const endM = rec?.end_meter ?? job.end_meter ?? '0';
  const area = rec?.area_acres ?? job.area_done_acres ?? job.area_acres ?? '1';
  const dtH = String(rec?.derived?.unbillable_downtime_hours ?? '0');
  const rate = job.rate ?? '1000.00';
  const calc = computeIndicativeBill({
    billingBasis: job.billing_basis ?? 'hour',
    startMeter: startM,
    endMeter: endM,
    areaAcres: area,
    rate,
    unbillableDowntimeHours: dtH,
  });
  return {
    lines: [
      {
        description: job.service_name,
        formula: calc.formula,
        inputs: {
          start_meter: String(startM),
          end_meter: String(endM),
          unbillable_downtime_hours: dtH,
          billable_hours: calc.qty,
          rate: String(rate),
        },
        amount: calc.total,
      },
    ],
    total: calc.total,
    is_preview: isPreview,
  };
}

function ensureSeeded(db: MockDb) {
  if (fpStore.seeded) return;
  fpStore.seeded = true;

  const farmer = db.farmers[0]!;
  const op = db.operators[0]!;
  const v = db.villages[0]!;
  const sharedHash = sha256Sync('duplicate-demo-photo');

  const specs: Array<{
    id: string;
    label: string;
    service_name: string;
    service_code: string;
    basis: 'hour' | 'acre';
    rate: string;
    startM: number;
    endM: number;
    area: number;
    status: Job['status'];
    downtimeMins?: number;
    dup?: boolean;
    meterGap?: boolean;
    boundary?: boolean;
    amend?: boolean;
    tamper?: boolean;
  }> = [
    {
      id: 'fp-job-01',
      label: 'Clean Verified',
      service_name: 'Tractor + Rotavator',
      service_code: 'tractor_rotavator',
      basis: 'hour',
      rate: '1000.00',
      startM: 1200,
      endM: 1203.5,
      area: 3.5,
      status: 'verified',
    },
    {
      id: 'fp-job-02',
      label: 'Stuck Downtime',
      service_name: 'Tractor + Rotavator',
      service_code: 'tractor_rotavator',
      basis: 'hour',
      rate: '1000.00',
      startM: 1250,
      endM: 1254.4,
      area: 4.0,
      status: 'verified',
      downtimeMins: 30,
    },
    {
      id: 'fp-job-03',
      label: 'Seed Drill Acres',
      service_name: 'Seed Drill',
      service_code: 'seed_drill',
      basis: 'acre',
      rate: '900.00',
      startM: 210,
      endM: 214,
      area: 8.5,
      status: 'completed',
    },
    {
      id: 'fp-job-04',
      label: 'GPS Boundary Trace',
      service_name: 'Tractor + Rotavator',
      service_code: 'tractor_rotavator',
      basis: 'hour',
      rate: '1000.00',
      startM: 310,
      endM: 312.5,
      area: 2.2,
      status: 'completed',
      boundary: true,
    },
    {
      id: 'fp-job-05',
      label: 'Meter Gap Warning',
      service_name: 'Tractor + Rotavator',
      service_code: 'tractor_rotavator',
      basis: 'hour',
      rate: '1000.00',
      startM: 320,
      endM: 322,
      area: 2.0,
      status: 'completed',
      meterGap: true,
    },
    {
      id: 'fp-job-06',
      label: 'Duplicate Photo Orig',
      service_name: 'Seed Drill',
      service_code: 'seed_drill',
      basis: 'acre',
      rate: '900.00',
      startM: 400,
      endM: 403,
      area: 5.0,
      status: 'verified',
      dup: true,
    },
    {
      id: 'fp-job-07',
      label: 'Duplicate Photo Review',
      service_name: 'Seed Drill',
      service_code: 'seed_drill',
      basis: 'acre',
      rate: '900.00',
      startM: 403,
      endM: 406,
      area: 5.0,
      status: 'needs_review',
      dup: true,
    },
    {
      id: 'fp-job-08',
      label: 'Amended Stale Confirm',
      service_name: 'Tractor + Rotavator',
      service_code: 'tractor_rotavator',
      basis: 'hour',
      rate: '1000.00',
      startM: 500,
      endM: 502.5,
      area: 2.5,
      status: 'completed',
      amend: true,
    },
    {
      id: 'fp-job-09',
      label: 'Disputed by Farmer',
      service_name: 'Combine Harvester',
      service_code: 'combine_harvester',
      basis: 'acre',
      rate: '2000.00',
      startM: 600,
      endM: 604,
      area: 10.0,
      status: 'disputed',
    },
    {
      id: 'fp-job-10',
      label: 'Tampered Chain Demo',
      service_name: 'Tractor + Rotavator',
      service_code: 'tractor_rotavator',
      basis: 'hour',
      rate: '1000.00',
      startM: 700,
      endM: 702,
      area: 2.0,
      status: 'completed',
      tamper: true,
    },
  ];

  specs.forEach((sp, idx) => {
    const existing = db.jobs.find((j) => j.id === sp.id);
    const job: Job = existing ?? {
      id: sp.id,
      booking_id: `fp-bk-${idx + 1}`,
      farmer_id: farmer.id,
      farmer_name: farmer.name,
      farmer_phone: farmer.phone,
      village_id: v.id,
      village_name: v.name,
      village_lat: Number(v.lat),
      village_lng: Number(v.lng),
      field_name: `खेत ${sp.label}`,
      area_acres: sp.area.toFixed(4),
      service_id: `svc-${sp.service_code}`,
      service_code: sp.service_code,
      service_name: sp.service_name,
      rate: sp.rate,
      billing_basis: sp.basis,
      operator_id: op.id,
      operator_name: op.name,
      machine_ids: [db.machines[0]!.id],
      machine_codes: [db.machines[0]!.code],
      status: sp.status,
      last_known_meter: sp.meterGap ? String(sp.startM - 5.5) : String(sp.startM),
      downtimes: sp.downtimeMins
        ? [
            {
              id: `dt-${sp.id}`,
              job_id: sp.id,
              minutes: sp.downtimeMins,
              reason: 'stuck',
              note: 'Muddy patch',
              billable: false,
              created_at: new Date().toISOString(),
            },
          ]
        : [],
      photos: [],
      dispute_reason: sp.status === 'disputed' ? 'Corners left uncut near bund' : null,
    };
    if (!existing) db.jobs.unshift(job);

    const evId = ++fpStore.nextEvidenceId;
    const dupOrig = sp.dup && idx > 5 ? fpStore.evidences.find((e) => e.sha256 === sharedHash) : undefined;
    const url = makeSvgPlaceholderDataUrl(`${sp.label} #${evId}`, sp.dup ? '#8b3a2e' : '#2d5e3a');
    const evRow = {
      id: evId,
      job_id: job.id,
      category: 'field_after',
      sha256: sp.dup ? sharedHash : sha256Sync(`photo-${sp.id}-${evId}`),
      size_bytes: 28412,
      mime: 'image/svg+xml',
      url,
      uploaded_at: new Date().toISOString(),
      duplicate_of_evidence_id: dupOrig?.id ?? null,
      duplicate_of_job_id: dupOrig?.job_id ?? null,
    };
    fpStore.evidences.push(evRow);
    job.photos.push({ id: String(evId), url, caption: 'field_after', uploaded_at: evRow.uploaded_at });

    appendMockEvent(job.id, 'job_started', op.id, 'operator', { start_meter: sp.startM.toFixed(2) });
    appendMockEvent(job.id, 'evidence_added', op.id, 'operator', { evidence_id: evId, sha256: evRow.sha256 });

    const polyPts = sp.boundary
      ? [
          { lat: Number(v.lat) - 0.0005, lng: Number(v.lng) - 0.0005 },
          { lat: Number(v.lat) - 0.0005, lng: Number(v.lng) + 0.0006 },
          { lat: Number(v.lat) + 0.0006, lng: Number(v.lng) + 0.0006 },
          { lat: Number(v.lat) + 0.0006, lng: Number(v.lng) - 0.0005 },
        ]
      : null;

    const r1 = buildRecord({
      db,
      job,
      kind: 'completion',
      actorId: op.id,
      actorRole: 'operator',
      startMeter: sp.startM,
      endMeter: sp.endM,
      areaAcres: sp.area,
      boundaryPoints: polyPts,
      gpsStart: { lat: Number(v.lat), lng: Number(v.lng), accuracy_m: 8 },
      gpsEnd: { lat: Number(v.lat), lng: Number(v.lng), accuracy_m: 9 },
      evidenceIds: [evId],
      clientRecordId: `seed-rec-${sp.id}`,
    });
    appendMockEvent(job.id, 'record_submitted', op.id, 'operator', { record_hash: r1.hash }, { recordId: r1.id });

    if (sp.amend) {
      appendMockEvent(job.id, 'farmer_confirmed', farmer.id, 'farmer', { accept: true, record_hash: r1.hash }, { recordId: r1.id });
      const r2 = buildRecord({
        db,
        job,
        kind: 'amendment',
        actorId: op.id,
        actorRole: 'operator',
        startMeter: sp.startM,
        endMeter: sp.endM + 0.4,
        areaAcres: sp.area,
        gpsStart: r1.gps_start,
        gpsEnd: r1.gps_end,
        evidenceIds: [evId],
        reason: 'Operator corrected tenths digit after checking meter photo',
      });
      appendMockEvent(job.id, 'record_amended', op.id, 'operator', { version: 2, record_hash: r2.hash }, { recordId: r2.id });
    }

    if (sp.status === 'verified') {
      appendMockEvent(job.id, 'farmer_confirmed', farmer.id, 'farmer', { accept: true, record_hash: r1.hash }, { recordId: r1.id });
      const calc = buildCalcForJob(job, r1, false);
      const invId = `fp-inv-${idx + 1}`;
      const inv: Invoice = {
        id: invId,
        invoice_number: `DH-2026-0090${idx + 1}`,
        farmer_id: farmer.id,
        farmer_name: farmer.name,
        farmer_phone: farmer.phone,
        village_id: v.id,
        village_name: v.name,
        job_id: job.id,
        status: 'issued',
        subtotal: calc.total,
        tax: '0.00',
        total: calc.total,
        paid_amount: '0.00',
        balance: calc.total,
        issued_at: new Date().toISOString(),
        note: 'Machine hire for farming: no GST',
        lines: calc.lines.map((l) => ({
          description: l.description,
          qty: calc.lines[0]!.inputs.billable_hours ?? sp.area.toFixed(2),
          unit: sp.basis,
          rate: sp.rate,
          amount: l.amount,
        })),
        fieldproof_record_id: r1.id,
        calc_breakdown: {
          basis: sp.basis,
          formula: calc.lines[0]!.formula,
          inputs: calc.lines[0]!.inputs,
          tax: '0.00',
          total: calc.total,
        },
      };
      db.invoices.unshift(inv);
      job.invoice_id = inv.id;
      job.invoice_number = inv.invoice_number;
      appendMockEvent(job.id, 'verified', farmer.id, 'farmer', { invoice_id: inv.id }, { recordId: r1.id });
    } else if (sp.status === 'disputed') {
      appendMockEvent(job.id, 'farmer_disputed', farmer.id, 'farmer', { accept: false, record_hash: r1.hash }, { recordId: r1.id });
    }

    if (sp.tamper) {
      const targetEv = fpStore.events.find((e) => e.job_id === job.id && e.seq === 2);
      if (targetEv) targetEv.payload = { ...targetEv.payload, tampered: true };
    }
  });

  // Compute initial daily anchor for today
  const leaves = db.jobs
    .filter((j) => fpStore.events.some((e) => e.job_id === j.id))
    .map((j) => {
      const evs = fpStore.events.filter((e) => e.job_id === j.id).sort((a, b) => a.seq - b.seq);
      const last = evs[evs.length - 1]!;
      return { job_id: j.id, seq: last.seq, head_hash: last.hash };
    });
  const tree = buildMerkleTreeSync(leaves.map((l) => l.head_hash));
  fpStore.anchors.push({
    date: todayIST(),
    merkle_root: tree.root,
    leaf_count: leaves.length,
    leaves,
    computed_at: new Date().toISOString(),
    notified_at: new Date().toISOString(),
  });
}

export function createFieldProofHandlers(db: MockDb) {
  ensureSeeded(db);

  return [
    http.post(api('/fieldproof/evidence'), async ({ request }) => {
      ensureSeeded(db);
      const fd = await request.formData();
      const jobId = String(fd.get('job_id') ?? '');
      const category = String(fd.get('category') ?? 'field_after');
      const file = fd.get('file') as File | null;
      const clientSha = fd.get('client_sha256') ? String(fd.get('client_sha256')) : null;
      const job = db.jobs.find((j) => j.id === jobId);
      if (!job) {
        return HttpResponse.json({ error: { code: 'NOT_FOUND', message: 'Job not found', details: null } }, { status: 404 });
      }
      const bytes = file ? new Uint8Array(await file.arrayBuffer()) : new Uint8Array([1, 2, 3]);
      const sha = sha256Sync(bytes);
      if (clientSha && clientSha.toLowerCase() !== sha) {
        return HttpResponse.json(
          { error: { code: 'HASH_MISMATCH', message: 'Client SHA-256 differs from uploaded bytes', details: null } },
          { status: 422 },
        );
      }
      const dup = fpStore.evidences.find((e) => e.sha256 === sha && e.job_id !== jobId);
      const id = ++fpStore.nextEvidenceId;
      const url = makeSvgPlaceholderDataUrl(`${category} #${id}`);
      const row: EvidenceUploadResponse = {
        id,
        job_id: jobId,
        category,
        sha256: sha,
        size_bytes: bytes.length,
        mime: file?.type || 'image/jpeg',
        url,
        gps_lat: fd.get('lat') ? String(fd.get('lat')) : null,
        gps_lng: fd.get('lng') ? String(fd.get('lng')) : null,
        gps_accuracy_m: fd.get('accuracy_m') ? String(fd.get('accuracy_m')) : null,
        captured_at_client: fd.get('captured_at') ? String(fd.get('captured_at')) : null,
        uploaded_at: new Date().toISOString(),
        duplicate_of_evidence_id: dup?.id ?? null,
        duplicate_of_job_id: dup?.job_id ?? null,
      };
      fpStore.evidences.push(row);
      job.photos.push({ id: String(id), url, caption: category, uploaded_at: row.uploaded_at });
      appendMockEvent(jobId, 'evidence_added', 'op-1', 'operator', { evidence_id: id, category, sha256: sha });
      return HttpResponse.json(row, { status: 201 });
    }),

    http.post(api('/jobs/:id/start'), async ({ params, request }) => {
      ensureSeeded(db);
      const job = db.jobs.find((j) => j.id === params.id);
      if (!job) {
        return HttpResponse.json({ error: { code: 'NOT_FOUND', message: 'Job not found', details: null } }, { status: 404 });
      }
      const body = (await request.json()) as {
        start_meter: number;
        gps?: Record<string, unknown>;
        client_at?: string;
        client_event_id?: string;
      };
      job.status = 'started';
      job.start_meter = Number(body.start_meter).toFixed(2);
      job.started_at = new Date().toISOString();
      appendMockEvent(job.id, 'job_started', job.operator_id ?? 'op-1', 'operator', body, {
        clientAt: body.client_at,
      });
      return HttpResponse.json(job);
    }),

    http.post(api('/jobs/:id/complete'), async ({ params, request }) => {
      ensureSeeded(db);
      const job = db.jobs.find((j) => j.id === params.id);
      if (!job) {
        return HttpResponse.json({ error: { code: 'NOT_FOUND', message: 'Job not found', details: null } }, { status: 404 });
      }
      const body = (await request.json()) as {
        end_meter: number;
        area_done_acres: number;
        gps_end?: { lat: number; lng: number; accuracy_m?: number };
        boundary_points?: Array<{ lat: number; lng: number }>;
        evidence_ids?: number[];
        notes?: string;
        client_record_id?: string;
        client_at?: string;
      };
      if (body.client_record_id) {
        const dup = fpStore.records.find(
          (r) => r.job_id === job.id && r.client_record_id === body.client_record_id,
        );
        if (dup) {
          return HttpResponse.json({ ...job, calc: buildCalcForJob(job, dup, true) });
        }
      }
      const evIds =
        body.evidence_ids ??
        fpStore.evidences.filter((e) => e.job_id === job.id).map((e) => e.id);
      const cats = new Set(
        fpStore.evidences.filter((e) => evIds.includes(e.id)).map((e) => e.category),
      );
      if (!cats.has('field_after') && job.photos.length === 0) {
        return HttpResponse.json(
          { error: { code: 'MISSING_REQUIRED_PHOTO', message: 'Missing required photo: field_after', details: null } },
          { status: 422 },
        );
      }
      const rec = buildRecord({
        db,
        job,
        kind: 'completion',
        actorId: job.operator_id ?? 'op-1',
        actorRole: 'operator',
        startMeter: Number(job.start_meter ?? 100),
        endMeter: Number(body.end_meter),
        areaAcres: Number(body.area_done_acres),
        boundaryPoints: body.boundary_points ?? null,
        gpsEnd: body.gps_end ?? null,
        evidenceIds: evIds,
        notes: body.notes ?? null,
        clientRecordId: body.client_record_id ?? null,
        clientRecordedAt: body.client_at ?? null,
      });
      job.status = 'completed';
      job.completed_at = new Date().toISOString();
      appendMockEvent(job.id, 'record_submitted', job.operator_id ?? 'op-1', 'operator', { record_hash: rec.hash }, {
        recordId: rec.id,
        clientAt: body.client_at,
      });
      return HttpResponse.json({ ...job, calc: buildCalcForJob(job, rec, true) });
    }),

    http.post(api('/fieldproof/jobs/:id/amend'), async ({ params, request }) => {
      ensureSeeded(db);
      const job = db.jobs.find((j) => j.id === params.id);
      if (!job) {
        return HttpResponse.json({ error: { code: 'NOT_FOUND', message: 'Job not found', details: null } }, { status: 404 });
      }
      const body = (await request.json()) as {
        fields: { start_meter?: number; end_meter?: number; area_acres?: number; notes?: string };
        reason: string;
        client_record_id?: string;
      };
      const prevs = fpStore.records.filter((r) => r.job_id === job.id).sort((a, b) => a.version - b.version);
      const prev = prevs[prevs.length - 1];
      const rec = buildRecord({
        db,
        job,
        kind: 'amendment',
        actorId: job.operator_id ?? 'op-1',
        actorRole: 'operator',
        startMeter: Number(body.fields.start_meter ?? prev?.start_meter ?? job.start_meter ?? 100),
        endMeter: Number(body.fields.end_meter ?? prev?.end_meter ?? job.end_meter ?? 102),
        areaAcres: Number(body.fields.area_acres ?? prev?.area_acres ?? job.area_acres ?? 1),
        boundaryPoints: prev?.boundary_points ?? null,
        gpsStart: prev?.gps_start ?? null,
        gpsEnd: prev?.gps_end ?? null,
        evidenceIds: prev?.evidence_ids ?? [],
        notes: body.fields.notes ?? prev?.notes ?? null,
        reason: body.reason,
        clientRecordId: body.client_record_id ?? null,
      });
      job.status = 'completed';
      appendMockEvent(job.id, 'record_amended', job.operator_id ?? 'op-1', 'operator', {
        version: rec.version,
        reason: body.reason,
        record_hash: rec.hash,
      }, { recordId: rec.id });
      return HttpResponse.json(rec);
    }),

    http.post(api('/jobs/:id/confirm'), async ({ params, request }) => {
      ensureSeeded(db);
      const job = db.jobs.find((j) => j.id === params.id);
      if (!job) {
        return HttpResponse.json({ error: { code: 'NOT_FOUND', message: 'Job not found', details: null } }, { status: 404 });
      }
      const body = (await request.json()) as { accept: boolean; farmer_note?: string; record_hash?: string };
      const recs = fpStore.records.filter((r) => r.job_id === job.id).sort((a, b) => a.version - b.version);
      const head = recs[recs.length - 1] ?? null;
      if (body.record_hash && head && body.record_hash !== head.hash) {
        return HttpResponse.json(
          { error: { code: 'STALE_RECORD', message: 'Record was updated; please review latest version', details: null } },
          { status: 409 },
        );
      }
      if (!body.accept) {
        job.status = 'disputed';
        job.dispute_reason = body.farmer_note ?? 'Disputed';
        appendMockEvent(job.id, 'farmer_disputed', job.farmer_id, 'farmer', { record_hash: head?.hash, note: body.farmer_note });
        return HttpResponse.json({ job });
      }
      appendMockEvent(job.id, 'farmer_confirmed', job.farmer_id, 'farmer', { record_hash: head?.hash, note: body.farmer_note });
      const hasCritical = (head?.flags ?? []).some((f) => f.severity === 'critical');
      if (hasCritical) {
        job.status = 'needs_review';
        return HttpResponse.json({ job });
      }
      job.status = 'verified';
      const calc = buildCalcForJob(job, head, false);
      const invId = `inv-${Date.now()}`;
      const invNum = `DH-2026-${String(db.invoices.length + 101).padStart(6, '0')}`;
      db.invoices.unshift({
        id: invId,
        invoice_number: invNum,
        farmer_id: job.farmer_id,
        farmer_name: job.farmer_name,
        farmer_phone: job.farmer_phone,
        village_id: job.village_id,
        village_name: job.village_name,
        job_id: job.id,
        status: 'issued',
        subtotal: calc.total,
        tax: '0.00',
        total: calc.total,
        paid_amount: '0.00',
        balance: calc.total,
        issued_at: new Date().toISOString(),
        note: 'Machine hire for farming: no GST',
        lines: calc.lines.map((l) => ({
          description: l.description,
          qty: l.inputs.billable_hours ?? job.area_acres,
          unit: job.billing_basis ?? 'hour',
          rate: job.rate ?? '1000.00',
          amount: l.amount,
        })),
        fieldproof_record_id: head?.id ?? null,
        calc_breakdown: {
          basis: job.billing_basis,
          formula: calc.lines[0]?.formula,
          inputs: calc.lines[0]?.inputs,
          tax: '0.00',
          total: calc.total,
        },
      });
      job.invoice_id = invId;
      job.invoice_number = invNum;
      appendMockEvent(job.id, 'verified', job.farmer_id, 'farmer', { invoice_id: invId }, { recordId: head?.id });
      return HttpResponse.json({ job, invoice_id: invId, invoice_number: invNum });
    }),

    http.post(api('/fieldproof/records/:id/review'), async ({ params, request }) => {
      ensureSeeded(db);
      const rec = fpStore.records.find((r) => r.id === params.id);
      if (!rec) {
        return HttpResponse.json({ error: { code: 'NOT_FOUND', message: 'Record not found', details: null } }, { status: 404 });
      }
      const job = db.jobs.find((j) => j.id === rec.job_id)!;
      const body = (await request.json()) as {
        decision: 'approve' | 'adjust' | 'reject';
        adjusted?: { area_acres?: number; end_meter?: number };
        reason: string;
      };
      const newRec = buildRecord({
        db,
        job,
        kind: 'staff_review',
        actorId: 'usr-owner',
        actorRole: 'owner',
        startMeter: Number(rec.start_meter),
        endMeter: Number(body.adjusted?.end_meter ?? rec.end_meter),
        areaAcres: Number(body.adjusted?.area_acres ?? rec.area_acres),
        boundaryPoints: rec.boundary_points ?? null,
        gpsStart: rec.gps_start ?? null,
        gpsEnd: rec.gps_end ?? null,
        evidenceIds: rec.evidence_ids,
        reason: `${body.decision}: ${body.reason}`,
      });
      appendMockEvent(job.id, 'staff_reviewed', 'usr-owner', 'owner', body, { recordId: newRec.id });
      if (body.decision === 'reject') {
        job.status = 'completed';
        return HttpResponse.json({ job });
      }
      job.status = 'verified';
      const calc = buildCalcForJob(job, newRec, false);
      const invId = `inv-rev-${Date.now()}`;
      const invNum = `DH-2026-${String(db.invoices.length + 201).padStart(6, '0')}`;
      db.invoices.unshift({
        id: invId,
        invoice_number: invNum,
        farmer_id: job.farmer_id,
        farmer_name: job.farmer_name,
        village_id: job.village_id,
        village_name: job.village_name,
        job_id: job.id,
        status: 'issued',
        subtotal: calc.total,
        tax: '0.00',
        total: calc.total,
        paid_amount: '0.00',
        balance: calc.total,
        issued_at: new Date().toISOString(),
        note: 'Machine hire for farming: no GST',
        lines: calc.lines.map((l) => ({
          description: l.description,
          qty: l.inputs.billable_hours ?? newRec.area_acres,
          unit: job.billing_basis ?? 'hour',
          rate: job.rate ?? '1000.00',
          amount: l.amount,
        })),
        fieldproof_record_id: newRec.id,
        calc_breakdown: {
          basis: job.billing_basis,
          formula: calc.lines[0]?.formula,
          inputs: calc.lines[0]?.inputs,
          tax: '0.00',
          total: calc.total,
        },
      });
      job.invoice_id = invId;
      job.invoice_number = invNum;
      return HttpResponse.json({ job, invoice_id: invId, invoice_number: invNum });
    }),

    http.get(api('/fieldproof/jobs/:id'), ({ params }) => {
      ensureSeeded(db);
      const job = db.jobs.find((j) => j.id === params.id);
      if (!job) {
        return HttpResponse.json({ error: { code: 'NOT_FOUND', message: 'Job not found', details: null } }, { status: 404 });
      }
      const recs = fpStore.records.filter((r) => r.job_id === job.id).sort((a, b) => a.version - b.version);
      const cur = recs[recs.length - 1] ?? null;
      const evs = fpStore.events.filter((e) => e.job_id === job.id).sort((a, b) => a.seq - b.seq);
      const lastConf = [...evs].reverse().find((e) => e.event_type === 'farmer_confirmed' || e.event_type === 'farmer_disputed');
      const boundHash = (lastConf?.payload?.record_hash as string | undefined) ?? null;
      const confState = !lastConf ? 'none' : cur && boundHash === cur.hash ? 'current' : 'stale';
      const inv = db.invoices.find((i) => i.job_id === job.id && i.status !== 'void') ?? null;

      return HttpResponse.json({
        job,
        current_record: cur,
        versions: recs.map((r) => ({
          id: r.id,
          version: r.version,
          kind: r.kind,
          recorded_by_role: r.recorded_by_role,
          recorded_at: r.recorded_at,
          hash: r.hash,
          flag_count: r.flags.length,
          has_critical_flag: r.flags.some((f) => f.severity === 'critical'),
        })),
        verification: {
          status:
            job.status === 'verified'
              ? 'verified'
              : job.status === 'needs_review'
                ? 'needs_review'
                : job.status === 'disputed'
                  ? 'disputed'
                  : job.status === 'completed'
                    ? 'awaiting_farmer'
                    : 'pending',
          verified_hours: job.billable_hours,
          verified_acres: job.verified_area_acres ?? job.area_done_acres,
          verified_at: job.status === 'verified' ? job.completed_at ?? new Date().toISOString() : null,
          basis: job.billing_basis ?? 'hour',
        },
        confirmation: { state: confState, at: lastConf?.at ?? null, bound_hash: boundHash },
        chain: verifyJobChainMock(job.id),
        invoice: inv ? { id: inv.id, number: inv.invoice_number, total: inv.total } : null,
        calc: buildCalcForJob(job, cur, !inv),
        evidence_files: fpStore.evidences.filter((e) => e.job_id === job.id),
      });
    }),

    http.get(api('/fieldproof/jobs/:id/timeline'), ({ params }) => {
      ensureSeeded(db);
      return HttpResponse.json(
        fpStore.events.filter((e) => e.job_id === params.id).sort((a, b) => a.seq - b.seq),
      );
    }),

    http.get(api('/fieldproof/jobs/:id/verify-chain'), ({ params }) => {
      ensureSeeded(db);
      return HttpResponse.json(verifyJobChainMock(String(params.id)));
    }),

    http.get(api('/fieldproof/jobs/:id/diff'), ({ params, request }) => {
      ensureSeeded(db);
      const url = new URL(request.url);
      const fromV = Number(url.searchParams.get('from') ?? 1);
      const toV = Number(url.searchParams.get('to') ?? 2);
      const recs = fpStore.records.filter((r) => r.job_id === params.id);
      const r1 = recs.find((r) => r.version === fromV);
      const r2 = recs.find((r) => r.version === toV);
      const changes: Record<string, { old: unknown; new: unknown }> = {};
      if (r1 && r2) {
        for (const k of ['start_meter', 'end_meter', 'area_acres', 'notes', 'reason'] as const) {
          if (JSON.stringify(r1[k]) !== JSON.stringify(r2[k])) {
            changes[k] = { old: r1[k], new: r2[k] };
          }
        }
      }
      return HttpResponse.json({ job_id: params.id, from_version: fromV, to_version: toV, changes });
    }),

    http.get(api('/fieldproof/jobs/:id/evidence-pack'), ({ params }) => {
      ensureSeeded(db);
      const recs = fpStore.records.filter((r) => r.job_id === params.id);
      const evs = fpStore.evidences.filter((e) => e.job_id === params.id);
      const timeline = fpStore.events.filter((e) => e.job_id === params.id);
      return HttpResponse.json({
        job_id: params.id,
        records: recs,
        evidence_files: evs,
        timeline,
        chain: verifyJobChainMock(String(params.id)),
      });
    }),

    http.get(api('/fieldproof/jobs/:id/proof'), ({ params }) => {
      ensureSeeded(db);
      const anc = fpStore.anchors[fpStore.anchors.length - 1];
      if (!anc) {
        return HttpResponse.json({ error: { code: 'NOT_FOUND', message: 'No anchor found', details: null } }, { status: 404 });
      }
      const idx = anc.leaves.findIndex((l) => l.job_id === params.id);
      const targetIdx = idx >= 0 ? idx : 0;
      const tree = buildMerkleTreeSync(anc.leaves.map((l) => l.head_hash));
      const leafHash = anc.leaves[targetIdx]?.head_hash ?? GENESIS_HASH;
      const proof = tree.proof(targetIdx);
      return HttpResponse.json({
        date: anc.date,
        job_id: params.id,
        leaf_hash: leafHash,
        merkle_root: anc.merkle_root,
        proof,
        valid: verifyMerkleProofSync(leafHash, proof, anc.merkle_root),
      });
    }),

    http.get(api('/fieldproof/review-queue'), () => {
      ensureSeeded(db);
      const items = db.jobs
        .filter((j) => j.status === 'needs_review' || j.status === 'disputed')
        .map((j) => {
          const recs = fpStore.records.filter((r) => r.job_id === j.id).sort((a, b) => a.version - b.version);
          const cur = recs[recs.length - 1];
          const calc = buildCalcForJob(j, cur ?? null, true);
          return {
            job_id: j.id,
            booking_id: j.booking_id,
            status: j.status,
            record_id: cur?.id ?? null,
            record_version: cur?.version ?? null,
            farmer_name: j.farmer_name,
            service_name: j.service_name,
            village_name: j.village_name,
            flags: cur?.flags ?? [],
            updated_at: j.completed_at ?? new Date().toISOString(),
            amount_at_stake: calc.total,
          };
        });
      return HttpResponse.json({ items, total: items.length });
    }),

    http.get(api('/fieldproof/stats'), () => {
      ensureSeeded(db);
      const flaggedByCode: Record<string, number> = {};
      for (const r of fpStore.records) {
        for (const f of r.flags) {
          flaggedByCode[f.code] = (flaggedByCode[f.code] ?? 0) + 1;
        }
      }
      const chainIds = [...new Set(fpStore.events.map((e) => e.job_id))];
      const valid = chainIds.filter((jid) => verifyJobChainMock(jid).valid).length;
      return HttpResponse.json({
        chains_checked: chainIds.length,
        chains_valid: valid,
        flagged_by_code: flaggedByCode,
        review_queue_size: db.jobs.filter((j) => j.status === 'needs_review' || j.status === 'disputed').length,
        jobs_verified_7d: db.jobs.filter((j) => j.status === 'verified').length,
      });
    }),

    http.get(api('/fieldproof/anchors'), () => {
      ensureSeeded(db);
      return HttpResponse.json(fpStore.anchors[fpStore.anchors.length - 1]);
    }),

    http.post(api('/fieldproof/anchors/:date/compute'), ({ params }) => {
      ensureSeeded(db);
      const d = String(params.date);
      const existing = fpStore.anchors.find((a) => a.date === d);
      if (existing) return HttpResponse.json(existing);
      const leaves = [...new Set(fpStore.events.map((e) => e.job_id))].map((jid) => {
        const last = fpStore.events.filter((e) => e.job_id === jid).sort((a, b) => a.seq - b.seq).pop()!;
        return { job_id: jid, seq: last.seq, head_hash: last.hash };
      });
      const tree = buildMerkleTreeSync(leaves.map((l) => l.head_hash));
      const anc: FieldProofAnchor = {
        date: d,
        merkle_root: tree.root,
        leaf_count: leaves.length,
        leaves,
        computed_at: new Date().toISOString(),
        notified_at: new Date().toISOString(),
      };
      fpStore.anchors.push(anc);
      return HttpResponse.json(anc);
    }),

    http.get(api('/fieldproof/verify-anchor'), ({ request }) => {
      ensureSeeded(db);
      const d = new URL(request.url).searchParams.get('date') || todayIST();
      const anc = fpStore.anchors.find((a) => a.date === d) ?? fpStore.anchors[fpStore.anchors.length - 1]!;
      const tree = buildMerkleTreeSync(anc.leaves.map((l) => l.head_hash));
      return HttpResponse.json({
        date: anc.date,
        stored_root: anc.merkle_root,
        recomputed_root: tree.root,
        valid: tree.root === anc.merkle_root,
        leaf_count: anc.leaf_count,
      });
    }),

    http.get(api('/fieldproof/settings'), () => HttpResponse.json(fpStore.settings)),

    http.put(api('/fieldproof/settings'), async ({ request }) => {
      const body = (await request.json()) as { values: Record<string, unknown> };
      fpStore.settings = { ...fpStore.settings, ...(body.values ?? {}) };
      return HttpResponse.json(fpStore.settings);
    }),

    http.post(api('/dev/demo/tamper'), () => {
      ensureSeeded(db);
      const tampered = fpStore.events.find((e) => e.job_id === 'fp-job-10' && e.seq === 2);
      if (tampered) tampered.payload = { ...tampered.payload, tampered: true };
      return HttpResponse.json({ job_id: 'fp-job-10', tampered_seq: 2, broken_at_seq: 2 });
    }),
  ];
}
