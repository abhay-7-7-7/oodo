# Dharti Agri Rentals — API Contract (`/api/v1`)

- **Auth:** `Authorization: Bearer <JWT>` on all endpoints except `/health`, `/auth/staff/login`, `/auth/otp/request`, `/auth/otp/verify`, and `/public/reports/{token}`.
- **Money:** Always serialized as 2-decimal strings (`"1000.00"`).
- **Timestamps:** ISO-8601 UTC (`timestamptz`). Business timezone: `Asia/Kolkata`.
- **Pagination:** List endpoints accept `?limit=50&offset=0` and return:
  ```json
  { "items": [], "total": 0 }
  ```
- **Error Envelope (all 4xx/5xx):**
  ```json
  {
    "error": {
      "code": "RESOURCE_CONFLICT",
      "message": "One or more requested resources are already booked in this window",
      "details": null
    }
  }
  ```
  Status codes: `401 UNAUTHORIZED`, `403 FORBIDDEN`, `404 NOT_FOUND`, `409 RESOURCE_CONFLICT` / `INVALID_STATE_TRANSITION`, `422 VALIDATION_ERROR`.

---

## Health

### `GET /health`
Response `200`:
```json
{ "status": "ok", "database": "ok" }
```

---

## Auth

### `POST /auth/staff/login`
Request:
```json
{ "email": "owner@dharti.test", "password": "Passw0rd!" }
```
Response `200`:
```json
{
  "access_token": "<jwt>",
  "token_type": "bearer",
  "user": {
    "id": "uuid", "role": "owner", "name": "धर्ती मालिक (Owner)",
    "phone": "+919826000000", "email": "owner@dharti.test",
    "language": "hi", "is_active": true,
    "created_at": "2026-12-19T07:00:00Z", "updated_at": "2026-12-19T07:00:00Z"
  }
}
```

### `POST /auth/otp/request`
Request: `{ "phone": "+919826100001" }`
Response `200`: `{ "phone": "+919826100001", "sent": true, "message": "OTP sent (use configured DEV_FIXED_OTP in development)" }`

### `POST /auth/otp/verify`
Request: `{ "phone": "+919826100001", "otp": "123456" }`
Response `200`: same `TokenResponse` shape as `/auth/staff/login`.

### `GET /auth/me`
Response `200`: `UserOut`.

---

## Master Data

### Villages
- `GET /villages?limit&offset` -> `{ items: [VillageOut], total }`
- `GET /villages/{id}` -> `VillageOut`
- `POST /villages` (admin):
  Request: `{ "name": "Sanwer", "district": "Indore", "lat": 22.9776, "lng": 75.8292, "bigha_to_acre": 0.625 }`
  Response `201`: `VillageOut`
- `PATCH /villages/{id}` (admin) -> `VillageOut`
- `DELETE /villages/{id}` (admin) -> `204`

### Farmer Groups
- `GET /farmer-groups?limit&offset` -> `{ items: [FarmerGroupOut], total }`
- `GET /farmer-groups/{id}` -> `FarmerGroupOut` (includes `rates`)
- `POST /farmer-groups` (admin): `{ "name": "Sanwer Group", "village_id": "uuid", "sarpanch_farmer_id": null }` -> `201 FarmerGroupOut`
- `PATCH /farmer-groups/{id}` (admin) -> `FarmerGroupOut`
- `GET /farmer-groups/{id}/rates` -> `[GroupRateOut]`
- `POST /farmer-groups/{id}/rates` (admin): `{ "service_id": "uuid", "rate": "850.00" }` -> `GroupRateOut`
- `DELETE /farmer-groups/{id}/rates/{service_id}` (admin) -> `204`

### Farmers
- `GET /farmers?village_id&group_id&search&limit&offset` -> `{ items: [FarmerOut], total }` (farmers see only themselves)
- `GET /farmers/{id}` -> `FarmerOut`
- `POST /farmers` (admin; duplicate phone returns existing farmer):
  Request: `{ "name": "Ramesh", "phone": "9826100001", "village_id": "uuid", "group_id": null, "address_note": "Near temple", "created_via": "phone", "language": "hi" }`
  Response `201`: `FarmerOut`
- `PATCH /farmers/{id}` (admin) -> `FarmerOut`
- `GET /farmers/{id}/fields` -> `[FieldOut]`
- `GET /farmers/{id}/history` -> `[FarmerHistoryItem]`
- `GET /farmers/{id}/ledger` -> `{ "farmer_id": "uuid", "total_billed": "3500.00", "total_paid": "1500.00", "balance": "2000.00", "entries": [...] }`

### Fields
- `GET /fields?farmer_id&village_id&limit&offset` -> `{ items: [FieldOut], total }`
- `GET /fields/{id}` -> `FieldOut`
- `POST /fields` (admin):
  Request: `{ "farmer_id": "uuid", "village_id": null, "name": "North Plot", "entered_value": 4, "entered_unit": "bigha", "crop": "soybean" }`
  Response `201`: `{ "id": "uuid", "area_acres": "2.5000", "entered_value": "4.0000", "entered_unit": "bigha", ... }`
- `PATCH /fields/{id}` (admin) -> `FieldOut`

