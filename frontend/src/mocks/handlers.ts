import { http, HttpResponse } from 'msw';
import { API_BASE_URL } from '@/lib/api/client';
import type {
  AuthUser,
  Booking,
  DashboardSummary,
  Farmer,
  Field,
  GeoVillageFeature,
  Invoice,
  Job,
  Machine,
  MachineMetric,
  Payment,
  ToolRental,
  VillageDuesRow,
} from '@/lib/api/types';
import type { TravelAlternative } from '@/lib/api/errors';
import { addMoney, bighaToAcres, cmpMoney, divMoney, mulMoney, subMoney, toBig } from '@/lib/money';
import { calculateLateDays, formatDateIST, minutesBetween, shiftDateString, todayIST } from '@/lib/dates';
import { normalizePhoneE164 } from '@/lib/format';
import { computeDayPlan, computeRoute, computeTravelMatrix, travelMinutesBetween } from './geoGraph';
import { createSeedDb, DEPOT_COORDS, DEPOT_ID, DEPOT_NAME, type MockDb } from './seedData';
import { createAgriPulseHandlers } from './agripulseHandlers';
import { createFieldProofHandlers } from './fieldproofHandlers';
import { snapshotHandlers } from './snapshotHandlers';
import {
  createActivityAndImpactHandlers,
  createInitialActivityStore,
  pushMockActivity,
} from './activityImpactHandlers';

const db: MockDb = createSeedDb();
const activityStore = createInitialActivityStore(db);

export function resetMockDb(): void {
  const fresh = createSeedDb();
  Object.assign(db, fresh);
  const freshAct = createInitialActivityStore(db);
  activityStore.seq = freshAct.seq;
  activityStore.events.splice(0, activityStore.events.length, ...freshAct.events);
}

const api = (path: string) => `${API_BASE_URL}${path.startsWith('/') ? path : `/${path}`}`;

function err(status: number, code: string, message: string, details: unknown = null) {
  return HttpResponse.json({ error: { code, message, details } }, { status });
}

function paginate<T>(items: T[], url: URL) {
  const limit = Math.max(1, Number(url.searchParams.get('limit') || 50));
  const offset = Math.max(0, Number(url.searchParams.get('offset') || 0));
  return {
    items: items.slice(offset, offset + limit),
    total: items.length,
  };
}

function makeId(prefix = 'mock'): string {
  return `${prefix}-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 8)}`;
}

function demoUserForToken(authHeader: string | null): AuthUser | null {
  if (!authHeader || !authHeader.startsWith('Bearer ')) return null;
  const tok = authHeader.slice(7);
  if (tok.startsWith('mock-owner')) {
    return {
      id: 'user-owner',
      role: 'owner',
      name: 'धर्ती मालिक (Owner)',
      email: 'owner@dharti.test',
      phone: '+919826000000',
      language: 'en',
      is_active: true,
    };
  }
  if (tok.startsWith('mock-manager')) {
    return {
      id: 'user-manager',
      role: 'manager',
      name: 'धर्ती मैनेजर (Manager)',
      email: 'manager@dharti.test',
      phone: '+919826000010',
      language: 'en',
      is_active: true,
    };
  }
  if (tok.startsWith('mock-mechanic')) {
    return {
      id: 'user-mechanic',
      role: 'mechanic',
      name: 'जगदीश मिस्त्री (Mechanic)',
      email: 'mechanic@dharti.test',
      phone: '+919826000020',
      language: 'en',
      is_active: true,
    };
  }
  if (tok.startsWith('mock-operator:')) {
    const opId = tok.split(':')[1];
    const op = db.operators.find((o) => o.id === opId) ?? db.operators[0]!;
    return {
      id: op.user_id ?? op.id,
      role: 'operator',
      name: op.name,
      phone: op.phone,
      language: 'hi',
      is_active: true,
      operator_id: op.id,
    };
  }
  if (tok.startsWith('mock-farmer:')) {
    const fId = tok.split(':')[1];
    const f = db.farmers.find((x) => x.id === fId) ?? db.farmers[0]!;
    return {
      id: f.id,
      role: 'farmer',
      name: f.name,
      phone: f.phone,
      language: 'hi',
      is_active: true,
      farmer_id: f.id,
    };
  }
  return null;
}

function recalcFarmerBalance(farmerId: string): void {
  const f = db.farmers.find((x) => x.id === farmerId);
  if (!f) return;
  f.outstanding_balance = db.invoices
    .filter((i) => i.farmer_id === farmerId && i.status !== 'void')
    .reduce((acc, i) => addMoney(acc, i.balance), '0.00');
}

function createInvoiceForJob(job: Job, verifiedArea: string, billableHours: string): Invoice {
  const svc = db.services.find((s) => s.id === job.service_id);
  const qty = svc?.billing_basis === 'hour' ? billableHours : verifiedArea;
  const rate = job.rate ?? svc?.rate ?? '1000.00';
  const total = mulMoney(qty, rate);
  const invNum = `DH-2026-${String(db.invoiceSeq++).padStart(6, '0')}`;
  const inv: Invoice = {
    id: makeId('inv'),
    invoice_number: invNum,
    farmer_id: job.farmer_id,
    farmer_name: job.farmer_name,
    farmer_phone: job.farmer_phone,
    village_id: job.village_id,
    village_name: job.village_name,
    booking_id: job.booking_id,
    job_id: job.id,
    status: 'issued',
    subtotal: total,
    tax: '0.00',
    total,
    paid_amount: '0.00',
    balance: total,
    issued_at: new Date().toISOString(),
    due_date: new Date(Date.now() + 7 * 86400000).toISOString(),
    note: 'Machine hire for farming: no GST',
    lines: [
      {
        id: makeId('line'),
        description: `${job.service_name} — ${job.field_name}`,
        qty,
        unit: svc?.billing_basis === 'hour' ? 'hr' : 'ac',
        rate,
        amount: total,
      },
    ],
    payments: [],
  };
  db.invoices.unshift(inv);
  job.invoice_id = inv.id;
  job.invoice_number = inv.invoice_number;
  const b = db.bookings.find((x) => x.id === job.booking_id);
  if (b) {
    b.status = 'verified';
    b.invoice_id = inv.id;
  }
  recalcFarmerBalance(job.farmer_id);

  // Stubble-burning rule: auto create straw_reaper follow-up booking when combine job is verified
  if (job.service_code === 'combine_harvester' || svc?.code === 'combine_harvester') {
    const strawSvc = db.services.find((s) => s.code === 'straw_reaper');
    if (strawSvc && b) {
      const followup: Booking = {
        ...b,
        id: makeId('bk'),
        service_id: strawSvc.id,
        service_code: strawSvc.code,
        service_name: strawSvc.name,
        billing_basis: strawSvc.billing_basis,
        rate: strawSvc.rate,
        estimated_amount: mulMoney(strawSvc.rate, verifiedArea),
        requested_date: shiftDateString(todayIST(), 1),
        status: 'requested',
        parent_booking_id: b.id,
        scheduled_start: null,
        scheduled_end: null,
        job_id: null,
        invoice_id: null,
        allocations: [],
        created_at: new Date().toISOString(),
        notes: 'कम्बाइन के बाद स्वतः बनाई गई स्ट्रॉ रीपर बुकिंग',
      };
      db.bookings.unshift(followup);
      db.notifications.unshift({
        id: makeId('ntf'),
        farmer_id: job.farmer_id,
        farmer_name: job.farmer_name,
        channel: 'whatsapp',
        body: `कम्बाइन कार्य सत्यापित हुआ। पराली न जलाएँ — कल के लिए स्ट्रॉ रीपर बुकिंग दर्ज की गई है।`,
        status: 'sent',
        related_entity: 'booking',
        related_id: followup.id,
        created_at: new Date().toISOString(),
      });
    }
  }

  return inv;
}

function checkTravelAndConflict(
  booking: Booking,
  startIso: string,
  endIso: string,
  machineIds: string[],
  operatorId: string | null,
) {
  const startMs = new Date(startIso).getTime();
  const endMs = new Date(endIso).getTime();
  const reqDate = todayIST(new Date(startIso));
  const resourceIds = [...machineIds, ...(operatorId ? [operatorId] : [])];

  for (const resId of resourceIds) {
    const machine = db.machines.find((m) => m.id === resId);
    const op = db.operators.find((o) => o.id === resId);
    const label = machine?.code ?? op?.name ?? resId;
    const resType = machine ? 'machine' : 'operator';
    const machineType = machine?.type ?? 'tractor';

    const otherBookings = db.bookings
      .filter(
        (other) =>
          other.id !== booking.id &&
          other.status !== 'cancelled' &&
          other.scheduled_start &&
          other.scheduled_end &&
          other.requested_date === reqDate &&
          other.allocations?.some((a) => a.resource_id === resId),
      )
      .sort((a, b) => new Date(a.scheduled_start!).getTime() - new Date(b.scheduled_start!).getTime());

    // Direct overlap check
    for (const other of otherBookings) {
      const oStart = new Date(other.scheduled_start!).getTime();
      const oEnd = new Date(other.scheduled_end!).getTime();
      if (startMs < oEnd && endMs > oStart) {
        return err(
          409,
          'RESOURCE_CONFLICT',
          `${label} is already booked in this time window (${other.village_name})`,
          {
            resource_id: resId,
            resource_label: label,
            conflicting_booking_id: other.id,
            start: other.scheduled_start,
            end: other.scheduled_end,
          },
        );
      }
    }

    // Previous job travel feasibility check
    const prevJob = [...otherBookings]
      .filter((other) => new Date(other.scheduled_end!).getTime() <= startMs)
      .sort((a, b) => new Date(b.scheduled_end!).getTime() - new Date(a.scheduled_end!).getTime())[0];

    if (prevJob) {
      const neededMin = travelMinutesBetween(db, prevJob.village_id, booking.village_id, machineType);
      const availMin = Math.max(0, minutesBetween(prevJob.scheduled_end!, startIso));
      if (neededMin > availMin) {
        const earliestStartMs = new Date(prevJob.scheduled_end!).getTime() + Math.ceil(neededMin) * 60000;
        const durationMs = endMs - startMs;
        const earliestStart = new Date(earliestStartMs).toISOString();
        const earliestEnd = new Date(earliestStartMs + durationMs).toISOString();
        const alternatives: TravelAlternative[] = [
          {
            kind: 'later_time',
            start: earliestStart,
            end: earliestEnd,
            machine_ids: machineIds,
            operator_id: operatorId,
          },
        ];

        // Suggest an alternate free machine of the same type
        if (machine) {
          const altMachine = db.machines.find(
            (m) =>
              m.id !== machine.id &&
              m.type === machine.type &&
              m.status === 'available' &&
              !db.bookings.some(
                (ob) =>
                  ob.id !== booking.id &&
                  ob.requested_date === reqDate &&
                  ob.status !== 'cancelled' &&
                  ob.scheduled_start &&
                  ob.scheduled_end &&
                  ob.allocations?.some((a) => a.resource_id === m.id) &&
                  startMs < new Date(ob.scheduled_end).getTime() &&
                  endMs > new Date(ob.scheduled_start).getTime(),
              ),
          );
          if (altMachine) {
            const replaced = machineIds.map((id) => (id === machine.id ? altMachine.id : id));
            alternatives.push({
              kind: 'alternate_machine',
              start: startIso,
              end: endIso,
              machine_ids: replaced,
              operator_id: operatorId,
              label: altMachine.code,
              machine_codes: [altMachine.code],
            });
          }
        }

        // Also offer a second later buffer option (+15 min)
        alternatives.push({
          kind: 'later_time',
          start: new Date(earliestStartMs + 15 * 60000).toISOString(),
          end: new Date(earliestStartMs + 15 * 60000 + durationMs).toISOString(),
          machine_ids: machineIds,
          operator_id: operatorId,
        });

        return err(
          409,
          'TRAVEL_INFEASIBLE',
          `Needs ${neededMin.toFixed(1)} min travel from ${prevJob.village_name}, only ${availMin.toFixed(1)} min available`,
          {
            resource: { id: resId, type: resType, label },
            direction: 'from_previous',
            previous_job: {
              booking_id: prevJob.id,
              job_id: prevJob.job_id ?? '',
              start: prevJob.scheduled_start!,
              end: prevJob.scheduled_end!,
            },
            previous_village: { id: prevJob.village_id, name: prevJob.village_name, is_depot: false },
            next_job: null,
            next_village: null,
            needed_minutes: neededMin,
            available_minutes: availMin,
            earliest_feasible_start: earliestStart,
            alternatives,
          },
        );
      }
    }
  }

  return null;
}

