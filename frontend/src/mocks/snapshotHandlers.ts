import { http, HttpResponse } from 'msw';
import snapshot from './snapshot.json';

const API = 'http://localhost:8000/api/v1';
const api = (path: string) => `${API}${path}`;

type SnapshotMachine = {
  id: string;
  code: string;
  type: string;
  status: string;
  engine_hours: string;
  service_interval_hours: string;
  last_service_at_hours: string;
  current_village_id: string;
  current_village_name: string;
  location_note: string;
  location_updated_at: string;
};

type SnapshotVillage = {
  id: string;
  name: string;
  district: string;
  lat: number;
  lng: number;
  bigha_to_acre: string;
  is_depot: boolean;
};

type SnapshotRoad = {
  id: string;
  village_a_id: string;
  village_b_id: string;
  distance_km: number;
  road_type: string;
  condition_factor: number;
  note: string | null;
  base_minutes?: number;
  effective_minutes?: number;
  is_active: boolean;
};

const state = {
  graphVersion: snapshot.graph_version,
  rainMultiplier: 1.0,
  roadTypeFactors: {
    kachha: 1.5,
    village_road: 1.2,
    district_road: 1.0,
    state_highway: 0.8,
  } as Record<string, number>,
  machines: (snapshot.machines as SnapshotMachine[]).map((m) => ({ ...m })),
  villages: (snapshot.villages as SnapshotVillage[]).map((v) => ({ ...v })),
  roads: (snapshot.roads as SnapshotRoad[]).map((r) => ({ ...r })),
  bookings: snapshot.bookings.map((b) => ({ ...b })),
  fairqueueConfig: {
    id: 'fq-cfg-1',
    version: 1,
    weights: { U: 0.3, W: 0.25, F: 0.2, G: 0.15, D: 0.1 } as Record<string, number>,
    params: {
      l_max_hours: 168,
      w_max_hours: 72,
      g_min_size: 5,
      g_ref: 20,
      d_max_minutes: 180,
      starvation_hours: 96,
      max_overrides_per_day: 3,
    } as Record<string, number>,
    is_active: true,
    created_at: snapshot.generated_at,
    note: 'Default FairQueue config from snapshot',
  },
  overrides: [] as Array<{
    id: string;
    booking_id: string;
    action: string;
    reason: string;
    created_at: string;
    revoked_at: string | null;
  }>,
};

const villageById = (id: string) => state.villages.find((v) => v.id === id);

function buildGeoMeta() {
  const depot = state.villages.find((v) => v.is_depot) ?? null;
  const lats = state.villages.map((v) => v.lat);
  const lngs = state.villages.map((v) => v.lng);
  const bounds = {
    south: Math.min(...lats),
    west: Math.min(...lngs),
    north: Math.max(...lats),
    east: Math.max(...lngs),
  };
  return {
    depot: depot ? { id: depot.id, name: depot.name, lat: depot.lat, lng: depot.lng } : null,
    village_count: state.villages.filter((v) => !v.is_depot).length,
    graph_version: state.graphVersion,
    bounds,
    center: {
      lat: (bounds.south + bounds.north) / 2,
      lng: (bounds.west + bounds.east) / 2,
    },
    default_zoom: 10,
  };
}

function buildFleetResponse() {
  const by_village: Record<string, number> = {};
  const by_type: Record<string, number> = {};
  const by_location_kind: Record<string, number> = {
    in_inventory: 0,
    deployed: 0,
    on_job: 0,
    broken: 0,
    in_service: 0,
  };

  const items = state.machines.map((m) => {
    const v = villageById(m.current_village_id) ?? state.villages[0]!;
    const location_kind =
      m.status === 'broken'
        ? 'broken'
        : m.status === 'in_service'
          ? 'in_service'
          : v.is_depot
            ? 'in_inventory'
            : 'deployed';
    by_village[v.name] = (by_village[v.name] ?? 0) + 1;
    by_type[m.type] = (by_type[m.type] ?? 0) + 1;
    by_location_kind[location_kind] = (by_location_kind[location_kind] ?? 0) + 1;
    return {
      resource_type: 'machine' as const,
      resource_id: m.id,
      label: m.code,
      code: m.code,
      type: m.type,
      machine_type: m.type,
      status: m.status,
      location_kind,
      village_id: v.id,
      village_name: v.name,
      current_village_id: v.id,
      current_village_name: v.name,
      since: m.location_updated_at,
      current_job: null,
      next_job: null,
      geometry: { type: 'Point' as const, coordinates: [v.lng, v.lat] as [number, number] },
    };
  });

  return {
    items,
    summary: {
      total_machines: state.machines.length,
      total_operators: 0,
      by_village,
      by_type,
      by_location_kind,
    },
  };
}