### Services
- `GET /services?active_only&limit&offset` -> `{ items: [ServiceOut], total }`
- `GET /services/{id}` -> `ServiceOut` (includes `requirements`, `needs_operator`, `rate` as decimal string)
- `POST /services` (admin):
  Request: `{ "code": "tractor_rotavator", "name": "Tractor + Rotavator", "billing_basis": "hour", "rate": "1000.00", "throughput_acres_per_hour": 1.0, "needs_operator": true, "requirements": [{"machine_type": "tractor", "qty": 1}, {"machine_type": "rotavator", "qty": 1}] }`
  Response `201`: `ServiceOut`
- `PATCH /services/{id}` (admin) -> `ServiceOut`

---

## Fleet & Fuel

### Machines
- `GET /machines?type&status&limit&offset` -> `{ items: [MachineOut], total }`
- `GET /machines/service-due` -> `[{ "machine_id": "uuid", "code": "TR-01", "engine_hours": "260.00", "remaining_hours": "-10.00", "overdue": true, ... }]`
- `GET /machines/{id}` -> `MachineOut`
- `POST /machines` (admin): `{ "code": "TR-01", "type": "tractor", "engine_hours": 100, "service_interval_hours": 250 }` -> `201 MachineOut`
- `PATCH /machines/{id}` (admin) -> `MachineOut`

### Operators
- `GET /operators?active_only&limit&offset` -> `{ items: [OperatorOut], total }` (operators see only themselves)
- `GET /operators/{id}` -> `OperatorOut`
- `POST /operators` (admin) -> `201 OperatorOut`
- `PATCH /operators/{id}` (admin) -> `OperatorOut`
- `GET /operators/{id}/leaves` -> `[OperatorLeaveOut]`
- `POST /operators/{id}/leaves` (admin): `{ "from_date": "2026-12-25", "to_date": "2026-12-26", "reason": "Family event" }` -> `201 OperatorLeaveOut`
- `GET /operators/{id}/payroll?from=YYYY-MM-DD&to=YYYY-MM-DD` -> `{ "operator_id": "uuid", "hourly_rate": "150.00", "total_hours": "4.00", "total_pay": "600.00", "jobs": [...] }`
- `POST /operators/{id}/payroll/pay` (admin): `{ "from_date": "2026-12-01", "to_date": "2026-12-31" }` -> `{ "expense_id": "uuid", "amount": "600.00" }`

### Tool Items
- `GET /tool-items?type&status&limit&offset` -> `{ items: [ToolItemOut], total }`
- `GET /tool-items/availability?type` -> `[ToolItemOut]`
- `POST /tool-items` (admin) -> `201 ToolItemOut`
- `PATCH /tool-items/{id}` (admin) -> `ToolItemOut`

### Fuel Logs, Breakdowns, Service Logs & Spare Parts
- `GET /fuel-logs?machine_id&limit&offset` -> `{ items: [FuelLogOut], total }`
- `POST /fuel-logs` (staff): `{ "machine_id": "uuid", "litres": 20, "amount": "1900.00", "meter_reading": 120.5 }` -> `201 FuelLogOut`
- `POST /machines/{id}/breakdowns` (staff): `{ "description": "Hydraulic leak", "job_id": null }` -> `201 { "breakdown": BreakdownOut, "released_booking_ids": ["uuid"] }`
- `POST /breakdowns/{id}/resolve` (owner/manager/mechanic): `{ "notes": "Replaced hose" }` -> `BreakdownOut`
- `GET /machines/{id}/service-logs?limit&offset` -> `{ items: [ServiceLogOut], total }`
- `POST /machines/{id}/service-logs` (owner/manager/mechanic): `{ "kind": "service", "at_engine_hours": 250, "cost": "2500.00", "parts": [{"spare_part_id": "uuid", "qty_used": 1}] }` -> `201 ServiceLogOut`
- `GET /spare-parts?limit&offset` -> `{ items: [SparePartOut], total }`
- `POST /spare-parts` (owner/manager/mechanic) -> `201 SparePartOut`
- `PATCH /spare-parts/{id}` (owner/manager/mechanic) -> `SparePartOut`
- `POST /spare-parts/{id}/adjust` (owner/manager/mechanic): `{ "delta": 5, "reason": "Restock" }` -> `SparePartOut`

---

## Intake Inbox

- `GET /inbound-requests?status&channel&limit&offset` -> `{ items: [InboundRequestOut], total }`
- `POST /inbound-requests` (admin): `{ "channel": "missed_call", "phone": "9826555111", "note": "Needs rotavator" }` -> `201 InboundRequestOut`
- `POST /inbound-requests/{id}/convert` (admin): `{ "farmer_name": "Kalu", "village_id": "uuid", "field_name": "East", "entered_value": 2, "entered_unit": "bigha", "service_id": "uuid", "requested_date": "2026-12-22" }` -> `{ "inbound_request": ..., "farmer_id": "uuid", "booking_id": "uuid" }`
- `POST /inbound-requests/{id}/dismiss` (admin) -> `InboundRequestOut`

---

## Bookings & Scheduling