function buildSummary(period: 'today' | 'week' | 'season'): DashboardSummary {
  const factor = period === 'today' ? 1 : period === 'week' ? 4.5 : 18;
  const baseIncome = db.invoices
    .filter((i) => i.status !== 'void')
    .reduce((acc, i) => addMoney(acc, i.paid_amount), '0.00');
  const income = period === 'season' ? mulMoney(baseIncome, '6.50') : period === 'week' ? mulMoney(baseIncome, '2.10') : baseIncome;
  const dues = db.invoices
    .filter((i) => i.status !== 'void')
    .reduce((acc, i) => addMoney(acc, i.balance), '0.00');

  const counts: DashboardSummary['bookings_by_status'] = {
    requested: 0,
    scheduled: 0,
    in_progress: 0,
    completed: 0,
    verified: 0,
    cancelled: 0,
  };
  for (const b of db.bookings) counts[b.status] += 1;

  const serviceDue = db.machines.filter(
    (m) => Number(m.engine_hours) - Number(m.last_service_at_hours) >= Number(m.service_interval_hours),
  ).length;
  const overdueTools = db.toolRentals.filter((r) => r.status === 'overdue').length;
  const overduePayments = db.invoices.filter((i) => i.status !== 'paid' && i.status !== 'void').length;
  const openInbound = db.inboundRequests.filter((r) => r.status === 'open' || r.status === 'new').length;
  const openBreakdowns = db.breakdowns.filter((b) => b.status === 'open').length;

  const today = todayIST();
  const daily_income = Array.from({ length: 7 }, (_, i) => ({
    date: shiftDateString(today, i - 6),
    income: Math.round((4200 + ((i * 1900) % 5500)) * (factor > 4 ? 1.6 : 1)),
  }));

  const income_by_service = db.services.slice(0, 4).map((s, idx) => ({
    service_name: s.name,
    income: Math.round((18000 - idx * 3200) * (factor > 4 ? 2.2 : 1)),
  }));

  return {
    period,
    income,
    outstanding_dues: dues,
    utilisation_pct: period === 'today' ? 68 : period === 'week' ? 74 : 79,
    bookings_by_status: counts,
    busiest_machine: { id: db.machines[0]!.id, code: 'TR-01', hours: (8.5 * factor).toFixed(1), revenue: mulMoney('1000', (8.5 * factor).toFixed(1)) },
    idlest_machine: { id: db.machines[14]!.id, code: 'SD-02', hours: (1.0 * factor).toFixed(1), revenue: mulMoney('900', (1.0 * factor).toFixed(1)) },
    alerts: {
      service_due: serviceDue,
      overdue_tools: overdueTools,
      overdue_payments: overduePayments,
      open_inbound: openInbound,
      open_breakdowns: openBreakdowns,
    },
    daily_income,
    income_by_service,
  };
}

function buildMachineMetrics(): MachineMetric[] {
  return db.machines.slice(0, 14).map((m, idx) => {
    const fuelSum = db.fuelLogs
      .filter((f) => f.machine_id === m.id)
      .reduce((acc, f) => addMoney(acc, f.amount), '0.00');
    const svcSum = db.serviceLogs
      .filter((s) => s.machine_id === m.id)
      .reduce((acc, s) => addMoney(acc, s.cost), '0.00');
    const hrs = (28 + ((idx * 17) % 65)).toFixed(1);
    const rate = m.type === 'combine_harvester' ? '2200.00' : '950.00';
    return {
      machine_id: m.id,
      code: m.code,
      type: m.type,
      status: m.status,
      revenue: mulMoney(rate, hrs),
      running_cost: addMoney(fuelSum, svcSum, '1200.00'),
      hours: hrs,
      utilisation_pct: Math.min(96, Math.max(18, 30 + ((idx * 19) % 62))),
    };
  });
}

function buildDuesByVillage(): VillageDuesRow[] {
  const map = new Map<string, VillageDuesRow>();
  for (const inv of db.invoices) {
    if (inv.status === 'void' || cmpMoney(inv.balance, '0') <= 0) continue;
    const existing = map.get(inv.village_id);
    if (existing) {
      existing.dues_total = addMoney(existing.dues_total, inv.balance);
      existing.invoice_count += 1;
    } else {
      map.set(inv.village_id, {
        village_id: inv.village_id,
        village_name: inv.village_name,
        dues_total: inv.balance,
        invoice_count: 1,
      });
    }
  }
  return Array.from(map.values()).sort((a, b) => cmpMoney(b.dues_total, a.dues_total));
}

