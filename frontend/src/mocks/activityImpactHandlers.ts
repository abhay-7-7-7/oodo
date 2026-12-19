import { http, HttpResponse } from 'msw';
import { API_BASE_URL } from '@/lib/api/client';
import type {
  ActivityEventItem,
  BookingImpactResponse,
  FastForwardJobResponse,
  HealthResponse,
} from '@/lib/api/types';
import { mulMoney } from '@/lib/money';
import { todayIST } from '@/lib/dates';
import { computeRoute, travelMinutesBetween } from './geoGraph';
import type { MockDb } from './seedData';

const api = (path: string) => `${API_BASE_URL}${path.startsWith('/') ? path : `/${path}`}`;

export interface MockActivityStore {
  seq: number;
  events: ActivityEventItem[];
}

export function createInitialActivityStore(db: MockDb): MockActivityStore {
  const now = Date.now();
  const sampleBooking = db.bookings[0];
  const sampleMachine = db.machines[0];
  const initial: ActivityEventItem[] = [
    {
      id: 103,
      at: new Date(now - 3 * 60_000).toISOString(),
      module: 'bookings',
      actor_id: 'user-owner',
      actor_name: 'Anita Sharma',
      title_en: `New booking: ${sampleBooking?.farmer_name ?? 'Ramesh Patel'}`,
      title_hi: `नई बुकिंग: ${sampleBooking?.farmer_name ?? 'रमेश पटेल'}`,
      detail_en: `${sampleBooking?.service_name ?? 'Seed Drill'} at ${sampleBooking?.village_name ?? 'Depalpur'}`,
      detail_hi: `${sampleBooking?.village_name ?? 'देपालपुर'} में ${sampleBooking?.service_name ?? 'सीड ड्रिल'}`,
      entity_type: 'booking',
      entity_id: sampleBooking?.id ?? null,
      farmer_id: sampleBooking?.farmer_id ?? null,
      severity: 'info',
    },
    {
      id: 102,
      at: new Date(now - 14 * 60_000).toISOString(),
      module: 'agripulse',
      actor_id: null,
      actor_name: 'AgriPulse Engine',
      title_en: 'Forecast warning: Depalpur approaching 100 mm',
      title_hi: 'पूर्वानुमान चेतावनी: देपालपुर 100 मिमी के करीब',
      detail_en: 'Monsoon Onset Day 4: 98.1 mm cumulative rainfall (simulated)',
      detail_hi: 'मानसून दिन 4: 98.1 मिमी कुल वर्षा (सिम्युलेटेड)',
      entity_type: 'agripulse',
      entity_id: null,
      farmer_id: null,
      severity: 'warning',
    },
    {
      id: 101,
      at: new Date(now - 32 * 60_000).toISOString(),
      module: 'georoute',
      actor_id: 'user-manager',
      actor_name: 'Anita Sharma',
      title_en: `Machine ${sampleMachine?.code ?? 'TR-01'} positioned at Rau`,
      title_hi: `मशीन ${sampleMachine?.code ?? 'TR-01'} राऊ पर तैनात`,
      detail_en: 'Dijkstra matrix updated for 7 Indore villages + Dharti Yard',
      detail_hi: '7 गाँवों और धरती यार्ड के लिए जियोरूट मैट्रिक्स अपडेट',
      entity_type: 'machine',
      entity_id: sampleMachine?.id ?? null,
      farmer_id: null,
      severity: 'info',
    },
  ];
  return { seq: 104, events: initial };
}

export function pushMockActivity(
  store: MockActivityStore,
  event: Omit<ActivityEventItem, 'id' | 'at'>,
): ActivityEventItem {
  const created: ActivityEventItem = {
    ...event,
    id: store.seq++,
    at: new Date().toISOString(),
  };
  store.events.unshift(created);
  if (store.events.length > 2000) {
    store.events.length = 2000;
  }
  return created;
}