- `POST /bookings` (admin): `{ "farmer_id": "uuid", "field_id": "uuid", "service_id": "uuid", "requested_date": "2026-12-22" }` -> `201 BookingOut`
- `POST /bookings/bulk` (admin): `{ "group_id": "uuid", "service_id": "uuid", "requested_date": "2026-12-22", "items": [{"farmer_id": "uuid", "field_id": "uuid"}] }` -> `201 [BookingOut]`
- `GET /bookings?status&village&service&farmer&from&to&limit&offset` -> `{ items: [BookingOut], total }`
- `GET /bookings/queue?limit&offset` -> FIFO `{ items: [BookingOut], total }`
- `GET /bookings/{id}` -> `BookingOut`
- `PATCH /bookings/{id}` (admin) -> `BookingOut`
- `POST /bookings/{id}/cancel` (admin): `{ "reason": "Rain" }` -> `BookingOut`
- `GET /availability?service_id&start&end&village_id` -> includes travel fields when `village_id` is supplied:
  ```json
  {
    "service_id": "uuid",
    "start": "2026-12-22T04:45:00Z",
    "end": "2026-12-22T05:45:00Z",
    "buffered_end": "2026-12-22T05:45:00Z",
    "free_machines": {
      "tractor": [{
        "id": "uuid", "code": "TR-01", "type": "tractor", "engine_hours": "100.00",
        "travel_minutes_from_previous": 35.0,
        "earliest_feasible_start": "2026-12-22T05:05:00Z"
      }]
    },
    "free_operators": [{
      "id": "uuid", "name": "Ravi Operator", "skills": ["tractor"],
      "travel_minutes_from_previous": 35.0,
      "earliest_feasible_start": "2026-12-22T05:05:00Z"
    }],
    "can_schedule": true
  }
  ```
- `POST /bookings/{id}/schedule` (admin): `{ "start": "2026-12-22T08:00:00+05:30", "machine_ids": null, "operator_id": null }` -> `{ "booking": BookingOut, "job_id": "uuid", "allocations": [...] }` (`409 RESOURCE_CONFLICT` on overlap, `409 TRAVEL_INFEASIBLE` when travel gap is insufficient):
  ```json
  {
    "error": {
      "code": "TRAVEL_INFEASIBLE",
      "message": "Needs 35.0 min travel from previous location, only 15.0 min available",
      "details": {
        "resource": { "id": "uuid", "type": "machine", "label": "TR-01" },
        "direction": "from_previous",
        "previous_job": { "booking_id": "uuid", "job_id": "uuid", "start": "2026-12-22T03:30:00Z", "end": "2026-12-22T04:30:00Z" },
        "previous_village": { "id": "uuid", "name": "Sanwer", "is_depot": false },
        "next_job": null,
        "next_village": null,
        "needed_minutes": 35.0,
        "available_minutes": 15.0,
        "earliest_feasible_start": "2026-12-22T05:05:00Z",
        "alternatives": [
          { "kind": "later_time", "start": "2026-12-22T05:05:00Z", "end": "2026-12-22T06:05:00Z", "machine_ids": ["uuid"], "operator_id": "uuid" }
        ]
      }
    }
  }
  ```
- `POST /bookings/{id}/reschedule` (admin) -> same response shape
- `POST /bookings/{id}/unschedule` (admin) -> `BookingOut`
- `GET /schedule?from&to&resource_type&resource_id` -> `[ScheduleBoardItem]`

---

## Jobs

- `GET /jobs?status&operator_id&limit&offset` -> `{ items: [JobOut], total }` (operators see only their own)
- `GET /jobs/{id}` -> `JobOut`
- `POST /jobs/{id}/start` (staff): `{ "start_meter": 100.0 }` -> `JobOut`
- `POST /jobs/{id}/downtime` (staff): `{ "minutes": 30, "reason": "stuck", "billable": false }` -> `201 JobDowntimeOut`
- `POST /jobs/{id}/photos` (staff, multipart `file`) -> `JobOut`
- `POST /jobs/{id}/complete` (staff): `{ "end_meter": 103.5, "area_done_acres": 2.5 }` -> `JobOut`
- `POST /jobs/{id}/confirm` (owner/manager/farmer): `{ "accept": true, "farmer_note": "Good" }` -> `{ "job": JobOut, "invoice_id": "uuid", "invoice_number": "DH-2026-000001", "followup_booking_id": null }`
- `POST /jobs/{id}/resolve` (admin): `{ "verified_area_acres": 4, "billable_hours": 2, "reason": "Field checked" }` -> `JobVerificationResponse`

---

## Small Tool Rentals

- `GET /tool-rentals?status=out|overdue|returned&limit&offset` -> `{ items: [ToolRentalOut], total }`
- `POST /tool-rentals/checkout` (admin): `{ "tool_item_id": "uuid", "farmer_id": "uuid", "due_at": "2026-12-23T12:00:00Z", "out_condition": "good" }` -> `201 ToolRentalOut` (`deposit_amount: "1000.00"`)
- `POST /tool-rentals/{id}/return` (admin): `{ "in_condition": "damaged", "damage_deduction": "250.00" }` -> `{ "rental": ToolRentalOut, "late_fee_invoice_id": "uuid", "late_fee_invoice_number": "DH-2026-000002" }`

