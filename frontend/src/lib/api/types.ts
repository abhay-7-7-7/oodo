import type { AuthUser, UserRole } from '@/lib/stores/authStore';
import type { components } from './schema';

export type { AuthUser, UserRole };

export type BookingStatus =
  | 'requested'
  | 'scheduled'
  | 'in_progress'
  | 'completed'
  | 'verified'
  | 'cancelled';

export type JobStatus =
  | 'assigned'
  | 'started'
  | 'completed'
  | 'needs_review'
  | 'confirmed'
  | 'disputed'
  | 'verified';

export type InvoiceStatus = 'issued' | 'partially_paid' | 'paid' | 'void';
export type MachineStatus = 'available' | 'broken' | 'in_service';
export type MachineType =
  | 'tractor'
  | 'rotavator'
  | 'seed_drill'
  | 'combine_harvester'
  | 'straw_reaper';

export type ServiceCode =
  | 'tractor_rotavator'
  | 'seed_drill'
  | 'combine_harvester'
  | 'straw_reaper'
  | 'small_tools';

export type ToolStatus = 'in_store' | 'rented' | 'repair';
export type ToolRentalStatus = 'out' | 'overdue' | 'returned';
export type SubsidyStatus = 'not_filed' | 'filed' | 'approved' | 'received';
export type InboundChannel =
  | 'call'
  | 'missed_call'
  | 'whatsapp_text'
  | 'whatsapp_voice'
  | 'walk_in'
  | 'app';

export type PaymentMethod = 'cash' | 'upi' | 'bank';

export interface TokenResponse {
  access_token: string;
  token_type: string;
  user: AuthUser;
}

export interface Village {
  id: string;
  name: string;
  district: string;
  lat: string | number;
  lng: string | number;
  bigha_to_acre: string | number;
  created_at?: string;
}

export interface GroupRate {
  id?: string;
  group_id?: string;
  service_id: string;
  service_code?: string;
  service_name?: string;
  standard_rate?: string;
  rate: string;
}

export interface FarmerGroup {
  id: string;
  name: string;
  village_id: string | null;
  village_name?: string | null;
  sarpanch_farmer_id: string | null;
  sarpanch_name?: string | null;
  member_count?: number;
  rates?: GroupRate[];
}

export interface Farmer {
  id: string;
  user_id?: string | null;
  name: string;
  phone: string;
  village_id: string;
  village_name?: string | null;
  group_id: string | null;
  group_name?: string | null;
  address_note?: string | null;
  language?: string | null;
  created_via?: string | null;
  outstanding_balance?: string;
  is_existing?: boolean;
  created_at?: string;
}

export interface Field {
  id: string;
  farmer_id: string;
  village_id: string | null;
  village_name?: string | null;
  name: string;
  entered_value: string | number;
  entered_unit: 'acre' | 'bigha';
  area_acres: string | number;
  crop?: string | null;
  lat?: string | number | null;
  lng?: string | number | null;
}

export interface ServiceRequirement {
  machine_type: MachineType;
  qty: number;
}

export interface Service {
  id: string;
  code: ServiceCode | string;
  name: string;
  billing_basis: 'hour' | 'acre' | 'day';
  rate: string;
  throughput_acres_per_hour: string | number;
  needs_operator: boolean;
  active: boolean;
  requirements: ServiceRequirement[];
}

export interface Machine {
  id: string;
  code: string;
  type: MachineType;
  status: MachineStatus;
  engine_hours: string;
  service_interval_hours: string;
  last_service_at_hours: string;
  purchase_date?: string | null;
  village_id?: string | null;
  total_revenue?: string;
  running_cost?: string;
}

export interface ServiceDueItem {
  machine_id: string;
  code: string;
  type: MachineType;
  engine_hours: string;
  last_service_at_hours: string;
  service_interval_hours: string;
  remaining_hours: string;
  overdue: boolean;
}

export interface Operator {
  id: string;
  user_id?: string;
  name: string;
  phone: string;
  skills: MachineType[];
  hourly_rate: string;
  shift_start: string;
  shift_end: string;
  works_days: number[];
  is_active: boolean;
  home_village_id?: string | null;
}

export interface OperatorLeave {
  id: string;
  operator_id: string;
  from_date: string;
  to_date: string;
  reason?: string | null;
}

export interface PayrollJobRow {
  job_id: string;
  booking_id: string;
  date: string;
  farmer_name: string;
  service_name: string;
  hours: string;
  amount: string;
}

export interface OperatorPayroll {
  operator_id: string;
  from_date?: string;
  to_date?: string;
  hourly_rate: string;
  total_hours: string;
  total_pay: string;
  jobs: PayrollJobRow[];
}

export interface SparePart {
  id: string;
  name: string;
  sku: string;
  qty_on_hand: number;
  reorder_level: number;
  unit_cost?: string;
}