type RainHookFn = (villageId: string, isDepot: boolean) => {
  today_mm: number;
  cumulative_mm: number;
  pct_of_threshold: number;
  status: string;
  data_source: string;
} | null;

type UrgencyHookFn = (bookingId: string, villageId: string, serviceId: string) => string;

let rainHook: RainHookFn | null = null;
let urgencyHook: UrgencyHookFn | null = null;

export function registerAgriPulseMockHooks(hooks: {
  rainHook: RainHookFn;
  urgencyHook: UrgencyHookFn;
}): void {
  rainHook = hooks.rainHook;
  urgencyHook = hooks.urgencyHook;
}

export const snapshotState = state;
export const snapshotData = snapshot;

export function matrixMinutes(fromId: string, toId: string): number {
  const i = snapshot.matrix_node_ids.indexOf(fromId);
  const j = snapshot.matrix_node_ids.indexOf(toId);
  if (i < 0 || j < 0) return 30;
  return Number(((snapshot.matrix[i]?.[j] ?? 30) * state.rainMultiplier).toFixed(2));
}

function buildFairQueueEntries() {
  const pending = state.bookings.filter((b) => b.status === 'requested');
  return pending.map((b, idx) => {
    const score = Number(Math.max(0.25, 0.88 - idx * 0.11).toFixed(4));
    const uSrc = urgencyHook ? urgencyHook(b.id, b.village_id, b.service_id) : 'crop_window';
    const uBoost = uSrc === 'rainfall_trigger' ? 0.95 : Number(Math.max(0.2, 0.9 - idx * 0.12).toFixed(2));
    const u = uBoost;
    const w = Number(Math.min(0.95, 0.35 + idx * 0.08).toFixed(2));
    const f = idx % 2 === 0 ? 1.0 : 0.5;
    const g = b.group_id ? 0.4 : 0.0;
    const d = 0.72;
    return {
      booking_id: b.id,
      rank: idx + 1,
      queue_size: pending.length,
      score,
      farmer_id: b.farmer_id,
      farmer_name: b.farmer_name,
      village_id: b.village_id,
      village_name: b.village_name,
      service_id: b.service_id,
      service_name: b.service_name,
      requested_date: b.requested_date,
      status: b.status,
      urgency_source: uSrc,
      factors: {
        U: { raw: 48 - idx * 6, normalised: u, weight: 0.3, contribution: Number((u * 0.3).toFixed(4)), source: uSrc },
        W: { raw: 18 + idx * 4, normalised: w, weight: 0.25, contribution: Number((w * 0.25).toFixed(4)) },
        F: { raw: idx % 2 === 0 ? 0 : 1, normalised: f, weight: 0.2, contribution: Number((f * 0.2).toFixed(4)) },
        G: { raw: b.group_id ? 8 : 0, normalised: g, weight: 0.15, contribution: Number((g * 0.15).toFixed(4)) },
        D: { raw: 25, normalised: d, weight: 0.1, contribution: Number((d * 0.1).toFixed(4)) },
      },
      flags: {
        at_risk: idx === 0 || uSrc === 'rainfall_trigger',
        starvation_guard: false,
        override: state.overrides.find((o) => o.booking_id === b.id && !o.revoked_at)?.action ?? null,
      },
      explanation:
        uSrc === 'rainfall_trigger'
          ? `Rank ${idx + 1}: active AgriPulse rainfall trigger in ${b.village_name} (urgency ${u})`
          : `Rank ${idx + 1}: sowing window approaching (U=${u}), waiting ${18 + idx * 4}h`,
      explanation_hi:
        uSrc === 'rainfall_trigger'
          ? `रैंक ${idx + 1}: ${b.village_name} में वर्षा ट्रिगर सक्रिय (अत्यावश्यकता ${u})`
          : `रैंक ${idx + 1}: बुवाई समय नज़दीक (U=${u}), प्रतीक्षा ${18 + idx * 4} घंटे`,
    };
  });
}