export const handlers = [
  ...createActivityAndImpactHandlers(db, activityStore, resetMockDb),
  ...createFieldProofHandlers(db),
  ...createAgriPulseHandlers(db),
  ...snapshotHandlers,

  // Auth
  http.post(api('/auth/staff/login'), async ({ request }) => {
    const body = (await request.json()) as { email?: string; password?: string };
    const email = (body.email ?? '').toLowerCase().trim();
    if (body.password !== 'Passw0rd!') {
      return err(401, 'UNAUTHORIZED', 'Invalid email or password');
    }
    if (email === 'owner@dharti.test') {
      return HttpResponse.json({
        access_token: 'mock-owner-token',
        token_type: 'bearer',
        user: demoUserForToken('Bearer mock-owner-token'),
      });
    }
    if (email === 'manager@dharti.test') {
      return HttpResponse.json({
        access_token: 'mock-manager-token',
        token_type: 'bearer',
        user: demoUserForToken('Bearer mock-manager-token'),
      });
    }
    if (email === 'mechanic@dharti.test') {
      return HttpResponse.json({
        access_token: 'mock-mechanic-token',
        token_type: 'bearer',
        user: demoUserForToken('Bearer mock-mechanic-token'),
      });
    }
    return err(401, 'UNAUTHORIZED', 'Invalid email or password');
  }),

  http.post(api('/auth/otp/request'), async ({ request }) => {
    const body = (await request.json()) as { phone?: string };
    const phone = normalizePhoneE164(body.phone ?? '');
    return HttpResponse.json({
      phone,
      sent: true,
      message: 'OTP sent (use 123456 in dev mode)',
    });
  }),

  http.post(api('/auth/otp/verify'), async ({ request }) => {
    const body = (await request.json()) as { phone?: string; otp?: string };
    if (body.otp !== '123456') {
      return err(401, 'UNAUTHORIZED', 'Invalid OTP');
    }
    const phone = normalizePhoneE164(body.phone ?? '');
    const op = db.operators.find((o) => normalizePhoneE164(o.phone) === phone);
    if (op) {
      const token = `mock-operator:${op.id}`;
      return HttpResponse.json({
        access_token: token,
        token_type: 'bearer',
        user: demoUserForToken(`Bearer ${token}`),
      });
    }
    const farmer = db.farmers.find((f) => normalizePhoneE164(f.phone) === phone) ?? db.farmers[0]!;
    const token = `mock-farmer:${farmer.id}`;
    return HttpResponse.json({
      access_token: token,
      token_type: 'bearer',
      user: demoUserForToken(`Bearer ${token}`),
    });
  }),

  http.get(api('/auth/me'), ({ request }) => {
    const user = demoUserForToken(request.headers.get('authorization'));
    if (!user) return err(401, 'UNAUTHORIZED', 'Not authenticated');
    return HttpResponse.json(user);
  }),

  // Villages
  http.get(api('/villages'), ({ request }) => HttpResponse.json(paginate(db.villages, new URL(request.url)))),
  http.get(api('/villages/:id'), ({ params }) => {
    const v = db.villages.find((x) => x.id === params.id);
    return v ? HttpResponse.json(v) : err(404, 'NOT_FOUND', 'Village not found');
  }),
  http.post(api('/villages'), async ({ request }) => {
    const body = (await request.json()) as Partial<(typeof db.villages)[0]>;
    const v = {
      id: makeId('vil'),
      name: body.name ?? 'New Village',
      district: body.district ?? 'Indore',
      lat: String(body.lat ?? 22.75),
      lng: String(body.lng ?? 75.82),
      bigha_to_acre: String(body.bigha_to_acre ?? '0.6250'),
    };
    db.villages.unshift(v);
    return HttpResponse.json(v, { status: 201 });
  }),
  http.patch(api('/villages/:id'), async ({ params, request }) => {
    const v = db.villages.find((x) => x.id === params.id);
    if (!v) return err(404, 'NOT_FOUND', 'Village not found');
    const body = (await request.json()) as Partial<typeof v>;
    Object.assign(v, body);
    return HttpResponse.json(v);
  }),

  // Farmer Groups
  http.get(api('/farmer-groups'), ({ request }) => HttpResponse.json(paginate(db.groups, new URL(request.url)))),
  http.get(api('/farmer-groups/:id'), ({ params }) => {
    const g = db.groups.find((x) => x.id === params.id);
    return g ? HttpResponse.json(g) : err(404, 'NOT_FOUND', 'Group not found');
  }),
  http.post(api('/farmer-groups'), async ({ request }) => {
    const body = (await request.json()) as { name: string; village_id?: string | null; sarpanch_farmer_id?: string | null };
    const v = db.villages.find((x) => x.id === body.village_id);
    const f = db.farmers.find((x) => x.id === body.sarpanch_farmer_id);
    const g = {
      id: makeId('grp'),
      name: body.name,
      village_id: body.village_id ?? null,
      village_name: v?.name ?? null,
      sarpanch_farmer_id: body.sarpanch_farmer_id ?? null,
      sarpanch_name: f?.name ?? null,
      member_count: 0,
      rates: [],
    };
    db.groups.unshift(g);
    return HttpResponse.json(g, { status: 201 });
  }),
  http.patch(api('/farmer-groups/:id'), async ({ params, request }) => {
    const g = db.groups.find((x) => x.id === params.id);
    if (!g) return err(404, 'NOT_FOUND', 'Group not found');
    const body = (await request.json()) as Partial<typeof g>;
    if (body.sarpanch_farmer_id !== undefined) {
      g.sarpanch_farmer_id = body.sarpanch_farmer_id;
      g.sarpanch_name = db.farmers.find((x) => x.id === body.sarpanch_farmer_id)?.name ?? null;
    }
    if (body.name) g.name = body.name;
    return HttpResponse.json(g);
  }),
  http.get(api('/farmer-groups/:id/rates'), ({ params }) => {
    const g = db.groups.find((x) => x.id === params.id);
    return g ? HttpResponse.json(g.rates ?? []) : err(404, 'NOT_FOUND', 'Group not found');
  }),
  http.post(api('/farmer-groups/:id/rates'), async ({ params, request }) => {
    const g = db.groups.find((x) => x.id === params.id);
    if (!g) return err(404, 'NOT_FOUND', 'Group not found');
    const body = (await request.json()) as { service_id: string; rate: string };
    const svc = db.services.find((s) => s.id === body.service_id);
    const rateObj = {
      service_id: body.service_id,
      service_code: svc?.code,
      service_name: svc?.name,
      standard_rate: svc?.rate,
      rate: toBig(body.rate).toFixed(2),
    };
    g.rates = [...(g.rates ?? []).filter((r) => r.service_id !== body.service_id), rateObj];
    return HttpResponse.json(rateObj);
  }),
  http.delete(api('/farmer-groups/:id/rates/:serviceId'), ({ params }) => {
    const g = db.groups.find((x) => x.id === params.id);
    if (g) g.rates = (g.rates ?? []).filter((r) => r.service_id !== params.serviceId);
    return new HttpResponse(null, { status: 204 });
  }),

  // Farmers
  http.get(api('/farmers'), ({ request }) => {
    const url = new URL(request.url);
    const search = (url.searchParams.get('search') ?? '').toLowerCase().trim();
    const villageId = url.searchParams.get('village_id');
    const groupId = url.searchParams.get('group_id');
    const filtered = db.farmers.filter((f) => {
      if (villageId && f.village_id !== villageId) return false;
      if (groupId && f.group_id !== groupId) return false;
      if (search && !f.name.toLowerCase().includes(search) && !f.phone.includes(search) && !(f.village_name ?? '').toLowerCase().includes(search)) {
        return false;
      }
      return true;
    });
    return HttpResponse.json(paginate(filtered, url));
  }),
  http.get(api('/farmers/:id'), ({ params }) => {
    const f = db.farmers.find((x) => x.id === params.id);
    return f ? HttpResponse.json(f) : err(404, 'NOT_FOUND', 'Farmer not found');
  }),
  http.post(api('/farmers'), async ({ request }) => {
    const body = (await request.json()) as Partial<Farmer>;
    const normalized = normalizePhoneE164(body.phone ?? '');
    const existing = db.farmers.find((f) => normalizePhoneE164(f.phone) === normalized);
    if (existing) {
      return HttpResponse.json({ ...existing, is_existing: true }, { status: 201 });
    }
    const v = db.villages.find((x) => x.id === body.village_id) ?? db.villages[0]!;
    const g = db.groups.find((x) => x.id === body.group_id);
    const farmer: Farmer = {
      id: makeId('frm'),
      name: body.name ?? 'New Farmer',
      phone: normalized,
      village_id: v.id,
      village_name: v.name,
      group_id: g?.id ?? null,
      group_name: g?.name ?? null,
      address_note: body.address_note ?? null,
      language: body.language ?? 'hi',
      created_via: body.created_via ?? 'staff',
      outstanding_balance: '0.00',
      created_at: new Date().toISOString(),
    };
    db.farmers.unshift(farmer);
    return HttpResponse.json(farmer, { status: 201 });
  }),
  http.patch(api('/farmers/:id'), async ({ params, request }) => {
    const f = db.farmers.find((x) => x.id === params.id);
    if (!f) return err(404, 'NOT_FOUND', 'Farmer not found');
    const body = (await request.json()) as Partial<Farmer>;
    Object.assign(f, body);
    if (body.village_id) f.village_name = db.villages.find((v) => v.id === body.village_id)?.name ?? f.village_name;
    if (body.group_id !== undefined) f.group_name = db.groups.find((g) => g.id === body.group_id)?.name ?? null;
    return HttpResponse.json(f);
  }),
  http.get(api('/farmers/:id/fields'), ({ params }) => {
    return HttpResponse.json(db.fields.filter((fld) => fld.farmer_id === params.id));
  }),
  http.get(api('/farmers/:id/history'), ({ params }) => {
    return HttpResponse.json(db.bookings.filter((b) => b.farmer_id === params.id));
  }),
  http.get(api('/farmers/:id/ledger'), ({ params }) => {
    const farmerInvoices = db.invoices.filter((i) => i.farmer_id === params.id && i.status !== 'void');
    const farmerPayments = db.payments.filter((p) => p.farmer_id === params.id && !p.reversed);
    const totalBilled = farmerInvoices.reduce((acc, i) => addMoney(acc, i.total), '0.00');
    const totalPaid = farmerPayments.reduce((acc, p) => addMoney(acc, p.amount), '0.00');
    const entries = [
      ...farmerInvoices.map((i) => ({
        id: i.id,
        date: i.issued_at,
        type: 'invoice' as const,
        reference: i.invoice_number,
        description: i.lines[0]?.description ?? 'Service Invoice',
        debit: i.total,
        credit: '0.00',
        running_balance: '0.00',
      })),
      ...farmerPayments.map((p) => ({
        id: p.id,
        date: p.paid_at,
        type: 'payment' as const,
        reference: p.reference ?? p.method.toUpperCase(),
        description: `Payment (${p.method.toUpperCase()}) for ${p.invoice_number ?? ''}`,
        debit: '0.00',
        credit: p.amount,
        running_balance: '0.00',
      })),
    ].sort((a, b) => new Date(a.date).getTime() - new Date(b.date).getTime());

    let run = '0.00';
    for (const e of entries) {
      run = subMoney(addMoney(run, e.debit), e.credit);
      e.running_balance = run;
    }

    return HttpResponse.json({
      farmer_id: params.id,
      total_billed: totalBilled,
      total_paid: totalPaid,
      balance: subMoney(totalBilled, totalPaid),
      entries,
    });
  }),

  // Fields
  http.get(api('/fields'), ({ request }) => {
    const url = new URL(request.url);
    const farmerId = url.searchParams.get('farmer_id');
    const villageId = url.searchParams.get('village_id');
    const list = db.fields.filter((f) => (!farmerId || f.farmer_id === farmerId) && (!villageId || f.village_id === villageId));
    return HttpResponse.json(paginate(list, url));
  }),
  http.post(api('/fields'), async ({ request }) => {
    const body = (await request.json()) as Partial<Field>;
    const farmer = db.farmers.find((f) => f.id === body.farmer_id);
    const v = db.villages.find((x) => x.id === (body.village_id ?? farmer?.village_id)) ?? db.villages[0]!;
    const unit = body.entered_unit ?? 'acre';
    const val = String(body.entered_value ?? '1');
    const areaAcres = unit === 'bigha' ? bighaToAcres(val, v.bigha_to_acre) : toBig(val).toFixed(4);
    const fld: Field = {
      id: makeId('fld'),
      farmer_id: body.farmer_id ?? db.farmers[0]!.id,
      village_id: v.id,
      village_name: v.name,
      name: body.name ?? 'New Field',
      entered_value: val,
      entered_unit: unit,
      area_acres: areaAcres,
      crop: body.crop ?? 'soybean',
      lat: v.lat,
      lng: v.lng,
    };
    db.fields.unshift(fld);
    return HttpResponse.json(fld, { status: 201 });
  }),
  http.patch(api('/fields/:id'), async ({ params, request }) => {
    const fld = db.fields.find((x) => x.id === params.id);
    if (!fld) return err(404, 'NOT_FOUND', 'Field not found');
    const body = (await request.json()) as Partial<Field>;
    Object.assign(fld, body);
    const v = db.villages.find((x) => x.id === fld.village_id);
    if (v && fld.entered_unit === 'bigha') {
      fld.area_acres = bighaToAcres(fld.entered_value, v.bigha_to_acre);
    } else {
      fld.area_acres = toBig(fld.entered_value).toFixed(4);
    }
    return HttpResponse.json(fld);
  }),
  http.delete(api('/fields/:id'), ({ params }) => {
    const idx = db.fields.findIndex((x) => x.id === params.id);
    if (idx === -1) return err(404, 'NOT_FOUND', 'Field not found');
    const hasOpen = db.bookings.some(
      (b) => b.field_id === params.id && ['requested', 'scheduled', 'in_progress'].includes(b.status),
    );
    if (hasOpen) {
      return err(409, 'FIELD_HAS_OPEN_BOOKINGS', 'Field has active bookings and cannot be deleted');
    }
    db.fields.splice(idx, 1);
    return new HttpResponse(null, { status: 204 });
  }),

  // Services
  http.get(api('/services'), ({ request }) => {
    const url = new URL(request.url);
    const activeOnly = url.searchParams.get('active_only') === 'true';
    const list = activeOnly ? db.services.filter((s) => s.active) : db.services;
    return HttpResponse.json(paginate(list, url));
  }),
  http.patch(api('/services/:id'), async ({ params, request }) => {
    const svc = db.services.find((x) => x.id === params.id);
    if (!svc) return err(404, 'NOT_FOUND', 'Service not found');
    const body = (await request.json()) as Partial<typeof svc>;
    const before = { rate: svc.rate, throughput: svc.throughput_acres_per_hour, active: svc.active };
    Object.assign(svc, body);
    db.auditLogs.unshift({
      id: makeId('aud'),
      entity: 'service',
      entity_id: svc.id,
      action: 'update',
      actor_name: 'Owner',
      before,
      after: { rate: svc.rate, throughput: svc.throughput_acres_per_hour, active: svc.active },
      created_at: new Date().toISOString(),
    });
    return HttpResponse.json(svc);
  }),

  // Machines
  http.get(api('/machines/service-due'), () => {
    const due = db.machines
      .map((m) => {
        const diff = Number(m.engine_hours) - Number(m.last_service_at_hours);
        const remaining = Number(m.service_interval_hours) - diff;
        return {
          machine_id: m.id,
          code: m.code,
          type: m.type,
          engine_hours: m.engine_hours,
          last_service_at_hours: m.last_service_at_hours,
          service_interval_hours: m.service_interval_hours,
          remaining_hours: remaining.toFixed(2),
          overdue: remaining <= 0,
        };
      })
      .filter((x) => Number(x.remaining_hours) <= 50)
      .sort((a, b) => Number(a.remaining_hours) - Number(b.remaining_hours));
    return HttpResponse.json(due);
  }),
  http.get(api('/machines'), ({ request }) => {
    const url = new URL(request.url);
    const type = url.searchParams.get('type');
    const status = url.searchParams.get('status');
    const list = db.machines.filter((m) => (!type || m.type === type) && (!status || m.status === status));
    return HttpResponse.json(paginate(list, url));
  }),
  http.get(api('/machines/:id'), ({ params }) => {
    const m = db.machines.find((x) => x.id === params.id);
    return m ? HttpResponse.json(m) : err(404, 'NOT_FOUND', 'Machine not found');
  }),
  http.post(api('/machines'), async ({ request }) => {
    const body = (await request.json()) as Partial<Machine>;
    const m: Machine = {
      id: makeId('mch'),
      code: body.code ?? 'TR-99',
      type: body.type ?? 'tractor',
      status: body.status ?? 'available',
      engine_hours: toBig(body.engine_hours ?? 0).toFixed(2),
      service_interval_hours: toBig(body.service_interval_hours ?? 250).toFixed(2),
      last_service_at_hours: toBig(body.last_service_at_hours ?? 0).toFixed(2),
      purchase_date: body.purchase_date ?? todayIST(),
    };
    db.machines.unshift(m);
    return HttpResponse.json(m, { status: 201 });
  }),
  http.patch(api('/machines/:id'), async ({ params, request }) => {
    const m = db.machines.find((x) => x.id === params.id);
    if (!m) return err(404, 'NOT_FOUND', 'Machine not found');
    Object.assign(m, await request.json());
    return HttpResponse.json(m);
  }),
  http.get(api('/machines/:id/service-logs'), ({ params, request }) => {
    const list = db.serviceLogs.filter((s) => s.machine_id === params.id);
    return HttpResponse.json(paginate(list, new URL(request.url)));
  }),
  http.post(api('/machines/:id/service-logs'), async ({ params, request }) => {
    const m = db.machines.find((x) => x.id === params.id);
    if (!m) return err(404, 'NOT_FOUND', 'Machine not found');
    const body = (await request.json()) as {
      kind: 'service' | 'repair';
      at_engine_hours: number | string;
      cost: string;
      notes?: string;
      parts?: Array<{ spare_part_id: string; qty_used: number }>;
    };
    const partsDetailed = (body.parts ?? []).map((p) => {
      const sp = db.spareParts.find((x) => x.id === p.spare_part_id);
      if (sp) sp.qty_on_hand = Math.max(0, sp.qty_on_hand - p.qty_used);
      return { ...p, spare_part_name: sp?.name };
    });
    const log = {
      id: makeId('svc'),
      machine_id: m.id,
      kind: body.kind,
      at_engine_hours: toBig(body.at_engine_hours).toFixed(2),
      cost: toBig(body.cost).toFixed(2),
      notes: body.notes ?? '',
      parts: partsDetailed,
      created_at: new Date().toISOString(),
    };
    db.serviceLogs.unshift(log);
    if (body.kind === 'service') m.last_service_at_hours = log.at_engine_hours;
    if (m.status === 'in_service') m.status = 'available';
    return HttpResponse.json(log, { status: 201 });
  }),
  http.post(api('/machines/:id/breakdowns'), async ({ params, request }) => {
    const m = db.machines.find((x) => x.id === params.id);
    if (!m) return err(404, 'NOT_FOUND', 'Machine not found');
    const body = (await request.json()) as { description: string; job_id?: string | null };
    m.status = 'broken';
    const released: string[] = [];
    for (const b of db.bookings) {
      if (b.status === 'scheduled' && b.allocations?.some((a) => a.resource_id === m.id)) {
        b.status = 'requested';
        b.allocations = [];
        b.scheduled_start = null;
        b.scheduled_end = null;
        released.push(b.id);
      }
    }
    const bd = {
      id: makeId('brk'),
      machine_id: m.id,
      machine_code: m.code,
      job_id: body.job_id ?? null,
      description: body.description,
      status: 'open' as const,
      reported_at: new Date().toISOString(),
      released_booking_ids: released,
    };
    db.breakdowns.unshift(bd);
    return HttpResponse.json({ breakdown: bd, released_booking_ids: released }, { status: 201 });
  }),

  // Breakdowns
  http.get(api('/breakdowns'), ({ request }) => {
    const url = new URL(request.url);
    const status = url.searchParams.get('status');
    const list = status ? db.breakdowns.filter((b) => b.status === status) : db.breakdowns;
    return HttpResponse.json(paginate(list, url));
  }),
  http.post(api('/breakdowns/:id/resolve'), async ({ params, request }) => {
    const bd = db.breakdowns.find((x) => x.id === params.id);
    if (!bd) return err(404, 'NOT_FOUND', 'Breakdown not found');
    const body = (await request.json()) as { notes?: string; resolved_by?: string };
    bd.status = 'resolved';
    bd.resolved_at = new Date().toISOString();
    bd.notes = body.notes ?? '';
    bd.resolved_by = body.resolved_by ?? 'जगदीश मिस्त्री (Mechanic)';
    const m = db.machines.find((x) => x.id === bd.machine_id);
    if (m) m.status = 'available';
    return HttpResponse.json(bd);
  }),

  // Spare parts
  http.get(api('/spare-parts'), ({ request }) => HttpResponse.json(paginate(db.spareParts, new URL(request.url)))),
  http.post(api('/spare-parts'), async ({ request }) => {
    const body = (await request.json()) as Partial<(typeof db.spareParts)[0]>;
    const sp = {
      id: makeId('sp'),
      name: body.name ?? 'Part',
      sku: body.sku ?? 'SKU-00',
      qty_on_hand: Number(body.qty_on_hand ?? 0),
      reorder_level: Number(body.reorder_level ?? 5),
      unit_cost: toBig(body.unit_cost ?? '0').toFixed(2),
    };
    db.spareParts.unshift(sp);
    return HttpResponse.json(sp, { status: 201 });
  }),
  http.patch(api('/spare-parts/:id'), async ({ params, request }) => {
    const sp = db.spareParts.find((x) => x.id === params.id);
    if (!sp) return err(404, 'NOT_FOUND', 'Part not found');
    Object.assign(sp, await request.json());
    return HttpResponse.json(sp);
  }),
  http.post(api('/spare-parts/:id/adjust'), async ({ params, request }) => {
    const sp = db.spareParts.find((x) => x.id === params.id);
    if (!sp) return err(404, 'NOT_FOUND', 'Part not found');
    const body = (await request.json()) as { delta: number; reason?: string };
    sp.qty_on_hand = Math.max(0, sp.qty_on_hand + Number(body.delta));
    return HttpResponse.json(sp);
  }),

  // Fuel Logs
  http.get(api('/fuel-logs'), ({ request }) => {
    const url = new URL(request.url);
    const machineId = url.searchParams.get('machine_id');
    const list = machineId ? db.fuelLogs.filter((f) => f.machine_id === machineId) : db.fuelLogs;
    return HttpResponse.json(paginate(list, url));
  }),
  http.post(api('/fuel-logs'), async ({ request }) => {
    const body = (await request.json()) as {
      machine_id: string;
      job_id?: string | null;
      litres: number | string;
      amount: string;
      meter_reading: number | string;
    };
    const m = db.machines.find((x) => x.id === body.machine_id);
    const fl = {
      id: makeId('fuel'),
      machine_id: body.machine_id,
      machine_code: m?.code ?? 'MCH',
      job_id: body.job_id ?? null,
      litres: toBig(body.litres).toFixed(2),
      amount: toBig(body.amount).toFixed(2),
      meter_reading: toBig(body.meter_reading).toFixed(2),
      logged_at: new Date().toISOString(),
      logged_by_name: 'Staff',
    };
    db.fuelLogs.unshift(fl);
    return HttpResponse.json(fl, { status: 201 });
  }),

  // Operators
  http.get(api('/operators'), ({ request }) => HttpResponse.json(paginate(db.operators, new URL(request.url)))),
  http.get(api('/operators/:id'), ({ params }) => {
    const op = db.operators.find((x) => x.id === params.id);
    return op ? HttpResponse.json(op) : err(404, 'NOT_FOUND', 'Operator not found');
  }),
  http.post(api('/operators'), async ({ request }) => {
    const body = (await request.json()) as Partial<(typeof db.operators)[0]>;
    const op = {
      id: makeId('op'),
      name: body.name ?? 'Operator',
      phone: normalizePhoneE164(body.phone ?? '+919826000099'),
      skills: body.skills ?? ['tractor'],
      hourly_rate: toBig(body.hourly_rate ?? '150').toFixed(2),
      shift_start: body.shift_start ?? '06:00',
      shift_end: body.shift_end ?? '18:00',
      works_days: body.works_days ?? [0, 1, 2, 3, 4, 5, 6],
      is_active: true,
    };
    db.operators.unshift(op);
    return HttpResponse.json(op, { status: 201 });
  }),
  http.patch(api('/operators/:id'), async ({ params, request }) => {
    const op = db.operators.find((x) => x.id === params.id);
    if (!op) return err(404, 'NOT_FOUND', 'Operator not found');
    Object.assign(op, await request.json());
    return HttpResponse.json(op);
  }),
  http.get(api('/operators/:id/leaves'), ({ params }) => {
    return HttpResponse.json(db.operatorLeaves.filter((l) => l.operator_id === params.id));
  }),
  http.post(api('/operators/:id/leaves'), async ({ params, request }) => {
    const body = (await request.json()) as { from_date: string; to_date: string; reason?: string };
    const lv = { id: makeId('lv'), operator_id: String(params.id), ...body };
    db.operatorLeaves.unshift(lv);
    return HttpResponse.json(lv, { status: 201 });
  }),
  http.delete(api('/operators/:id/leaves/:leaveId'), ({ params }) => {
    db.operatorLeaves = db.operatorLeaves.filter((l) => l.id !== params.leaveId);
    return new HttpResponse(null, { status: 204 });
  }),
  http.get(api('/operators/:id/payroll'), ({ params, request }) => {
    const op = db.operators.find((x) => x.id === params.id) ?? db.operators[0]!;
    const url = new URL(request.url);
    const opJobs = db.jobs.filter((j) => j.operator_id === op.id && ['completed', 'confirmed', 'disputed', 'verified'].includes(j.status));
    const rows = opJobs.map((j) => {
      const hrs = j.billable_hours ?? '2.00';
      return {
        job_id: j.id,
        booking_id: j.booking_id,
        date: j.completed_at ?? j.scheduled_start ?? new Date().toISOString(),
        farmer_name: j.farmer_name,
        service_name: j.service_name,
        hours: hrs,
        amount: mulMoney(hrs, op.hourly_rate),
      };
    });
    const totalHours = rows.reduce((acc, r) => addMoney(acc, r.hours), '0.00');
    const totalPay = rows.reduce((acc, r) => addMoney(acc, r.amount), '0.00');
    return HttpResponse.json({
      operator_id: op.id,
      from_date: url.searchParams.get('from') ?? undefined,
      to_date: url.searchParams.get('to') ?? undefined,
      hourly_rate: op.hourly_rate,
      total_hours: totalHours,
      total_pay: totalPay,
      jobs: rows,
    });
  }),
  http.post(api('/operators/:id/payroll/pay'), async ({ params, request }) => {
    const op = db.operators.find((x) => x.id === params.id) ?? db.operators[0]!;
    const body = (await request.json()) as { amount?: string; from_date?: string; to_date?: string };
    const amt = body.amount ?? '1200.00';
    const exp = {
      id: makeId('exp'),
      category: 'operator_pay',
      amount: toBig(amt).toFixed(2),
      date: todayIST(),
      description: `Payroll: ${op.name} (${body.from_date ?? ''}–${body.to_date ?? ''})`,
      method: 'upi' as const,
    };
    db.expenses.unshift(exp);
    return HttpResponse.json({ expense_id: exp.id, amount: exp.amount });
  }),

  // Tool items & rentals
  http.get(api('/tool-items/availability'), ({ request }) => {
    const type = new URL(request.url).searchParams.get('type');
    const list = db.toolItems.filter((t) => t.status === 'in_store' && (!type || t.type === type));
    return HttpResponse.json(list);
  }),
  http.get(api('/tool-items'), ({ request }) => {
    const url = new URL(request.url);
    const type = url.searchParams.get('type');
    const status = url.searchParams.get('status');
    const list = db.toolItems.filter((t) => (!type || t.type === type) && (!status || t.status === status));
    return HttpResponse.json(paginate(list, url));
  }),
  http.get(api('/tool-rentals'), ({ request }) => {
    const url = new URL(request.url);
    const status = url.searchParams.get('status');
    const list = status ? db.toolRentals.filter((r) => r.status === status) : db.toolRentals;
    return HttpResponse.json(paginate(list, url));
  }),
  http.post(api('/tool-rentals/checkout'), async ({ request }) => {
    const body = (await request.json()) as {
      tool_item_id: string;
      farmer_id: string;
      due_at: string;
      out_condition?: string;
    };
    const item = db.toolItems.find((t) => t.id === body.tool_item_id);
    const farmer = db.farmers.find((f) => f.id === body.farmer_id);
    if (!item || !farmer) return err(404, 'NOT_FOUND', 'Tool item or farmer not found');
    item.status = 'rented';
    const rental: ToolRental = {
      id: makeId('tr'),
      tool_item_id: item.id,
      tool_code: item.code,
      tool_type: item.type,
      farmer_id: farmer.id,
      farmer_name: farmer.name,
      farmer_phone: farmer.phone,
      village_name: farmer.village_name ?? undefined,
      checked_out_at: new Date().toISOString(),
      due_at: body.due_at,
      out_condition: body.out_condition ?? 'good',
      deposit_amount: '1000.00',
      status: 'out',
    };
    db.toolRentals.unshift(rental);
    return HttpResponse.json(rental, { status: 201 });
  }),
  http.post(api('/tool-rentals/:id/return'), async ({ params, request }) => {
    const r = db.toolRentals.find((x) => x.id === params.id);
    if (!r) return err(404, 'NOT_FOUND', 'Rental not found');
    const body = (await request.json()) as { in_condition: string; damage_deduction?: string };
    const lateDays = calculateLateDays(r.due_at);
    const lateFee = mulMoney(lateDays, '300.00');
    const dmg = toBig(body.damage_deduction ?? '0');
    const cappedDmg = dmg.gt(1000) ? '1000.00' : dmg.toFixed(2);
    const refund = subMoney('1000.00', cappedDmg);
    r.status = 'returned';
    r.returned_at = new Date().toISOString();
    r.in_condition = body.in_condition;
    r.damage_deduction = cappedDmg;
    r.deposit_refunded = refund;
    r.late_days = lateDays;
    r.late_fee_amount = lateFee;

    const item = db.toolItems.find((t) => t.id === r.tool_item_id);
    if (item) {
      item.condition = body.in_condition;
      item.status = ['damaged', 'broken', 'repair'].includes(body.in_condition) ? 'repair' : 'in_store';
    }

    let lateFeeInvId: string | null = null;
    let lateFeeInvNum: string | null = null;
    if (lateDays > 0) {
      const f = db.farmers.find((x) => x.id === r.farmer_id);
      const inv: Invoice = {
        id: makeId('inv'),
        invoice_number: `DH-2026-${String(db.invoiceSeq++).padStart(6, '0')}`,
        farmer_id: r.farmer_id,
        farmer_name: r.farmer_name ?? f?.name ?? 'Farmer',
        farmer_phone: r.farmer_phone,
        village_id: f?.village_id ?? db.villages[0]!.id,
        village_name: r.village_name ?? f?.village_name ?? 'Indore',
        status: 'issued',
        subtotal: lateFee,
        tax: '0.00',
        total: lateFee,
        paid_amount: '0.00',
        balance: lateFee,
        issued_at: new Date().toISOString(),
        note: 'Machine hire for farming: no GST',
        lines: [
          {
            description: `Late fee: ${r.tool_code} (${lateDays} days × ₹300/day)`,
            qty: String(lateDays),
            unit: 'day',
            rate: '300.00',
            amount: lateFee,
          },
        ],
        payments: [],
      };
      db.invoices.unshift(inv);
      lateFeeInvId = inv.id;
      lateFeeInvNum = inv.invoice_number;
      r.late_fee_invoice_id = inv.id;
      recalcFarmerBalance(r.farmer_id);
    }

    return HttpResponse.json({
      rental: r,
      late_fee_invoice_id: lateFeeInvId,
      late_fee_invoice_number: lateFeeInvNum,
    });
  }),

  // Inbound Requests
  http.get(api('/inbound-requests'), ({ request }) => {
    const url = new URL(request.url);
    const status = url.searchParams.get('status');
    const channel = url.searchParams.get('channel');
    const list = db.inboundRequests.filter((r) => (!status || r.status === status) && (!channel || r.channel === channel));
    return HttpResponse.json(paginate(list, url));
  }),
  http.post(api('/inbound-requests'), async ({ request }) => {
    const body = (await request.json()) as Partial<(typeof db.inboundRequests)[0]>;
    const req = {
      id: makeId('inb'),
      channel: body.channel ?? 'call',
      phone: normalizePhoneE164(body.phone ?? ''),
      note: body.note ?? '',
      media_url: body.media_url ?? null,
      status: 'open' as const,
      created_at: new Date().toISOString(),
    };
    db.inboundRequests.unshift(req);
    return HttpResponse.json(req, { status: 201 });
  }),
  http.post(api('/inbound-requests/:id/convert'), async ({ params, request }) => {
    const inb = db.inboundRequests.find((x) => x.id === params.id);
    if (!inb) return err(404, 'NOT_FOUND', 'Inbound request not found');
    const body = (await request.json()) as {
      farmer_name: string;
      village_id: string;
      field_name: string;
      entered_value: number | string;
      entered_unit: 'acre' | 'bigha';
      service_id: string;
      requested_date: string;
    };
    const v = db.villages.find((x) => x.id === body.village_id) ?? db.villages[0]!;
    let farmer = db.farmers.find((f) => normalizePhoneE164(f.phone) === normalizePhoneE164(inb.phone));
    if (!farmer) {
      farmer = {
        id: makeId('frm'),
        name: body.farmer_name,
        phone: normalizePhoneE164(inb.phone),
        village_id: v.id,
        village_name: v.name,
        group_id: null,
        language: 'hi',
        outstanding_balance: '0.00',
        created_at: new Date().toISOString(),
      };
      db.farmers.unshift(farmer);
    }
    const areaAcres =
      body.entered_unit === 'bigha' ? bighaToAcres(body.entered_value, v.bigha_to_acre) : toBig(body.entered_value).toFixed(4);
    const fld: Field = {
      id: makeId('fld'),
      farmer_id: farmer.id,
      village_id: v.id,
      village_name: v.name,
      name: body.field_name || 'Main Plot',
      entered_value: String(body.entered_value),
      entered_unit: body.entered_unit,
      area_acres: areaAcres,
    };
    db.fields.unshift(fld);
    const svc = db.services.find((s) => s.id === body.service_id) ?? db.services[0]!;
    const estMin = Math.max(30, Math.ceil((Number(areaAcres) / Number(svc.throughput_acres_per_hour || 1)) * 60));
    const bk: Booking = {
      id: makeId('bk'),
      farmer_id: farmer.id,
      farmer_name: farmer.name,
      farmer_phone: farmer.phone,
      village_id: v.id,
      village_name: v.name,
      field_id: fld.id,
      field_name: fld.name,
      area_acres: areaAcres,
      service_id: svc.id,
      service_code: svc.code,
      service_name: svc.name,
      billing_basis: svc.billing_basis,
      rate: svc.rate,
      estimated_minutes: estMin,
      estimated_amount: svc.billing_basis === 'hour' ? mulMoney(svc.rate, (estMin / 60).toFixed(2)) : mulMoney(svc.rate, areaAcres),
      requested_date: body.requested_date,
      status: 'requested',
      notes: inb.note,
      allocations: [],
      created_at: new Date().toISOString(),
    };
    db.bookings.unshift(bk);
    inb.status = 'converted';
    inb.booking_id = bk.id;
    inb.farmer_id = farmer.id;
    inb.farmer_name = farmer.name;
    return HttpResponse.json({ inbound_request: inb, farmer_id: farmer.id, booking_id: bk.id });
  }),
  http.post(api('/inbound-requests/:id/dismiss'), ({ params }) => {
    const inb = db.inboundRequests.find((x) => x.id === params.id);
    if (!inb) return err(404, 'NOT_FOUND', 'Inbound request not found');
    inb.status = 'dismissed';
    return HttpResponse.json(inb);
  }),

  // Bookings & Scheduler
  http.get(api('/bookings/queue'), ({ request }) => {
    const queue = db.bookings
      .filter((b) => b.status === 'requested')
      .sort((a, b) => new Date(a.created_at).getTime() - new Date(b.created_at).getTime());
    return HttpResponse.json(paginate(queue, new URL(request.url)));
  }),
  http.get(api('/bookings'), ({ request }) => {
    const url = new URL(request.url);
    const status = url.searchParams.get('status');
    const village = url.searchParams.get('village');
    const service = url.searchParams.get('service');
    const farmer = url.searchParams.get('farmer');
    const from = url.searchParams.get('from');
    const to = url.searchParams.get('to');
    const list = db.bookings.filter((b) => {
      if (status && b.status !== status) return false;
      if (village && b.village_id !== village) return false;
      if (service && b.service_id !== service) return false;
      if (farmer && b.farmer_id !== farmer && !b.farmer_name.toLowerCase().includes(farmer.toLowerCase())) return false;
      if (from && b.requested_date < from) return false;
      if (to && b.requested_date > to) return false;
      return true;
    });
    return HttpResponse.json(paginate(list, url));
  }),
  http.get(api('/bookings/:id'), ({ params }) => {
    const b = db.bookings.find((x) => x.id === params.id);
    return b ? HttpResponse.json(b) : err(404, 'NOT_FOUND', 'Booking not found');
  }),
  http.post(api('/bookings'), async ({ request }) => {
    const body = (await request.json()) as {
      farmer_id: string;
      field_id: string;
      service_id: string;
      requested_date: string;
      preferred_window?: string;
      notes?: string;
    };
    const farmer = db.farmers.find((f) => f.id === body.farmer_id) ?? db.farmers[0]!;
    const fld = db.fields.find((x) => x.id === body.field_id) ?? db.fields.find((x) => x.farmer_id === farmer.id) ?? db.fields[0]!;
    const v = db.villages.find((x) => x.id === (fld.village_id ?? farmer.village_id)) ?? db.villages[0]!;
    const svc = db.services.find((s) => s.id === body.service_id) ?? db.services[0]!;
    const estMin = Math.max(30, Math.ceil((Number(fld.area_acres) / Number(svc.throughput_acres_per_hour || 1)) * 60));
    const b: Booking = {
      id: makeId('bk'),
      farmer_id: farmer.id,
      farmer_name: farmer.name,
      farmer_phone: farmer.phone,
      village_id: v.id,
      village_name: v.name,
      field_id: fld.id,
      field_name: fld.name,
      area_acres: String(fld.area_acres),
      service_id: svc.id,
      service_code: svc.code,
      service_name: svc.name,
      billing_basis: svc.billing_basis,
      rate: svc.rate,
      estimated_minutes: estMin,
      estimated_amount: svc.billing_basis === 'hour' ? mulMoney(svc.rate, (estMin / 60).toFixed(2)) : mulMoney(svc.rate, fld.area_acres),
      requested_date: body.requested_date,
      preferred_window: body.preferred_window ?? 'morning',
      status: 'requested',
      notes: body.notes,
      allocations: [],
      created_at: new Date().toISOString(),
    };
    db.bookings.unshift(b);
    pushMockActivity(activityStore, {
      module: 'bookings',
      actor_id: farmer.id,
      actor_name: farmer.name,
      title_en: `New booking: ${farmer.name}`,
      title_hi: `नई बुकिंग: ${farmer.name}`,
      detail_en: `${svc.name} at ${v.name} (${fld.area_acres} ac)`,
      detail_hi: `${v.name} में ${svc.name} (${fld.area_acres} एकड़)`,
      entity_type: 'booking',
      entity_id: b.id,
      farmer_id: farmer.id,
      severity: 'info',
    });
    return HttpResponse.json(b, { status: 201 });
  }),
  http.post(api('/bookings/bulk'), async ({ request }) => {
    const body = (await request.json()) as {
      group_id: string;
      service_id: string;
      requested_date: string;
      items: Array<{ farmer_id: string; field_id: string }>;
    };
    const svc = db.services.find((s) => s.id === body.service_id) ?? db.services[0]!;
    const created: Booking[] = [];
    for (const item of body.items) {
      const f = db.farmers.find((x) => x.id === item.farmer_id);
      const fld = db.fields.find((x) => x.id === item.field_id);
      if (!f || !fld) continue;
      const v = db.villages.find((x) => x.id === (fld.village_id ?? f.village_id)) ?? db.villages[0]!;
      const estMin = Math.max(30, Math.ceil((Number(fld.area_acres) / Number(svc.throughput_acres_per_hour || 1)) * 60));
      const bk: Booking = {
        id: makeId('bk'),
        farmer_id: f.id,
        farmer_name: f.name,
        farmer_phone: f.phone,
        village_id: v.id,
        village_name: v.name,
        field_id: fld.id,
        field_name: fld.name,
        area_acres: String(fld.area_acres),
        service_id: svc.id,
        service_code: svc.code,
        service_name: svc.name,
        billing_basis: svc.billing_basis,
        rate: svc.rate,
        estimated_minutes: estMin,
        estimated_amount: mulMoney(svc.rate, fld.area_acres),
        requested_date: body.requested_date,
        group_id: body.group_id,
        status: 'requested',
        allocations: [],
        created_at: new Date().toISOString(),
      };
      db.bookings.unshift(bk);
      created.push(bk);
    }
    return HttpResponse.json(created, { status: 201 });
  }),
  http.patch(api('/bookings/:id'), async ({ params, request }) => {
    const b = db.bookings.find((x) => x.id === params.id);
    if (!b) return err(404, 'NOT_FOUND', 'Booking not found');
    Object.assign(b, await request.json());
    return HttpResponse.json(b);
  }),
  http.post(api('/bookings/:id/cancel'), async ({ params, request }) => {
    const b = db.bookings.find((x) => x.id === params.id);
    if (!b) return err(404, 'NOT_FOUND', 'Booking not found');
    const body = (await request.json()) as { reason?: string };
    b.status = 'cancelled';
    b.cancel_reason = body.reason ?? '';
    b.allocations = [];
    return HttpResponse.json(b);
  }),
  http.get(api('/availability'), ({ request }) => {
    const url = new URL(request.url);
    const serviceId = url.searchParams.get('service_id') ?? db.services[0]!.id;
    const start = url.searchParams.get('start') ?? new Date().toISOString();
    const end = url.searchParams.get('end') ?? new Date(Date.now() + 3600000).toISOString();
    const villageId = url.searchParams.get('village_id');
    const reqDate = todayIST(new Date(start));
    const svc = db.services.find((s) => s.id === serviceId) ?? db.services[0]!;

    const freeMachines: Record<
      string,
      Array<{
        id: string;
        code: string;
        type: Machine['type'];
        engine_hours: string;
        travel_minutes_from_previous: number | null;
        earliest_feasible_start: string | null;
      }>
    > = {};

    for (const req of svc.requirements) {
      const candidates = db.machines.filter((m) => m.type === req.machine_type && m.status === 'available');
      freeMachines[req.machine_type] = candidates.map((m) => {
        const prev = db.bookings
          .filter(
            (b) =>
              b.requested_date === reqDate &&
              b.status !== 'cancelled' &&
              b.scheduled_end &&
              new Date(b.scheduled_end).getTime() <= new Date(start).getTime() &&
              b.allocations?.some((a) => a.resource_id === m.id),
          )
          .sort((a, b) => new Date(b.scheduled_end!).getTime() - new Date(a.scheduled_end!).getTime())[0];

        const travelMin =
          villageId && prev
            ? travelMinutesBetween(db, prev.village_id, villageId, m.type)
            : villageId
              ? travelMinutesBetween(db, DEPOT_ID, villageId, m.type)
              : null;
        const earliest =
          prev && travelMin !== null
            ? new Date(new Date(prev.scheduled_end!).getTime() + Math.ceil(travelMin) * 60000).toISOString()
            : start;
        return {
          id: m.id,
          code: m.code,
          type: m.type,
          engine_hours: m.engine_hours,
          travel_minutes_from_previous: travelMin,
          earliest_feasible_start: earliest,
        };
      });
    }

    const freeOperators = db.operators.filter((o) => o.is_active).map((o) => ({
      id: o.id,
      name: o.name,
      skills: o.skills,
      travel_minutes_from_previous: villageId ? 20 : null,
      earliest_feasible_start: start,
    }));

    return HttpResponse.json({
      service_id: serviceId,
      start,
      end,
      buffered_end: end,
      free_machines: freeMachines,
      free_operators: freeOperators,
      can_schedule: freeOperators.length > 0,
    });
  }),
  http.post(api('/bookings/:id/schedule'), async ({ params, request }) => {
    const b = db.bookings.find((x) => x.id === params.id);
    if (!b) return err(404, 'NOT_FOUND', 'Booking not found');
    const body = (await request.json()) as {
      start: string;
      end?: string;
      machine_ids?: string[] | null;
      operator_id?: string | null;
    };
    const startIso = new Date(body.start).toISOString();
    const endIso = body.end
      ? new Date(body.end).toISOString()
      : new Date(new Date(startIso).getTime() + (b.estimated_minutes ?? b.est_duration_minutes ?? 60) * 60000).toISOString();

    const svc = db.services.find((s) => s.id === b.service_id);
    const machineIds =
      body.machine_ids && body.machine_ids.length > 0
        ? body.machine_ids
        : (svc?.requirements ?? [])
            .map((r) => db.machines.find((m) => m.type === r.machine_type && m.status === 'available')?.id)
            .filter((id): id is string => Boolean(id));
    const operatorId = body.operator_id ?? db.operators[0]?.id ?? null;

    const conflict = checkTravelAndConflict(b, startIso, endIso, machineIds, operatorId);
    if (conflict) return conflict;

    b.status = 'scheduled';
    b.requested_date = todayIST(new Date(startIso));
    b.scheduled_start = startIso;
    b.scheduled_end = endIso;
    b.allocations = [
      ...machineIds.map((id) => {
        const m = db.machines.find((x) => x.id === id);
        return {
          id: makeId('alc'),
          booking_id: b.id,
          resource_type: 'machine' as const,
          resource_id: id,
          resource_label: m?.code ?? 'MCH',
          machine_type: m?.type,
          start: startIso,
          end: endIso,
        };
      }),
      ...(operatorId
        ? [
            {
              id: makeId('alc'),
              booking_id: b.id,
              resource_type: 'operator' as const,
              resource_id: operatorId,
              resource_label: db.operators.find((o) => o.id === operatorId)?.name ?? 'OP',
              start: startIso,
              end: endIso,
            },
          ]
        : []),
    ];

    let job = db.jobs.find((j) => j.booking_id === b.id);
    if (!job) {
      const v = db.villages.find((x) => x.id === b.village_id)!;
      job = {
        id: makeId('job'),
        booking_id: b.id,
        farmer_id: b.farmer_id,
        farmer_name: b.farmer_name,
        farmer_phone: b.farmer_phone,
        village_id: b.village_id,
        village_name: b.village_name,
        village_lat: Number(v.lat),
        village_lng: Number(v.lng),
        field_name: b.field_name,
        area_acres: b.area_acres,
        service_id: b.service_id,
        service_code: b.service_code,
        service_name: b.service_name,
        rate: b.rate,
        billing_basis: b.billing_basis,
        operator_id: operatorId,
        operator_name: db.operators.find((o) => o.id === operatorId)?.name ?? null,
        machine_ids: machineIds,
        machine_codes: machineIds.map((id) => db.machines.find((m) => m.id === id)?.code ?? ''),
        status: 'assigned',
        scheduled_start: startIso,
        scheduled_end: endIso,
        last_known_meter: db.machines.find((m) => m.id === machineIds[0])?.engine_hours ?? '100.00',
        downtimes: [],
        photos: [],
        estimated_amount: b.estimated_amount,
      };
      db.jobs.unshift(job);
      b.job_id = job.id;
    }

    return HttpResponse.json({ booking: b, job_id: job.id, allocations: b.allocations });
  }),
  http.post(api('/bookings/:id/reschedule'), async ({ params, request }) => {
    const b = db.bookings.find((x) => x.id === params.id);
    if (!b) return err(404, 'NOT_FOUND', 'Booking not found');
    const body = (await request.json()) as {
      start: string;
      machine_ids?: string[] | null;
      operator_id?: string | null;
    };
    const startIso = new Date(body.start).toISOString();
    const endIso = new Date(new Date(startIso).getTime() + (b.estimated_minutes ?? b.est_duration_minutes ?? 60) * 60000).toISOString();
    const machineIds =
      body.machine_ids ??
      b.allocations?.filter((a) => a.resource_type === 'machine').map((a) => a.resource_id) ??
      [];
    const operatorId =
      body.operator_id ??
      b.allocations?.find((a) => a.resource_type === 'operator')?.resource_id ??
      null;
    const conflict = checkTravelAndConflict(b, startIso, endIso, machineIds, operatorId);
    if (conflict) return conflict;

    b.scheduled_start = startIso;
    b.scheduled_end = endIso;
    b.requested_date = todayIST(new Date(startIso));
    b.allocations = (b.allocations ?? []).map((a) => ({ ...a, start: startIso, end: endIso }));
    return HttpResponse.json({ booking: b, job_id: b.job_id, allocations: b.allocations });
  }),
  http.post(api('/bookings/:id/unschedule'), ({ params }) => {
    const b = db.bookings.find((x) => x.id === params.id);
    if (!b) return err(404, 'NOT_FOUND', 'Booking not found');
    b.status = 'requested';
    b.scheduled_start = null;
    b.scheduled_end = null;
    b.allocations = [];
    return HttpResponse.json(b);
  }),
  http.get(api('/schedule'), ({ request }) => {
    const url = new URL(request.url);
    const from = url.searchParams.get('from');
    const to = url.searchParams.get('to');
    const resourceType = url.searchParams.get('resource_type');
    const items = [];
    for (const b of db.bookings) {
      if (b.status === 'cancelled' || !b.scheduled_start || !b.scheduled_end) continue;
      if (from && b.requested_date < from.slice(0, 10)) continue;
      if (to && b.requested_date > to.slice(0, 10)) continue;
      for (const a of b.allocations ?? []) {
        if (resourceType && a.resource_type !== resourceType) continue;
        items.push({
          booking_id: b.id,
          job_id: b.job_id ?? null,
          resource_type: a.resource_type,
          resource_id: a.resource_id,
          resource_label: a.resource_label,
          machine_type: a.machine_type,
          service_code: b.service_code,
          service_name: b.service_name,
          farmer_name: b.farmer_name,
          village_id: b.village_id,
          village_name: b.village_name,
          status: b.status,
          start: a.start,
          end: a.end,
        });
      }
    }
    return HttpResponse.json(items);
  }),

  // Jobs
  http.get(api('/jobs'), ({ request }) => {
    const url = new URL(request.url);
    const status = url.searchParams.get('status');
    const operatorId = url.searchParams.get('operator_id');
    const farmerId = url.searchParams.get('farmer_id');
    const list = db.jobs.filter(
      (j) =>
        (!status || j.status === status) &&
        (!operatorId || j.operator_id === operatorId) &&
        (!farmerId || j.farmer_id === farmerId),
    );
    return HttpResponse.json(paginate(list, url));
  }),
  http.get(api('/jobs/:id'), ({ params }) => {
    const j = db.jobs.find((x) => x.id === params.id);
    return j ? HttpResponse.json(j) : err(404, 'NOT_FOUND', 'Job not found');
  }),
  http.post(api('/jobs/:id/start'), async ({ params, request }) => {
    const j = db.jobs.find((x) => x.id === params.id);
    if (!j) return err(404, 'NOT_FOUND', 'Job not found');
    const body = (await request.json()) as { start_meter: number | string };
    j.start_meter = toBig(body.start_meter).toFixed(2);
    j.status = 'started';
    j.started_at = new Date().toISOString();
    const b = db.bookings.find((x) => x.id === j.booking_id);
    if (b) b.status = 'in_progress';
    return HttpResponse.json(j);
  }),
  http.post(api('/jobs/:id/downtime'), async ({ params, request }) => {
    const j = db.jobs.find((x) => x.id === params.id);
    if (!j) return err(404, 'NOT_FOUND', 'Job not found');
    const body = (await request.json()) as { minutes: number; reason: string; note?: string; billable: boolean };
    const dt = {
      id: makeId('dt'),
      job_id: j.id,
      minutes: body.minutes,
      reason: body.reason,
      note: body.note ?? '',
      billable: body.billable,
      created_at: new Date().toISOString(),
    };
    j.downtimes.push(dt);
    return HttpResponse.json(dt, { status: 201 });
  }),
  http.post(api('/jobs/:id/photos'), async ({ params }) => {
    const j = db.jobs.find((x) => x.id === params.id);
    if (!j) return err(404, 'NOT_FOUND', 'Job not found');
    const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="640" height="400"><rect width="640" height="400" fill="#3a6b49"/><text x="36" y="72" font-family="sans-serif" font-size="24" fill="#fff">Uploaded Job Photo (${j.village_name})</text></svg>`;
    j.photos.push({
      id: makeId('ph'),
      url: `data:image/svg+xml;utf8,${encodeURIComponent(svg)}`,
      caption: 'Field photo',
      uploaded_at: new Date().toISOString(),
    });
    return HttpResponse.json(j);
  }),
  http.post(api('/jobs/:id/complete'), async ({ params, request }) => {
    const j = db.jobs.find((x) => x.id === params.id);
    if (!j) return err(404, 'NOT_FOUND', 'Job not found');
    const body = (await request.json()) as { end_meter: number | string; area_done_acres: number | string };
    const startM = Number(j.start_meter ?? 0);
    if (Number(body.end_meter) < startM) {
      return err(422, 'VALIDATION_ERROR', 'End meter must be greater than or equal to start meter.');
    }
    j.end_meter = toBig(body.end_meter).toFixed(2);
    j.area_done_acres = toBig(body.area_done_acres).toFixed(2);
    const nonBillableMin = j.downtimes.filter((d) => !d.billable).reduce((s, d) => s + d.minutes, 0);
    const rawHours = Math.max(0.25, Number(j.end_meter) - startM - nonBillableMin / 60);
    j.billable_hours = rawHours.toFixed(2);
    j.status = 'completed';
    j.completed_at = new Date().toISOString();
    const b = db.bookings.find((x) => x.id === j.booking_id);
    if (b) b.status = 'completed';
    return HttpResponse.json(j);
  }),
  http.post(api('/jobs/:id/confirm'), async ({ params, request }) => {
    const j = db.jobs.find((x) => x.id === params.id);
    if (!j) return err(404, 'NOT_FOUND', 'Job not found');
    const body = (await request.json()) as { accept: boolean; farmer_note?: string };
    j.farmer_note = body.farmer_note ?? '';
    if (!body.accept) {
      j.status = 'disputed';
      j.dispute_reason = body.farmer_note ?? 'Farmer raised a dispute';
      return HttpResponse.json({ job: j, invoice_id: null, invoice_number: null, followup_booking_id: null });
    }
    j.status = 'verified';
    const inv = createInvoiceForJob(j, j.area_done_acres ?? j.area_acres, j.billable_hours ?? '1.00');
    return HttpResponse.json({
      job: j,
      invoice_id: inv.id,
      invoice_number: inv.invoice_number,
      followup_booking_id: null,
    });
  }),
  http.post(api('/jobs/:id/resolve'), async ({ params, request }) => {
    const j = db.jobs.find((x) => x.id === params.id);
    if (!j) return err(404, 'NOT_FOUND', 'Job not found');
    const body = (await request.json()) as { verified_area_acres: number | string; billable_hours: number | string; reason: string };
    j.verified_area_acres = toBig(body.verified_area_acres).toFixed(2);
    j.billable_hours = toBig(body.billable_hours).toFixed(2);
    j.farmer_note = body.reason;
    j.status = 'verified';
    const inv = createInvoiceForJob(j, j.verified_area_acres, j.billable_hours);
    return HttpResponse.json({
      job: j,
      invoice_id: inv.id,
      invoice_number: inv.invoice_number,
      followup_booking_id: null,
    });
  }),

  // Billing & Payments
  http.get(api('/invoices'), ({ request }) => {
    const url = new URL(request.url);
    const status = url.searchParams.get('status');
    const farmerId = url.searchParams.get('farmer_id');
    const list = db.invoices.filter((i) => (!status || i.status === status) && (!farmerId || i.farmer_id === farmerId));
    return HttpResponse.json(paginate(list, url));
  }),
  http.get(api('/invoices/:id'), ({ params }) => {
    const inv = db.invoices.find((x) => x.id === params.id);
    return inv ? HttpResponse.json(inv) : err(404, 'NOT_FOUND', 'Invoice not found');
  }),
  http.post(api('/invoices/:id/void'), async ({ params, request }) => {
    const inv = db.invoices.find((x) => x.id === params.id);
    if (!inv) return err(404, 'NOT_FOUND', 'Invoice not found');
    const body = (await request.json()) as { reason?: string };
    inv.status = 'void';
    inv.void_reason = body.reason ?? '';
    inv.balance = '0.00';
    recalcFarmerBalance(inv.farmer_id);
    return HttpResponse.json(inv);
  }),
  http.post(api('/invoices/:id/promise'), async ({ params, request }) => {
    const inv = db.invoices.find((x) => x.id === params.id);
    if (!inv) return err(404, 'NOT_FOUND', 'Invoice not found');
    const body = (await request.json()) as { date: string };
    inv.promised_date = body.date;
    return HttpResponse.json(inv);
  }),
  http.post(api('/payments'), async ({ request }) => {
    const body = (await request.json()) as {
      invoice_id: string;
      amount: string;
      method: Payment['method'];
      reference?: string;
    };
    const inv = db.invoices.find((x) => x.id === body.invoice_id);
    if (!inv) return err(404, 'NOT_FOUND', 'Invoice not found');
    const amt = toBig(body.amount).toFixed(2);
    const pmt: Payment = {
      id: makeId('pmt'),
      invoice_id: inv.id,
      invoice_number: inv.invoice_number,
      farmer_id: inv.farmer_id,
      farmer_name: inv.farmer_name,
      amount: amt,
      method: body.method,
      reference: body.reference ?? null,
      paid_at: new Date().toISOString(),
    };
    db.payments.unshift(pmt);
    inv.payments = [...(inv.payments ?? []), pmt];
    inv.paid_amount = addMoney(inv.paid_amount, amt);
    inv.balance = cmpMoney(subMoney(inv.total, inv.paid_amount), '0') < 0 ? '0.00' : subMoney(inv.total, inv.paid_amount);
    inv.status = cmpMoney(inv.balance, '0') === 0 ? 'paid' : 'partially_paid';
    recalcFarmerBalance(inv.farmer_id);
    return HttpResponse.json(pmt, { status: 201 });
  }),
  http.post(api('/farmers/:id/payments'), async ({ params, request }) => {
    const body = (await request.json()) as { amount: string; method: Payment['method']; reference?: string };
    let remaining = toBig(body.amount);
    const openInvoices = db.invoices
      .filter((i) => i.farmer_id === params.id && i.status !== 'void' && cmpMoney(i.balance, '0') > 0)
      .sort((a, b) => new Date(a.issued_at).getTime() - new Date(b.issued_at).getTime());

    const created: Payment[] = [];
    let allocated = '0.00';

    for (const inv of openInvoices) {
      if (remaining.lte(0)) break;
      const due = toBig(inv.balance);
      const apply = remaining.gte(due) ? due : remaining;
      const applyStr = apply.toFixed(2);
      const pmt: Payment = {
        id: makeId('pmt'),
        invoice_id: inv.id,
        invoice_number: inv.invoice_number,
        farmer_id: inv.farmer_id,
        farmer_name: inv.farmer_name,
        amount: applyStr,
        method: body.method,
        reference: body.reference ?? null,
        paid_at: new Date().toISOString(),
      };
      db.payments.unshift(pmt);
      created.push(pmt);
      inv.payments = [...(inv.payments ?? []), pmt];
      inv.paid_amount = addMoney(inv.paid_amount, applyStr);
      inv.balance = subMoney(inv.total, inv.paid_amount);
      inv.status = cmpMoney(inv.balance, '0') === 0 ? 'paid' : 'partially_paid';
      allocated = addMoney(allocated, applyStr);
      remaining = remaining.minus(apply);
    }

    recalcFarmerBalance(String(params.id));
    return HttpResponse.json({
      allocated_total: allocated,
      unallocated_amount: remaining.gt(0) ? remaining.toFixed(2) : '0.00',
      payments: created,
    });
  }),
  http.get(api('/dues'), ({ request }) => {
    const groupBy = new URL(request.url).searchParams.get('group_by') || 'farmer';
    const open = db.invoices.filter((i) => i.status !== 'void' && cmpMoney(i.balance, '0') > 0);
    const map = new Map<
      string,
      {
        id: string;
        name: string;
        village_name?: string;
        phone?: string;
        invoice_count: number;
        total_due: string;
        ageing_0_30: string;
        ageing_31_90: string;
        ageing_90_plus: string;
        oldest_due_date: string;
        promised_date?: string | null;
      }
    >();

    for (const inv of open) {
      const key = groupBy === 'village' ? inv.village_id : inv.farmer_id;
      const age = Math.max(0, Math.floor((Date.now() - new Date(inv.issued_at).getTime()) / 86400000));
      const b0 = age <= 30 ? inv.balance : '0.00';
      const b31 = age > 30 && age <= 90 ? inv.balance : '0.00';
      const b90 = age > 90 ? inv.balance : '0.00';
      const ex = map.get(key);
      if (ex) {
        ex.invoice_count += 1;
        ex.total_due = addMoney(ex.total_due, inv.balance);
        ex.ageing_0_30 = addMoney(ex.ageing_0_30, b0);
        ex.ageing_31_90 = addMoney(ex.ageing_31_90, b31);
        ex.ageing_90_plus = addMoney(ex.ageing_90_plus, b90);
      } else {
        map.set(key, {
          id: key,
          name: groupBy === 'village' ? inv.village_name : inv.farmer_name,
          village_name: inv.village_name,
          phone: inv.farmer_phone,
          invoice_count: 1,
          total_due: inv.balance,
          ageing_0_30: b0,
          ageing_31_90: b31,
          ageing_90_plus: b90,
          oldest_due_date: inv.issued_at,
          promised_date: inv.promised_date,
        });
      }
    }
    return HttpResponse.json(Array.from(map.values()).sort((a, b) => cmpMoney(b.total_due, a.total_due)));
  }),
  http.get(api('/reminders/due'), () => {
    const items = db.invoices
      .filter((i) => i.status !== 'void' && cmpMoney(i.balance, '0') > 0)
      .map((i) => ({
        invoice_id: i.id,
        invoice_number: i.invoice_number,
        farmer_id: i.farmer_id,
        farmer_name: i.farmer_name,
        farmer_phone: i.farmer_phone ?? '',
        village_name: i.village_name,
        balance: i.balance,
        promised_date: i.promised_date,
        days_overdue: Math.max(0, Math.floor((Date.now() - new Date(i.issued_at).getTime()) / 86400000)),
      }))
      .sort((a, b) => b.days_overdue - a.days_overdue);
    return HttpResponse.json(items);
  }),

  // Money (Expenses, Loans, Subsidies)
  http.get(api('/expenses'), ({ request }) => {
    const url = new URL(request.url);
    const cat = url.searchParams.get('category');
    const machineId = url.searchParams.get('machine_id');
    const list = db.expenses.filter((e) => (!cat || e.category === cat) && (!machineId || e.machine_id === machineId));
    return HttpResponse.json(paginate(list, url));
  }),
  http.post(api('/expenses'), async ({ request }) => {
    const body = (await request.json()) as Partial<(typeof db.expenses)[0]>;
    const m = db.machines.find((x) => x.id === body.machine_id);
    const exp = {
      id: makeId('exp'),
      category: body.category ?? 'other',
      machine_id: body.machine_id ?? null,
      machine_code: m?.code ?? null,
      amount: toBig(body.amount ?? '0').toFixed(2),
      date: body.date ?? todayIST(),
      description: body.description ?? '',
      method: body.method ?? 'cash',
    };
    db.expenses.unshift(exp);
    return HttpResponse.json(exp, { status: 201 });
  }),
  http.delete(api('/expenses/:id'), ({ params }) => {
    db.expenses = db.expenses.filter((e) => e.id !== params.id);
    return new HttpResponse(null, { status: 204 });
  }),
  http.get(api('/loans'), ({ request }) => HttpResponse.json(paginate(db.loans, new URL(request.url)))),
  http.post(api('/loans'), async ({ request }) => {
    const body = (await request.json()) as Partial<(typeof db.loans)[0]>;
    const m = db.machines.find((x) => x.id === body.machine_id);
    const loan = {
      id: makeId('ln'),
      lender: body.lender ?? 'Bank',
      machine_id: body.machine_id ?? null,
      machine_code: m?.code ?? null,
      principal: toBig(body.principal ?? '0').toFixed(2),
      outstanding_balance: toBig(body.principal ?? '0').toFixed(2),
      emi_amount: toBig(body.emi_amount ?? '0').toFixed(2),
      total_emis: Number(body.total_emis ?? 36),
      paid_emis: 0,
      next_due_date: body.next_due_date ?? shiftDateString(todayIST(), 30),
    };
    db.loans.unshift(loan);
    return HttpResponse.json(loan, { status: 201 });
  }),
  http.post(api('/loans/:id/pay'), async ({ params }) => {
    const loan = db.loans.find((x) => x.id === params.id);
    if (!loan) return err(404, 'NOT_FOUND', 'Loan not found');
    loan.paid_emis = Math.min(loan.total_emis, loan.paid_emis + 1);
    const nextBal = subMoney(loan.outstanding_balance, mulMoney(loan.emi_amount, '0.82'));
    loan.outstanding_balance = cmpMoney(nextBal, '0') < 0 ? '0.00' : nextBal;
    loan.next_due_date = shiftDateString(loan.next_due_date, 30);
    return HttpResponse.json(loan);
  }),
  http.get(api('/subsidies'), ({ request }) => HttpResponse.json(paginate(db.subsidies, new URL(request.url)))),
  http.post(api('/subsidies'), async ({ request }) => {
    const body = (await request.json()) as Partial<(typeof db.subsidies)[0]>;
    const m = db.machines.find((x) => x.id === body.machine_id);
    const elig = toBig(body.eligible_amount ?? '0').toFixed(2);
    const sub = {
      id: makeId('sub'),
      scheme_name: body.scheme_name ?? 'Scheme',
      machine_id: body.machine_id ?? null,
      machine_code: m?.code ?? null,
      eligible_amount: elig,
      claim_amount: mulMoney(elig, '0.40'),
      status: body.status ?? ('not_filed' as const),
      filed_date: body.filed_date ?? null,
      notes: body.notes ?? '',
    };
    db.subsidies.unshift(sub);
    return HttpResponse.json(sub, { status: 201 });
  }),
  http.patch(api('/subsidies/:id'), async ({ params, request }) => {
    const sub = db.subsidies.find((x) => x.id === params.id);
    if (!sub) return err(404, 'NOT_FOUND', 'Subsidy not found');
    Object.assign(sub, await request.json());
    if (sub.status === 'filed' && !sub.filed_date) sub.filed_date = todayIST();
    if (sub.status === 'received' && !sub.received_date) sub.received_date = todayIST();
    return HttpResponse.json(sub);
  }),

  // Reports, Notifications, Audit, Admin
  http.get(api('/dashboard/summary'), ({ request }) => {
    const period = (new URL(request.url).searchParams.get('period') || 'today') as 'today' | 'week' | 'season';
    return HttpResponse.json(buildSummary(period));
  }),
  http.get(api('/dashboard/machines'), () => HttpResponse.json(buildMachineMetrics())),
  http.get(api('/dashboard/dues-by-village'), () => HttpResponse.json(buildDuesByVillage())),
  http.post(api('/reports/share'), async ({ request }) => {
    const body = (await request.json()) as { scope?: string; expires_in_hours?: number };
    const hours = body.expires_in_hours ?? 72;
    const token = `rpt-${Date.now().toString(36)}`;
    const entry = {
      token,
      scope: body.scope ?? 'summary',
      expires_at: new Date(Date.now() + hours * 3600000).toISOString(),
      created_at: new Date().toISOString(),
    };
    db.sharedReports.unshift(entry);
    return HttpResponse.json(entry, { status: 201 });
  }),
  http.get(api('/reports/shares'), () => HttpResponse.json(db.sharedReports)),
  http.get(api('/public/reports/:token'), ({ params }) => {
    const found = db.sharedReports.find((r) => r.token === params.token);
    if (!found) return err(404, 'NOT_FOUND', 'Report link not found or expired');
    return HttpResponse.json({
      token: found.token,
      scope: found.scope,
      generated_at: new Date().toISOString(),
      expires_at: found.expires_at,
      summary: buildSummary('season'),
      machines: buildMachineMetrics(),
      dues_by_village: buildDuesByVillage(),
    });
  }),
  http.get(api('/exports/:dataset'), ({ params }) => {
    const name = String(params.dataset).replace(/\.csv$/, '');
    const header = 'id,name,extra\n';
    const rows =
      name === 'villages'
        ? db.villages.map((v) => `${v.id},"${v.name}",${v.bigha_to_acre}`).join('\n')
        : name === 'farmers'
          ? db.farmers.map((f) => `${f.id},"${f.name}",${f.phone}`).join('\n')
          : name === 'invoices'
            ? db.invoices.map((i) => `${i.invoice_number},"${i.farmer_name}",${i.balance}`).join('\n')
            : db.bookings.map((b) => `${b.id},"${b.farmer_name}",${b.status}`).join('\n');
    return new HttpResponse(header + rows, {
      headers: {
        'Content-Type': 'text/csv',
        'Content-Disposition': `attachment; filename="${name}.csv"`,
      },
    });
  }),
  http.get(api('/notifications'), ({ request }) => {
    const url = new URL(request.url);
    const farmerId = url.searchParams.get('farmer_id');
    const list = farmerId ? db.notifications.filter((n) => n.farmer_id === farmerId) : db.notifications;
    return HttpResponse.json(paginate(list, url));
  }),
  http.get(api('/audit-log'), ({ request }) => {
    const url = new URL(request.url);
    const entity = url.searchParams.get('entity');
    const entityId = url.searchParams.get('entity_id');
    const list = db.auditLogs.filter((a) => (!entity || a.entity === entity) && (!entityId || a.entity_id === entityId));
    return HttpResponse.json(paginate(list, url));
  }),
  http.post(api('/admin/run-daily-tasks'), () => {
    return HttpResponse.json({
      day_before_job_reminders: 5,
      overdue_payment_reminders: db.invoices.filter((i) => i.status !== 'paid' && i.status !== 'void').length,
      overdue_tool_alerts: db.toolRentals.filter((r) => r.status === 'overdue').length,
      service_due_alerts: db.machines.filter(
        (m) => Number(m.engine_hours) - Number(m.last_service_at_hours) >= Number(m.service_interval_hours),
      ).length,
    });
  }),

  // Geo Endpoints ([lng, lat] order per RFC 7946!)
  http.get(api('/geo/villages'), () => {
    const features: GeoVillageFeature[] = [
      {
        type: 'Feature',
        geometry: { type: 'Point', coordinates: [DEPOT_COORDS.lng, DEPOT_COORDS.lat] },
        properties: {
          id: DEPOT_ID,
          name: DEPOT_NAME,
          district: 'Indore',
          farmers_count: 0,
          pending_bookings: 0,
          scheduled_bookings: 0,
          dues_total: '0.00',
          bigha_to_acre: '0.6250',
          is_depot: true,
        },
      },
      ...db.villages.map((v) => {
        const farmers_count = db.farmers.filter((f) => f.village_id === v.id).length;
        const pending_bookings = db.bookings.filter((b) => b.village_id === v.id && b.status === 'requested').length;
        const scheduled_bookings = db.bookings.filter((b) => b.village_id === v.id && b.status === 'scheduled').length;
        const dues_total = db.invoices
          .filter((i) => i.village_id === v.id && i.status !== 'void')
          .reduce((acc, i) => addMoney(acc, i.balance), '0.00');
        return {
          type: 'Feature' as const,
          geometry: { type: 'Point' as const, coordinates: [Number(v.lng), Number(v.lat)] as [number, number] },
          properties: {
            id: v.id,
            name: v.name,
            district: v.district,
            farmers_count,
            pending_bookings,
            scheduled_bookings,
            dues_total,
            bigha_to_acre: String(v.bigha_to_acre),
            is_depot: false,
          },
        };
      }),
    ];
    return HttpResponse.json({ type: 'FeatureCollection', features });
  }),
  http.get(api('/geo/roads'), () => {
    const vMap = new Map(db.villages.map((v) => [v.id, v]));
    const features = db.roads
      .filter((r) => r.is_active)
      .map((r) => {
        const a = vMap.get(r.village_a_id);
        const b = vMap.get(r.village_b_id);
        if (!a || !b) return null;
        return {
          type: 'Feature' as const,
          geometry: {
            type: 'LineString' as const,
            coordinates: [
              [Number(a.lng), Number(a.lat)],
              [Number(b.lng), Number(b.lat)],
            ],
          },
          properties: { ...r },
        };
      })
      .filter(Boolean);
    return HttpResponse.json({ type: 'FeatureCollection', features });
  }),
  http.get(api('/geo/route'), ({ request }) => {
    const url = new URL(request.url);
    const fromId = url.searchParams.get('from') || DEPOT_ID;
    const toId = url.searchParams.get('to') || db.villages[0]!.id;
    const machineType = url.searchParams.get('machine_type') || 'tractor';
    return HttpResponse.json(computeRoute(db, fromId, toId, machineType));
  }),
  http.get(api('/geo/travel-matrix'), ({ request }) => {
    const machineType = new URL(request.url).searchParams.get('machine_type') || 'tractor';
    return HttpResponse.json(computeTravelMatrix(db, machineType));
  }),
  http.get(api('/geo/bookings'), ({ request }) => {
    const url = new URL(request.url);
    const status = url.searchParams.get('status');
    const date = url.searchParams.get('date');
    const features = db.bookings
      .filter((b) => (!status || b.status === status) && (!date || b.requested_date === date))
      .map((b) => {
        const v = db.villages.find((x) => x.id === b.village_id)!;
        return {
          type: 'Feature',
          geometry: { type: 'Point', coordinates: [Number(v.lng), Number(v.lat)] },
          properties: {
            booking_id: b.id,
            farmer_id: b.farmer_id,
            farmer_name: b.farmer_name,
            service_id: b.service_id,
            service_name: b.service_name,
            village_id: b.village_id,
            village_name: b.village_name,
            status: b.status,
            requested_date: b.requested_date,
            start: b.scheduled_start,
            end: b.scheduled_end,
          },
        };
      });
    return HttpResponse.json({ type: 'FeatureCollection', features });
  }),
  http.get(api('/geo/fleet'), () => {
    const items = db.machines.slice(0, 12).map((m, idx) => {
      const todayBk = db.bookings.find(
        (b) => b.requested_date === todayIST() && b.status !== 'cancelled' && b.allocations?.some((a) => a.resource_id === m.id),
      );
      const v =
        db.villages.find((x) => x.id === (todayBk?.village_id ?? m.village_id)) ??
        db.villages[idx % db.villages.length]!;
      return {
        resource_type: 'machine' as const,
        resource_id: m.id,
        label: m.code,
        machine_type: m.type,
        status: m.status === 'broken' ? 'broken' : m.status === 'in_service' ? 'in_service' : todayBk?.status === 'in_progress' ? 'on_job' : 'available',
        current_village_id: v.id,
        current_village_name: v.name,
        current_job:
          todayBk && todayBk.scheduled_start && todayBk.scheduled_end
            ? { booking_id: todayBk.id, village_name: todayBk.village_name, start: todayBk.scheduled_start, end: todayBk.scheduled_end }
            : null,
        next_job:
          todayBk && todayBk.scheduled_start && todayBk.scheduled_end
            ? {
                booking_id: todayBk.id,
                village_id: todayBk.village_id,
                village_name: todayBk.village_name,
                start: todayBk.scheduled_start,
                end: todayBk.scheduled_end,
              }
            : null,
        geometry: { type: 'Point' as const, coordinates: [Number(v.lng), Number(v.lat)] as [number, number] },
      };
    });
    return HttpResponse.json(items);
  }),
  http.get(api('/geo/day-plan'), ({ request }) => {
    const url = new URL(request.url);
    const date = url.searchParams.get('date') || todayIST();
    const resourceId = url.searchParams.get('resource_id') || db.machines[0]!.id;
    return HttpResponse.json(computeDayPlan(db, date, resourceId));
  }),
  http.post(api('/geo/check-feasibility'), async ({ request }) => {
    const body = (await request.json()) as {
      village_id: string;
      service_id: string;
      start: string;
      end: string;
      resource_ids: string[];
    };
    const startIso = new Date(body.start).toISOString();
    const endIso = new Date(body.end).toISOString();
    const reqDate = todayIST(new Date(startIso));
    const results = body.resource_ids.map((rid) => {
      const m = db.machines.find((x) => x.id === rid);
      const op = db.operators.find((x) => x.id === rid);
      const label = m?.code ?? op?.name ?? rid;
      const type = m ? 'machine' : 'operator';
      const prev = db.bookings
        .filter(
          (b) =>
            b.requested_date === reqDate &&
            b.status !== 'cancelled' &&
            b.scheduled_end &&
            new Date(b.scheduled_end).getTime() <= new Date(startIso).getTime() &&
            b.allocations?.some((a) => a.resource_id === rid),
        )
        .sort((a, b) => new Date(b.scheduled_end!).getTime() - new Date(a.scheduled_end!).getTime())[0];

      const travelMin = prev
        ? travelMinutesBetween(db, prev.village_id, body.village_id, m?.type ?? 'tractor')
        : 0;
      const availMin = prev ? Math.max(0, minutesBetween(prev.scheduled_end!, startIso)) : 180;
      const feasible = travelMin <= availMin;
      return {
        resource_id: rid,
        resource_type: type as 'machine' | 'operator',
        resource_label: label,
        feasible,
        direction: feasible ? null : 'from_previous',
        reason: feasible
          ? null
          : `Needs ${travelMin.toFixed(1)} min travel from ${prev?.village_name ?? 'Depot'}, only ${availMin.toFixed(1)} min available`,
        travel_minutes_from_previous: travelMin,
        available_minutes_from_previous: availMin,
        earliest_feasible_start:
          prev && !feasible
            ? new Date(new Date(prev.scheduled_end!).getTime() + Math.ceil(travelMin) * 60000).toISOString()
            : startIso,
      };
    });
    return HttpResponse.json({
      feasible: results.every((r) => r.feasible),
      target_village_id: body.village_id,
      start: startIso,
      end: endIso,
      results,
    });
  }),
  http.put(api('/geo/villages/:id/coordinates'), async ({ params, request }) => {
    const v = db.villages.find((x) => x.id === params.id);
    if (!v) return err(404, 'NOT_FOUND', 'Village not found');
    const body = (await request.json()) as { lat: number; lng: number };
    v.lat = Number(body.lat).toFixed(6);
    v.lng = Number(body.lng).toFixed(6);
    db.matrixVersion += 1;
    return HttpResponse.json(v);
  }),
  http.get(api('/geo/roads/admin'), () => HttpResponse.json(db.roads)),
  http.post(api('/geo/roads/admin'), async ({ request }) => {
    const body = (await request.json()) as {
      village_a_id: string;
      village_b_id: string;
      distance_km: number;
      road_type: 'kachha' | 'village_road' | 'district_road' | 'state_highway';
      is_active?: boolean;
    };
    const va = db.villages.find((v) => v.id === body.village_a_id);
    const vb = db.villages.find((v) => v.id === body.village_b_id);
    const factor = db.geoSettings.road_type_factors[body.road_type] ?? 1.0;
    const road = {
      id: makeId('rd'),
      village_a_id: body.village_a_id,
      village_a_name: va?.name,
      village_b_id: body.village_b_id,
      village_b_name: vb?.name,
      distance_km: Number(body.distance_km),
      road_type: body.road_type,
      base_minutes: Number((((Number(body.distance_km) / 18) * 60) * factor).toFixed(1)),
      is_active: body.is_active ?? true,
    };
    db.roads.unshift(road);
    db.matrixVersion += 1;
    return HttpResponse.json(road, { status: 201 });
  }),
  http.put(api('/geo/roads/admin/:roadId'), async ({ params, request }) => {
    const road = db.roads.find((r) => r.id === params.roadId);
    if (!road) return err(404, 'NOT_FOUND', 'Road not found');
    Object.assign(road, await request.json());
    db.matrixVersion += 1;
    return HttpResponse.json(road);
  }),
  http.delete(api('/geo/roads/admin/:roadId'), ({ params }) => {
    db.roads = db.roads.filter((r) => r.id !== params.roadId);
    db.matrixVersion += 1;
    return new HttpResponse(null, { status: 204 });
  }),
  http.get(api('/geo/speed-profiles'), () => HttpResponse.json(db.speedProfiles)),
  http.put(api('/geo/speed-profiles'), async ({ request }) => {
    const body = (await request.json()) as { profiles: Array<{ machine_type: string; speed_kmph: number }> };
    for (const upd of body.profiles) {
      const sp = db.speedProfiles.find((x) => x.machine_type === upd.machine_type);
      if (sp) sp.speed_kmph = Number(upd.speed_kmph).toFixed(2);
    }
    db.matrixVersion += 1;
    return HttpResponse.json(db.speedProfiles);
  }),
  http.get(api('/geo/settings'), () => HttpResponse.json(db.geoSettings)),
  http.put(api('/geo/settings'), async ({ request }) => {
    const body = (await request.json()) as Partial<typeof db.geoSettings>;
    if (body.rain_multiplier !== undefined) db.geoSettings.rain_multiplier = Number(body.rain_multiplier);
    if (body.road_type_factors) db.geoSettings.road_type_factors = body.road_type_factors;
    db.matrixVersion += 1;
    return HttpResponse.json(db.geoSettings);
  }),
  http.post(api('/geo/rebuild-matrix'), () => {
    db.matrixVersion += 1;
    const nodes = db.villages.length + 1;
    return HttpResponse.json({
      version: db.matrixVersion,
      nodes,
      pairs: nodes * nodes,
      elapsed_ms: 2.14,
    });
  }),
];

export const mockHelper = { formatDateIST, divMoney };