export interface Breakdown {
  id: string;
  machine_id: string;
  machine_code?: string;
  job_id?: string | null;
  description: string;
  status: 'open' | 'resolved';
  reported_at: string;
  resolved_at?: string | null;
  resolved_by?: string | null;
  notes?: string | null;
  released_booking_ids?: string[];
}

export interface ServiceLog {
  id: string;
  machine_id: string;
  kind: 'service' | 'repair';
  at_engine_hours: string;
  cost: string;
  notes?: string | null;
  parts?: Array<{ spare_part_id: string; spare_part_name?: string; qty_used: number }>;
  created_at: string;
}

export interface FuelLog {
  id: string;
  machine_id: string;
  machine_code?: string;
  job_id?: string | null;
  litres: string;
  amount: string;
  meter_reading: string;
  logged_at: string;
  logged_by_name?: string;
}

export interface ToolItem {
  id: string;
  code: string;
  type: 'sprayer' | 'pump' | string;
  condition: 'good' | 'fair' | 'damaged' | 'broken' | string;
  status: ToolStatus;
}

export interface ToolRental {
  id: string;
  tool_item_id: string;
  tool_code?: string;
  tool_type?: string;
  farmer_id: string;
  farmer_name?: string;
  farmer_phone?: string;
  village_name?: string;
  checked_out_at: string;
  due_at: string;
  returned_at?: string | null;
  out_condition: string;
  in_condition?: string | null;
  deposit_amount: string;
  deposit_refunded?: string | null;
  damage_deduction?: string | null;
  late_days?: number;
  late_fee_amount?: string | null;
  late_fee_invoice_id?: string | null;
  status: ToolRentalStatus;
}

export interface InboundRequest {
  id: string;
  channel: InboundChannel;
  phone: string;
  farmer_id?: string | null;
  farmer_name?: string | null;
  note: string;
  media_url?: string | null;
  status: 'new' | 'open' | 'converted' | 'dismissed';
  booking_id?: string | null;
  created_at: string;
}

export interface BookingAllocation {
  id: string;
  booking_id: string;
  resource_type: 'machine' | 'operator';
  resource_id: string;
  resource_label: string;
  machine_type?: MachineType;
  start: string;
  end: string;
}

export interface Booking {
  id: string;
  farmer_id: string;
  farmer_name: string;
  farmer_phone?: string;
  village_id: string;
  village_name: string;
  field_id: string;
  field_name: string;
  area_acres: string;
  service_id: string;
  service_code?: string;
  service_name: string;
  billing_basis?: 'hour' | 'acre' | 'day';
  rate?: string;
  estimated_minutes?: number;
  est_duration_minutes?: number;
  estimated_amount?: string;
  requested_date: string;
  deadline?: string | null;
  preferred_window?: string | null;
  status: BookingStatus;
  score?: number | null;
  rank?: number | null;
  factors?: Record<string, unknown> | null;
  flags?: { at_risk?: boolean; starvation_guard?: boolean; override?: string | null } | null;
  explanation?: string | null;
  explanation_hi?: string | null;
  urgency_source?: string | null;
  notes?: string | null;
  cancel_reason?: string | null;
  group_id?: string | null;
  parent_booking_id?: string | null;
  scheduled_start?: string | null;
  scheduled_end?: string | null;
  job_id?: string | null;
  invoice_id?: string | null;
  allocations?: BookingAllocation[];
  created_at: string;
}

export interface ScheduleBoardItem {
  booking_id: string;
  job_id?: string | null;
  resource_type: 'machine' | 'operator';
  resource_id: string;
  resource_label: string;
  machine_type?: MachineType;
  service_code?: string;
  service_name: string;
  farmer_name: string;
  village_id: string;
  village_name: string;
  status: BookingStatus;
  start: string;
  end: string;
  travel_minutes_from_previous?: number | null;
  infeasible?: boolean;
}

export interface AvailabilityResponse {
  service_id: string;
  start: string;
  end: string;
  buffered_end: string;
  free_machines: Record<
    string,
    Array<{
      id: string;
      code: string;
      type: MachineType;
      engine_hours: string;
      travel_minutes_from_previous: number | null;
      earliest_feasible_start: string | null;
    }>
  >;
  free_operators: Array<{
    id: string;
    name: string;
    skills: MachineType[];
    travel_minutes_from_previous: number | null;
    earliest_feasible_start: string | null;
  }>;
  can_schedule: boolean;
}

export interface JobDowntime {
  id: string;
  job_id: string;
  minutes: number;
  reason: string;
  note?: string | null;
  billable: boolean;
  created_at: string;
}

export interface JobPhoto {
  id: string;
  url: string;
  caption?: string | null;
  uploaded_at: string;
}

