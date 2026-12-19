import { http, HttpResponse } from 'msw';
import { API_BASE_URL } from '@/lib/api/client';
import type {
  AgriPulseCapacityDay,
  AgriPulseMaintenanceMachine,
  AgriPulsePlan,
  AgriPulsePlanPreview,
  AgriPulseRecommendation,
  AgriPulseRule,
  AgriPulseScenario,
  AgriPulseSetting,
  AgriPulseShortage,
  AgriPulseTrigger,
} from '@/lib/api/types';
import { binarySearchCrossingIndex, formatPoolBottleneckSentence } from '@/lib/agripulse';
import { shiftDateString } from '@/lib/dates';
import type { MockDb } from './seedData';
import { matrixMinutes as matrixTime, registerAgriPulseMockHooks, snapshotData, snapshotState } from './snapshotHandlers';

const api = (path: string) => `${API_BASE_URL}${path.startsWith('/') ? path : `/${path}`}`;

function lcg(seed: number) {
  let s = seed >>> 0 || 42;
  return () => {
    s = (Math.imul(1664525, s) + 1013904223) >>> 0;
    return s / 4294967296;
  };
}

interface SimState {
  active: boolean;
  run_id: number;
  scenario_id: number;
  seed: number;
  sim_start_date: string;
  sim_today: string;
  day_index: number;
}

