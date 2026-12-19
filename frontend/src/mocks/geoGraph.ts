import type { GeoDayPlan, GeoDayPlanLeg, GeoRouteResponse, GeoTravelMatrix } from '@/lib/api/types';
import { haversineKm } from '@/lib/geo';
import { istLocalToIsoUTC, minutesBetween } from '@/lib/dates';
import { DEPOT_COORDS, DEPOT_ID, DEPOT_NAME, type MockDb } from './seedData';

interface AdjEdge {
  to: string;
  km: number;
  baseMin: number;
  roadType: string;
}

interface NodeInfo {
  id: string;
  name: string;
  lat: number;
  lng: number;
  is_depot: boolean;
}

function getSpeedForType(db: MockDb, machineType: string): number {
  const found = db.speedProfiles.find((p) => p.machine_type === machineType);
  return found ? Number(found.speed_kmph) || 18 : 18;
}

function buildNodes(db: MockDb): NodeInfo[] {
  return [
    { id: DEPOT_ID, name: DEPOT_NAME, lat: DEPOT_COORDS.lat, lng: DEPOT_COORDS.lng, is_depot: true },
    ...db.villages.map((v) => ({
      id: v.id,
      name: v.name,
      lat: Number(v.lat),
      lng: Number(v.lng),
      is_depot: false,
    })),
  ];
}

function buildAdjacency(db: MockDb): { nodes: Map<string, NodeInfo>; adj: Map<string, AdjEdge[]> } {
  const nodeList = buildNodes(db);
  const nodes = new Map<string, NodeInfo>(nodeList.map((n) => [n.id, n]));
  const adj = new Map<string, AdjEdge[]>();
  nodeList.forEach((n) => adj.set(n.id, []));

  const rain = db.geoSettings.rain_multiplier || 1.0;

  for (const r of db.roads) {
    if (!r.is_active) continue;
    const factor = db.geoSettings.road_type_factors[r.road_type] ?? 1.0;
    const min = Number((((r.distance_km / 18) * 60) * factor * rain).toFixed(1));
    adj.get(r.village_a_id)?.push({ to: r.village_b_id, km: r.distance_km, baseMin: min, roadType: r.road_type });
    adj.get(r.village_b_id)?.push({ to: r.village_a_id, km: r.distance_km, baseMin: min, roadType: r.road_type });
  }

  // Connect depot to 4 nearest villages
  const nearest = db.villages
    .map((v) => ({
      id: v.id,
      km: Number((haversineKm([DEPOT_COORDS.lat, DEPOT_COORDS.lng], [Number(v.lat), Number(v.lng)]) * 1.3).toFixed(2)),
    }))
    .sort((a, b) => a.km - b.km)
    .slice(0, 4);

  for (const n of nearest) {
    const min = Number((((n.km / 18) * 60) * rain).toFixed(1));
    adj.get(DEPOT_ID)?.push({ to: n.id, km: n.km, baseMin: min, roadType: 'district_road' });
    adj.get(n.id)?.push({ to: DEPOT_ID, km: n.km, baseMin: min, roadType: 'district_road' });
  }

  return { nodes, adj };
}