export interface Job {
  id: string;
  booking_id: string;
  farmer_id: string;
  farmer_name: string;
  farmer_phone?: string;
  village_id: string;
  village_name: string;
  village_lat?: number;
  village_lng?: number;
  field_name: string;
  area_acres: string;
  service_id: string;
  service_code?: string;
  service_name: string;
  rate?: string;
  billing_basis?: 'hour' | 'acre' | 'day';
  operator_id?: string | null;
  operator_name?: string | null;
  machine_ids: string[];
  machine_codes: string[];
  status: JobStatus;
  scheduled_start?: string | null;
  scheduled_end?: string | null;
  started_at?: string | null;
  completed_at?: string | null;
  start_meter?: string | null;
  end_meter?: string | null;
  last_known_meter?: string | null;
  area_done_acres?: string | null;
  verified_area_acres?: string | null;
  billable_hours?: string | null;
  farmer_note?: string | null;
  dispute_reason?: string | null;
  invoice_id?: string | null;
  invoice_number?: string | null;
  downtimes: JobDowntime[];
  photos: JobPhoto[];
  travel_minutes_from_previous?: number | null;
  estimated_amount?: string;
  current_record_id?: string | null;
  record_hash?: string | null;
  flags?: FieldProofFlag[] | null;
  calc?: {
    lines: Array<{ description: string; formula: string; inputs: Record<string, string>; amount: string }>;
    total: string;
    is_preview: boolean;
  } | null;
}

export type EvidenceCategory = 'meter_start' | 'meter_end' | 'field_after' | 'other';

export interface EvidenceUploadResponse {
  id: number;
  job_id: string;
  category: EvidenceCategory | string;
  sha256: string;
  size_bytes: number;
  mime: string;
  url: string;
  gps_lat?: string | null;
  gps_lng?: string | null;
  gps_accuracy_m?: string | null;
  captured_at_client?: string | null;
  uploaded_at: string;
  duplicate_of_evidence_id?: number | null;
  duplicate_of_job_id?: string | null;
}

export interface FieldProofFlag {
  code: string;
  severity: 'info' | 'warn' | 'critical';
  message: string;
  message_hi?: string;
  details?: Record<string, unknown>;
}

export interface FieldProofRecord {
  id: string;
  job_id: string;
  version: number;
  kind: 'completion' | 'amendment' | 'staff_review' | string;
  recorded_by: string | { id: string; name?: string; role?: string };
  recorded_by_role: string;
  recorded_at: string;
  client_recorded_at?: string | null;
  client_record_id?: string | null;
  start_meter: string;
  end_meter: string;
  area_acres: string;
  boundary_points?: Array<{ lat: number; lng: number }> | null;
  gps_start?: { lat: number; lng: number; accuracy_m?: number } | null;
  gps_end?: { lat: number; lng: number; accuracy_m?: number } | null;
  evidence_ids: number[];
  notes?: string | null;
  reason?: string | null;
  supersedes_id?: string | null;
  flags: FieldProofFlag[];
  derived: Record<string, unknown>;
  content_hash: string;
  prev_hash: string;
  hash: string;
}

export interface FieldProofJobDetail {
  job: Record<string, unknown>;
  current_record: FieldProofRecord | null;
  versions: Array<{
    id: string;
    version: number;
    kind: string;
    recorded_by_role: string;
    recorded_at: string;
    hash: string;
    flag_count: number;
    has_critical_flag: boolean;
  }>;
  verification: {
    status: 'pending' | 'awaiting_farmer' | 'needs_review' | 'disputed' | 'verified';
    verified_hours?: string | null;
    verified_acres?: string | null;
    verified_at?: string | null;
    basis: string;
  };
  confirmation: {
    state: 'none' | 'current' | 'stale';
    at?: string | null;
    bound_hash?: string | null;
  };
  chain: {
    valid: boolean;
    length: number;
    head_hash: string;
    broken_at_seq?: number | null;
    checked_at: string;
  };
  invoice?: { id: string; number: string; total: string } | null;
  calc?: {
    lines: Array<{ description: string; formula: string; inputs: Record<string, string>; amount: string }>;
    total: string;
    is_preview: boolean;
  } | null;
  evidence_files?: Array<{
    id: number;
    category: string;
    sha256: string;
    size_bytes: number;
    mime: string;
    url: string;
    duplicate_of_evidence_id?: number | null;
    duplicate_of_job_id?: string | null;
    uploaded_at: string;
  }>;
}

export interface FieldProofEvent {
  id: string;
  job_id: string;
  seq: number;
  event_type: string;
  actor_id?: string | null;
  actor_role: string;
  at: string;
  client_at?: string | null;
  payload: Record<string, unknown>;
  record_id?: string | null;
  prev_hash: string;
  hash: string;
}

export interface FieldProofReviewItem {
  job_id: string;
  booking_id: string;
  status: string;
  record_id?: string | null;
  record_version?: number | null;
  farmer_name: string;
  service_name: string;
  village_name: string;
  flags: FieldProofFlag[];
  updated_at: string;
  amount_at_stake?: string;
}