---

## Billing & Payments

- `GET /invoices?status&farmer_id&limit&offset` -> `{ items: [InvoiceOut], total }`
- `GET /invoices/{id}` -> `InvoiceOut` (with `lines`, `tax: "0.00"`)
- `POST /invoices/{id}/void` (admin): `{ "reason": "Duplicate" }` -> `InvoiceOut`
- `POST /invoices/{id}/promise` (admin): `{ "date": "2026-12-30" }` -> `InvoiceOut`
- `POST /payments` (admin): `{ "invoice_id": "uuid", "amount": "1500.00", "method": "upi", "reference": "UTR123" }` -> `201 PaymentOut`
- `POST /payments/{id}/reverse` (admin): `{ "reason": "UPI bounced" }` -> `PaymentOut`
- `POST /farmers/{id}/payments` (admin): `{ "amount": "2500.00", "method": "upi" }` -> `{ "allocated_total": "2500.00", "unallocated_amount": "0.00", "payments": [...] }`
- `GET /dues?group_by=farmer|village` -> `[DueGroupItem]`
- `GET /reminders/due` -> `[ReminderDueItem]`

---

## Money & Subsidies

- `/expenses`: `GET`, `POST`, `PATCH /{id}`, `DELETE /{id}` (admin)
- `/loans`: `GET`, `POST`, `PATCH /{id}`, `POST /{id}/pay` (admin)
- `/subsidies`: `GET`, `POST`, `PATCH /{id}` (admin)

---

## Reports, Notifications, Audit & Admin

- `GET /dashboard/summary?period=today|week|season` (admin)
- `GET /dashboard/machines` (admin)
- `GET /dashboard/dues-by-village` (admin)
- `POST /reports/share` (admin): `{ "scope": "summary", "expires_in_hours": 72 }` -> `{ "token": "...", "scope": "summary", "expires_at": "..." }`
- `GET /public/reports/{token}` (public, read-only)
- `GET /exports/{dataset}.csv` (admin; datasets: `villages`, `farmers`, `fields`, `bookings`, `invoices`, `payments`, `expenses`, `machines`)
- `GET /notifications?farmer_id&limit&offset`
- `GET /audit-log?entity&entity_id&limit&offset` (admin)
- `POST /admin/run-daily-tasks` (admin) -> `{ "day_before_job_reminders": 0, "overdue_payment_reminders": 0, "overdue_tool_alerts": 0, "service_due_alerts": 0 }`

---

## GeoRoute (`/api/v1/geo`, GeoJSON uses `[lng, lat]`)

### `GET /geo/villages` (staff)
Response `200`:
```json
{
  "type": "FeatureCollection",
  "features": [{
    "type": "Feature",
    "geometry": { "type": "Point", "coordinates": [75.8292, 22.9776] },
    "properties": {
      "id": "uuid", "name": "Sanwer", "district": "Indore",
      "farmers_count": 30, "pending_bookings": 4, "scheduled_bookings": 2,
      "dues_total": "12500.00", "bigha_to_acre": "0.6250"
    }
  }]
}
```

### `GET /geo/roads` (staff)
Response `200`:
```json
{
  "type": "FeatureCollection",
  "features": [{
    "type": "Feature",
    "geometry": { "type": "LineString", "coordinates": [[75.8292, 22.9776], [75.5453, 22.8511]] },
    "properties": {
      "id": "uuid", "village_a_id": "uuid", "village_b_id": "uuid",
      "distance_km": 8.75, "road_type": "village_road", "base_minutes": 35.0, "is_active": true
    }
  }]
}
```

### `GET /geo/route?from={id}&to={id}&machine_type=tractor` (staff)
Response `200`:
```json
{
  "from_id": "uuid", "to_id": "uuid", "machine_type": "tractor",
  "path": [{ "id": "uuid", "name": "Sanwer", "is_depot": false }, { "id": "uuid", "name": "Depalpur", "is_depot": false }],
  "geometry": { "type": "LineString", "coordinates": [[75.8292, 22.9776], [75.5453, 22.8511]] },
  "distance_km": 8.75, "minutes": 35.0, "version": 1,
  "legs": [{
    "from_id": "uuid", "to_id": "uuid", "from_name": "Sanwer", "to_name": "Depalpur",
    "distance_km": 8.75, "minutes": 35.0, "road_type": "village_road",
    "geometry": { "type": "LineString", "coordinates": [[75.8292, 22.9776], [75.5453, 22.8511]] }
  }]
}
```

### `GET /geo/travel-matrix?machine_type=tractor` (staff)
Response `200`:
```json
{
  "version": 1, "machine_type": "tractor",
  "villages": [{ "id": "uuid", "name": "Sanwer", "is_depot": false }],
  "matrix": [[0.0, 35.0], [35.0, 0.0]]
}
```

### `GET /geo/bookings?status=&date=` (staff)
Response `200`: GeoJSON `FeatureCollection` of booking Points (field pin if set, else village pin) with `booking_id`, `farmer_id`, `farmer_name`, `service_id`, `service_name`, `village_id`, `village_name`, `status`, `requested_date`, `start`, `end`.