export const snapshotHandlers = [
  http.get(api('/health'), () =>
    HttpResponse.json({ status: 'ok', database: 'ok', demo_tools: true }),
  ),
  http.get(api('/geo/meta'), () => HttpResponse.json(buildGeoMeta())),
  http.get(api('/geo/villages'), () => {
    const features = state.villages.map((v) => ({
      type: 'Feature',
      geometry: { type: 'Point', coordinates: [v.lng, v.lat] },
      properties: {
        id: v.id,
        name: v.name,
        district: v.district,
        farmers_count: snapshot.farmers.filter((f) => f.village_id === v.id).length,
        pending_bookings: state.bookings.filter((b) => b.village_id === v.id && b.status === 'requested').length,
        scheduled_bookings: state.bookings.filter((b) => b.village_id === v.id && b.status === 'scheduled').length,
        dues_total: snapshot.invoices
          .filter((inv) => inv.village_id === v.id)
          .reduce((acc, inv) => acc + Number(inv.balance), 0)
          .toFixed(2),
        bigha_to_acre: v.bigha_to_acre,
        is_depot: v.is_depot,
        tools_out: v.is_depot ? 0 : 1,
        machines_here: state.machines.filter((m) => m.current_village_id === v.id).map((m) => m.code),
        rain: rainHook ? rainHook(v.id, v.is_depot) : null,
      },
    }));
    return HttpResponse.json({ type: 'FeatureCollection', features });
  }),
  http.get(api('/geo/roads'), () => {
    const features = state.roads
      .map((r) => {
        const va = villageById(r.village_a_id);
        const vb = villageById(r.village_b_id);
        if (!va || !vb) return null;
        const eff = Number(((r.effective_minutes ?? r.base_minutes ?? 20) * state.rainMultiplier).toFixed(2));
        return {
          type: 'Feature',
          geometry: {
            type: 'LineString',
            coordinates: [
              [va.lng, va.lat],
              [vb.lng, vb.lat],
            ],
          },
          properties: {
            id: r.id,
            village_a_id: r.village_a_id,
            village_b_id: r.village_b_id,
            distance_km: r.distance_km,
            road_type: r.road_type,
            condition_factor: r.condition_factor,
            note: r.note,
            base_minutes: eff,
            effective_minutes: eff,
            is_active: r.is_active,
          },
        };
      })
      .filter(Boolean);
    return HttpResponse.json({ type: 'FeatureCollection', features });
  }),
  http.get(api('/geo/fleet'), () => HttpResponse.json(buildFleetResponse())),
  http.get(api('/geo/travel-matrix'), ({ request }) => {
    const machineType = new URL(request.url).searchParams.get('machine_type') || 'tractor';
    const ordered = snapshot.matrix_node_ids.map((id) => villageById(id)!).filter(Boolean);
    return HttpResponse.json({
      version: state.graphVersion,
      machine_type: machineType,
      villages: ordered.map((v) => ({ id: v.id, name: v.name, is_depot: v.is_depot })),
      matrix: ordered.map((u) => ordered.map((v) => matrixMinutes(u.id, v.id))),
    });
  }),
  http.get(api('/geo/nearest-machines'), ({ request }) => {
    const url = new URL(request.url);
    const villageId = url.searchParams.get('village_id') || state.villages[0]!.id;
    const serviceId = url.searchParams.get('service_id') || snapshot.services[0]!.id;
    const start = url.searchParams.get('start') || new Date().toISOString();
    const rows = state.machines
      .map((m) => {
        const v = villageById(m.current_village_id);
        const mins = matrixMinutes(m.current_village_id, villageId);
        return {
          machine_id: m.id,
          code: m.code,
          type: m.type,
          status: m.status,
          current_village_id: m.current_village_id,
          current_village_name: v?.name ?? null,
          origin_village_id: m.current_village_id,
          origin_village_name: v?.name ?? null,
          travel_minutes: mins,
          feasible: m.status === 'available',
          reason: m.status === 'available' ? null : `Machine status is '${m.status}'`,
          earliest_feasible_start: start,
          is_nearest: false,
        };
      })
      .sort((a, b) => (a.feasible === b.feasible ? a.travel_minutes - b.travel_minutes : a.feasible ? -1 : 1));
    const firstFeas = rows.find((r) => r.feasible);
    if (firstFeas) firstFeas.is_nearest = true;
    return HttpResponse.json({
      village_id: villageId,
      service_id: serviceId,
      start,
      end: new Date(new Date(start).getTime() + 60 * 60000).toISOString(),
      items: rows,
    });
  }),
  http.put(api('/machines/:id/location'), async ({ params, request }) => {
    const body = (await request.json()) as { village_id: string; note?: string | null };
    const m = state.machines.find((x) => x.id === params.id);
    if (!m) {
      return HttpResponse.json({ error: { code: 'NOT_FOUND', message: 'Machine not found', details: null } }, { status: 404 });
    }
    const v = villageById(body.village_id);
    if (!v) {
      return HttpResponse.json({ error: { code: 'NOT_FOUND', message: 'Village not found', details: null } }, { status: 404 });
    }
    m.current_village_id = v.id;
    m.current_village_name = v.name;
    m.location_note = body.note ?? `Moved to ${v.name}`;
    m.location_updated_at = new Date().toISOString();
    return HttpResponse.json(m);
  }),
  http.post(api('/geo/fleet/shuffle'), async ({ request }) => {
    const body = (await request.json().catch(() => ({}))) as { seed?: number };
    const seed = body.seed ?? Math.floor(Date.now() % 100000);
    const nonDepot = state.villages.filter((v) => !v.is_depot);
    const depot = state.villages.find((v) => v.is_depot)!;
    state.machines.forEach((m, idx) => {
      const target = (idx + seed) % 5 < 2 ? depot : nonDepot[(idx + seed) % nonDepot.length]!;
      m.current_village_id = target.id;
      m.current_village_name = target.name;
      m.location_updated_at = new Date().toISOString();
    });
    return HttpResponse.json({
      seed,
      machines_updated: state.machines.length,
      operators_updated: 0,
      fleet: buildFleetResponse(),
    });
  }),
  http.post(api('/dev/demo/booking-burst'), async ({ request }) => {
    const body = (await request.json().catch(() => ({}))) as { n?: number; service_id?: string };
    const n = Math.min(50, Math.max(1, body.n ?? 20));
    const ids: string[] = [];
    for (let i = 0; i < n; i++) {
      const fr = snapshot.farmers[i % snapshot.farmers.length]!;
      const fl = snapshot.fields.find((x) => x.farmer_id === fr.id) ?? snapshot.fields[0]!;
      const svc = snapshot.services.find((s) => s.id === body.service_id) ?? snapshot.services[i % 4]!;
      const id = `burst-${Date.now()}-${i}`;
      state.bookings.unshift({
        id,
        farmer_id: fr.id,
        farmer_name: fr.name,
        field_id: fl.id,
        village_id: fl.village_id,
        village_name: fr.village_name,
        service_id: svc.id,
        service_name: svc.name,
        group_id: fr.group_id,
        source: 'demo_burst',
        requested_date: '2026-12-20',
        area_acres: fl.area_acres,
        est_duration_minutes: 120,
        status: 'requested',
        created_at: new Date().toISOString(),
      });
      ids.push(id);
    }
    return HttpResponse.json({ created: ids.length, booking_ids: ids });
  }),
  http.get(api('/geo/settings'), () =>
    HttpResponse.json({
      rain_multiplier: state.rainMultiplier,
      road_type_factors: state.roadTypeFactors,
      elapsed_ms: 1.4,
      graph_version: state.graphVersion,
    }),
  ),
  http.put(api('/geo/settings'), async ({ request }) => {
    const body = (await request.json()) as { rain_multiplier?: number; road_type_factors?: Record<string, number> };
    if (body.rain_multiplier !== undefined) state.rainMultiplier = Number(body.rain_multiplier);
    if (body.road_type_factors) state.roadTypeFactors = { ...state.roadTypeFactors, ...body.road_type_factors };
    state.graphVersion += 1;
    return HttpResponse.json({
      rain_multiplier: state.rainMultiplier,
      road_type_factors: state.roadTypeFactors,
      elapsed_ms: 1.85,
      graph_version: state.graphVersion,
    });
  }),
  http.get(api('/fairqueue/queue'), () => {
    const entries = buildFairQueueEntries();
    return HttpResponse.json({
      items: entries,
      total: entries.length,
      config_version: state.fairqueueConfig.version,
    });
  }),
  http.get(api('/fairqueue/bookings/:id/explain'), ({ params }) => {
    const entries = buildFairQueueEntries();
    const idx = entries.findIndex((e) => e.booking_id === params.id);
    const entry = entries[idx >= 0 ? idx : 0];
    const above = idx > 0 ? entries[idx - 1] : null;
    const aboveFactors = (above?.factors ?? {}) as Record<string, { contribution: number }>;
    const entryFactors = (entry?.factors ?? {}) as Record<string, { contribution: number }>;
    return HttpResponse.json({
      entry,
      above: above
        ? {
            booking_id: above.booking_id,
            rank: above.rank,
            score: above.score,
            factor_diffs: Object.fromEntries(
              Object.keys(entryFactors).map((k) => [
                k,
                Number(((aboveFactors[k]?.contribution ?? 0) - (entryFactors[k]?.contribution ?? 0)).toFixed(4)),
              ]),
            ),
          }
        : null,
    });
  }),
  http.get(api('/fairqueue/config'), () => HttpResponse.json(state.fairqueueConfig)),
  http.put(api('/fairqueue/config'), async ({ request }) => {
    const body = (await request.json()) as { weights?: Record<string, number>; params?: Record<string, number>; note?: string };
    state.fairqueueConfig = {
      ...state.fairqueueConfig,
      version: state.fairqueueConfig.version + 1,
      weights: body.weights ?? state.fairqueueConfig.weights,
      params: body.params ?? state.fairqueueConfig.params,
      note: body.note ?? 'Updated from UI',
      created_at: new Date().toISOString(),
    };
    return HttpResponse.json(state.fairqueueConfig);
  }),
  http.get(api('/fairqueue/overrides'), () =>
    HttpResponse.json({ items: state.overrides, total: state.overrides.length }),
  ),
  http.post(api('/fairqueue/overrides'), async ({ request }) => {
    const body = (await request.json()) as { booking_id: string; action: string; reason: string };
    const ov = {
      id: `ov-${Date.now()}`,
      booking_id: body.booking_id,
      action: body.action,
      reason: body.reason,
      created_at: new Date().toISOString(),
      revoked_at: null,
    };
    state.overrides.push(ov);
    return HttpResponse.json(ov, { status: 201 });
  }),
  http.delete(api('/fairqueue/overrides/:id'), ({ params }) => {
    const ov = state.overrides.find((o) => o.id === params.id);
    if (ov) ov.revoked_at = new Date().toISOString();
    return HttpResponse.json({ ok: true });
  }),
  http.post(api('/fairqueue/allocate-next'), async ({ request }) => {
    const body = (await request.json().catch(() => ({}))) as { max_bookings?: number; dry_run?: boolean };
    const entries = buildFairQueueEntries().slice(0, body.max_bookings ?? 5);
    return HttpResponse.json({
      dry_run: Boolean(body.dry_run),
      results: entries.map((e, i) => ({
        booking_id: e.booking_id,
        rank: e.rank,
        outcome: i < 3 ? 'scheduled' : 'skipped',
        reason: i < 3 ? null : 'No travel-feasible machine available',
        slot: i < 3 ? { start: '2026-12-20T04:30:00Z', end: '2026-12-20T06:30:00Z' } : null,
      })),
    });
  }),
  http.get(api('/fairqueue/my-position'), () => {
    const entries = buildFairQueueEntries().slice(0, 2);
    return HttpResponse.json(entries);
  }),
  http.get(api('/public/queue'), () => {
    const entries = buildFairQueueEntries();
    return HttpResponse.json({
      items: entries.map((e) => ({
        booking_code: e.booking_id.slice(-6).toUpperCase(),
        village_name: e.village_name ?? 'Sanwer',
        service_name: e.service_name ?? 'Tractor + Rotavator',
        requested_date: e.requested_date ?? '2026-12-20',
        rank: e.rank,
        wait_hours: Number(e.factors.W?.raw ?? 12),
        reason: e.explanation,
        flags: e.flags,
      })),
      total: entries.length,
    });
  }),
];