export interface FieldProofStats {
  chains_checked: number;
  chains_valid: number;
  flagged_by_code: Record<string, number>;
  review_queue_size: number;
  jobs_verified_7d: number;
}

export interface FieldProofAnchor {
  date: string;
  merkle_root: string;
  leaf_count: number;
  leaves: Array<{ job_id: string; seq: number; head_hash: string }>;
  computed_at: string;
  notified_at?: string | null;
}

export interface FieldProofProofResponse {
  date: string;
  job_id: string;
  leaf_hash: string;
  merkle_root: string;
  proof: Array<[string, 'left' | 'right']>;
  valid: boolean;
}

export interface FieldProofDiffResponse {
  job_id: string;
  from_version: number;
  to_version: number;
  changes: Record<string, { old: unknown; new: unknown }>;
}

export interface InvoiceLine {
  id?: string;
  description: string;
  qty: string;
  unit: string;
  rate: string;
  amount: string;
}

export interface Payment {
  id: string;
  invoice_id: string;
  invoice_number?: string;
  farmer_id: string;
  farmer_name?: string;
  amount: string;
  method: PaymentMethod;
  reference?: string | null;
  paid_at: string;
  reversed?: boolean;
  reverse_reason?: string | null;
}

export interface Invoice {
  id: string;
  invoice_number: string;
  farmer_id: string;
  farmer_name: string;
  farmer_phone?: string;
  village_id: string;
  village_name: string;
  booking_id?: string | null;
  job_id?: string | null;
  status: InvoiceStatus;
  subtotal: string;
  tax: string;
  total: string;
  paid_amount: string;
  balance: string;
  issued_at: string;
  due_date?: string | null;
  promised_date?: string | null;
  note?: string | null;
  void_reason?: string | null;
  lines: InvoiceLine[];
  payments?: Payment[];
  fieldproof_record_id?: string | null;
  calc_breakdown?: {
    basis?: string;
    formula?: string;
    inputs?: Record<string, string>;
    tax?: string;
    note?: string;
    total?: string;
    previous_invoice?: string;
    delta?: string;
  } | null;
  replaced_by_invoice_id?: string | null;
}

export interface DueGroupItem {
  id: string;
  name: string;
  village_name?: string;
  phone?: string;
  invoice_count: number;
  total_due: string;
  ageing_0_30: string;
  ageing_31_90: string;
  ageing_90_plus: string;
  oldest_due_date?: string | null;
  promised_date?: string | null;
}

export interface ReminderDueItem {
  invoice_id: string;
  invoice_number: string;
  farmer_id: string;
  farmer_name: string;
  farmer_phone: string;
  village_name: string;
  balance: string;
  promised_date?: string | null;
  days_overdue: number;
}

export interface FarmerLedger {
  farmer_id: string;
  total_billed: string;
  total_paid: string;
  balance: string;
  entries: Array<{
    id: string;
    date: string;
    type: 'invoice' | 'payment' | 'reversal';
    reference: string;
    description: string;
    debit: string;
    credit: string;
    running_balance: string;
  }>;
}

export interface Expense {
  id: string;
  category:
    | 'fuel'
    | 'repair'
    | 'operator_pay'
    | 'spare_part'
    | 'insurance'
    | 'rent'
    | 'other'
    | string;
  machine_id?: string | null;
  machine_code?: string | null;
  amount: string;
  date: string;
  description: string;
  method?: PaymentMethod;
}

export interface Loan {
  id: string;
  lender: string;
  machine_id?: string | null;
  machine_code?: string | null;
  principal: string;
  outstanding_balance: string;
  emi_amount: string;
  total_emis: number;
  paid_emis: number;
  next_due_date: string;
  interest_rate?: string;
}

export interface Subsidy {
  id: string;
  scheme_name: string;
  machine_id?: string | null;
  machine_code?: string | null;
  eligible_amount: string;
  claim_amount: string;
  status: SubsidyStatus;
  filed_date?: string | null;
  received_date?: string | null;
  notes?: string | null;
}

export interface DashboardSummary {
  period: 'today' | 'week' | 'season';
  income: string;
  outstanding_dues: string;
  utilisation_pct: number;
  bookings_by_status: Record<BookingStatus, number>;
  busiest_machine?: { id: string; code: string; hours: string; revenue: string } | null;
  idlest_machine?: { id: string; code: string; hours: string; revenue: string } | null;
  alerts: {
    service_due: number;
    overdue_tools: number;
    overdue_payments: number;
    open_inbound: number;
    open_breakdowns: number;
  };
  daily_income?: Array<{ date: string; income: number }>;
  income_by_service?: Array<{ service_name: string; income: number }>;
}

export interface MachineMetric {
  machine_id: string;
  code: string;
  type: MachineType;
  status: MachineStatus;
  revenue: string;
  running_cost: string;
  hours: string;
  utilisation_pct: number;
}

export interface VillageDuesRow {
  village_id: string;
  village_name: string;
  dues_total: string;
  invoice_count: number;
}