### `GET /geo/fleet?at=` (staff)
Response `200`:
```json
[{
  "resource_type": "machine", "resource_id": "uuid", "label": "TR-01",
  "machine_type": "tractor", "status": "available",
  "current_village_id": "uuid", "current_village_name": "Sanwer",
  "next_job": { "booking_id": "uuid", "village_id": "uuid", "village_name": "Depalpur", "start": "2026-12-22T05:10:00Z", "end": "2026-12-22T06:10:00Z" },
  "geometry": { "type": "Point", "coordinates": [75.8292, 22.9776] }
}]
```

### `GET /geo/day-plan?date=YYYY-MM-DD&resource_id={uuid}` (staff)
Response `200`:
```json
{
  "date": "2026-12-22", "resource_id": "uuid", "resource_type": "machine", "resource_label": "TR-01",
  "stops": [{ "booking_id": "uuid", "job_id": "uuid", "village_id": "uuid", "village_name": "Sanwer", "service_name": "Tractor + Rotavator", "start": "2026-12-22T03:30:00Z", "end": "2026-12-22T04:30:00Z" }],
  "legs": [{ "from_id": "uuid", "to_id": "uuid", "from_name": "Dharti Yard", "to_name": "Sanwer", "depart_at": "2026-12-22T00:30:00Z", "arrive_by": "2026-12-22T03:30:00Z", "distance_km": 0.0, "travel_minutes": 0.0, "available_minutes": 180.0, "idle_minutes": 180.0, "infeasible": false, "geometry": { "type": "LineString", "coordinates": [[75.8292, 22.9776], [75.8292, 22.9776]] } }],
  "total_travel_minutes": 0.0, "total_idle_minutes": 180.0, "has_infeasible_leg": false
}
```

### `POST /geo/check-feasibility` (staff, dry-run, no writes)
Request:
```json
{ "village_id": "uuid", "service_id": "uuid", "start": "2026-12-22T10:15:00+05:30", "end": "2026-12-22T11:15:00+05:30", "resource_ids": ["uuid"] }
```
Response `200`:
```json
{
  "feasible": false, "target_village_id": "uuid",
  "start": "2026-12-22T04:45:00Z", "end": "2026-12-22T05:45:00Z",
  "results": [{
    "resource_id": "uuid", "resource_type": "machine", "resource_label": "TR-01",
    "feasible": false, "direction": "from_previous",
    "reason": "Needs 35.0 min travel from previous location, only 15.0 min available",
    "travel_minutes_from_previous": 35.0, "available_minutes_from_previous": 15.0,
    "travel_minutes_to_next": null, "available_minutes_to_next": null,
    "earliest_feasible_start": "2026-12-22T05:05:00Z"
  }]
}
```

### Admin Geo Endpoints (`owner`, `manager`)
- `PUT /geo/villages/{id}/coordinates`: `{ "lat": 22.80, "lng": 75.74 }` -> `VillageOut` (rebuilds matrix)
- `GET /geo/roads/admin` -> `[RoadOut]`
- `POST /geo/roads/admin`: `{ "village_a_id": "uuid", "village_b_id": "uuid", "distance_km": 8.75, "road_type": "village_road", "is_active": true }` -> `201 RoadOut` (rebuilds matrix)
- `PUT /geo/roads/admin/{road_id}`: `{ "distance_km": 9.0, "road_type": "district_road", "is_active": true }` -> `RoadOut` (rebuilds matrix)
- `DELETE /geo/roads/admin/{road_id}` -> `204` (rebuilds matrix)
- `GET /geo/speed-profiles` -> `[{ "machine_type": "tractor", "speed_kmph": "18.00", "notes": "..." }]`
- `PUT /geo/speed-profiles`: `{ "profiles": [{ "machine_type": "tractor", "speed_kmph": 20.0 }] }` -> `[SpeedProfileOut]` (rebuilds matrix)
- `GET /geo/settings` -> `{ "rain_multiplier": 1.0, "road_type_factors": { "kachha": 1.5, "village_road": 1.2, "district_road": 1.0, "state_highway": 0.8 } }`
- `PUT /geo/settings`: `{ "rain_multiplier": 1.5 }` -> `GeoSettingsOut` (rebuilds matrix)
- `POST /geo/rebuild-matrix` -> `{ "version": 2, "nodes": 41, "pairs": 1681, "elapsed_ms": 1.85 }`

---

## FairQueue API Changes (Additive — Non-Breaking for Frontend)

1. `GET /api/v1/bookings/queue` now respects `QUEUE_STRATEGY=fairqueue|fifo` (default `fairqueue`) and adds optional fields on each item (all existing fields unchanged):
   - `score`: `number | null`
   - `rank`: `integer | null`
   - `factors`: `{ U, W, F, G, D }` (each `{ raw, normalised, weight, contribution }`) or `null`
   - `flags`: `{ at_risk, starvation_guard, override }` or `null`
   - `explanation`: `string | null` (English)
   - `explanation_hi`: `string | null` (Hindi)
2. `BookingCreate` / `BookingUpdate` / `BookingOut` add optional `deadline` (`timestamptz | null`, auto-set from `crop_windows` on create).
3. New endpoints under `/api/v1/fairqueue/*` and `/api/v1/public/queue`:

### `GET /fairqueue/queue?service_id&village_id&limit` (`owner`, `manager`)
Response `200`:
```json
{
  "config_version": 1, "queue_size": 20, "computed_at": "2026-12-19T09:00:00Z",
  "items": [{
    "booking_id": "uuid", "short_code": "BK-1A2B3C",
    "farmer_id": "uuid", "farmer_name": "रमेश पटेल",
    "village_id": "uuid", "village_name": "Sanwer",
    "service_id": "uuid", "service_name": "Tractor + Rotavator",
    "group_id": null, "requested_date": "2026-12-22", "deadline": "2026-12-28T14:30:00Z",
    "rank": 1, "score": 0.7245, "wait_hours": 31.2, "laxity_hours": 46.5, "served_jobs": 0,
    "factors": {
      "U": { "raw": 46.5, "normalised": 0.7232, "weight": 0.3, "contribution": 0.2170 },
      "W": { "raw": 31.2, "normalised": 0.4333, "weight": 0.25, "contribution": 0.1083 },
      "F": { "raw": 0.0, "normalised": 1.0, "weight": 0.2, "contribution": 0.2 },
      "G": { "raw": 0.0, "normalised": 0.0, "weight": 0.15, "contribution": 0.0 },
      "D": { "raw": 0.0, "normalised": 1.0, "weight": 0.1, "contribution": 0.1 }
    },
    "flags": { "at_risk": false, "starvation_guard": false, "override": null },
    "override": null,
    "explanation": "Rank 1: window closes in 1.9 days (urgency 0.72), waiting 31 h, first job this season",
    "explanation_hi": "रैंक 1: समय-सीमा 1.9 दिन में समाप्त (तातकालिकता 0.72), प्रतीक्षा 31 घंटे, इस सीजन का पहला काम"
  }]
}
```

### `GET /fairqueue/bookings/{id}/explain` (`owner`, `manager`)
Response `200`: `{ "config_version": 1, "queue_size": 20, "entry": {...}, "why_not_higher": { "above_booking_id": "uuid", "above_rank": 1, "above_score": 0.7245, "score_gap": 0.0812, "factor_diffs": { "U": 0.05, "W": 0.02, "F": 0.0, "G": 0.0, "D": 0.0112 }, "summary": "..." } }`

### `GET /fairqueue/compare?a={uuid}&b={uuid}` (`owner`, `manager`)
Response `200`: `{ "config_version": 1, "a": {...}, "b": {...}, "score_diff_a_minus_b": 0.0812, "factor_diffs_a_minus_b": {...}, "winner_booking_id": "uuid", "winning_factors": ["U", "W"] }`

### `POST /fairqueue/simulate` (`owner`, `manager`, NO writes)
Request: `{ "weights": { "U": 0.5, "W": 0.2, "F": 0.1, "G": 0.1, "D": 0.1 }, "params": null, "service_id": null }`
Response `200`: `{ "active_config_version": 1, "candidate_weights": {...}, "candidate_params": {...}, "items": [{ "booking_id": "uuid", "active_rank": 4, "simulated_rank": 1, "rank_delta": 3, "active_score": 0.55, "simulated_score": 0.74, "flags": {...} }] }`