export function computeRoute(
  db: MockDb,
  fromId: string,
  toId: string,
  machineType = 'tractor',
): GeoRouteResponse {
  const { nodes, adj } = buildAdjacency(db);
  const speedScale = 18 / getSpeedForType(db, machineType);
  const startNode = nodes.get(fromId) ?? nodes.get(DEPOT_ID)!;
  const endNode = nodes.get(toId) ?? nodes.get(DEPOT_ID)!;

  if (startNode.id === endNode.id) {
    return {
      from_id: startNode.id,
      to_id: endNode.id,
      machine_type: machineType,
      path: [{ id: startNode.id, name: startNode.name, is_depot: startNode.is_depot }],
      geometry: {
        type: 'LineString',
        coordinates: [
          [startNode.lng, startNode.lat],
          [endNode.lng, endNode.lat],
        ],
      },
      distance_km: 0,
      minutes: 0,
      version: db.matrixVersion,
      legs: [],
    };
  }

  const dist = new Map<string, number>();
  const prev = new Map<string, { id: string; edge: AdjEdge }>();
  const unvisited = new Set<string>(nodes.keys());
  nodes.forEach((_, id) => dist.set(id, Infinity));
  dist.set(startNode.id, 0);

  while (unvisited.size > 0) {
    let cur: string | null = null;
    let best = Infinity;
    for (const id of unvisited) {
      const d = dist.get(id) ?? Infinity;
      if (d < best) {
        best = d;
        cur = id;
      }
    }
    if (!cur || best === Infinity || cur === endNode.id) break;
    unvisited.delete(cur);

    for (const edge of adj.get(cur) ?? []) {
      const alt = best + edge.baseMin;
      if (alt < (dist.get(edge.to) ?? Infinity)) {
        dist.set(edge.to, alt);
        prev.set(edge.to, { id: cur, edge });
      }
    }
  }

  // Fallback straight line if disconnected
  if (!prev.has(endNode.id)) {
    const km = Number((haversineKm([startNode.lat, startNode.lng], [endNode.lat, endNode.lng]) * 1.3).toFixed(2));
    const min = Number((((km / 18) * 60) * speedScale * (db.geoSettings.rain_multiplier || 1)).toFixed(1));
    return {
      from_id: startNode.id,
      to_id: endNode.id,
      machine_type: machineType,
      path: [
        { id: startNode.id, name: startNode.name, is_depot: startNode.is_depot },
        { id: endNode.id, name: endNode.name, is_depot: endNode.is_depot },
      ],
      geometry: {
        type: 'LineString',
        coordinates: [
          [startNode.lng, startNode.lat],
          [endNode.lng, endNode.lat],
        ],
      },
      distance_km: km,
      minutes: min,
      version: db.matrixVersion,
      legs: [
        {
          from_id: startNode.id,
          to_id: endNode.id,
          from_name: startNode.name,
          to_name: endNode.name,
          distance_km: km,
          minutes: min,
          road_type: 'district_road',
          geometry: {
            type: 'LineString',
            coordinates: [
              [startNode.lng, startNode.lat],
              [endNode.lng, endNode.lat],
            ],
          },
        },
      ],
    };
  }

  const chain: Array<{ from: string; to: string; edge: AdjEdge }> = [];
  let cursor = endNode.id;
  while (cursor !== startNode.id) {
    const step = prev.get(cursor)!;
    chain.unshift({ from: step.id, to: cursor, edge: step.edge });
    cursor = step.id;
  }

  const path = [{ id: startNode.id, name: startNode.name, is_depot: startNode.is_depot }];
  const coords: Array<[number, number]> = [[startNode.lng, startNode.lat]];
  const legs: GeoRouteResponse['legs'] = [];
  let totalKm = 0;
  let totalMin = 0;

  for (const step of chain) {
    const f = nodes.get(step.from)!;
    const t = nodes.get(step.to)!;
    const m = Number((step.edge.baseMin * speedScale).toFixed(1));
    totalKm += step.edge.km;
    totalMin += m;
    path.push({ id: t.id, name: t.name, is_depot: t.is_depot });
    coords.push([t.lng, t.lat]);
    legs.push({
      from_id: f.id,
      to_id: t.id,
      from_name: f.name,
      to_name: t.name,
      distance_km: step.edge.km,
      minutes: m,
      road_type: step.edge.roadType,
      geometry: {
        type: 'LineString',
        coordinates: [
          [f.lng, f.lat],
          [t.lng, t.lat],
        ],
      },
    });
  }

  return {
    from_id: startNode.id,
    to_id: endNode.id,
    machine_type: machineType,
    path,
    geometry: { type: 'LineString', coordinates: coords },
    distance_km: Number(totalKm.toFixed(2)),
    minutes: Number(totalMin.toFixed(1)),
    version: db.matrixVersion,
    legs,
  };
}

export function travelMinutesBetween(
  db: MockDb,
  fromId: string,
  toId: string,
  machineType = 'tractor',
): number {
  if (fromId === toId) return 0;
  return computeRoute(db, fromId, toId, machineType).minutes;
}