export interface NotificationItem {
  id: string;
  farmer_id?: string | null;
  farmer_name?: string | null;
  channel: 'whatsapp' | 'sms' | 'in_app' | string;
  body: string;
  status: 'sent' | 'queued' | 'failed';
  related_entity?: string | null;
  related_id?: string | null;
  created_at: string;
}

export interface AuditLogItem {
  id: string;
  entity: string;
  entity_id: string;
  action: string;
  actor_name: string;
  before?: Record<string, unknown> | null;
  after?: Record<string, unknown> | null;
  created_at: string;
}

export interface SharedReport {
  token: string;
  scope: string;
  expires_at: string;
  created_at?: string;
}

export interface PublicReportData {
  token: string;
  scope: string;
  generated_at: string;
  expires_at: string;
  summary: DashboardSummary;
  machines: MachineMetric[];
  dues_by_village: VillageDuesRow[];
}

export interface HealthResponse {
  status: string;
  database: string;
  demo_tools?: boolean;
}

export interface GeoMetaResponse {
  depot: { id: string; name: string; lat: number; lng: number } | null;
  village_count: number;
  graph_version: number;
  bounds: { south: number; west: number; north: number; east: number };
  center: { lat: number; lng: number };
  default_zoom: number;
}

// GeoJSON types (RFC 7946 [lng, lat])
export interface GeoVillageFeature {
  type: 'Feature';
  geometry: { type: 'Point'; coordinates: [number, number] };
  properties: {
    id: string;
    name: string;
    district: string;
    farmers_count: number;
    pending_bookings: number;
    scheduled_bookings: number;
    dues_total: string;
    bigha_to_acre: string;
    is_depot?: boolean;
    tools_out?: number;
    machines_here?: string[];
    rain?: {
      today_mm: number;
      cumulative_mm: number;
      pct_of_threshold: number;
      status: 'dry' | 'building' | 'warning' | 'crossed' | string;
      data_source: string;
    } | null;
  };
}

export interface GeoVillageCollection {
  type: 'FeatureCollection';
  features: GeoVillageFeature[];
}

export interface GeoRoadFeature {
  type: 'Feature';
  geometry: { type: 'LineString'; coordinates: Array<[number, number]> };
  properties: {
    id: string;
    village_a_id: string;
    village_b_id: string;
    distance_km: number;
    road_type: 'kachha' | 'village_road' | 'district_road' | 'state_highway' | string;
    condition_factor?: number;
    note?: string | null;
    base_minutes: number;
    effective_minutes?: number;
    is_active: boolean;
  };
}

export interface GeoRoadCollection {
  type: 'FeatureCollection';
  features: GeoRoadFeature[];
}

export interface AvoidedEdge {
  from_name?: string;
  to_name?: string;
  road_type?: string;
  direct_minutes?: number;
  chosen_minutes?: number;
  saved_minutes?: number;
  note?: string | null;
}

export interface GeoRouteResponse {
  from_id: string;
  to_id: string;
  machine_type: string;
  path: Array<{ id: string; name: string; is_depot: boolean }>;
  geometry: { type: 'LineString'; coordinates: Array<[number, number]> };
  distance_km: number;
  minutes: number;
  avoided_edges?: AvoidedEdge[];
  version: number;
  legs: Array<{
    from_id: string;
    to_id: string;
    from_name: string;
    to_name: string;
    distance_km: number;
    minutes: number;
    road_type: string;
    geometry: { type: 'LineString'; coordinates: Array<[number, number]> };
  }>;
}

export interface GeoTravelMatrix {
  version: number;
  machine_type: string;
  villages: Array<{ id: string; name: string; is_depot: boolean }>;
  matrix: number[][];
}

export type FleetLocationKind =
  | 'in_inventory'
  | 'deployed'
  | 'on_job'
  | 'broken'
  | 'in_service';

export interface GeoFleetItem {
  resource_type: 'machine' | 'operator';
  resource_id: string;
  label: string;
  code?: string | null;
  type?: string | null;
  machine_type?: MachineType | string | null;
  status: 'available' | 'on_job' | 'broken' | 'in_service' | 'active' | 'inactive' | string;
  location_kind?: FleetLocationKind;
  village_id?: string | null;
  village_name?: string | null;
  current_village_id?: string | null;
  current_village_name?: string | null;
  since?: string | null;
  current_job?: { booking_id: string; village_id?: string | null; village_name: string; start: string; end: string } | null;
  next_job?: {
    booking_id: string;
    village_id: string | null;
    village_name: string;
    start: string;
    end: string;
  } | null;
  geometry: { type: 'Point'; coordinates: [number, number] } | null;
}

export interface GeoFleetSummary {
  total_machines: number;
  total_operators: number;
  by_village: Record<string, number>;
  by_type: Record<string, number>;
  by_location_kind: Record<string, number>;
}