export function createAgriPulseHandlers(db: MockDb) {
  const nonDepotVillages = snapshotState.villages.filter((v) => !v.is_depot);
  const depotVillage = snapshotState.villages.find((v) => v.is_depot) ?? snapshotState.villages[0]!;
  const seedDrillSvc =
    snapshotData.services.find((s) => s.code === 'seed_drill') ?? snapshotData.services[0]!;
  const combineSvc =
    snapshotData.services.find((s) => s.code === 'combine_harvester') ?? snapshotData.services[0]!;
  const strawSvc =
    snapshotData.services.find((s) => s.code === 'straw_reaper') ?? snapshotData.services[0]!;

  const scenarios: AgriPulseScenario[] = [
    {
      id: 1,
      name: 'Monsoon onset',
      description:
        '12-day progressive Indore monsoon onset (~Day 5 western crossing, ~Day 6-7 eastern crossing).',
      definition: {
        daily_base_mm: [8, 14, 22, 30, 18, 25, 12, 20, 10, 8, 6, 5],
        village_multipliers: {
          depalpur: 1.25,
          gautampura: 1.2,
          betma: 1.1,
          hatod: 1.0,
          sanwer: 0.95,
          rau: 0.85,
          mhow: 0.8,
        },
        noise_pct: 10,
        seed: 42,
      },
      built_in: true,
    },
    {
      id: 2,
      name: 'Heavy burst',
      description: 'Intense 4-day burst where all 7 villages cross 100 mm within 2 days.',
      definition: {
        daily_base_mm: [62, 58, 18, 8],
        village_multipliers: {
          depalpur: 1.05,
          gautampura: 1.05,
          betma: 1.0,
          hatod: 1.0,
          sanwer: 1.0,
          rau: 0.95,
          mhow: 0.95,
        },
        noise_pct: 8,
        seed: 101,
      },
      built_in: true,
    },
    {
      id: 3,
      name: 'Dry spell',
      description: 'Weak 10-day dry spell staying below 100 mm threshold.',
      definition: {
        daily_base_mm: [2, 0, 3, 1, 0, 4, 2, 0, 1, 0],
        village_multipliers: {},
        noise_pct: 10,
        seed: 102,
      },
      built_in: true,
    },
  ];

  const rules: AgriPulseRule[] = [
    {
      id: 1,
      name: 'Soybean Seed Drill Monsoon Onset',
      rule_type: 'rainfall_cumulative',
      crop: 'soybean',
      service_id: seedDrillSvc.id,
      threshold_mm: '100.0',
      rolling_days: null,
      calendar_start_md: null,
      calendar_length_days: null,
      demand_window_days: 5,
      adoption_rate: '0.60',
      daily_profile: [0.3, 0.3, 0.2, 0.12, 0.08],
      follow_up_service_id: null,
      follow_up_area_pct: null,
      active: true,
      created_at: new Date().toISOString(),
    },
    {
      id: 2,
      name: 'Wheat Combine Harvest Window',
      rule_type: 'calendar_window',
      crop: 'wheat',
      service_id: combineSvc.id,
      threshold_mm: null,
      rolling_days: null,
      calendar_start_md: '03-10',
      calendar_length_days: 25,
      demand_window_days: 25,
      adoption_rate: '0.90',
      daily_profile: Array.from({ length: 25 }, () => 0.04),
      follow_up_service_id: strawSvc.id,
      follow_up_area_pct: '0.80',
      active: true,
      created_at: new Date().toISOString(),
    },
  ];

  const settingsList: AgriPulseSetting[] = [
    { key: 'provider', value: 'simulated', is_assumption: false, updated_at: new Date().toISOString() },
    { key: 'season_start_md', value: '06-15', is_assumption: false, updated_at: new Date().toISOString() },
    { key: 'shift_hours', value: 14, is_assumption: false, updated_at: new Date().toISOString() },
    { key: 'utilisation_factor', value: 0.7, is_assumption: true, updated_at: new Date().toISOString() },
    { key: 'default_adoption_rate', value: 0.6, is_assumption: true, updated_at: new Date().toISOString() },
    {
      key: 'default_daily_profile',
      value: [0.3, 0.3, 0.2, 0.12, 0.08],
      is_assumption: true,
      updated_at: new Date().toISOString(),
    },
    { key: 'forecast_lookahead_days', value: 7, is_assumption: false, updated_at: new Date().toISOString() },
    { key: 'notify_cooldown_hours', value: 24, is_assumption: false, updated_at: new Date().toISOString() },
    { key: 'auto_travel_adjust', value: false, is_assumption: false, updated_at: new Date().toISOString() },
    { key: 'travel_adjust_per_100mm', value: 0.5, is_assumption: true, updated_at: new Date().toISOString() },
    { key: 'lead_days', value: 0, is_assumption: false, updated_at: new Date().toISOString() },
  ];

  const getSetting = <T>(k: string, fb: T): T =>
    ((settingsList.find((x) => x.key === k)?.value as T | undefined) ?? fb);

  let simState: SimState | null = null;
  let obsByVillage: Record<string, Array<{ obs_date: string; mm: number }>> = {};
  let fcByVillage: Record<string, Array<{ forecast_date: string; mm: number }>> = {};
  let manualObs: Array<{ id: number; village_id: string; obs_date: string; mm: number; source: string }> = [];
  let triggers: AgriPulseTrigger[] = [];
  const plans: AgriPulsePlan[] = [];
  const notifiedFarmersByTrigger = new Map<number, Set<string>>();
  let nextObsId = 1;
  let nextTrigId = 1;
  let nextPlanId = 1;
  let lastEvalAt: string | null = null;
  let stale = false;

  const generateSeriesForScenario = (scen: AgriPulseScenario, startDate: string, seed: number) => {
    const def = scen.definition as {
      daily_base_mm: number[];
      village_multipliers: Record<string, number>;
      noise_pct: number;
    };
    const rng = lcg(seed);
    obsByVillage = {};
    fcByVillage = {};
    for (const v of nonDepotVillages) {
      const slug = v.name.trim().toLowerCase();
      const mult = def.village_multipliers[slug] ?? 1.0;
      const obsArr: Array<{ obs_date: string; mm: number }> = [];
      const fcArr: Array<{ forecast_date: string; mm: number }> = [];
      for (let d = 0; d < def.daily_base_mm.length; d += 1) {
        const dt = shiftDateString(startDate, d);
        const factor = 1 + (rng() * 2 - 1) * ((def.noise_pct || 0) / 100);
        const mm = Number(Math.max(0, def.daily_base_mm[d]! * mult * factor).toFixed(1));
        obsArr.push({ obs_date: dt, mm });
        const fcBias = 0.92 + rng() * 0.16;
        fcArr.push({ forecast_date: dt, mm: Number((mm * fcBias).toFixed(1)) });
      }
      obsByVillage[v.id] = obsArr;
      fcByVillage[v.id] = fcArr;
    }
  };

  const getCurrentObsAndForecast = (villageId: string) => {
    const prov = String(getSetting('provider', 'simulated'));
    if (prov === 'manual') {
      return {
        dataSource: 'manual',
        refToday: new Date().toISOString().slice(0, 10),
        obs: manualObs
          .filter((o) => o.village_id === villageId)
          .map((o) => ({ date: o.obs_date, mm: o.mm })),
        fc: [] as Array<{ date: string; mm: number }>,
      };
    }
    if (!simState || !simState.active) {
      return {
        dataSource: prov,
        refToday: new Date().toISOString().slice(0, 10),
        obs: [] as Array<{ date: string; mm: number }>,
        fc: [] as Array<{ date: string; mm: number }>,
      };
    }
    const lookahead = Number(getSetting('forecast_lookahead_days', 7));
    const maxFcDate = shiftDateString(simState.sim_today, lookahead);
    return {
      dataSource: prov === 'open_meteo' ? 'open_meteo' : 'simulated',
      refToday: simState.sim_today,
      obs: (obsByVillage[villageId] ?? [])
        .filter((o) => o.obs_date <= simState!.sim_today)
        .map((o) => ({ date: o.obs_date, mm: o.mm })),
      fc: (fcByVillage[villageId] ?? [])
        .filter((f) => f.forecast_date > simState!.sim_today && f.forecast_date <= maxFcDate)
        .map((f) => ({ date: f.forecast_date, mm: f.mm })),
    };
  };

  const evaluateAll = (): AgriPulseTrigger[] => {
    const created: AgriPulseTrigger[] = [];
    const lookahead = Number(getSetting('forecast_lookahead_days', 7));
    const simRunId = simState?.active ? simState.run_id : 0;
    const rainRule = rules.find((r) => r.active && r.rule_type === 'rainfall_cumulative');
    if (!rainRule) return created;
    const thresh = Number(rainRule.threshold_mm ?? 100);
    lastEvalAt = new Date().toISOString();

    for (const v of nonDepotVillages) {
      const cur = getCurrentObsAndForecast(v.id);
      const cumArr: number[] = [];
      let running = 0;
      for (const p of cur.obs) {
        running += p.mm;
        cumArr.push(running);
      }
      const crossIdx = binarySearchCrossingIndex(cumArr, thresh);
      const curCum = cumArr.length > 0 ? cumArr[cumArr.length - 1]! : 0;

      if (crossIdx !== null) {
        const already = triggers.find(
          (t) =>
            t.rule_id === rainRule.id &&
            t.village_id === v.id &&
            t.kind === 'crossed' &&
            t.sim_run_id === simRunId,
        );
        if (!already) {
          const crossDate = cur.obs[crossIdx]!.date;
          const tr: AgriPulseTrigger = {
            id: nextTrigId++,
            rule_id: rainRule.id,
            rule_name: rainRule.name,
            rule_type: rainRule.rule_type,
            crop: rainRule.crop,
            service_id: rainRule.service_id,
            service_name: seedDrillSvc.name,
            village_id: v.id,
            village_name: v.name,
            kind: 'crossed',
            detected_on: crossDate,
            cumulative_mm: Number(curCum.toFixed(1)),
            threshold_mm: thresh,
            expected_cross_date: crossDate,
            window_start: crossDate,
            window_end: shiftDateString(crossDate, rainRule.demand_window_days),
            status: 'open',
            sim_run_id: simRunId,
            season_key: `${simRunId}:2026`,
            data_source: cur.dataSource,
            created_at: new Date().toISOString(),
          };
          triggers.unshift(tr);
          created.push(tr);
        }
      } else if (cur.fc.length > 0) {
        let proj = curCum;
        let offset: number | null = null;
        for (let i = 0; i < cur.fc.length; i += 1) {
          proj += cur.fc[i]!.mm;
          if (proj >= thresh) {
            offset = i + 1;
            break;
          }
        }
        if (offset !== null && offset <= lookahead) {
          const alreadyWarn = triggers.find(
            (t) =>
              t.rule_id === rainRule.id &&
              t.village_id === v.id &&
              t.kind === 'forecast_warning' &&
              t.sim_run_id === simRunId,
          );
          if (!alreadyWarn) {
            const expDate = shiftDateString(cur.refToday, offset);
            const tr: AgriPulseTrigger = {
              id: nextTrigId++,
              rule_id: rainRule.id,
              rule_name: rainRule.name,
              rule_type: rainRule.rule_type,
              crop: rainRule.crop,
              service_id: rainRule.service_id,
              service_name: seedDrillSvc.name,
              village_id: v.id,
              village_name: v.name,
              kind: 'forecast_warning',
              detected_on: cur.refToday,
              cumulative_mm: Number(curCum.toFixed(1)),
              threshold_mm: thresh,
              expected_cross_date: expDate,
              window_start: expDate,
              window_end: shiftDateString(expDate, rainRule.demand_window_days),
              status: 'open',
              sim_run_id: simRunId,
              season_key: `${simRunId}:2026`,
              data_source: cur.dataSource,
              created_at: new Date().toISOString(),
            };
            triggers.unshift(tr);
            created.push(tr);
          }
        }
      }
    }
    return created;
  };

  const getVillageSummary = (villageId: string, isDepot: boolean) => {
    if (isDepot) return null;
    const cur = getCurrentObsAndForecast(villageId);
    const thresh = Number(rules[0]?.threshold_mm ?? 100);
    const cumMm = cur.obs.reduce((a, b) => a + b.mm, 0);
    const todayMm = cur.obs.find((o) => o.date === cur.refToday)?.mm ?? 0;
    const simId = simState?.active ? simState.run_id : 0;
    const openTr = triggers.find(
      (t) => t.village_id === villageId && t.sim_run_id === simId && ['open', 'planned'].includes(t.status),
    );
    let status: 'dry' | 'building' | 'warning' | 'crossed' = 'dry';
    let expCross: string | null = null;
    if (cumMm >= thresh || openTr?.kind === 'crossed') {
      status = 'crossed';
      expCross = openTr?.expected_cross_date ?? cur.refToday;
    } else if (openTr?.kind === 'forecast_warning') {
      status = 'warning';
      expCross = openTr.expected_cross_date ?? null;
    } else if (cumMm > 0) {
      status = 'building';
    }
    return {
      today_mm: Number(todayMm.toFixed(1)),
      cumulative_mm: Number(cumMm.toFixed(1)),
      threshold_mm: thresh,
      pct_of_threshold: Math.min(100, Number(((cumMm / thresh) * 100).toFixed(1))),
      status,
      data_source: cur.dataSource,
      expected_cross_date: expCross,
      trigger_id: openTr?.id ?? null,
    };
  };

  registerAgriPulseMockHooks({
    rainHook: getVillageSummary,
    urgencyHook: (_bid, villageId, serviceId) => {
      const simId = simState?.active ? simState.run_id : 0;
      const hit = triggers.find(
        (t) =>
          t.sim_run_id === simId &&
          t.village_id === villageId &&
          t.kind === 'crossed' &&
          ['open', 'planned'].includes(t.status) &&
          (!t.service_id || t.service_id === serviceId),
      );
      return hit ? 'rainfall_trigger' : 'crop_window';
    },
  });

  const computeVillageDemandMock = (
    villageId: string,
    serviceId: string,
    windowStart: string,
    adoption: number,
    profile: number[],
  ) => {
    const v = nonDepotVillages.find((x) => x.id === villageId);
    const matchingFields = snapshotData.fields.filter(
      (f) => f.village_id === villageId && f.crop === 'soybean',
    );
    const registered =
      matchingFields.length > 0
        ? matchingFields.reduce((a, f) => a + Number(f.area_acres), 0)
        : 45;
    const booked = snapshotState.bookings
      .filter((b) => b.village_id === villageId && b.service_id === serviceId && b.status === 'requested')
      .reduce((a, b) => a + Number(b.area_acres), 0);
    const served = 4;
    const potential = Math.max(0, registered - served - booked);
    const expectedTotal = Number((potential * adoption).toFixed(2));
    const daily = profile.map((w, idx) => {
      const d = shiftDateString(windowStart, idx);
      const known = idx === 0 ? Math.min(booked, 8) : 0;
      const expAdd = Number((expectedTotal * w).toFixed(2));
      return {
        day: d,
        day_offset: idx,
        known_acres: known,
        expected_additional_acres: expAdd,
        total_demand_acres: Number((known + expAdd).toFixed(2)),
      };
    });
    return {
      village_id: villageId,
      village_name: v?.name ?? 'Village',
      service_id: serviceId,
      registered_acres: Number(registered.toFixed(2)),
      served_acres: served,
      booked_acres: Number(booked.toFixed(2)),
      potential_acres: Number(potential.toFixed(2)),
      adoption_rate: adoption,
      expected_total_acres: expectedTotal,
      daily,
    };
  };

  const buildPlanPreviewData = (body: {
    trigger_ids?: number[];
    window_start?: string;
    window_end?: string;
    overrides?: {
      adoption_rate?: number;
      daily_profile?: number[];
      utilisation_factor?: number;
      shift_hours?: number;
    };
  }): AgriPulsePlanPreview => {
    const activeTrs =
      body.trigger_ids && body.trigger_ids.length > 0
        ? triggers.filter((t) => body.trigger_ids!.includes(t.id))
        : triggers.filter((t) => t.status === 'open');
    const adoption = body.overrides?.adoption_rate ?? Number(getSetting('default_adoption_rate', 0.6));
    const profile = body.overrides?.daily_profile ?? (getSetting('default_daily_profile', [0.3, 0.3, 0.2, 0.12, 0.08]) as number[]);
    const util = body.overrides?.utilisation_factor ?? Number(getSetting('utilisation_factor', 0.7));
    const shiftH = body.overrides?.shift_hours ?? Number(getSetting('shift_hours', 14));

    const wStart =
      body.window_start ?? activeTrs[0]?.window_start ?? simState?.sim_today ?? new Date().toISOString().slice(0, 10);
    const wEnd = body.window_end ?? activeTrs[0]?.window_end ?? shiftDateString(wStart, profile.length - 1);

    const targetTrs =
      activeTrs.length > 0
        ? activeTrs
        : [
            {
              id: 0,
              rule_id: 1,
              village_id: nonDepotVillages[3]!.id,
              village_name: nonDepotVillages[3]!.name,
              window_start: wStart,
              window_end: wEnd,
              data_source: String(getSetting('provider', 'simulated')),
            } as AgriPulseTrigger,
          ];

    const perTrigger = targetTrs.map((tr) =>
      computeVillageDemandMock(tr.village_id, seedDrillSvc.id, wStart, adoption, profile),
    );
    const totalExpected = Number(
      perTrigger.reduce((acc, v) => acc + v.expected_total_acres, 0).toFixed(2),
    );

    const tractorsAvail = snapshotState.machines.filter(
      (m) => m.type === 'tractor' && m.status === 'available',
    ).length;
    const drillsAvail = snapshotState.machines.filter(
      (m) => m.type === 'seed_drill' && m.status === 'available',
    ).length;
    const opsAvail = Math.max(1, Math.min(tractorsAvail, drillsAvail) - 1); // intentionally highlight operators pool bottleneck
    const units = Math.min(tractorsAvail, drillsAvail, opsAvail);
    const effMins = shiftH * 60 * util;
    const efficiency = 0.78;
    const capDay = Number((units * effMins * (1.5 / 60) * efficiency).toFixed(2));

    const capacityDays: AgriPulseCapacityDay[] = [];
    const shortages: AgriPulseShortage[] = [];
    for (let d = 0; d < profile.length; d += 1) {
      const dayStr = shiftDateString(wStart, d);
      const demandDay = Number(
        perTrigger.reduce((acc, v) => acc + (v.daily[d]?.total_demand_acres ?? 0), 0).toFixed(2),
      );
      const committed = d === 0 ? 4.5 : 1.5;
      const rem = Number(Math.max(0, capDay - committed).toFixed(2));
      capacityDays.push({
        day: dayStr,
        service_id: seedDrillSvc.id,
        service_name: seedDrillSvc.name,
        units,
        bottleneck_pool: 'operators',
        pool_sizes: { tractors: tractorsAvail, seed_drill: drillsAvail, operators: opsAvail },
        effective_minutes: Math.round(effMins),
        avg_job_minutes: 90,
        travel_overhead_minutes: 25,
        efficiency,
        capacity_acres_day: capDay,
        committed_acres: committed,
        remaining_capacity_acres: rem,
      });
      shortages.push({
        day: dayStr,
        service_id: seedDrillSvc.id,
        service_name: seedDrillSvc.name,
        demand_acres: demandDay,
        remaining_capacity_acres: rem,
        shortage_acres: Number(Math.max(0, demandDay - rem).toFixed(2)),
        bottleneck_pool: 'operators',
      });
    }

    const idleTr = snapshotState.machines.find(
      (m) => m.type === 'tractor' && m.status === 'available' && m.current_village_id !== targetTrs[0]!.village_id,
    );
    const targetV = nonDepotVillages.find((v) => v.id === targetTrs[0]!.village_id) ?? nonDepotVillages[0]!;
    const recs: AgriPulseRecommendation[] = [];
    if (idleTr) {
      const savedMins = Math.max(12, Math.round(matrixTime(idleTr.current_village_id, targetV.id) * 0.6));
      recs.push({
        id: 'rec-move-001',
        type: 'MOVE_MACHINE',
        title: `Pre-position ${idleTr.code} to ${targetV.name}`,
        rationale: `${idleTr.code} is idle at ${idleTr.current_village_name}; moving it before peak days avoids deadhead travel.`,
        impact: `Saves ~${savedMins} min travel vs remote dispatch`,
        params: {
          machine_id: idleTr.id,
          machine_code: idleTr.code,
          from_village_id: idleTr.current_village_id,
          from_village_name: idleTr.current_village_name,
          to_village_id: targetV.id,
          to_village_name: targetV.name,
          saved_minutes: savedMins,
        },
        status: 'proposed',
      });
    }
    const inSvc = snapshotState.machines.find((m) => m.status === 'in_service');
    if (inSvc) {
      recs.push({
        id: 'rec-back-002',
        type: 'BRING_BACK_MACHINE',
        title: `Return ${inSvc.code} from workshop`,
        rationale: `${inSvc.code} is in_service and returning it before peak adds +1 unit.`,
        impact: '+1 unit in active pool',
        params: { machine_id: inSvc.id, code: inSvc.code },
        status: 'proposed',
      });
    }
    recs.push({
      id: 'rec-op-003',
      type: 'OPERATOR_COVER',
      title: 'Arrange operator cover for peak sowing days',
      rationale: formatPoolBottleneckSentence(seedDrillSvc.name, 'operators', {
        operators: opsAvail,
        tractors: tractorsAvail,
        seed_drill: drillsAvail,
      }),
      impact: 'Removes operator ceiling on peak days',
      params: {},
      status: 'proposed',
    });
    recs.push({
      id: 'rec-outreach-004',
      type: 'FARMER_OUTREACH',
      title: 'Send proactive Hindi booking heads-up to farmers',
      rationale: `${totalExpected} expected additional unbooked acres detected.`,
      impact: 'Converts potential demand into clustered slots',
      params: { expected_additional_acres: totalExpected },
      status: 'proposed',
    });

    const proposedAllocs = snapshotState.bookings
      .filter((b) => b.status === 'requested')
      .slice(0, 5)
      .map((b, idx) => ({
        booking_id: b.id,
        service_id: b.service_id,
        village_id: b.village_id,
        requested_date: b.requested_date,
        area_acres: b.area_acres,
        fairqueue_rank: idx + 1,
        fairqueue_score: Number((0.91 - idx * 0.08).toFixed(3)),
      }));

    return {
      trigger_ids: activeTrs.map((t) => t.id),
      window_start: wStart,
      window_end: wEnd,
      data_source: String(getSetting('provider', 'simulated')),
      inputs: {
        utilisation_factor: { value: util, is_assumption: true },
        shift_hours: { value: shiftH, is_assumption: false },
        adoption_override: body.overrides?.adoption_rate ?? null,
        daily_profile_override: body.overrides?.daily_profile ?? null,
      },
      demand: {
        per_trigger: perTrigger,
        total_expected_additional_acres: totalExpected,
      },
      capacity: { days: capacityDays },
      shortages,
      bottlenecks: { operators: profile.length },
      recommendations: recs,
      proposed_allocations: proposedAllocs,
    };
  };

  const buildMaintenanceList = (): AgriPulseMaintenanceMachine[] =>
    snapshotState.machines.map((m, idx) => {
      const rem = Math.round(
        Number(m.last_service_at_hours) + Number(m.service_interval_hours) - Number(m.engine_hours),
      );
      const bds = idx === 0 ? 3 : idx === 1 ? 3 : idx === 2 ? 1 : 0;
      const mtbfVal = bds >= 3 ? Number((65 - idx * 5).toFixed(1)) : null;
      const risk = idx === 0 || rem <= 15 ? 'high' : bds === 1 || rem <= 60 ? 'medium' : 'low';
      return {
        machine_id: m.id,
        code: m.code,
        type: m.type,
        status: m.status,
        engine_hours: m.engine_hours,
        last_service_at_hours: m.last_service_at_hours,
        service_interval_hours: m.service_interval_hours,
        hours_remaining: idx === 0 ? 12 : rem,
        projected_daily_hours: 3.5,
        projected_crossing_date:
          idx === 0 || rem <= 25
            ? shiftDateString(new Date().toISOString().slice(0, 10), 4)
            : shiftDateString(new Date().toISOString().slice(0, 10), 22),
        breakdowns_90d: bds,
        mtbf_hours: mtbfVal,
        insufficient_data: mtbfVal === null,
        risk_level: risk,
        rationale:
          risk === 'high'
            ? 'Projected to reach service-due inside planning window or >= 2 breakdowns in 90d.'
            : risk === 'medium'
              ? '1 breakdown in last 90 days or within 25% of interval.'
              : 'Healthy interval remaining and 0 recent breakdowns.',
        confidence: 'rule_based',
      };
    });

  return [
    http.get(api('/agripulse/overview'), () => {
      const prov = String(getSetting('provider', 'simulated'));
      const simRunId = simState?.active ? simState.run_id : 0;
      const scen = simState ? scenarios.find((s) => s.id === simState!.scenario_id) : null;
      return HttpResponse.json({
        data_source: prov === 'simulated' || !prov ? 'simulated' : prov,
        provider: prov,
        attribution:
          prov === 'open_meteo' ? 'Weather data by Open-Meteo.com (CC BY 4.0)' : null,
        simulation: simState?.active
          ? {
              active: true,
              run_id: simState.run_id,
              sim_today: simState.sim_today,
              sim_start_date: simState.sim_start_date,
              scenario_id: simState.scenario_id,
              scenario_name: scen?.name ?? null,
              seed: simState.seed,
              status: 'active',
            }
          : { active: false, run_id: 0 },
        season_start: simState?.sim_start_date ?? '2026-06-15',
        villages: nonDepotVillages.map((v) => {
          const s = getVillageSummary(v.id, false)!;
          return {
            village_id: v.id,
            name: v.name,
            today_mm: s.today_mm,
            cumulative_mm: s.cumulative_mm,
            threshold_mm: s.threshold_mm,
            pct: s.pct_of_threshold,
            status: s.status,
            expected_cross_date: s.expected_cross_date,
            trigger_id: s.trigger_id,
          };
        }),
        open_triggers: triggers.filter((t) => t.sim_run_id === simRunId && t.status === 'open').length,
        last_evaluated_at: lastEvalAt,
        stale,
      });
    }),

    http.get(api('/agripulse/rainfall'), ({ request }) => {
      const vid = new URL(request.url).searchParams.get('village_id') ?? nonDepotVillages[0]!.id;
      const cur = getCurrentObsAndForecast(vid);
      return HttpResponse.json({
        data_source: cur.dataSource,
        attribution:
          cur.dataSource === 'open_meteo' ? 'Weather data by Open-Meteo.com (CC BY 4.0)' : null,
        stale,
        observations: cur.obs.map((o, idx) => ({
          id: idx + 1,
          village_id: vid,
          obs_date: o.date,
          mm: o.mm,
          source: cur.dataSource,
          sim_run_id: simState?.run_id ?? 0,
          created_at: new Date().toISOString(),
        })),
        forecasts: cur.fc.map((f, idx) => ({
          id: idx + 1,
          village_id: vid,
          forecast_date: f.date,
          mm: f.mm,
          issued_at: new Date().toISOString(),
          source: cur.dataSource,
          sim_run_id: simState?.run_id ?? 0,
        })),
      });
    }),

    http.post(api('/agripulse/rainfall'), async ({ request }) => {
      const body = (await request.json()) as { village_id: string; date: string; mm: number };
      const row = {
        id: nextObsId++,
        village_id: body.village_id,
        obs_date: body.date,
        mm: Number(body.mm),
        source: 'manual',
        sim_run_id: 0,
        created_at: new Date().toISOString(),
      };
      manualObs = manualObs.filter(
        (o) => !(o.village_id === body.village_id && o.obs_date === body.date),
      );
      manualObs.push(row);
      return HttpResponse.json(row, { status: 201 });
    }),

    http.post(api('/agripulse/rainfall/sync'), () => {
      stale = false;
      return HttpResponse.json({
        provider: 'open_meteo',
        synced_villages: nonDepotVillages.length,
        stale_villages: 0,
        attribution: 'Weather data by Open-Meteo.com (CC BY 4.0)',
      });
    }),

    http.get(api('/agripulse/scenarios'), () => HttpResponse.json(scenarios)),
    http.get(api('/agripulse/simulation'), () => {
      if (!simState?.active) return HttpResponse.json({ active: false, run_id: 0 });
      const scen = scenarios.find((s) => s.id === simState!.scenario_id);
      return HttpResponse.json({
        active: true,
        run_id: simState.run_id,
        sim_today: simState.sim_today,
        sim_start_date: simState.sim_start_date,
        scenario_id: simState.scenario_id,
        scenario_name: scen?.name ?? null,
        seed: simState.seed,
        status: 'active',
      });
    }),

    http.post(api('/agripulse/simulation/start'), async ({ request }) => {
      const body = (await request.json()) as {
        scenario_id: number;
        sim_start_date?: string;
        seed?: number;
      };
      const scen = scenarios.find((s) => s.id === Number(body.scenario_id)) ?? scenarios[0]!;
      const startDt = body.sim_start_date || '2026-06-15';
      const seed = Number(body.seed ?? (scen.definition.seed as number) ?? 42);
      const nextRunId = (simState?.run_id ?? 0) + 1;
      simState = {
        active: true,
        run_id: nextRunId,
        scenario_id: scen.id,
        seed,
        sim_start_date: startDt,
        sim_today: startDt,
        day_index: 1,
      };
      generateSeriesForScenario(scen, startDt, seed);
      const newTrs = evaluateAll();
      return HttpResponse.json({
        evaluated_on: startDt,
        data_source: 'simulated',
        sim_run_id: nextRunId,
        new_triggers_count: newTrs.length,
        triggers: newTrs,
        stale: false,
      });
    }),

    http.post(api('/agripulse/simulation/advance'), async ({ request }) => {
      if (!simState?.active) {
        return HttpResponse.json(
          { error: { code: 'INVALID_STATE_TRANSITION', message: 'No active simulation run', details: null } },
          { status: 409 },
        );
      }
      const body = (await request.json()) as { days?: number };
      const days = Math.max(1, Math.min(7, Number(body.days ?? 1)));
      const newTrs: AgriPulseTrigger[] = [];
      for (let i = 0; i < days; i += 1) {
        simState.sim_today = shiftDateString(simState.sim_today, 1);
        simState.day_index += 1;
        newTrs.push(...evaluateAll());
      }
      const scen = scenarios.find((s) => s.id === simState!.scenario_id);
      return HttpResponse.json({
        simulation: {
          active: true,
          run_id: simState.run_id,
          sim_today: simState.sim_today,
          sim_start_date: simState.sim_start_date,
          scenario_id: simState.scenario_id,
          scenario_name: scen?.name ?? null,
          seed: simState.seed,
          status: 'active',
        },
        new_triggers: newTrs,
      });
    }),

    http.post(api('/agripulse/simulation/reset'), () => {
      simState = null;
      triggers = [];
      return HttpResponse.json({ active: false, run_id: 0 });
    }),

    http.post(api('/agripulse/simulation/generate-demand'), async ({ request }) => {
      const body = (await request.json()) as { trigger_id: number; pct_of_expected?: number };
      const tr = triggers.find((t) => t.id === Number(body.trigger_id));
      const vid = tr?.village_id ?? nonDepotVillages[0]!.id;
      const vName = nonDepotVillages.find((v) => v.id === vid)?.name ?? 'Depalpur';
      const farmer = snapshotData.farmers.find((f) => f.village_id === vid) ?? snapshotData.farmers[0]!;
      const createdIds: string[] = [];
      for (let i = 0; i < 3; i += 1) {
        const bid = `ap-bk-${Date.now()}-${i}`;
        snapshotState.bookings.unshift({
          id: bid,
          farmer_id: farmer.id,
          farmer_name: farmer.name,
          village_id: vid,
          village_name: vName,
          field_id: snapshotData.fields[0]!.id,
          service_id: seedDrillSvc.id,
          service_name: seedDrillSvc.name,
          group_id: '',
          source: 'agripulse_demo',
          requested_date: tr?.window_start ?? '2026-06-20',
          status: 'requested',
          area_acres: '4.0000',
          est_duration_minutes: 120,
          created_at: new Date().toISOString(),
        });
        createdIds.push(bid);
      }
      return HttpResponse.json({
        trigger_id: body.trigger_id,
        created_bookings: createdIds.length,
        booking_ids: createdIds,
      });
    }),

    http.post(api('/agripulse/evaluate'), () => {
      const created = evaluateAll();
      return HttpResponse.json({
        evaluated_on: simState?.sim_today ?? new Date().toISOString().slice(0, 10),
        data_source: String(getSetting('provider', 'simulated')),
        sim_run_id: simState?.run_id ?? 0,
        new_triggers_count: created.length,
        triggers: created,
        stale,
      });
    }),

    http.get(api('/agripulse/triggers'), ({ request }) => {
      const url = new URL(request.url);
      const st = url.searchParams.get('status');
      const kd = url.searchParams.get('kind');
      const list = triggers.filter((t) => (!st || t.status === st) && (!kd || t.kind === kd));
      return HttpResponse.json({ items: list, total: list.length });
    }),

    http.get(api('/agripulse/triggers/:id'), ({ params }) => {
      const tr = triggers.find((t) => t.id === Number(params.id));
      if (!tr) {
        return HttpResponse.json({ error: { code: 'NOT_FOUND', message: 'Not found', details: null } }, { status: 404 });
      }
      const adoption = Number(getSetting('default_adoption_rate', 0.6));
      const profile = getSetting('default_daily_profile', [0.3, 0.3, 0.2, 0.12, 0.08]) as number[];
      const est = computeVillageDemandMock(tr.village_id, seedDrillSvc.id, tr.window_start, adoption, profile);
      return HttpResponse.json({
        trigger: tr,
        latest_estimate: {
          id: tr.id,
          computed_at: new Date().toISOString(),
          registered_acres: String(est.registered_acres),
          served_acres: String(est.served_acres),
          booked_acres: String(est.booked_acres),
          potential_acres: String(est.potential_acres),
          expected_acres: String(est.expected_total_acres),
          daily: est.daily,
        },
      });
    }),

    http.get(api('/agripulse/demand'), ({ request }) => {
      const url = new URL(request.url);
      const trId = Number(url.searchParams.get('trigger_id') ?? 0);
      const tr = triggers.find((t) => t.id === trId) ?? triggers[0];
      const vId = tr?.village_id ?? nonDepotVillages[0]!.id;
      const wStart = tr?.window_start ?? '2026-06-20';
      const adoption = Number(getSetting('default_adoption_rate', 0.6));
      const profile = getSetting('default_daily_profile', [0.3, 0.3, 0.2, 0.12, 0.08]) as number[];
      const vEst = computeVillageDemandMock(vId, seedDrillSvc.id, wStart, adoption, profile);
      return HttpResponse.json({
        trigger_id: tr?.id ?? null,
        rule_id: 1,
        service_id: seedDrillSvc.id,
        window_start: wStart,
        window_end: tr?.window_end ?? shiftDateString(wStart, 5),
        assumptions: {
          adoption_rate: { value: adoption, is_assumption: true },
          daily_profile: { value: profile, is_assumption: true },
        },
        total_expected_acres: vEst.expected_total_acres,
        villages: [vEst],
      });
    }),

    http.get(api('/agripulse/capacity'), ({ request }) => {
      const url = new URL(request.url);
      const serviceId = url.searchParams.get('service_id') ?? seedDrillSvc.id;
      const from = url.searchParams.get('from') ?? '2026-06-20';
      const to = url.searchParams.get('to') ?? shiftDateString(from, 4);
      const preview = buildPlanPreviewData({ window_start: from, window_end: to });
      return HttpResponse.json({ service_id: serviceId, from_date: from, to_date: to, days: preview.capacity.days ?? [] });
    }),

    http.post(api('/agripulse/plans/preview'), async ({ request }) => {
      const body = (await request.json().catch(() => ({}))) as Parameters<typeof buildPlanPreviewData>[0];
      return HttpResponse.json(buildPlanPreviewData(body));
    }),

    http.post(api('/agripulse/plans'), async ({ request }) => {
      const body = (await request.json().catch(() => ({}))) as Parameters<typeof buildPlanPreviewData>[0];
      const preview = buildPlanPreviewData(body);
      const plan: AgriPulsePlan = {
        id: nextPlanId++,
        trigger_ids: preview.trigger_ids,
        window_start: preview.window_start,
        window_end: preview.window_end,
        status: 'draft',
        created_by: 'user-owner',
        created_at: new Date().toISOString(),
        inputs: preview.inputs,
        demand: preview.demand,
        capacity: preview.capacity,
        shortages: preview.shortages,
        bottlenecks: preview.bottlenecks,
        recommendations: preview.recommendations,
        proposed_allocations: preview.proposed_allocations,
        applied_summary: null,
      };
      plans.unshift(plan);
      for (const tid of plan.trigger_ids) {
        const tr = triggers.find((t) => t.id === tid);
        if (tr && tr.status === 'open') tr.status = 'planned';
      }
      return HttpResponse.json(plan, { status: 201 });
    }),

    http.get(api('/agripulse/plans'), () => HttpResponse.json({ items: plans, total: plans.length })),

    http.get(api('/agripulse/plans/:id'), ({ params }) => {
      const p = plans.find((x) => x.id === Number(params.id));
      if (!p) {
        return HttpResponse.json({ error: { code: 'NOT_FOUND', message: 'Plan not found', details: null } }, { status: 404 });
      }
      return HttpResponse.json(p);
    }),

    http.post(api('/agripulse/plans/:id/approve'), ({ params }) => {
      const p = plans.find((x) => x.id === Number(params.id));
      if (!p) return HttpResponse.json({ error: { code: 'NOT_FOUND', message: 'Not found', details: null } }, { status: 404 });
      p.status = 'approved';
      return HttpResponse.json(p);
    }),

    http.post(api('/agripulse/plans/:id/discard'), ({ params }) => {
      const p = plans.find((x) => x.id === Number(params.id));
      if (!p) return HttpResponse.json({ error: { code: 'NOT_FOUND', message: 'Not found', details: null } }, { status: 404 });
      p.status = 'discarded';
      return HttpResponse.json(p);
    }),

    http.post(api('/agripulse/plans/:id/recommendations/:rid/apply'), ({ params }) => {
      const p = plans.find((x) => x.id === Number(params.id));
      if (!p) return HttpResponse.json({ error: { code: 'NOT_FOUND', message: 'Not found', details: null } }, { status: 404 });
      const rec = p.recommendations.find((r) => r.id === params.rid);
      if (!rec) return HttpResponse.json({ error: { code: 'NOT_FOUND', message: 'Rec not found', details: null } }, { status: 404 });
      if (rec.type === 'MOVE_MACHINE') {
        const mid = String(rec.params.machine_id);
        const vid = String(rec.params.to_village_id);
        const vName = String(rec.params.to_village_name ?? depotVillage.name);
        const sm = snapshotState.machines.find((x) => x.id === mid);
        if (sm) {
          sm.current_village_id = vid;
          sm.current_village_name = vName;
          sm.location_note = `Moved by AgriPulse Plan #${p.id}`;
          sm.location_updated_at = new Date().toISOString();
        }
        const dm = db.machines.find((x) => x.id === mid) as Record<string, unknown> | undefined;
        if (dm) {
          dm.current_village_id = vid;
          dm.current_village_name = vName;
        }
      }
      rec.status = 'applied';
      rec.acted_by = 'Owner';
      rec.acted_at = new Date().toISOString();
      return HttpResponse.json(p);
    }),

    http.post(api('/agripulse/plans/:id/recommendations/:rid/dismiss'), async ({ params, request }) => {
      const body = (await request.json()) as { reason: string };
      const p = plans.find((x) => x.id === Number(params.id));
      if (!p) return HttpResponse.json({ error: { code: 'NOT_FOUND', message: 'Not found', details: null } }, { status: 404 });
      const rec = p.recommendations.find((r) => r.id === params.rid);
      if (!rec) return HttpResponse.json({ error: { code: 'NOT_FOUND', message: 'Rec not found', details: null } }, { status: 404 });
      rec.status = 'dismissed';
      rec.dismiss_reason = body.reason;
      rec.acted_at = new Date().toISOString();
      return HttpResponse.json(p);
    }),

    http.post(api('/agripulse/plans/:id/apply-allocations'), ({ params }) => {
      const p = plans.find((x) => x.id === Number(params.id));
      if (!p) return HttpResponse.json({ error: { code: 'NOT_FOUND', message: 'Not found', details: null } }, { status: 404 });
      if (p.status !== 'approved' && p.status !== 'applied') {
        return HttpResponse.json(
          { error: { code: 'INVALID_STATE_TRANSITION', message: 'Approve plan first', details: null } },
          { status: 409 },
        );
      }
      const prev = new Set((p.applied_summary?.scheduled_booking_ids as string[] | undefined) ?? []);
      let scheduledNow = 0;
      let alreadyNow = 0;
      const outcomes = p.proposed_allocations.map((a) => {
        if (prev.has(a.booking_id)) {
          alreadyNow += 1;
          return { booking_id: a.booking_id, outcome: 'already_scheduled' };
        }
        prev.add(a.booking_id);
        scheduledNow += 1;
        const sb = snapshotState.bookings.find((x) => x.id === a.booking_id);
        if (sb) sb.status = 'scheduled';
        return {
          booking_id: a.booking_id,
          outcome: 'scheduled',
          start: `${a.requested_date}T08:00:00+05:30`,
        };
      });
      p.status = 'applied';
      p.applied_summary = { scheduled_booking_ids: Array.from(prev), scheduled_count: prev.size };
      return HttpResponse.json({
        plan_id: p.id,
        status: p.status,
        scheduled_count: scheduledNow,
        skipped_count: 0,
        already_scheduled_count: alreadyNow,
        outcomes,
      });
    }),

    http.post(api('/agripulse/triggers/:id/notify-farmers'), async ({ params, request }) => {
      const trId = Number(params.id);
      const body = (await request.json()) as { dry_run?: boolean };
      const tr = triggers.find((t) => t.id === trId);
      const vName = tr?.village_name ?? 'Depalpur';
      const sentSet = notifiedFarmersByTrigger.get(trId) ?? new Set<string>();
      const totalEligible = 4;
      if (sentSet.size >= totalEligible) {
        return HttpResponse.json({
          trigger_id: trId,
          dry_run: Boolean(body.dry_run),
          total_recipients: 0,
          skipped_cooldown: totalEligible,
          by_village: {},
          sample_messages: [],
        });
      }
      if (!body.dry_run) {
        for (let i = 0; i < totalEligible; i += 1) sentSet.add(`farmer-${i}`);
        notifiedFarmersByTrigger.set(trId, sentSet);
      }
      return HttpResponse.json({
        trigger_id: trId,
        dry_run: Boolean(body.dry_run),
        total_recipients: totalEligible,
        skipped_cooldown: 0,
        by_village: { [vName]: totalEligible },
        sample_messages: [
          `नमस्ते किसान भाई, आपके ग्राम ${vName} में मौसम के अनुसार ${seedDrillSvc.name} की उपयुक्त अवधि शुरू हो गई है।`,
        ],
      });
    }),

    http.get(api('/agripulse/maintenance/outlook'), ({ request }) => {
      const url = new URL(request.url);
      const ws = url.searchParams.get('window_start') ?? new Date().toISOString().slice(0, 10);
      const we = url.searchParams.get('window_end') ?? shiftDateString(ws, 7);
      return HttpResponse.json({
        window_start: ws,
        window_end: we,
        confidence: 'rule_based',
        machines: buildMaintenanceList(),
      });
    }),

    http.get(api('/agripulse/maintenance/machines/:id'), ({ params }) => {
      const list = buildMaintenanceList();
      return HttpResponse.json(list.find((m) => m.machine_id === params.id) ?? list[0]!);
    }),

    http.get(api('/agripulse/my-alerts'), () => {
      const simId = simState?.active ? simState.run_id : 0;
      const openList = triggers.filter(
        (t) => t.sim_run_id === simId && ['open', 'planned'].includes(t.status),
      );
      if (openList.length > 0) {
        return HttpResponse.json(
          openList.map((tr) => ({
            trigger_id: tr.id,
            kind: tr.kind,
            village_id: tr.village_id,
            village_name: tr.village_name ?? 'Sanwer',
            crop: 'soybean',
            service_id: seedDrillSvc.id,
            service_name: seedDrillSvc.name,
            window_start: tr.window_start,
            window_end: tr.window_end,
            cumulative_mm: tr.cumulative_mm,
            threshold_mm: tr.threshold_mm,
            data_source: tr.data_source,
            message_hi: `${tr.village_name} में soybean के लिए ${seedDrillSvc.name} की उपयुक्त अवधि ${tr.window_start} से ${tr.window_end} तक है।`,
            cta: 'book_now',
          })),
        );
      }
      // Always provide an open alert for farmer demo convenience in mock mode
      const sanwer = nonDepotVillages.find((v) => v.name === 'Sanwer') ?? nonDepotVillages[0]!;
      return HttpResponse.json([
        {
          trigger_id: 99,
          kind: 'crossed',
          village_id: sanwer.id,
          village_name: sanwer.name,
          crop: 'soybean',
          service_id: seedDrillSvc.id,
          service_name: seedDrillSvc.name,
          window_start: '2026-06-20',
          window_end: '2026-06-25',
          cumulative_mm: '108.4',
          threshold_mm: '100.0',
          data_source: String(getSetting('provider', 'simulated')),
          message_hi: `${sanwer.name} में soybean के लिए ${seedDrillSvc.name} की उपयुक्त अवधि 20-06 से 25-06 तक है।`,
          cta: 'book_now',
        },
      ]);
    }),

    http.get(api('/agripulse/rules'), () => HttpResponse.json(rules)),
    http.post(api('/agripulse/rules'), async ({ request }) => {
      const body = (await request.json()) as Partial<AgriPulseRule>;
      const nr: AgriPulseRule = {
        id: rules.length + 1,
        name: body.name ?? 'Custom Rule',
        rule_type: body.rule_type ?? 'rainfall_cumulative',
        crop: body.crop ?? 'soybean',
        service_id: body.service_id ?? seedDrillSvc.id,
        threshold_mm: body.threshold_mm ?? '100.0',
        rolling_days: body.rolling_days ?? null,
        calendar_start_md: body.calendar_start_md ?? null,
        calendar_length_days: body.calendar_length_days ?? null,
        demand_window_days: body.demand_window_days ?? 5,
        adoption_rate: body.adoption_rate ?? '0.60',
        daily_profile: body.daily_profile ?? [0.3, 0.3, 0.2, 0.12, 0.08],
        follow_up_service_id: body.follow_up_service_id ?? null,
        follow_up_area_pct: body.follow_up_area_pct ?? null,
        active: body.active ?? true,
        created_at: new Date().toISOString(),
      };
      rules.push(nr);
      return HttpResponse.json(nr, { status: 201 });
    }),
    http.put(api('/agripulse/rules/:id'), async ({ params, request }) => {
      const r = rules.find((x) => x.id === Number(params.id));
      if (!r) return HttpResponse.json({ error: { code: 'NOT_FOUND', message: 'Rule not found', details: null } }, { status: 404 });
      Object.assign(r, await request.json());
      return HttpResponse.json(r);
    }),

    http.get(api('/agripulse/settings'), () => HttpResponse.json(settingsList)),
    http.put(api('/agripulse/settings'), async ({ request }) => {
      const body = (await request.json()) as { values?: Record<string, unknown> };
      for (const [k, val] of Object.entries(body.values ?? {})) {
        const s = settingsList.find((x) => x.key === k);
        if (s) {
          s.value = val;
          s.updated_at = new Date().toISOString();
        }
      }
      return HttpResponse.json(settingsList);
    }),
  ];
}