export function createActivityAndImpactHandlers(
  db: MockDb,
  activityStore: MockActivityStore,
  resetAll: () => void,
) {
  return [
    http.get(api('/health'), () => {
      const payload: HealthResponse = {
        status: 'ok',
        database: 'ok',
        db_latency_ms: 4.2,
        alembic_head: '0010_demo_polish_activity_and_indexes',
        showcase_version: '2026.12.showcase.1',
        seeded_at: new Date().toISOString(),
        demo_tools: true,
      };
      return HttpResponse.json(payload);
    }),

    http.get(api('/activity'), ({ request }) => {
      const url = new URL(request.url);
      const sinceId = url.searchParams.get('since_id');
      const mod = url.searchParams.get('module');
      const limit = Math.max(1, Math.min(200, Number(url.searchParams.get('limit') || 50)));

      let rows = activityStore.events;
      if (mod) {
        rows = rows.filter((r) => r.module === mod);
      }
      if (sinceId !== null && sinceId !== '') {
        const sid = Number(sinceId);
        rows = rows.filter((r) => r.id > sid);
      }
      const sliced = rows.slice(0, limit);
      const nextSinceId =
        activityStore.events.length > 0 ? activityStore.events[0]!.id : 0;

      return HttpResponse.json({
        items: sliced,
        total: rows.length,
        next_since_id: nextSinceId,
      });
    }),

    http.get(api('/activity/farmer'), ({ request }) => {
      const url = new URL(request.url);
      const limit = Math.max(1, Math.min(200, Number(url.searchParams.get('limit') || 20)));
      const auth = request.headers.get('Authorization') ?? '';
      const farmerId = auth.includes('mock-farmer:') ? auth.split('mock-farmer:')[1]?.trim() : null;
      const filtered = activityStore.events.filter(
        (ev) => !farmerId || ev.farmer_id === farmerId || ev.module === 'agripulse',
      );
      const items = filtered.slice(0, limit).map((ev) => ({
        id: ev.id,
        at: ev.at,
        module: ev.module,
        title_en: ev.title_en,
        title_hi: ev.title_hi,
        detail_en: ev.detail_en,
        detail_hi: ev.detail_hi,
        entity_type: ev.entity_type,
        entity_id: ev.entity_id,
        severity: ev.severity,
      }));
      return HttpResponse.json({
        items,
        total: filtered.length,
        next_since_id: items[0]?.id ?? 0,
      });
    }),

    http.get(api('/bookings/:id/impact'), ({ params }) => {
      const b = db.bookings.find((x) => x.id === params.id);
      if (!b) {
        return HttpResponse.json(
          { error: { code: 'NOT_FOUND', message: 'Booking not found', details: null } },
          { status: 404 },
        );
      }
      const fld = db.fields.find((f) => f.id === b.field_id);
      const svc = db.services.find((s) => s.id === b.service_id);
      const pending = db.bookings.filter((x) => x.status === 'requested');
      const idx = Math.max(0, pending.findIndex((x) => x.id === b.id));
      const displaced = pending.slice(idx + 1, idx + 6).map((p, off) => ({
        booking_id: p.id,
        farmer_name: p.farmer_name ?? 'Farmer',
        village_name: p.village_name ?? 'Indore',
        old_rank: idx + off + 1,
        new_rank: idx + off + 2,
      }));

      const depotId = db.villages.find((v) => v.name.toLowerCase().includes('yard'))?.id ?? db.villages[0]!.id;
      const route = computeRoute(db, depotId, b.village_id ?? depotId, 'tractor');
      const nearestMachines = db.machines
        .filter((m) => m.status === 'available' && (m.type === 'tractor' || m.type === 'combine_harvester'))
        .slice(0, 3)
        .map((m) => {
          const vId = m.village_id ?? depotId;
          const vName = db.villages.find((x) => x.id === vId)?.name ?? 'Dharti Yard';
          const tMin = travelMinutesBetween(db, vId, b.village_id ?? depotId, m.type);
          return {
            machine_id: m.id,
            code: m.code,
            type: m.type,
            current_village_name: vName,
            travel_minutes: Number(tMin.toFixed(1)),
            feasible: true,
            earliest_feasible_start: `${b.requested_date || todayIST()}T09:00:00+05:30`,
          };
        })
        .sort((a, c) => a.travel_minutes - c.travel_minutes);

      const areaNum = Number(b.area_acres || 2.5);
      const rate = b.rate ?? svc?.rate ?? '900.00';
      const estAmt = b.estimated_amount ?? mulMoney(rate, areaNum.toFixed(2));
      const payload: BookingImpactResponse = {
        booking: {
          id: b.id,
          status: b.status,
          service_id: b.service_id,
          service_code: b.service_code ?? svc?.code ?? 'seed_drill',
          service_name: b.service_name ?? svc?.name ?? 'Seed Drill',
          farmer_id: b.farmer_id,
          farmer_name: b.farmer_name ?? 'Farmer',
          village_id: b.village_id ?? depotId,
          village_name: b.village_name ?? 'Indore',
          area_acres: String(b.area_acres),
          entered_value: String(fld?.entered_value ?? b.area_acres),
          entered_unit: fld?.entered_unit ?? 'acre',
          requested_date: b.requested_date,
          est_duration_minutes: b.est_duration_minutes || 90,
          est_amount: estAmt,
          is_estimate: true,
        },
        fairqueue: {
          in_queue: b.status === 'requested',
          rank: b.status === 'requested' ? idx + 1 : null,
          queue_size: pending.length,
          score: 0.784,
          factors: {
            U: { raw: 48, normalised: 0.74, weight: 0.3, contribution: 0.222 },
            W: { raw: 6, normalised: 0.52, weight: 0.25, contribution: 0.13 },
            F: { raw: 0, normalised: 1.0, weight: 0.2, contribution: 0.2 },
            G: { raw: 0, normalised: 0.0, weight: 0.15, contribution: 0.0 },
            D: { raw: 18, normalised: 0.85, weight: 0.1, contribution: 0.085 },
          },
          urgency_source: 'crop_window',
          flags: { at_risk: false, starvation_guard: false },
          displaced_count: displaced.length,
          displaced_top_5: displaced,
        },
        georoute: {
          nearest_machines: nearestMachines,
          depot_travel_minutes: Number(route.minutes.toFixed(1)),
          route: route as unknown as Record<string, unknown>,
        },
        agripulse: {
          data_source: 'simulated',
          village_status: 'warning',
          cumulative_mm: 98.1,
          threshold_mm: 100,
          expected_cross_date: todayIST(),
          before: { known_acres: 12.4, expected_additional_acres: 38.0, shortage_days: 1 },
          after: {
            known_acres: Number((12.4 + areaNum).toFixed(2)),
            expected_additional_acres: Number(Math.max(0, 38.0 - areaNum).toFixed(2)),
            shortage_days: areaNum > 3 ? 2 : 1,
          },
        },
        fieldproof: {
          billing_basis: svc?.billing_basis ?? 'acre',
          required_photo_categories: ['field_after'],
          required_evidence: ['field_after photo (SHA-256)', 'GPS start/end', 'Hour meter reading'],
        },
        billing: {
          lines: [
            {
              description: `${b.service_name ?? svc?.name ?? 'Service'} (${formatAreaSummary(fld, b)})`,
              formula: `${areaNum.toFixed(2)} ${svc?.billing_basis === 'hour' ? 'h' : 'ac'} × ₹${rate}`,
              qty: areaNum.toFixed(2),
              unit: svc?.billing_basis === 'hour' ? 'hr' : 'ac',
              rate: String(rate),
              amount: estAmt,
            },
          ],
          total: estAmt,
          tax: '0.00',
          group_rate_applied: Boolean(b.group_id),
          group_name: b.group_id ? 'Sanwer Kisan Samuh' : null,
          effective_rate: String(rate),
          is_estimate: true,
        },
        notifications: db.notifications
          .filter((n) => n.farmer_id === b.farmer_id)
          .slice(0, 3)
          .map((n) => ({ id: n.id, body: n.body, channel: n.channel, created_at: n.created_at })),
        timeline: activityStore.events
          .filter((ev) => ev.entity_id === b.id || ev.farmer_id === b.farmer_id)
          .slice(0, 6) as unknown as Record<string, unknown>[],
      };
      return HttpResponse.json(payload);
    }),

    http.post(api('/dev/demo/fast-forward-job'), async ({ request }) => {
      const body = (await request.json()) as {
        booking_id: string;
        outcome?: 'clean' | 'critical_flag' | 'disputed';
      };
      const outcome = body.outcome ?? 'clean';
      const bk = db.bookings.find((x) => x.id === body.booking_id) ?? db.bookings[0];
      if (!bk) {
        return HttpResponse.json(
          { error: { code: 'NOT_FOUND', message: 'Booking not found', details: null } },
          { status: 404 },
        );
      }
      bk.status = outcome === 'clean' ? 'verified' : 'completed';
      const jobId = bk.job_id ?? `job-ff-${Date.now()}`;
      bk.job_id = jobId;
      const invNum = outcome === 'clean' ? `DH-2026-${String(db.invoiceSeq++).padStart(6, '0')}` : null;
      if (invNum) {
        bk.invoice_id = `inv-ff-${Date.now()}`;
      }
      pushMockActivity(activityStore, {
        module: 'fieldproof',
        actor_id: 'user-owner',
        actor_name: 'Vikram Joshi',
        title_en: `Fast-forwarded job (${outcome}): ${bk.farmer_name ?? 'Farmer'}`,
        title_hi: `जॉब पूर्ण (${outcome}): ${bk.farmer_name ?? 'किसान'}`,
        detail_en: invNum ? `Verified & invoiced ${invNum}` : `Job marked ${outcome} for review`,
        detail_hi: invNum ? `सत्यापित व बिल ${invNum} बना` : `समीक्षा के लिए ${outcome} चिह्नित`,
        entity_type: 'booking',
        entity_id: bk.id,
        farmer_id: bk.farmer_id,
        severity: outcome === 'clean' ? 'success' : 'warning',
      });
      const resp: FastForwardJobResponse = {
        booking_id: bk.id,
        job_id: jobId,
        outcome,
        job_status: outcome === 'clean' ? 'verified' : outcome === 'disputed' ? 'disputed' : 'needs_review',
        invoice_id: bk.invoice_id ?? null,
        invoice_number: invNum,
        steps_performed: ['schedule', 'start', 'upload_evidence', 'complete', `confirm:${outcome}`],
        flags:
          outcome === 'critical_flag'
            ? [{ code: 'PHOTO_DUPLICATE', severity: 'critical', message: 'Duplicate photo hash detected' }]
            : [],
      };
      return HttpResponse.json(resp);
    }),

    http.post(api('/dev/demo/reset-showcase'), async ({ request }) => {
      const body = (await request.json()) as { confirm?: string };
      if (body.confirm !== 'RESET') {
        return HttpResponse.json(
          { error: { code: 'VALIDATION_ERROR', message: "Confirmation phrase must be exact 'RESET'", details: null } },
          { status: 422 },
        );
      }
      resetAll();
      return HttpResponse.json({
        status: 'ok',
        showcase_version: '2026.12.showcase.1',
        facts: { farmers: db.farmers.length, machines: db.machines.length },
      });
    }),
  ];
}

function formatAreaSummary(
  fld: { entered_value?: string | number; entered_unit?: string } | undefined,
  b: { area_acres: string | number },
): string {
  if (fld?.entered_unit === 'bigha') {
    return `${fld.entered_value} bigha = ${Number(b.area_acres).toFixed(2)} ac`;
  }
  return `${Number(b.area_acres).toFixed(2)} ac`;
}