export interface GeoFleetResponse {
  items: GeoFleetItem[];
  summary: GeoFleetSummary;
}

export interface NearestMachineItem {
  machine_id: string;
  code: string;
  type: string;
  status: string;
  current_village_id?: string | null;
  current_village_name?: string | null;
  origin_village_id?: string | null;
  origin_village_name?: string | null;
  travel_minutes: number;
  feasible: boolean;
  reason?: string | null;
  earliest_feasible_start?: string | null;
  is_nearest: boolean;
}

export interface NearestMachinesResponse {
  village_id: string;
  service_id: string;
  start: string;
  end: string;
  items: NearestMachineItem[];
}

export interface FairQueueFactorDetail {
  raw: number | string | null;
  normalised: number;
  weight: number;
  contribution: number;
  source?: string | null;
}

export interface FairQueueEntry {
  booking_id: string;
  rank: number;
  queue_size?: number;
  score: number;
  farmer_id?: string;
  farmer_name?: string;
  village_id?: string;
  village_name?: string;
  service_id?: string;
  service_name?: string;
  requested_date?: string;
  status?: string;
  factors: Record<string, FairQueueFactorDetail>;
  flags: {
    at_risk?: boolean;
    starvation_guard?: boolean;
    override?: string | null;
  };
  explanation: string;
  explanation_hi?: string;
  urgency_source?: string;
}

export interface FairQueueExplainResponse {
  entry: FairQueueEntry;
  above?: {
    booking_id: string;
    rank: number;
    score: number;
    factor_diffs: Record<string, number>;
  } | null;
}

export interface FairQueueConfig {
  id: string;
  version: number;
  weights: Record<string, number>;
  params: Record<string, number>;
  is_active: boolean;
  created_at: string;
  note?: string | null;
}

export interface PublicQueueItem {
  booking_code: string;
  village_name: string;
  service_name: string;
  requested_date: string;
  rank: number;
  wait_hours: number;
  reason: string;
  flags: {
    at_risk?: boolean;
    starvation_guard?: boolean;
    override?: string | null;
  };
}

export interface GeoDayPlanStop {
  booking_id: string;
  job_id?: string | null;
  village_id: string;
  village_name: string;
  service_name: string;
  start: string;
  end: string;
}

export interface GeoDayPlanLeg {
  from_id: string;
  to_id: string;
  from_name: string;
  to_name: string;
  depart_at: string;
  arrive_by: string;
  distance_km: number;
  travel_minutes: number;
  available_minutes: number;
  idle_minutes: number;
  infeasible: boolean;
  geometry: { type: 'LineString'; coordinates: Array<[number, number]> };
}

export interface GeoDayPlan {
  date: string;
  resource_id: string;
  resource_type: 'machine' | 'operator';
  resource_label: string;
  stops: GeoDayPlanStop[];
  legs: GeoDayPlanLeg[];
  total_travel_minutes: number;
  total_idle_minutes: number;
  has_infeasible_leg: boolean;
}

export interface FeasibilityCheckResponse {
  feasible: boolean;
  target_village_id: string;
  start: string;
  end: string;
  results: Array<{
    resource_id: string;
    resource_type: 'machine' | 'operator';
    resource_label: string;
    feasible: boolean;
    direction?: string | null;
    reason?: string | null;
    travel_minutes_from_previous?: number | null;
    available_minutes_from_previous?: number | null;
    travel_minutes_to_next?: number | null;
    available_minutes_to_next?: number | null;
    earliest_feasible_start?: string | null;
  }>;
}

export interface RoadAdmin {
  id: string;
  village_a_id: string;
  village_a_name?: string;
  village_b_id: string;
  village_b_name?: string;
  distance_km: number;
  road_type: 'kachha' | 'village_road' | 'district_road' | 'state_highway';
  base_minutes: number;
  is_active: boolean;
  home_village_id?: string | null;
}

export interface SpeedProfile {
  machine_type: string;
  speed_kmph: string | number;
  notes?: string | null;
}

export interface GeoSettings {
  rain_multiplier: number;
  road_type_factors: Record<string, number>;
  elapsed_ms?: number | null;
  graph_version?: number | null;
}

// --- AgriPulse ---
export interface AgriPulseSimulationStatus {
  active: boolean;
  run_id: number;
  sim_today?: string | null;
  sim_start_date?: string | null;
  scenario_id?: number | null;
  scenario_name?: string | null;
  seed?: number | null;
  status?: string | null;
}

export interface AgriPulseOverviewVillage {
  village_id: string;
  name: string;
  today_mm: string | number;
  cumulative_mm: string | number;
  threshold_mm?: string | number | null;
  pct: number;
  status: 'dry' | 'building' | 'warning' | 'crossed' | string;
  expected_cross_date?: string | null;
  trigger_id?: number | null;
}