export function computeTravelMatrix(db: MockDb, machineType = 'tractor'): GeoTravelMatrix {
  const { nodes, adj } = buildAdjacency(db);
  const speedScale = 18 / getSpeedForType(db, machineType);
  const list = Array.from(nodes.values());
  const indexMap = new Map(list.map((n, i) => [n.id, i]));
  const matrix: number[][] = list.map(() => list.map(() => 0));

  for (let s = 0; s < list.length; s++) {
    const startId = list[s]!.id;
    const dist = new Map<string, number>();
    const visited = new Set<string>();
    list.forEach((n) => dist.set(n.id, Infinity));
    dist.set(startId, 0);

    for (let step = 0; step < list.length; step++) {
      let cur: string | null = null;
      let best = Infinity;
      for (const n of list) {
        if (visited.has(n.id)) continue;
        const d = dist.get(n.id) ?? Infinity;
        if (d < best) {
          best = d;
          cur = n.id;
        }
      }
      if (!cur || best === Infinity) break;
      visited.add(cur);
      const j = indexMap.get(cur)!;
      matrix[s]![j] = Number((best * speedScale).toFixed(1));
      for (const edge of adj.get(cur) ?? []) {
        const alt = best + edge.baseMin;
        if (alt < (dist.get(edge.to) ?? Infinity)) {
          dist.set(edge.to, alt);
        }
      }
    }
  }

  return {
    version: db.matrixVersion,
    machine_type: machineType,
    villages: list.map((n) => ({ id: n.id, name: n.name, is_depot: n.is_depot })),
    matrix,
  };
}

export function computeDayPlan(db: MockDb, dateStr: string, resourceId: string): GeoDayPlan {
  const machine = db.machines.find((m) => m.id === resourceId);
  const operator = db.operators.find((o) => o.id === resourceId);
  const resourceType: 'machine' | 'operator' = machine ? 'machine' : 'operator';
  const label = machine?.code ?? operator?.name ?? 'Resource';
  const machineType = machine?.type ?? 'tractor';

  const allocatedBookings = db.bookings
    .filter(
      (b) =>
        b.requested_date === dateStr &&
        b.status !== 'cancelled' &&
        b.scheduled_start &&
        b.scheduled_end &&
        b.allocations?.some((a) => a.resource_id === resourceId),
    )
    .sort(
      (a, b) => new Date(a.scheduled_start!).getTime() - new Date(b.scheduled_start!).getTime(),
    );

  const stops = allocatedBookings.map((b) => ({
    booking_id: b.id,
    job_id: b.job_id ?? null,
    village_id: b.village_id,
    village_name: b.village_name,
    service_name: b.service_name,
    start: b.scheduled_start!,
    end: b.scheduled_end!,
  }));

  const legs: GeoDayPlanLeg[] = [];
  let prevId = DEPOT_ID;
  let prevName = DEPOT_NAME;
  let prevEnd = istLocalToIsoUTC(dateStr, '06:00');
  let totalTravel = 0;
  let totalIdle = 0;
  let hasInfeasible = false;

  for (const stop of stops) {
    const route = computeRoute(db, prevId, stop.village_id, machineType);
    const available = Math.max(0, minutesBetween(prevEnd, stop.start));
    const infeasible = route.minutes > available;
    const idle = Math.max(0, available - route.minutes);
    if (infeasible) hasInfeasible = true;
    totalTravel += route.minutes;
    totalIdle += idle;

    legs.push({
      from_id: prevId,
      to_id: stop.village_id,
      from_name: prevName,
      to_name: stop.village_name,
      depart_at: prevEnd,
      arrive_by: stop.start,
      distance_km: route.distance_km,
      travel_minutes: route.minutes,
      available_minutes: available,
      idle_minutes: Number(idle.toFixed(1)),
      infeasible,
      geometry: route.geometry,
    });

    prevId = stop.village_id;
    prevName = stop.village_name;
    prevEnd = stop.end;
  }

  return {
    date: dateStr,
    resource_id: resourceId,
    resource_type: resourceType,
    resource_label: label,
    stops,
    legs,
    total_travel_minutes: Number(totalTravel.toFixed(1)),
    total_idle_minutes: Number(totalIdle.toFixed(1)),
    has_infeasible_leg: hasInfeasible,
  };
}
