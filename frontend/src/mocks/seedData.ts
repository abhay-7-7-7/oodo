import type {
  AuditLogItem,
  Booking,
  Breakdown,
  Expense,
  Farmer,
  FarmerGroup,
  Field,
  FuelLog,
  GeoSettings,
  InboundRequest,
  Invoice,
  Job,
  Loan,
  Machine,
  MachineType,
  NotificationItem,
  Operator,
  OperatorLeave,
  Payment,
  RoadAdmin,
  Service,
  ServiceLog,
  SparePart,
  SpeedProfile,
  Subsidy,
  ToolItem,
  ToolRental,
  Village,
} from '@/lib/api/types';
import { addMoney, bighaToAcres, mulMoney, subMoney } from '@/lib/money';
import { haversineKm } from '@/lib/geo';
import { istLocalToIsoUTC, shiftDateString, todayIST } from '@/lib/dates';

/** Deterministic PRNG (Mulberry32) so mock state is repeatable across reloads. */
function mulberry32(seed: number) {
  let a = seed >>> 0;
  return () => {
    a |= 0;
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function makeUuid(prefix: number, index: number): string {
  const p = prefix.toString(16).padStart(8, '0');
  const i = index.toString(16).padStart(12, '0');
  return `${p}-0000-4000-8000-${i}`;
}

export const DEPOT_ID = '000000de-0000-4000-8000-000000000001';
export const DEPOT_COORDS = { lat: 22.7196, lng: 75.8577 };
export const DEPOT_NAME = 'Dharti Yard (Indore)';

const VILLAGE_SPECS: Array<[string, string, number, number, string]> = [
  ['Sanwer', 'Indore', 22.9776, 75.8292, '0.6250'],
  ['Depalpur', 'Indore', 22.8511, 75.5453, '0.6250'],
  ['Hatod', 'Indore', 22.7966, 75.7364, '0.6250'],
  ['Mhow', 'Indore', 22.5525, 75.7565, '0.6250'],
  ['Rau', 'Indore', 22.6331, 75.8152, '0.6250'],
  ['Betma', 'Indore', 22.6904, 75.6143, '0.6000'],
  ['Simrol', 'Indore', 22.521, 75.908, '0.6250'],
  ['Kampel', 'Indore', 22.671, 76.002, '0.6250'],
  ['Kshipra', 'Indore', 22.845, 75.981, '0.6250'],
  ['Pithampur', 'Dhar', 22.6012, 75.6968, '0.5800'],
  ['Dharampuri', 'Indore', 22.82, 75.79, '0.6250'],
  ['Ajnod', 'Indore', 23.021, 75.741, '0.6250'],
  ['Chandrawatiganj', 'Indore', 22.976, 75.709, '0.6250'],
  ['Dharmakund', 'Indore', 22.912, 75.845, '0.6250'],
  ['Mangliya', 'Indore', 22.801, 75.932, '0.6250'],
  ['Khudel', 'Indore', 22.692, 76.038, '0.6250'],
  ['Double Chowki', 'Indore', 22.648, 76.091, '0.6250'],
  ['Badgonda', 'Indore', 22.512, 75.724, '0.6000'],
  ['Manpur', 'Indore', 22.433, 75.619, '0.6000'],
  ['Gautampura', 'Indore', 22.989, 75.524, '0.6250'],
  ['Chambal', 'Indore', 22.885, 75.589, '0.6250'],
  ['Rangwasa', 'Indore', 22.681, 75.774, '0.6250'],
  ['Tejaji Nagar', 'Indore', 22.652, 75.899, '0.6250'],
  ['Lasudiya', 'Indore', 22.778, 75.908, '0.6250'],
  ['Palda', 'Indore', 22.699, 75.901, '0.6250'],
  ['Bardari', 'Indore', 22.852, 75.845, '0.6250'],
  ['Dhabli', 'Indore', 22.752, 75.961, '0.6250'],
  ['Paliya', 'Indore', 22.828, 75.714, '0.6250'],
  ['Dakacha', 'Indore', 22.881, 75.926, '0.6250'],
  ['Jamli', 'Indore', 22.567, 75.712, '0.6000'],
  ['Kajlana', 'Indore', 22.931, 75.769, '0.6250'],
  ['Kudana', 'Indore', 22.961, 75.884, '0.6250'],
  ['Tillor Khurd', 'Indore', 22.605, 75.964, '0.6250'],
  ['Tillor Buzurg', 'Indore', 22.618, 75.982, '0.6250'],
  ['Gokulpur', 'Indore', 22.905, 75.641, '0.6250'],
  ['Atawada', 'Indore', 22.874, 75.502, '0.6000'],
  ['Ujjaini', 'Dewas', 22.741, 76.098, '0.6500'],
  ['Barlai', 'Indore', 22.838, 75.969, '0.6250'],
  ['Bicholi', 'Indore', 22.705, 75.944, '0.6250'],
  ['Harsola', 'Indore', 22.575, 75.822, '0.6250'],
];

const FIRST_HI = [
  'रामेश',
  'सुरेश',
  'महेश',
  'दिनेश',
  'राजेश',
  'गणेश',
  'कमलेश',
  'अशोक',
  'विजय',
  'अनिल',
  'सुनील',
  'मनोज',
  'संतोष',
  'प्रदीप',
  'दीपक',
  'मुकेश',
  'मोहन',
  'गोपाल',
  'श्याम',
  'हरि',
  'नारायण',
  'लक्ष्मण',
  'कैलाश',
  'बबलू',
  'सीता',
  'गीता',
  'रेखा',
  'सुनीता',
  'कविता',
  'आशा',
];

const LAST_HI = [
  'पटेल',
  'पाटीदार',
  'शर्मा',
  'वर्मा',
  'चौहान',
  'यादव',
  'परमार',
  'सोलंकी',
  'मालवीय',
  'जाट',
  'गुर्जर',
  'राव',
  'ठाकुर',
  'जोशी',
];

const OP_NAMES = [
  'रवि पाटीदार',
  'विक्रम चौहान',
  'संदीप पटेल',
  'बंटी मालवीय',
  'राहुल सोलंकी',
  'अजय वर्मा',
  'दीपू जाट',
  'पवन यादव',
  'लखन परमार',
  'नरेश गुर्जर',
];

const CROPS = ['soybean', 'wheat', 'gram', 'onion', 'garlic', 'maize'];

function placeholderPhotoDataUrl(label: string, bg: string): string {
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="640" height="400" viewBox="0 0 640 400">
    <rect width="640" height="400" fill="${bg}"/>
    <path d="M0 290 Q160 250 320 285 T640 270 L640 400 L0 400 Z" fill="#2d5e3a" opacity="0.55"/>
    <path d="M0 320 Q200 295 400 325 T640 310 L640 400 L0 400 Z" fill="#1e4028" opacity="0.8"/>
    <circle cx="520" cy="95" r="38" fill="#e9c46a" opacity="0.85"/>
    <text x="36" y="64" font-family="sans-serif" font-size="24" font-weight="700" fill="#f7f4ec">DHARTI FIELD PHOTO</text>
    <text x="36" y="102" font-family="sans-serif" font-size="18" fill="#f7f4ec" opacity="0.9">${label}</text>
  </svg>`;
  return `data:image/svg+xml;utf8,${encodeURIComponent(svg)}`;
}

export interface MockDb {
  villages: Village[];
  services: Service[];
  groups: FarmerGroup[];
  farmers: Farmer[];
  fields: Field[];
  machines: Machine[];
  operators: Operator[];
  operatorLeaves: OperatorLeave[];
  spareParts: SparePart[];
  breakdowns: Breakdown[];
  serviceLogs: ServiceLog[];
  fuelLogs: FuelLog[];
  toolItems: ToolItem[];
  toolRentals: ToolRental[];
  inboundRequests: InboundRequest[];
  bookings: Booking[];
  jobs: Job[];
  invoices: Invoice[];
  payments: Payment[];
  expenses: Expense[];
  loans: Loan[];
  subsidies: Subsidy[];
  notifications: NotificationItem[];
  auditLogs: AuditLogItem[];
  roads: RoadAdmin[];
  speedProfiles: SpeedProfile[];
  geoSettings: GeoSettings;
  matrixVersion: number;
  sharedReports: Array<{ token: string; scope: string; expires_at: string; created_at: string }>;
  invoiceSeq: number;
}

export function createSeedDb(): MockDb {
  const rng = mulberry32(20261219);
  const today = todayIST();

  // 1. Villages (40 around Indore)
  const villages: Village[] = VILLAGE_SPECS.map(([name, district, lat, lng, factor], i) => ({
    id: makeUuid(1, i + 1),
    name,
    district,
    lat: lat.toFixed(6),
    lng: lng.toFixed(6),
    bigha_to_acre: factor,
  }));

  // 2. Services (5 standard services)
  const services: Service[] = [
    {
      id: makeUuid(2, 1),
      code: 'tractor_rotavator',
      name: 'Tractor + Rotavator',
      billing_basis: 'hour',
      rate: '1000.00',
      throughput_acres_per_hour: '1.00',
      needs_operator: true,
      active: true,
      requirements: [
        { machine_type: 'tractor', qty: 1 },
        { machine_type: 'rotavator', qty: 1 },
      ],
    },
    {
      id: makeUuid(2, 2),
      code: 'seed_drill',
      name: 'Seed Drill',
      billing_basis: 'acre',
      rate: '900.00',
      throughput_acres_per_hour: '2.00',
      needs_operator: true,
      active: true,
      requirements: [
        { machine_type: 'tractor', qty: 1 },
        { machine_type: 'seed_drill', qty: 1 },
      ],
    },
    {
      id: makeUuid(2, 3),
      code: 'combine_harvester',
      name: 'Combine Harvester',
      billing_basis: 'acre',
      rate: '2000.00',
      throughput_acres_per_hour: '2.50',
      needs_operator: true,
      active: true,
      requirements: [{ machine_type: 'combine_harvester', qty: 1 }],
    },
    {
      id: makeUuid(2, 4),
      code: 'straw_reaper',
      name: 'Straw Reaper',
      billing_basis: 'acre',
      rate: '800.00',
      throughput_acres_per_hour: '2.00',
      needs_operator: true,
      active: true,
      requirements: [
        { machine_type: 'tractor', qty: 1 },
        { machine_type: 'straw_reaper', qty: 1 },
      ],
    },
    {
      id: makeUuid(2, 5),
      code: 'small_tools',
      name: 'Small Tools (Sprayer / Pump)',
      billing_basis: 'day',
      rate: '300.00',
      throughput_acres_per_hour: '1.00',
      needs_operator: false,
      active: true,
      requirements: [],
    },
  ];

  // 3. Farmer Groups (6 groups)
  const groupNames = [
    'Sanwer Krishi Samooh',
    'Depalpur Vikas Mandali',
    'Mhow Patel Parivar',
    'Hatod Soya Group',
    'Betma Samajik Samooh',
    'Rau Yuva Kisan Club',
  ];
  const groups: FarmerGroup[] = groupNames.map((name, i) => ({
    id: makeUuid(3, i + 1),
    name,
    village_id: villages[i]!.id,
    village_name: villages[i]!.name,
    sarpanch_farmer_id: null,
    sarpanch_name: null,
    member_count: 0,
    rates:
      i % 2 === 0
        ? [
            {
              service_id: services[0]!.id,
              service_code: services[0]!.code,
              service_name: services[0]!.name,
              standard_rate: services[0]!.rate,
              rate: '900.00',
            },
            {
              service_id: services[1]!.id,
              service_code: services[1]!.code,
              service_name: services[1]!.name,
              standard_rate: services[1]!.rate,
              rate: '825.00',
            },
          ]
        : [
            {
              service_id: services[2]!.id,
              service_code: services[2]!.code,
              service_name: services[2]!.name,
              standard_rate: services[2]!.rate,
              rate: '1850.00',
            },
          ],
  }));

  // 4. Farmers (60 farmers with Hindi names)
  const farmers: Farmer[] = Array.from({ length: 60 }, (_, idx) => {
    const first = FIRST_HI[idx % FIRST_HI.length]!;
    const last = LAST_HI[Math.floor(idx / 4) % LAST_HI.length]!;
    const v = villages[idx % villages.length]!;
    const grp = idx < 36 ? groups[idx % groups.length]! : null;
    if (grp) grp.member_count = (grp.member_count ?? 0) + 1;
    const phone = `+9198261${String(idx + 1).padStart(5, '0')}`;
    return {
      id: makeUuid(4, idx + 1),
      name: `${first} ${last}`,
      phone,
      village_id: v.id,
      village_name: v.name,
      group_id: grp?.id ?? null,
      group_name: grp?.name ?? null,
      address_note: idx % 3 === 0 ? 'मंदिर के पास' : 'तालाब मार्ग',
      language: 'hi',
      created_via: idx % 2 === 0 ? 'phone' : 'walk_in',
      outstanding_balance: '0.00',
      created_at: new Date(Date.now() - (90 - idx) * 86400000).toISOString(),
    };
  });

  // Assign sarpanch to each group
  groups.forEach((g, idx) => {
    const f = farmers[idx];
    if (f) {
      g.sarpanch_farmer_id = f.id;
      g.sarpanch_name = f.name;
    }
  });

  // 5. Fields (2 per farmer for first 40, 1 for rest => 100 fields)
  const fields: Field[] = [];
  let fieldIdx = 1;
  farmers.forEach((farmer, fIdx) => {
    const v = villages.find((vil) => vil.id === farmer.village_id)!;
    const count = fIdx < 40 ? 2 : 1;
    for (let k = 0; k < count; k++) {
      const unit: 'bigha' | 'acre' = k === 0 ? 'bigha' : 'acre';
      const val = unit === 'bigha' ? (2 + Math.floor(rng() * 7)).toFixed(2) : (1.5 + rng() * 5).toFixed(2);
      const areaAcres = unit === 'bigha' ? bighaToAcres(val, v.bigha_to_acre) : Number(val).toFixed(4);
      fields.push({
        id: makeUuid(5, fieldIdx++),
        farmer_id: farmer.id,
        village_id: v.id,
        village_name: v.name,
        name: k === 0 ? 'North Plot' : 'Canal Field',
        entered_value: val,
        entered_unit: unit,
        area_acres: areaAcres,
        crop: CROPS[(fIdx + k) % CROPS.length]!,
        lat: (Number(v.lat) + (rng() - 0.5) * 0.015).toFixed(6),
        lng: (Number(v.lng) + (rng() - 0.5) * 0.015).toFixed(6),
      });
    }
  });

  // 6. Machines (25 total: 8 TR, 8 RT, 5 SD, 2 CH, 2 SR)
  const fleetSpecs: Array<[string, MachineType, number, string]> = [
    ['TR', 'tractor', 8, '250.00'],
    ['RT', 'rotavator', 8, '200.00'],
    ['SD', 'seed_drill', 5, '150.00'],
    ['CH', 'combine_harvester', 2, '200.00'],
    ['SR', 'straw_reaper', 2, '150.00'],
  ];
  const machines: Machine[] = [];
  let mIdx = 1;
  for (const [prefix, type, count, interval] of fleetSpecs) {
    for (let i = 1; i <= count; i++) {
      const code = `${prefix}-${String(i).padStart(2, '0')}`;
      const eng = 120 + Math.floor(rng() * 720);
      // Make TR-03 overdue for service, TR-07 broken, CH-02 in_service
      let lastSvc = Math.max(0, eng - (40 + Math.floor(rng() * 140)));
      let status: Machine['status'] = 'available';
      if (code === 'TR-03') lastSvc = Math.max(0, eng - 272);
      if (code === 'RT-05') lastSvc = Math.max(0, eng - 218);
      if (code === 'TR-07') status = 'broken';
      if (code === 'CH-02') status = 'in_service';
      machines.push({
        id: makeUuid(6, mIdx++),
        code,
        type,
        status,
        engine_hours: eng.toFixed(2),
        service_interval_hours: interval,
        last_service_at_hours: lastSvc.toFixed(2),
        purchase_date: `2023-0${(i % 9) + 1}-15`,
        village_id: villages[(mIdx * 3) % villages.length]!.id,
      });
    }
  }

  // 7. Operators (10)
  const skillSets: MachineType[][] = [
    ['tractor', 'rotavator', 'seed_drill', 'straw_reaper', 'combine_harvester'],
    ['tractor', 'rotavator', 'seed_drill', 'straw_reaper'],
    ['tractor', 'rotavator', 'seed_drill'],
    ['tractor', 'rotavator', 'straw_reaper'],
    ['tractor', 'rotavator', 'combine_harvester'],
  ];
  const operators: Operator[] = OP_NAMES.map((name, idx) => ({
    id: makeUuid(7, idx + 1),
    user_id: makeUuid(70, idx + 1),
    name,
    phone: idx === 9 ? '+919826000019' : `+9198260000${String(idx + 1).padStart(2, '0')}`,
    skills: skillSets[idx % skillSets.length]!,
    hourly_rate: idx % 2 === 0 ? '150.00' : '175.00',
    shift_start: idx < 7 ? '06:00' : '08:00',
    shift_end: idx < 7 ? '18:00' : '20:00',
    works_days: [0, 1, 2, 3, 4, 5, 6],
    is_active: true,
  }));

  const operatorLeaves: OperatorLeave[] = [
    {
      id: makeUuid(71, 1),
      operator_id: operators[2]!.id,
      from_date: shiftDateString(today, 3),
      to_date: shiftDateString(today, 4),
      reason: 'पारिवारिक कार्यक्रम',
    },
  ];

  // 8. Spare Parts
  const spareParts: SparePart[] = [
    { id: makeUuid(8, 1), name: 'Engine Oil Filter', sku: 'SP-OIL-01', qty_on_hand: 20, reorder_level: 5, unit_cost: '420.00' },
    { id: makeUuid(8, 2), name: 'Rotavator Blade Set', sku: 'RT-BLD-01', qty_on_hand: 3, reorder_level: 5, unit_cost: '2800.00' },
    { id: makeUuid(8, 3), name: 'Fuel Filter', sku: 'FL-FLT-01', qty_on_hand: 18, reorder_level: 5, unit_cost: '350.00' },
    { id: makeUuid(8, 4), name: 'Hydraulic Seal Kit', sku: 'HY-SLK-01', qty_on_hand: 2, reorder_level: 4, unit_cost: '1150.00' },
    { id: makeUuid(8, 5), name: 'Air Cleaner Element', sku: 'AC-ELM-01', qty_on_hand: 12, reorder_level: 4, unit_cost: '680.00' },
  ];

  // 9. Tool Items (30 sprayers, 10 pumps)
  const toolItems: ToolItem[] = [];
  for (let i = 1; i <= 30; i++) {
    toolItems.push({
      id: makeUuid(9, i),
      code: `SP-${String(i).padStart(2, '0')}`,
      type: 'sprayer',
      condition: i === 29 ? 'damaged' : 'good',
      status: i <= 6 ? 'rented' : i === 29 ? 'repair' : 'in_store',
    });
  }
  for (let i = 1; i <= 10; i++) {
    toolItems.push({
      id: makeUuid(9, 30 + i),
      code: `WP-${String(i).padStart(2, '0')}`,
      type: 'pump',
      condition: 'good',
      status: i <= 3 ? 'rented' : 'in_store',
    });
  }

  // 10. Tool Rentals (out + overdue + returned)
  const toolRentals: ToolRental[] = [
    // Overdue rentals
    ...Array.from({ length: 3 }, (_, i) => {
      const item = toolItems[i]!;
      const farmer = farmers[i * 3]!;
      const outAt = new Date(Date.now() - (8 + i * 2) * 86400000).toISOString();
      const dueAt = new Date(Date.now() - (3 + i) * 86400000).toISOString();
      return {
        id: makeUuid(10, i + 1),
        tool_item_id: item.id,
        tool_code: item.code,
        tool_type: item.type,
        farmer_id: farmer.id,
        farmer_name: farmer.name,
        farmer_phone: farmer.phone,
        village_name: farmer.village_name ?? undefined,
        checked_out_at: outAt,
        due_at: dueAt,
        out_condition: 'good',
        deposit_amount: '1000.00',
        status: 'overdue' as const,
      };
    }),
    // Active out rentals
    ...Array.from({ length: 6 }, (_, i) => {
      const item = i < 3 ? toolItems[3 + i]! : toolItems[30 + (i - 3)]!;
      const farmer = farmers[10 + i * 2]!;
      const outAt = new Date(Date.now() - 86400000).toISOString();
      const dueAt = new Date(Date.now() + (2 + i) * 86400000).toISOString();
      return {
        id: makeUuid(10, 4 + i),
        tool_item_id: item.id,
        tool_code: item.code,
        tool_type: item.type,
        farmer_id: farmer.id,
        farmer_name: farmer.name,
        farmer_phone: farmer.phone,
        village_name: farmer.village_name ?? undefined,
        checked_out_at: outAt,
        due_at: dueAt,
        out_condition: 'good',
        deposit_amount: '1000.00',
        status: 'out' as const,
      };
    }),
    // Returned history
    {
      id: makeUuid(10, 10),
      tool_item_id: toolItems[10]!.id,
      tool_code: toolItems[10]!.code,
      tool_type: toolItems[10]!.type,
      farmer_id: farmers[0]!.id,
      farmer_name: farmers[0]!.name,
      farmer_phone: farmers[0]!.phone,
      village_name: farmers[0]!.village_name ?? undefined,
      checked_out_at: new Date(Date.now() - 12 * 86400000).toISOString(),
      due_at: new Date(Date.now() - 9 * 86400000).toISOString(),
      returned_at: new Date(Date.now() - 8 * 86400000).toISOString(),
      out_condition: 'good',
      in_condition: 'good',
      deposit_amount: '1000.00',
      deposit_refunded: '1000.00',
      damage_deduction: '0.00',
      late_days: 1,
      late_fee_amount: '300.00',
      status: 'returned',
    },
  ];

  // 11. Road graph (connected kNN graph k=4 + depot connections)
  const roads: RoadAdmin[] = [];
  const edgeSet = new Set<string>();
  const roadTypes: RoadAdmin['road_type'][] = ['state_highway', 'district_road', 'village_road', 'kachha'];

  const addRoad = (aIdx: number, bIdx: number) => {
    const va = villages[aIdx]!;
    const vb = villages[bIdx]!;
    const [idA, idB] = va.id < vb.id ? [va.id, vb.id] : [vb.id, va.id];
    const [nameA, nameB] = va.id < vb.id ? [va.name, vb.name] : [vb.name, va.name];
    const key = `${idA}|${idB}`;
    if (edgeSet.has(key) || idA === idB) return;
    edgeSet.add(key);
    const dist = Number((haversineKm([Number(va.lat), Number(va.lng)], [Number(vb.lat), Number(vb.lng)]) * 1.3).toFixed(2));
    const rType = dist > 16 ? 'state_highway' : dist > 10 ? 'district_road' : dist > 6 ? 'village_road' : roadTypes[(aIdx + bIdx) % 4]!;
    const factor = rType === 'state_highway' ? 0.8 : rType === 'district_road' ? 1.0 : rType === 'village_road' ? 1.2 : 1.5;
    const baseMinutes = Number((((dist / 18) * 60) * factor).toFixed(1));
    roads.push({
      id: makeUuid(11, roads.length + 1),
      village_a_id: idA,
      village_a_name: nameA,
      village_b_id: idB,
      village_b_name: nameB,
      distance_km: Math.max(1.5, dist),
      road_type: rType,
      base_minutes: Math.max(5, baseMinutes),
      is_active: true,
    });
  };

  for (let i = 0; i < villages.length; i++) {
    const vi = villages[i]!;
    const sorted = villages
      .map((vj, j) => ({
        j,
        d: haversineKm([Number(vi.lat), Number(vi.lng)], [Number(vj.lat), Number(vj.lng)]),
      }))
      .filter((x) => x.j !== i)
      .sort((a, b) => a.d - b.d)
      .slice(0, 4);
    sorted.forEach((n) => addRoad(i, n.j));
  }

  // Ensure Sanwer (0) <-> Depalpur (1) has a direct road of ~35 min for the TRAVEL_INFEASIBLE demo
  const existingSD = roads.find(
    (r) =>
      (r.village_a_id === villages[0]!.id && r.village_b_id === villages[1]!.id) ||
      (r.village_a_id === villages[1]!.id && r.village_b_id === villages[0]!.id),
  );
  if (existingSD) {
    existingSD.distance_km = 10.5;
    existingSD.road_type = 'district_road';
    existingSD.base_minutes = 35;
  } else {
    roads.push({
      id: makeUuid(11, roads.length + 1),
      village_a_id: villages[0]!.id,
      village_a_name: villages[0]!.name,
      village_b_id: villages[1]!.id,
      village_b_name: villages[1]!.name,
      distance_km: 10.5,
      road_type: 'district_road',
      base_minutes: 35,
      is_active: true,
    });
  }

  const speedProfiles: SpeedProfile[] = [
    { machine_type: 'tractor', speed_kmph: '18.00', notes: 'Standard road speed with trailer/implement' },
    { machine_type: 'rotavator', speed_kmph: '18.00', notes: 'Towed by tractor' },
    { machine_type: 'seed_drill', speed_kmph: '18.00', notes: 'Towed by tractor' },
    { machine_type: 'straw_reaper', speed_kmph: '16.00', notes: 'Wide towed implement' },
    { machine_type: 'combine_harvester', speed_kmph: '12.00', notes: 'Self-propelled heavy machine' },
  ];

  const geoSettings: GeoSettings = {
    rain_multiplier: 1.0,
    road_type_factors: {
      kachha: 1.5,
      village_road: 1.2,
      district_road: 1.0,
      state_highway: 0.8,
    },
  };

  // 12. Bookings + Jobs + Invoices + Payments across statuses
  const bookings: Booking[] = [];
  const jobs: Job[] = [];
  const invoices: Invoice[] = [];
  const payments: Payment[] = [];
  let invoiceSeq = 1;

  const tr1 = machines.find((m) => m.code === 'TR-01')!;
  const tr2 = machines.find((m) => m.code === 'TR-02')!;
  const tr3 = machines.find((m) => m.code === 'TR-03')!;
  const tr4 = machines.find((m) => m.code === 'TR-04')!;
  const rt1 = machines.find((m) => m.code === 'RT-01')!;
  const rt2 = machines.find((m) => m.code === 'RT-02')!;
  const sd1 = machines.find((m) => m.code === 'SD-01')!;
  const ch1 = machines.find((m) => m.code === 'CH-01')!;
  const sr1 = machines.find((m) => m.code === 'SR-01')!;

  const mkBooking = (
    idx: number,
    farmerIdx: number,
    svcIdx: number,
    status: Booking['status'],
    dateOffset: number,
    startHHMM?: string,
    durMin = 90,
    mList: Machine[] = [],
    op?: Operator,
    preferredWindow = 'morning',
  ): Booking => {
    const f = farmers[farmerIdx]!;
    const fld = fields.find((x) => x.farmer_id === f.id) ?? fields[0]!;
    const v = villages.find((x) => x.id === f.village_id)!;
    const svc = services[svcIdx]!;
    const reqDate = shiftDateString(today, dateOffset);
    const startIso = startHHMM ? istLocalToIsoUTC(reqDate, startHHMM) : null;
    const endIso = startIso ? new Date(new Date(startIso).getTime() + durMin * 60000).toISOString() : null;
    const estAmt =
      svc.billing_basis === 'hour'
        ? mulMoney(svc.rate, (durMin / 60).toFixed(2))
        : mulMoney(svc.rate, fld.area_acres);
    const bId = makeUuid(12, idx);
    const b: Booking = {
      id: bId,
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
      estimated_minutes: durMin,
      estimated_amount: estAmt,
      requested_date: reqDate,
      preferred_window: preferredWindow,
      status,
      notes: idx % 3 === 0 ? 'खेत सूखा है, सुबह जल्दी आ जाएँ।' : undefined,
      scheduled_start: startIso,
      scheduled_end: endIso,
      allocations:
        startIso && endIso
          ? [
              ...mList.map((m, mi) => ({
                id: makeUuid(120, idx * 10 + mi),
                booking_id: bId,
                resource_type: 'machine' as const,
                resource_id: m.id,
                resource_label: m.code,
                machine_type: m.type,
                start: startIso,
                end: endIso,
              })),
              ...(op
                ? [
                    {
                      id: makeUuid(120, idx * 10 + 9),
                      booking_id: bId,
                      resource_type: 'operator' as const,
                      resource_id: op.id,
                      resource_label: op.name,
                      start: startIso,
                      end: endIso,
                    },
                  ]
                : []),
            ]
          : [],
      created_at: new Date(Date.now() - (40 - idx) * 3600000 * 3).toISOString(),
    };
    bookings.push(b);
    return b;
  };

  // Seed key today schedule for TR-01 at Sanwer (09:00-10:00), creating intentional 35-min travel demo to Depalpur!
  const bSanwer = mkBooking(1, 0, 0, 'scheduled', 0, '09:00', 60, [tr1, rt1], operators[0]!);
  // Request in Depalpur (farmer index 1 -> village Depalpur) so scheduling TR-01 at 10:15 triggers TRAVEL_INFEASIBLE (35 min needed vs 15 min available)!
  mkBooking(2, 1, 0, 'requested', 0, undefined, 60, [], undefined, 'morning');
  const bToday2 = mkBooking(3, 2, 1, 'in_progress', 0, '08:00', 120, [tr2, sd1], operators[1]!);
  const bToday3 = mkBooking(4, 3, 2, 'scheduled', 0, '11:30', 90, [ch1], operators[4]!);
  const bToday4 = mkBooking(5, 4, 3, 'scheduled', 0, '13:00', 90, [tr3, sr1], operators[3]!);
  const bToday5 = mkBooking(6, 5, 0, 'scheduled', 0, '14:30', 90, [tr4, rt2], operators[5]!);

  // Additional unscheduled queue requests (oldest first)
  for (let i = 0; i < 6; i++) {
    mkBooking(7 + i, 6 + i * 2, i % 4, 'requested', i % 3, undefined, 60 + (i % 3) * 30, [], undefined, i % 2 === 0 ? 'morning' : 'afternoon');
  }

  // Completed job waiting for farmer confirmation (assigned to farmer[0] so farmer demo can confirm!)
  const bCompleted = mkBooking(13, 0, 1, 'completed', -1, '10:00', 90, [tr2, sd1], operators[1]!);
  // Disputed job
  const bDisputed = mkBooking(14, 14, 0, 'completed', -2, '11:00', 120, [tr1, rt1], operators[0]!);
  // Verified historical bookings with invoices
  const verifiedBookings: Booking[] = [];
  for (let i = 0; i < 10; i++) {
    const vb = mkBooking(
      15 + i,
      (i * 4) % 40,
      i % 4,
      'verified',
      -(3 + i * 4),
      '09:00',
      90 + (i % 2) * 30,
      [i % 2 === 0 ? tr1 : tr2],
      operators[i % 5]!,
    );
    verifiedBookings.push(vb);
  }
  // Cancelled booking
  const bCancelled = mkBooking(25, 19, 2, 'cancelled', -4);
  bCancelled.cancel_reason = 'बारिश के कारण खेत गीला था';

  // Build Jobs for scheduled, in_progress, completed, disputed, verified bookings
  const mkJob = (
    idx: number,
    b: Booking,
    status: Job['status'],
    op: Operator,
    mCodes: string[],
    mIds: string[],
    opts?: { startMeter?: string; endMeter?: string; areaDone?: string; billableHours?: string; withPhoto?: boolean; farmerNote?: string },
  ): Job => {
    const v = villages.find((x) => x.id === b.village_id)!;
    const j: Job = {
      id: makeUuid(13, idx),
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
      operator_id: op.id,
      operator_name: op.name,
      machine_ids: mIds,
      machine_codes: mCodes,
      status,
      scheduled_start: b.scheduled_start,
      scheduled_end: b.scheduled_end,
      started_at: ['started', 'completed', 'confirmed', 'disputed', 'verified'].includes(status) ? b.scheduled_start : null,
      completed_at: ['completed', 'confirmed', 'disputed', 'verified'].includes(status) ? b.scheduled_end : null,
      start_meter: opts?.startMeter ?? '120.00',
      end_meter: opts?.endMeter ?? null,
      last_known_meter: opts?.startMeter ?? '120.00',
      area_done_acres: opts?.areaDone ?? null,
      billable_hours: opts?.billableHours ?? null,
      farmer_note: opts?.farmerNote ?? null,
      dispute_reason: status === 'disputed' ? opts?.farmerNote ?? 'क्षेत्रफल कम लगता है' : null,
      downtimes:
        status === 'started'
          ? [
              {
                id: makeUuid(131, idx),
                job_id: makeUuid(13, idx),
                minutes: 20,
                reason: 'Blade cleaning',
                note: 'Wet mud stuck in blades',
                billable: false,
                created_at: new Date(Date.now() - 1800000).toISOString(),
              },
            ]
          : [],
      photos: opts?.withPhoto
        ? [
            {
              id: makeUuid(132, idx),
              url: placeholderPhotoDataUrl(`${b.village_name} · ${b.service_name}`, '#4a7c59'),
              caption: 'Work completion proof',
              uploaded_at: new Date(Date.now() - 3600000).toISOString(),
            },
          ]
        : [],
      travel_minutes_from_previous: idx === 1 ? 0 : 22,
      estimated_amount: b.estimated_amount,
    };
    b.job_id = j.id;
    jobs.push(j);
    return j;
  };

  mkJob(1, bSanwer, 'assigned', operators[0]!, [tr1.code, rt1.code], [tr1.id, rt1.id], { startMeter: tr1.engine_hours });
  mkJob(2, bToday2, 'started', operators[1]!, [tr2.code, sd1.code], [tr2.id, sd1.id], { startMeter: '340.50' });
  mkJob(3, bToday3, 'assigned', operators[4]!, [ch1.code], [ch1.id], { startMeter: ch1.engine_hours });
  mkJob(4, bToday4, 'assigned', operators[3]!, [tr3.code, sr1.code], [tr3.id, sr1.id], { startMeter: tr3.engine_hours });
  mkJob(5, bToday5, 'assigned', operators[5]!, [tr4.code, rt2.code], [tr4.id, rt2.id], { startMeter: tr4.engine_hours });
  mkJob(6, bCompleted, 'completed', operators[1]!, [tr2.code, sd1.code], [tr2.id, sd1.id], {
    startMeter: '338.00',
    endMeter: '340.00',
    areaDone: bCompleted.area_acres,
    billableHours: '2.00',
    withPhoto: true,
  });
  mkJob(7, bDisputed, 'disputed', operators[0]!, [tr1.code, rt1.code], [tr1.id, rt1.id], {
    startMeter: '210.00',
    endMeter: '212.50',
    areaDone: '3.20',
    billableHours: '2.50',
    withPhoto: true,
    farmerNote: 'खेत का एक कोना बाकी है, बिल ज़्यादा लग रहा है।',
  });

  // Invoices for verified bookings (mix of paid, partially_paid, issued, plus older ageing buckets)
  verifiedBookings.forEach((vb, i) => {
    const j = mkJob(8 + i, vb, 'verified', operators[i % 5]!, [i % 2 === 0 ? tr1.code : tr2.code], [i % 2 === 0 ? tr1.id : tr2.id], {
      startMeter: `${150 + i * 5}.00`,
      endMeter: `${152 + i * 5}.00`,
      areaDone: vb.area_acres,
      billableHours: '2.00',
      withPhoto: true,
    });
    const total = vb.estimated_amount ?? '2500.00';
    const invId = makeUuid(14, i + 1);
    const invNum = `DH-2026-${String(invoiceSeq++).padStart(6, '0')}`;
    const issuedDate = new Date(Date.now() - (i < 3 ? 10 + i * 4 : i < 7 ? 38 + i * 5 : 98 + i * 3) * 86400000).toISOString();
    const paidRatio = i % 3 === 0 ? 1 : i % 3 === 1 ? 0.4 : 0;
    const paidAmt = paidRatio === 1 ? total : paidRatio === 0 ? '0.00' : mulMoney(total, '0.40');
    const bal = subMoney(total, paidAmt);
    const invStatus: Invoice['status'] =
      paidRatio === 1 ? 'paid' : paidRatio > 0 ? 'partially_paid' : 'issued';

    const inv: Invoice = {
      id: invId,
      invoice_number: invNum,
      farmer_id: vb.farmer_id,
      farmer_name: vb.farmer_name,
      farmer_phone: vb.farmer_phone,
      village_id: vb.village_id,
      village_name: vb.village_name,
      booking_id: vb.id,
      job_id: j.id,
      status: invStatus,
      subtotal: total,
      tax: '0.00',
      total,
      paid_amount: paidAmt,
      balance: bal,
      issued_at: issuedDate,
      due_date: new Date(new Date(issuedDate).getTime() + 7 * 86400000).toISOString(),
      promised_date: invStatus !== 'paid' && i % 2 === 1 ? shiftDateString(today, i === 1 ? 0 : 4) : null,
      note: 'Machine hire for farming: no GST',
      lines: [
        {
          id: makeUuid(141, i + 1),
          description: `${vb.service_name} — ${vb.field_name}`,
          qty: vb.billing_basis === 'hour' ? '2.00' : vb.area_acres,
          unit: vb.billing_basis === 'hour' ? 'hr' : 'ac',
          rate: vb.rate ?? '1000.00',
          amount: total,
        },
      ],
      payments: [],
    };

    if (paidRatio > 0) {
      const pmt: Payment = {
        id: makeUuid(15, payments.length + 1),
        invoice_id: inv.id,
        invoice_number: inv.invoice_number,
        farmer_id: inv.farmer_id,
        farmer_name: inv.farmer_name,
        amount: paidAmt,
        method: i % 2 === 0 ? 'upi' : 'cash',
        reference: i % 2 === 0 ? `UTR2026${1000 + i}` : null,
        paid_at: new Date(new Date(issuedDate).getTime() + 2 * 86400000).toISOString(),
      };
      payments.push(pmt);
      inv.payments = [pmt];
    }

    vb.invoice_id = inv.id;
    j.invoice_id = inv.id;
    j.invoice_number = inv.invoice_number;
    invoices.push(inv);
  });

  // Update farmer outstanding balances from invoices
  farmers.forEach((f) => {
    const due = invoices
      .filter((inv) => inv.farmer_id === f.id && inv.status !== 'void')
      .reduce((sum, inv) => addMoney(sum, inv.balance), '0.00');
    f.outstanding_balance = due;
  });

  // 13. Breakdowns
  const breakdowns: Breakdown[] = [
    {
      id: makeUuid(16, 1),
      machine_id: machines.find((m) => m.code === 'TR-07')!.id,
      machine_code: 'TR-07',
      description: 'Hydraulic lift hose leaking oil under load',
      status: 'open',
      reported_at: new Date(Date.now() - 18 * 3600000).toISOString(),
      released_booking_ids: [bookings[7]!.id],
    },
    {
      id: makeUuid(16, 2),
      machine_id: tr1.id,
      machine_code: tr1.code,
      description: 'Minor radiator belt squeal',
      status: 'resolved',
      reported_at: new Date(Date.now() - 9 * 86400000).toISOString(),
      resolved_at: new Date(Date.now() - 8 * 86400000).toISOString(),
      resolved_by: 'जगदीश मिस्त्री (Mechanic)',
      notes: 'Belt tension adjusted and checked coolant',
    },
  ];

  // 14. Service Logs
  const serviceLogs: ServiceLog[] = [
    {
      id: makeUuid(17, 1),
      machine_id: tr1.id,
      kind: 'service',
      at_engine_hours: tr1.last_service_at_hours,
      cost: '3200.00',
      notes: 'Routine 250h oil & filter service',
      parts: [{ spare_part_id: spareParts[0]!.id, spare_part_name: spareParts[0]!.name, qty_used: 1 }],
      created_at: new Date(Date.now() - 15 * 86400000).toISOString(),
    },
    {
      id: makeUuid(17, 2),
      machine_id: ch1.id,
      kind: 'repair',
      at_engine_hours: ch1.last_service_at_hours,
      cost: '6800.00',
      notes: 'Replaced hydraulic seal kit before harvest',
      parts: [{ spare_part_id: spareParts[3]!.id, spare_part_name: spareParts[3]!.name, qty_used: 1 }],
      created_at: new Date(Date.now() - 22 * 86400000).toISOString(),
    },
  ];

  // 15. Fuel Logs
  const fuelLogs: FuelLog[] = Array.from({ length: 10 }, (_, i) => {
    const m = machines[i % 8]!;
    const litres = 15 + (i % 5) * 5;
    return {
      id: makeUuid(18, i + 1),
      machine_id: m.id,
      machine_code: m.code,
      litres: litres.toFixed(2),
      amount: mulMoney(litres, '95.00'),
      meter_reading: (Number(m.engine_hours) - i * 4).toFixed(2),
      logged_at: new Date(Date.now() - i * 86400000).toISOString(),
      logged_by_name: operators[i % operators.length]!.name,
    };
  });

  // 16. Inbound Requests
  const inboundRequests: InboundRequest[] = [
    {
      id: makeUuid(19, 1),
      channel: 'missed_call',
      phone: '+919826555111',
      note: 'Missed call from Sanwer area, needs rotavator tomorrow',
      status: 'open',
      created_at: new Date(Date.now() - 2 * 3600000).toISOString(),
    },
    {
      id: makeUuid(19, 2),
      channel: 'whatsapp_voice',
      phone: '+919826100003',
      farmer_id: farmers[2]!.id,
      farmer_name: farmers[2]!.name,
      note: 'Voice note: 4 bigha seed drill booking needed this week',
      status: 'new',
      created_at: new Date(Date.now() - 5 * 3600000).toISOString(),
    },
    {
      id: makeUuid(19, 3),
      channel: 'walk_in',
      phone: '+919826555222',
      note: 'Walk-in inquiry for combine harvester in Depalpur',
      status: 'open',
      created_at: new Date(Date.now() - 26 * 3600000).toISOString(),
    },
    {
      id: makeUuid(19, 4),
      channel: 'whatsapp_text',
      phone: farmers[0]!.phone,
      farmer_id: farmers[0]!.id,
      farmer_name: farmers[0]!.name,
      note: 'कल सुबह रोटावेटर चाहिए 3 बीघा के लिए',
      status: 'converted',
      booking_id: bSanwer.id,
      created_at: new Date(Date.now() - 48 * 3600000).toISOString(),
    },
  ];

  // 17. Expenses, Loans, Subsidies
  const expenses: Expense[] = [
    { id: makeUuid(20, 1), category: 'operator_pay', amount: '4500.00', date: shiftDateString(today, -5), description: 'Weekly operator payout batch', method: 'bank' },
    { id: makeUuid(20, 2), category: 'insurance', machine_id: ch1.id, machine_code: ch1.code, amount: '18500.00', date: shiftDateString(today, -12), description: 'Annual combine insurance renewal', method: 'bank' },
    { id: makeUuid(20, 3), category: 'rent', amount: '12000.00', date: shiftDateString(today, -18), description: 'Indore depot yard monthly rent', method: 'upi' },
    { id: makeUuid(20, 4), category: 'spare_part', machine_id: tr2.id, machine_code: tr2.code, amount: '2800.00', date: shiftDateString(today, -2), description: 'Rotavator blade replacement', method: 'cash' },
  ];

  const loans: Loan[] = [
    {
      id: makeUuid(21, 1),
      lender: 'SBI Agri Finance',
      machine_id: ch1.id,
      machine_code: ch1.code,
      principal: '1800000.00',
      outstanding_balance: '1120000.00',
      emi_amount: '42000.00',
      total_emis: 48,
      paid_emis: 18,
      next_due_date: shiftDateString(today, 10),
      interest_rate: '9.25',
    },
    {
      id: makeUuid(21, 2),
      lender: 'HDFC Tractor Loan',
      machine_id: tr1.id,
      machine_code: tr1.code,
      principal: '650000.00',
      outstanding_balance: '260000.00',
      emi_amount: '18500.00',
      total_emis: 36,
      paid_emis: 22,
      next_due_date: shiftDateString(today, 5),
      interest_rate: '10.10',
    },
  ];

  const subsidies: Subsidy[] = [
    {
      id: makeUuid(22, 1),
      scheme_name: 'SMAM Custom Hiring Centre Grant',
      machine_id: ch1.id,
      machine_code: ch1.code,
      eligible_amount: '1500000.00',
      claim_amount: '600000.00',
      status: 'approved',
      filed_date: shiftDateString(today, -60),
      notes: 'Inspection completed by MP Agro office',
    },
    {
      id: makeUuid(22, 2),
      scheme_name: 'MP E-Krishi Yantra Anudan',
      machine_id: sd1.id,
      machine_code: sd1.code,
      eligible_amount: '85000.00',
      claim_amount: '34000.00',
      status: 'filed',
      filed_date: shiftDateString(today, -20),
    },
    {
      id: makeUuid(22, 3),
      scheme_name: 'Straw Reaper Stubble Prevention Subsidy',
      machine_id: sr1.id,
      machine_code: sr1.code,
      eligible_amount: '220000.00',
      claim_amount: '88000.00',
      status: 'received',
      filed_date: shiftDateString(today, -120),
      received_date: shiftDateString(today, -30),
    },
  ];

  // 18. Notifications (Hindi)
  const notifications: NotificationItem[] = [
    {
      id: makeUuid(23, 1),
      farmer_id: farmers[0]!.id,
      farmer_name: farmers[0]!.name,
      channel: 'whatsapp',
      body: `नमस्ते ${farmers[0]!.name}, आपकी Tractor + Rotavator बुकिंग आज सुबह 09:00 बजे तय है। मशीन: TR-01।`,
      status: 'sent',
      related_entity: 'booking',
      related_id: bSanwer.id,
      created_at: new Date(Date.now() - 3600000 * 4).toISOString(),
    },
    {
      id: makeUuid(23, 2),
      farmer_id: farmers[0]!.id,
      farmer_name: farmers[0]!.name,
      channel: 'whatsapp',
      body: `आपका Seed Drill काम पूरा हो गया है। कृपया धरती ऐप में जाँच कर काम की पुष्टि करें।`,
      status: 'sent',
      related_entity: 'job',
      related_id: jobs.find((j) => j.booking_id === bCompleted.id)?.id ?? null,
      created_at: new Date(Date.now() - 3600000 * 2).toISOString(),
    },
    {
      id: makeUuid(23, 3),
      farmer_id: farmers[3]!.id,
      farmer_name: farmers[3]!.name,
      channel: 'sms',
      body: `स्मरण: धरती कृषि यंत्र का ₹${toolRentals[0] ? '300.00/दिन' : '0'} विलंब शुल्क लागू है। कृपया स्प्रेयर ${toolRentals[0]!.tool_code} जल्द लौटाएँ।`,
      status: 'sent',
      related_entity: 'tool_rental',
      related_id: toolRentals[0]!.id,
      created_at: new Date(Date.now() - 3600000 * 8).toISOString(),
    },
    {
      id: makeUuid(23, 4),
      channel: 'in_app',
      body: `मशीन TR-07 में खराबी दर्ज की गई है: Hydraulic lift hose leaking oil। 1 बुकिंग क़तार में लौटाई गई।`,
      status: 'sent',
      related_entity: 'machine',
      related_id: machines.find((m) => m.code === 'TR-07')!.id,
      created_at: new Date(Date.now() - 3600000 * 18).toISOString(),
    },
  ];

  // 19. Audit Log
  const auditLogs: AuditLogItem[] = [
    {
      id: makeUuid(24, 1),
      entity: 'service',
      entity_id: services[0]!.id,
      action: 'update',
      actor_name: 'धर्ती मालिक (Owner)',
      before: { rate: '950.00' },
      after: { rate: '1000.00' },
      created_at: new Date(Date.now() - 5 * 86400000).toISOString(),
    },
    {
      id: makeUuid(24, 2),
      entity: 'machine',
      entity_id: machines.find((m) => m.code === 'TR-07')!.id,
      action: 'breakdown_reported',
      actor_name: 'रवि पाटीदार',
      before: { status: 'available' },
      after: { status: 'broken', released_bookings: 1 },
      created_at: new Date(Date.now() - 18 * 3600000).toISOString(),
    },
    {
      id: makeUuid(24, 3),
      entity: 'geo_settings',
      entity_id: 'settings',
      action: 'rebuild_matrix',
      actor_name: 'धर्ती मैनेजर (Manager)',
      before: { rain_multiplier: 1.0, version: 0 },
      after: { rain_multiplier: 1.0, version: 1 },
      created_at: new Date(Date.now() - 2 * 86400000).toISOString(),
    },
  ];

  return {
    villages,
    services,
    groups,
    farmers,
    fields,
    machines,
    operators,
    operatorLeaves,
    spareParts,
    breakdowns,
    serviceLogs,
    fuelLogs,
    toolItems,
    toolRentals,
    inboundRequests,
    bookings,
    jobs,
    invoices,
    payments,
    expenses,
    loans,
    subsidies,
    notifications,
    auditLogs,
    roads,
    speedProfiles,
    geoSettings,
    matrixVersion: 1,
    sharedReports: [
      {
        token: 'demo-report-2026',
        scope: 'summary',
        expires_at: new Date(Date.now() + 72 * 3600000).toISOString(),
        created_at: new Date().toISOString(),
      },
    ],
    invoiceSeq,
  };
}