export interface AgriPulseOverviewResponse {
  data_source: string;
  provider: string;
  attribution?: string | null;
  simulation: AgriPulseSimulationStatus;
  season_start: string;
  villages: AgriPulseOverviewVillage[];
  open_triggers: number;
  last_evaluated_at?: string | null;
  stale: boolean;
}

export interface AgriPulseRainfallObs {
  id: number;
  village_id: string;
  obs_date: string;
  mm: string | number;
  source: string;
  sim_run_id: number;
  created_at: string;
}

export interface AgriPulseRainfallForecast {
  id: number;
  village_id: string;
  forecast_date: string;
  mm: string | number;
  issued_at: string;
  source: string;
  sim_run_id: number;
}

export interface AgriPulseRainfallSeries {
  data_source: string;
  attribution?: string | null;
  stale: boolean;
  observations: AgriPulseRainfallObs[];
  forecasts: AgriPulseRainfallForecast[];
}

export interface AgriPulseScenario {
  id: number;
  name: string;
  description: string;
  definition: Record<string, unknown>;
  built_in: boolean;
}

export interface AgriPulseTrigger {
  id: number;
  rule_id: number;
  rule_name?: string | null;
  rule_type?: string | null;
  crop?: string | null;
  service_id?: string | null;
  service_name?: string | null;
  village_id: string;
  village_name?: string | null;
  kind: 'forecast_warning' | 'crossed' | string;
  detected_on: string;
  cumulative_mm: string | number;
  threshold_mm: string | number;
  expected_cross_date?: string | null;
  window_start: string;
  window_end: string;
  status: 'open' | 'planned' | 'dismissed' | 'resolved' | string;
  sim_run_id: number;
  season_key: string;
  data_source: string;
  created_at: string;
}

export interface AgriPulseEvaluateResponse {
  evaluated_on: string;
  data_source: string;
  sim_run_id: number;
  new_triggers_count: number;
  triggers: AgriPulseTrigger[];
  stale: boolean;
  travel_multiplier_updated?: number | null;
}

export interface AgriPulseDemandResponse {
  trigger_id?: number | null;
  rule_id: number;
  service_id: string;
  window_start: string;
  window_end: string;
  assumptions: Record<string, unknown>;
  total_expected_acres: number;
  villages: Array<{
    village_id: string;
    village_name: string;
    service_id: string;
    registered_acres: number;
    served_acres: number;
    booked_acres: number;
    potential_acres: number;
    adoption_rate: number;
    expected_total_acres: number;
    daily: Array<{
      day: string;
      day_offset: number;
      known_acres: number;
      expected_additional_acres: number;
      total_demand_acres: number;
    }>;
  }>;
}

export interface AgriPulseCapacityDay {
  day: string;
  service_id: string;
  service_name: string;
  units: number;
  bottleneck_pool?: string | null;
  pool_sizes: Record<string, number>;
  effective_minutes: number;
  avg_job_minutes: number;
  travel_overhead_minutes: number;
  efficiency: number;
  capacity_acres_day: number;
  committed_acres: number;
  remaining_capacity_acres: number;
}

export interface AgriPulseCapacityResponse {
  service_id: string;
  from_date: string;
  to_date: string;
  days: AgriPulseCapacityDay[];
}

export interface AgriPulseRecommendation {
  id: string;
  type:
    | 'MOVE_MACHINE'
    | 'PRE_SEASON_SERVICE'
    | 'BRING_BACK_MACHINE'
    | 'OPERATOR_COVER'
    | 'EXTEND_SHIFT'
    | 'CLUSTER_VILLAGES'
    | 'SPARES_LOW'
    | 'FARMER_OUTREACH'
    | string;
  title: string;
  rationale: string;
  impact: string;
  params: Record<string, unknown>;
  status: 'proposed' | 'applied' | 'dismissed' | string;
  acted_by?: string | null;
  acted_at?: string | null;
  dismiss_reason?: string | null;
}

export interface AgriPulseShortage {
  day: string;
  service_id: string;
  service_name: string;
  demand_acres: number;
  remaining_capacity_acres: number;
  shortage_acres: number;
  bottleneck_pool?: string | null;
}

export interface AgriPulseProposedAllocation {
  booking_id: string;
  service_id: string;
  village_id?: string | null;
  requested_date: string;
  area_acres: string;
  fairqueue_rank: number;
  fairqueue_score: number;
}

export interface AgriPulsePlan {
  id: number;
  trigger_ids: number[];
  window_start: string;
  window_end: string;
  status: 'draft' | 'approved' | 'applied' | 'discarded' | string;
  created_by?: string | null;
  created_at: string;
  inputs: Record<string, unknown>;
  demand: {
    per_trigger?: Array<Record<string, unknown>>;
    total_expected_additional_acres?: number;
  };
  capacity: {
    days?: AgriPulseCapacityDay[];
  };
  shortages: AgriPulseShortage[];
  bottlenecks: Record<string, number>;
  recommendations: AgriPulseRecommendation[];
  proposed_allocations: AgriPulseProposedAllocation[];
  applied_summary?: Record<string, unknown> | null;
}