### `GET /fairqueue/config`, `GET /fairqueue/config/history`, `PUT /fairqueue/config` (`owner` for PUT)
`PUT` Request: `{ "weights": { "U": 0.4, "W": 0.2, "F": 0.2, "G": 0.1, "D": 0.1 }, "params": { "starvation_hours": 96 }, "note": "Peak sowing" }`
Response `200`: `{ "id": "uuid", "version": 2, "weights": {...}, "params": {...}, "is_active": true, "created_by": "uuid", "created_at": "...", "note": "Peak sowing" }` (`422` if weights don't sum to 1 or are negative).

### `GET /fairqueue/overrides`, `POST /fairqueue/overrides`, `DELETE /fairqueue/overrides/{id}` (`owner`)
- `POST`: `{ "booking_id": "uuid", "action": "pin_top", "reason": "Emergency irrigation need", "expires_at": null }` -> `201 OverrideOut` (`409 OVERRIDE_LIMIT_EXCEEDED` past daily cap)
- `DELETE`: `{ "reason": "Resolved manually" }` -> `200 OverrideOut`

### `POST /fairqueue/allocate-next` (`owner`, `manager`)
Request: `{ "service_id": "uuid", "date": "2026-12-22", "max_bookings": 20, "dry_run": true }`
Response `200`: `{ "config_version": 1, "dry_run": true, "scheduled_count": 12, "skipped_count": 8, "results": [{ "booking_id": "uuid", "rank": 1, "score": 0.72, "outcome": "scheduled", "skip_reason": null, "slot_start": "...", "slot_end": "...", "job_id": "uuid", "resource_ids": ["uuid"] }] }`

### `GET /fairqueue/decisions?booking_id&limit&offset` (`owner`, `manager`)
Response `200`: `{ "items": [FairQueueDecisionOut], "total": 20 }`

### `GET /fairqueue/my-position` (`farmer`)
Response `200`: `[{ "booking_id": "uuid", "short_code": "BK-1A2B3C", "service_name": "...", "requested_date": "2026-12-22", "rank": 3, "queue_size": 20, "explanation": "...", "explanation_hi": "...", "flags": {...} }]`

### `GET /public/queue?service_id` (no auth, zero PII)
Response `200`:
```json
{
  "generated_at": "2026-12-19T09:00:00Z", "queue_size": 20,
  "items": [{
    "short_code": "BK-1A2B3C", "village_name": "Sanwer",
    "service_name": "Tractor + Rotavator", "requested_date": "2026-12-22",
    "rank": 1, "approx_wait_hours": 31,
    "reason": "window closes in 1.9 days (urgency 0.72), waiting 31 h, first job this season",
    "starvation_guard": false, "override": false
  }]
}
```

---

## GeoRoute API Changes for the Frontend

> **Mock data tip:** Use [`data/geo_static.json`](../data/geo_static.json) directly for local frontend mock data — it contains the exact 7 villages, Hindi names, approximate Indore coordinates, depot, and 11 roads.

Additive endpoints & fields (zero breaking changes):
1. `GET /api/v1/geo/meta` (`staff`): `{ depot, village_count: 7, graph_version, bounds: {south, west, north, east}, center: {lat, lng}, default_zoom: 10 }` for fitting the Leaflet/OSM map.
2. `GET /api/v1/geo/matrix-table?machine_type=tractor` (`staff`): readable 8×8 village-by-village minutes table `{ version, machine_type, names: [...], rows: [{ from, is_depot, ... }] }`.
3. `GET /api/v1/geo/villages`: each feature now includes `properties.is_depot` (`true` for Dharti Yard, `false` for the 7 farmer villages). `GET /api/v1/villages` excludes the depot.
4. `GET /api/v1/geo/roads`: each feature now includes `condition_factor`, `note`, and `effective_minutes` (tractor).
5. `GET /api/v1/geo/route` & `GET /api/v1/geo/day-plan`: now include `avoided_edges` listing any slower direct road skipped by Dijkstra (e.g. Betma→Mhow monsoon-damaged `kachha` track).

---

## FieldProof API Changes for the Frontend

Additive endpoints & fields (existing `/jobs/{id}/start`, `/photos`, `/complete`, `/confirm` remain backward-compatible):
1. **Extended job endpoints:**
   - `POST /api/v1/jobs/{id}/start`: accepts optional `{ gps, client_at, client_event_id }`.
   - `POST /api/v1/jobs/{id}/complete`: accepts optional `{ gps_end, boundary_points, evidence_ids, notes, client_record_id, client_at }`; idempotent on `client_record_id`; enforces `required_photo_categories` (`422 MISSING_REQUIRED_PHOTO`); returns `current_record_id`, `record_hash`, `flags[]`, and indicative `calc` bill preview.
   - `POST /api/v1/jobs/{id}/confirm`: accepts optional `record_hash` (`409 STALE_RECORD` on mismatch). Accepting a record with a `critical` flag routes the job to `status: "needs_review"` instead of auto-invoicing.
2. **Evidence & Audit Endpoints (`/api/v1/fieldproof`):**
   - `POST /fieldproof/evidence` (multipart `job_id`, `category`, `file`, optional `lat`, `lng`, `accuracy_m`, `captured_at`, `client_sha256` -> `422 HASH_MISMATCH`)
   - `GET /fieldproof/jobs/{id}` -> `{ job, current_record, versions, verification, confirmation, chain, invoice, calc }`
   - `GET /fieldproof/records/{id}`, `GET /fieldproof/jobs/{id}/timeline`, `GET /fieldproof/jobs/{id}/verify-chain`, `GET /fieldproof/jobs/{id}/diff?from&to`, `GET /fieldproof/jobs/{id}/evidence-pack`
   - `POST /fieldproof/jobs/{id}/amend` (`{ fields, reason, client_record_id }`) — voids & reissues unpaid invoices (`replaced_by_invoice_id`), rejects (`409 INVOICE_HAS_PAYMENTS`) if paid
   - `POST /fieldproof/records/{id}/review` (`{ decision: "approve"|"adjust"|"reject", adjusted, reason }`)
   - `POST /fieldproof/jobs/{id}/adjust-billing` (`owner`, creates debit/credit adjustment invoice)
   - `GET /fieldproof/review-queue`, `GET /fieldproof/stats`, `GET/PUT /fieldproof/settings`
   - `GET /fieldproof/anchors?date`, `POST /fieldproof/anchors/{date}/compute`, `GET /fieldproof/jobs/{id}/proof`, `GET /fieldproof/verify-anchor?date`
   - `POST /dev/demo/tamper` (`owner` + `DEMO_TOOLS=true`) — creates throwaway demo job and tampers event 2 so `/verify-chain` fails at `seq=2`.

---

## AgriPulse API Changes for the Frontend

Additive endpoints & fields (zero breaking changes; every weather payload includes `data_source` and configurable estimates mark `is_assumption: true`):

1. **Modified existing endpoints:**
   - `GET /api/v1/geo/villages`: each feature property now includes `rain: { today_mm, cumulative_mm, pct_of_threshold, status ("dry"|"building"|"warning"|"crossed"), data_source }`.
   - `GET /api/v1/bookings/queue`, `GET /api/v1/fairqueue/queue`, `GET /api/v1/fairqueue/bookings/{id}/explain`, `POST /api/v1/fairqueue/simulate`: entries gain `urgency_source ("crop_window"|"rainfall_trigger")` and `factors.U.source`.
   - `POST /api/v1/admin/run-daily-tasks`: returns optional `agripulse_triggers_created` and evaluates active AgriPulse rules (syncing Open-Meteo first when active provider is `open_meteo`).

2. **Overview & Rainfall (`/api/v1/agripulse`):**
   - `GET /agripulse/overview` (`staff`) -> `{ data_source, provider, attribution?, simulation: { active, run_id, sim_today, scenario_name }, season_start, villages: [...], open_triggers, last_evaluated_at, stale }`
   - `GET /agripulse/rainfall?village_id&from&to` (`staff`) -> `{ data_source, attribution?, stale, observations, forecasts }`
   - `POST /agripulse/rainfall` (`manager|owner`) `{ village_id, date, mm }` -> `201 RainfallObsOut`
   - `POST /agripulse/rainfall/sync` (`manager|owner`) -> `{ provider, synced_villages, stale_villages, attribution }`

3. **Scenarios & Simulation:**
   - `GET /agripulse/scenarios` (`staff`) -> list built-in scenarios (`Monsoon onset`, `Heavy burst`, `Dry spell`, `Patchy`, `Replay real monsoon`)
   - `GET /agripulse/simulation` (`staff`) -> `SimulationStatusOut`
   - `POST /agripulse/simulation/start` (`manager|owner`) `{ scenario_id, sim_start_date?, seed? }` -> `EvaluateResponse`
   - `POST /agripulse/simulation/advance` (`manager|owner`) `{ days: 1..7 }` -> `{ simulation, new_triggers }`
   - `POST /agripulse/simulation/reset` (`manager|owner`) -> `SimulationStatusOut`
   - `POST /agripulse/simulation/generate-demand` (`owner` + `DEMO_TOOLS=true`) `{ trigger_id, pct_of_expected }` -> `{ trigger_id, created_bookings, booking_ids }`

4. **Triggers, Demand, Capacity & Plans:**
   - `POST /agripulse/evaluate` (`manager|owner`) -> `EvaluateResponse`
   - `GET /agripulse/triggers?status&kind&limit&offset` (`staff`) -> `{ items, total }`
   - `GET /agripulse/triggers/{id}` (`staff`) -> `{ trigger, latest_estimate }`
   - `GET /agripulse/demand?trigger_id&rule_id&village_ids` (`staff`) -> `DemandEstimateResponse` (`assumptions` annotated `is_assumption: true`)
   - `GET /agripulse/capacity?service_id&from&to` (`staff`) -> `{ service_id, from_date, to_date, days: [{ units, bottleneck_pool, pool_sizes, efficiency, capacity_acres_day, committed_acres, remaining_capacity_acres }] }`
   - `POST /agripulse/plans/preview` (`manager|owner`) `{ trigger_ids?, window_start?, window_end?, overrides? }` -> non-persisted what-if plan with shortages, bottlenecks, recommendations (`MOVE_MACHINE`, `PRE_SEASON_SERVICE`, `BRING_BACK_MACHINE`, `OPERATOR_COVER`, `EXTEND_SHIFT`, `CLUSTER_VILLAGES`, `SPARES_LOW`, `FARMER_OUTREACH`), and proposed allocations
   - `POST /agripulse/plans` (`manager|owner`) -> `201 PlanOut` (`status: "draft"`)
   - `GET /agripulse/plans` (`staff`) -> `{ items, total }`; `GET /agripulse/plans/{id}` (`staff`)
   - `POST /agripulse/plans/{id}/approve` (`manager|owner`); `POST /agripulse/plans/{id}/discard` (`manager|owner`)
   - `POST /agripulse/plans/{id}/recommendations/{rid}/apply` & `/dismiss { reason }` (`manager|owner`)
   - `POST /agripulse/plans/{id}/apply-allocations { max? }` (`manager|owner`, requires `approved` plan, idempotent) -> `{ scheduled_count, skipped_count, already_scheduled_count, outcomes }`
   - `POST /agripulse/triggers/{id}/notify-farmers { dry_run, village_ids?, max_per_village? }` (`manager|owner`) -> per-village counts & sample Hindi messages

5. **Maintenance Outlook, Farmer Alerts, Rules & Settings:**
   - `GET /agripulse/maintenance/outlook?window_start&window_end` (`staff`) -> `{ window_start, window_end, confidence: "rule_based", machines: [...] }`
   - `GET /agripulse/maintenance/machines/{id}` (`staff`) -> `MaintenanceMachineOutlookOut`
   - `GET /agripulse/my-alerts` (`farmer`) -> open triggers matching farmer's village & crops in Hindi with `"book_now"` CTA
   - `GET/POST /agripulse/rules`, `PUT /agripulse/rules/{id}` (`owner` writes, `staff` reads)
   - `GET/PUT /agripulse/settings` (`owner` writes, `staff` reads, audited)

