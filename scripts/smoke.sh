#!/usr/bin/env bash
set -euo pipefail

BASE_URL="${BASE_URL:-http://localhost:8000/api/v1}"
echo "==> Health check"
curl -sf "${BASE_URL}/health" | python3 -m json.tool

echo "==> Staff login (owner)"
TOKEN=$(curl -sf -X POST "${BASE_URL}/auth/staff/login" \
  -H "Content-Type: application/json" \
  -d '{"email":"owner@dharti.test","password":"Passw0rd!"}' \
  | python3 -c "import sys,json; print(json.load(sys.stdin)['access_token'])")
AUTH="Authorization: Bearer ${TOKEN}"

echo "==> Fetch village & rotavator service"
VILLAGE_ID=$(curl -sf -H "${AUTH}" "${BASE_URL}/villages?limit=1" \
  | python3 -c "import sys,json; print(json.load(sys.stdin)['items'][0]['id'])")
SERVICE_ID=$(curl -sf -H "${AUTH}" "${BASE_URL}/services?limit=20" \
  | python3 -c "import sys,json; items=json.load(sys.stdin)['items']; print(next(s['id'] for s in items if s['code']=='tractor_rotavator'))")

echo "==> Create farmer"
FARMER_ID=$(curl -sf -X POST "${BASE_URL}/farmers" -H "${AUTH}" \
  -H "Content-Type: application/json" \
  -d "{\"name\":\"Smoke Farmer\",\"phone\":\"+919826999001\",\"village_id\":\"${VILLAGE_ID}\"}" \
  | python3 -c "import sys,json; print(json.load(sys.stdin)['id'])")

echo "==> Create field (4 bigha)"
FIELD_ID=$(curl -sf -X POST "${BASE_URL}/fields" -H "${AUTH}" \
  -H "Content-Type: application/json" \
  -d "{\"farmer_id\":\"${FARMER_ID}\",\"name\":\"Smoke Field\",\"entered_value\":4,\"entered_unit\":\"bigha\",\"crop\":\"soybean\"}" \
  | python3 -c "import sys,json; print(json.load(sys.stdin)['id'])")

echo "==> Create booking"
REQ_DATE=$(python3 -c "from datetime import date, timedelta; print((date.today()+timedelta(days=2)).isoformat())")
BOOKING_ID=$(curl -sf -X POST "${BASE_URL}/bookings" -H "${AUTH}" \
  -H "Content-Type: application/json" \
  -d "{\"farmer_id\":\"${FARMER_ID}\",\"field_id\":\"${FIELD_ID}\",\"service_id\":\"${SERVICE_ID}\",\"requested_date\":\"${REQ_DATE}\"}" \
  | python3 -c "import sys,json; print(json.load(sys.stdin)['id'])")

echo "==> Schedule booking"
JOB_ID=$(curl -sf -X POST "${BASE_URL}/bookings/${BOOKING_ID}/schedule" -H "${AUTH}" \
  -H "Content-Type: application/json" \
  -d "{\"start\":\"${REQ_DATE}T08:00:00+05:30\"}" \
  | python3 -c "import sys,json; print(json.load(sys.stdin)['job_id'])")

echo "==> Start job"
curl -sf -X POST "${BASE_URL}/jobs/${JOB_ID}/start" -H "${AUTH}" \
  -H "Content-Type: application/json" \
  -d '{"start_meter": 100.0}' | python3 -m json.tool

echo "==> Upload job photo"
TMP_IMG=$(mktemp /tmp/dharti_smoke_XXXXXX.png)
printf '\x89PNG\r\n\x1a\n' > "${TMP_IMG}"
curl -sf -X POST "${BASE_URL}/jobs/${JOB_ID}/photos" -H "${AUTH}" \
  -F "file=@${TMP_IMG};type=image/png" > /dev/null
rm -f "${TMP_IMG}"

echo "==> Complete job (3.5 h meter)"
curl -sf -X POST "${BASE_URL}/jobs/${JOB_ID}/complete" -H "${AUTH}" \
  -H "Content-Type: application/json" \
  -d '{"end_meter": 103.5, "area_done_acres": 2.5}' | python3 -m json.tool

echo "==> Confirm job (accept -> auto invoice)"
INVOICE_ID=$(curl -sf -X POST "${BASE_URL}/jobs/${JOB_ID}/confirm" -H "${AUTH}" \
  -H "Content-Type: application/json" \
  -d '{"accept": true, "farmer_note": "Looks good"}' \
  | python3 -c "import sys,json; print(json.load(sys.stdin)['invoice_id'])")

echo "==> Partial payment (1500.00)"
curl -sf -X POST "${BASE_URL}/payments" -H "${AUTH}" \
  -H "Content-Type: application/json" \
  -d "{\"invoice_id\":\"${INVOICE_ID}\",\"amount\":\"1500.00\",\"method\":\"upi\",\"reference\":\"SMOKE-1\"}" \
  | python3 -m json.tool

echo "==> Inspect invoice"
curl -sf -H "${AUTH}" "${BASE_URL}/invoices/${INVOICE_ID}" | python3 -m json.tool
echo "==> Smoke test complete!"