export interface AgriPulsePlanPreview {
  trigger_ids: number[];
  window_start: string;
  window_end: string;
  data_source: string;
  inputs: Record<string, unknown>;
  demand: AgriPulsePlan['demand'];
  capacity: AgriPulsePlan['capacity'];
  shortages: AgriPulseShortage[];
  bottlenecks: Record<string, number>;
  recommendations: AgriPulseRecommendation[];
  proposed_allocations: AgriPulseProposedAllocation[];
}

export interface AgriPulseNotifyFarmersResponse {
  trigger_id: number;
  dry_run: boolean;
  total_recipients: number;
  skipped_cooldown: number;
  by_village: Record<string, number>;
  sample_messages: string[];
}

export interface AgriPulseMaintenanceMachine {
  machine_id: string;
  code: string;
  type: string;
  status: string;
  engine_hours: string | number;
  last_service_at_hours: string | number;
  service_interval_hours: string | number;
  hours_remaining: number;
  projected_daily_hours: number;
  projected_crossing_date?: string | null;
  breakdowns_90d: number;
  mtbf_hours?: number | null;
  insufficient_data: boolean;
  risk_level: 'high' | 'medium' | 'low' | string;
  rationale: string;
  confidence: string;
}

export interface AgriPulseMaintenanceOutlook {
  window_start: string;
  window_end: string;
  confidence: string;
  machines: AgriPulseMaintenanceMachine[];
}

export interface AgriPulseFarmerAlert {
  trigger_id: number;
  kind: string;
  village_id: string;
  village_name: string;
  crop: string;
  service_id: string;
  service_name: string;
  window_start: string;
  window_end: string;
  cumulative_mm: string | number;
  threshold_mm: string | number;
  data_source: string;
  message_hi: string;
  cta: string;
}

export interface AgriPulseRule {
  id: number;
  name: string;
  rule_type: 'rainfall_cumulative' | 'rainfall_rolling' | 'calendar_window' | string;
  crop: string;
  service_id: string;
  threshold_mm?: string | number | null;
  rolling_days?: number | null;
  calendar_start_md?: string | null;
  calendar_length_days?: number | null;
  demand_window_days: number;
  adoption_rate: string | number;
  daily_profile: number[];
  follow_up_service_id?: string | null;
  follow_up_area_pct?: string | number | null;
  active: boolean;
  created_at: string;
}

export interface AgriPulseSetting {
  key: string;
  value: unknown;
  is_assumption: boolean;
  updated_at: string;
}

// --- Demo Polish: Activity Feed, Booking Impact, Demo Helpers, Extended Health ---
export type ActivityModule =
  | 'bookings'
  | 'fairqueue'
  | 'georoute'
  | 'fieldproof'
  | 'agripulse'
  | 'billing'
  | 'fleet'
  | 'tools';

export type ActivitySeverity = 'info' | 'success' | 'warning' | 'critical';

export type ActivityEventItem = components['schemas']['ActivityEventOut'];
export type ActivityFeedResponse = components['schemas']['ActivityFeedResponse'];
export type FarmerActivityEventItem = components['schemas']['FarmerActivityEventOut'];
export type FarmerActivityFeedResponse = components['schemas']['FarmerActivityFeedResponse'];

export type ImpactBookingSummary = components['schemas']['ImpactBookingSummary'];
export type ImpactDisplacedBooking = components['schemas']['ImpactDisplacedBooking'];
export type ImpactFairQueueSummary = components['schemas']['ImpactFairQueueSummary'];
export type ImpactNearestMachine = components['schemas']['ImpactNearestMachine'];
export type ImpactGeoRouteSummary = components['schemas']['ImpactGeoRouteSummary'];
export type ImpactAgriPulseMetrics = components['schemas']['ImpactAgriPulseMetrics'];
export type ImpactAgriPulseSummary = components['schemas']['ImpactAgriPulseSummary'];
export type ImpactFieldProofSummary = components['schemas']['ImpactFieldProofSummary'];
export type ImpactBillingLine = components['schemas']['ImpactBillingLine'];
export type ImpactBillingSummary = components['schemas']['ImpactBillingSummary'];
export type BookingImpactResponse = components['schemas']['BookingImpactResponse'];

export type FastForwardJobRequest = components['schemas']['FastForwardJobRequest'];
export type FastForwardJobResponse = components['schemas']['FastForwardJobResponse'];
export type ResetShowcaseRequest = components['schemas']['ResetShowcaseRequest'];

export interface HealthResponse {
  status: string;
  database: string;
  db_latency_ms?: number | null;
  alembic_head?: string | null;
  showcase_version?: string | null;
  seeded_at?: string | null;
  demo_tools?: boolean;
}

export interface ResetShowcaseResponse {
  status?: string;
  showcase_version?: string;
  facts?: Record<string, unknown>;
}
