# FieldProof — Evidence-Based Job Completion & Tamper-Evident Billing

## 1. Principles
1. **Append-Only Evidence & Records:** Corrections never overwrite past submissions; every amendment or staff review appends a new `JobRecord` (`version = N + 1`) referencing `supersedes_id` and requiring a reason.
2. **Database-Enforced Immutability:** PostgreSQL triggers (`trg_*_immutable` `BEFORE UPDATE OR DELETE`) reject any `UPDATE` or `DELETE` on `evidence_files`, `job_records`, `job_events`, and `fieldproof_anchors`.
3. **Server Time Is Authoritative:** Client timestamps (`client_at`, `client_recorded_at`) are recorded for audit transparency and clock-skew detection, while server UTC time governs billing, amend windows, and sequencing.
4. **Records Are Source of Truth for Billing:** Verified invoices are computed solely from the verified `JobRecord` using pure Decimal rules (`app/algorithms/billing_rules.py`) and store an immutable `calc_breakdown` JSONB snapshot.
5. **No Silent Edits:** Any farmer confirmation binds to the exact `record_hash` (`409 STALE_RECORD` if an amendment intervened).

---

## 2. Data Model (Migration `0008_fieldproof`)
| Table | Purpose | Immutable Trigger |
| --- | --- | --- |
| `evidence_files` | Uploaded photos + server SHA-256 + duplicate pointer | Yes |
| `job_records` | Versioned completion/amendment/staff_review snapshots + hash chain | Yes |
| `job_events` | Sequential per-job hash-chained event log (`seq`, `prev_hash`, `hash`) | Yes |
| `fieldproof_anchors` | Daily Merkle root over head hashes of changed job chains | Yes |
| `fieldproof_settings` | Owner-configurable tolerances & required photo categories | No (audited) |

Additions:
- `jobs.current_record_id` (denormalised projection pointer)
- `invoices.fieldproof_record_id`, `invoices.calc_breakdown`, `invoices.replaced_by_invoice_id`

---

## 3. Chain & Daily Merkle Anchor Architecture
```mermaid
flowchart LR
  E1["Seq 1: job_started<br/>prev=0000... -> H1"] --> E2["Seq 2: evidence_added<br/>prev=H1 -> H2"]
  E2 --> E3["Seq 3: record_submitted<br/>prev=H2 -> H3"]
  E3 --> E4["Seq 4: verified + invoice<br/>prev=H3 -> H4 (Head)"]
  H4 --> M["Daily Merkle Tree"]
  J2H["Other Job Head H'"] --> M
  M --> R["fieldproof_anchors.merkle_root<br/>(Sent to Owner)"]
```

---

## 4. Anomaly & Evidence Flag Thresholds
All thresholds are stored in `fieldproof_settings`:
| Code | Default Threshold | Severity | Trigger Condition |
| --- | --- | --- | --- |
| `MISSING_REQUIRED_PHOTO` | `["field_after"]` | `critical` (422 blocks completion) | Missing required photo category |
| `PHOTO_DUPLICATE` | exact SHA-256 match on other job | `critical` | Same file hash reused across jobs |
| `METER_GAP` | `0.3` hours | `warn` | `abs(start_meter - last_verified_end_meter) > 0.3` |
| `METER_CLOCK_MISMATCH` | `[0.5, 1.1]` ratio | `warn` | `meter_hours / (elapsed - unbillable_downtime)` outside band |
| `THROUGHPUT_OUTLIER` | `50%` | `warn` | Actual `acres / meter_hours` deviates > 50% from service throughput |
| `AREA_VS_FIELD` | `15%` | `warn` | Reported acres differs > 15% from field record |
| `AREA_VS_GPS` | `15%` (`>30%` critical) | `warn` / `critical` | Reported acres differs from GPS Shoelace boundary |
| `GPS_OUTSIDE_FIELD` | `3 km` (`>6 km` critical) | `warn` / `critical` | Completion pin distance beyond threshold |
| `GPS_LOW_ACCURACY` | `50 m` | `warn` | GPS accuracy exceeds 50m |
| `CLOCK_SKEW` | `10 min` | `info` | Client clock differs > 10 min from server UTC |
| `MISSING_METER_PHOTO` | `hour` billing basis | `info` | Hourly job lacks `meter_start` or `meter_end` |
| `MISSING_GPS` | — | `warn` | No GPS coordinate captured at completion |

---

## 5. Worked Billing Examples (`Decimal`, `ROUND_HALF_UP`, 0% GST)
1. **Tractor + Rotavator (hourly):**
   - `start_meter = 1250.00`, `end_meter = 1254.40` (`4.40 h` meter), unbillable stuck downtime = `30 min` (`0.50 h`), standard rate `Rs 1,000.00/h`
   - Billable = `4.40 - 0.50 = 3.90 h` -> `3.90 × 1000.00 = Rs 3,900.00`, tax = `Rs 0.00`
2. **Seed Drill (acreage, group rate):**
   - `verified_acres = 3.555` -> rounded half-up `3.56 ac`, group override rate `Rs 820.00/ac`
   - Amount = `3.56 × 820.00 = Rs 2,919.20`, tax = `Rs 0.00`
3. **Combine Harvester (acreage):**
   - `verified_acres = 10.00 ac`, standard rate `Rs 2,000.00/ac`
   - Amount = `Rs 20,000.00`, tax = `Rs 0.00`

---

## 6. Honest Threat Model
- **What IS proven:**
  - Tamper-evidence against direct in-database edits to historical records/events (`verify-chain` pinpoints the exact broken `seq`).
  - Database triggers block ordinary SQL `UPDATE`/`DELETE` on append-only tables.
  - Cryptographic binding between what the farmer confirmed (`record_hash`) and what the invoice billed (`calc_breakdown` + `fieldproof_record_id`).
- **What is NOT proven:**
  - A privileged DBA who disables triggers and rewrites an *entire* job chain from genesis forward can only be caught by comparing against externally delivered daily `fieldproof_anchors.merkle_root` digests.
  - GPS coordinates and photos can still be spoofed by a determined operator on a rooted device; FieldProof flags anomalies (`PHOTO_DUPLICATE`, `GPS_OUTSIDE_FIELD`, `METER_GAP`) to route suspicious jobs into staff review rather than claiming physical impossibility.

---

## 7. Assumptions
1. **Evidence file IDs:** `evidence_files.id` uses auto-increment `INTEGER` so `job_records.evidence_ids` matches `integer[]` directly.
2. **Legacy `/jobs/{id}/photos` compatibility:** Existing callers uploading via `POST /jobs/{id}/photos` create a `field_after` `EvidenceFile` row automatically, so existing workflows satisfy `required_photo_categories=["field_after"]` without breaking.
3. **Rejection return state:** When staff chooses `decision="reject"` in `POST /fieldproof/records/{id}/review`, a `staff_review` record & `staff_reviewed` event are appended and the job returns to `completed` so the operator can submit an amendment within the amend window.

---

## 8. Running Demo
```bash
python -m scripts.fieldproof_demo
# or via Make:
make fieldproof-demo
```
