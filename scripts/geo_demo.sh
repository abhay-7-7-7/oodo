#!/usr/bin/env bash
set -euo pipefail

BASE_URL="${BASE_URL:-http://localhost:8000/api/v1}"
echo "==> GeoRoute demo: 35 minutes needed, 15 minutes available"

TOKEN=$(curl -sf -X POST "${BASE_URL}/auth/staff/login" \
  -H "Content-Type: application/json" \
  -d '{"email":"owner@dharti.test","password":"Passw0rd!"}' \
  | python3 -c "import sys,json; print(json.load(sys.stdin)['access_token'])")
AUTH="Authorization: Bearer ${TOKEN}"

echo "==> Create two demo villages (A and B) linked by an 8.75 km village_road (35 min @ 18 km/h)"
VA_ID=$(curl -sf -X POST "${BASE_URL}/villages" -H "${AUTH}" \
  -H "Content-Type: application/json" \
  -d '{"name":"GeoDemo A","district":"Indore","lat":22.90,"lng":75.80,"bigha_to_acre":0.625}' \
  | python3 -c "import sys,json; print(json.load(sys.stdin)['id'])")
VB_ID=$(curl -sf -X POST "${BASE_URL}/villages" -H "${AUTH}" \
  -H "Content-Type: application/json" \
  -d '{"name":"GeoDemo B","district":"Indore","lat":22.84,"lng":75.74,"bigha_to_acre":0.625}' \
  | python3 -c "import sys,json; print(json.load(sys.stdin)['id'])")

curl -sf -X POST "${BASE_URL}/geo/roads/admin" -H "${AUTH}" \
  -H "Content-Type: application/json" \
  -d "{\"village_a_id\":\"${VA_ID}\",\"village_b_id\":\"${VB_ID}\",\"distance_km\":8.75,\"road_type\":\"village_road\"}" \
  | python3 -m json.tool

echo "==> Ensure tractor route A -> B is ~35 minutes"
curl -sf -H "${AUTH}" "${BASE_URL}/geo/route?from=${VA_ID}&to=${VB_ID}&machine_type=tractor" \
  | python3 -m json.tool

SERVICE_ID=$(curl -sf -H "${AUTH}" "${BASE_URL}/services?limit=20" \
  | python3 -c "import sys,json; items=json.load(sys.stdin)['items']; print(next(s['id'] for s in items if s['code']=='tractor_rotavator'))")
TRACTOR_ID=$(curl -sf -H "${AUTH}" "${BASE_URL}/machines?type=tractor&limit=1" \
  | python3 -c "import sys,json; print(json.load(sys.stdin)['items'][0]['id'])")
ROTA_ID=$(curl -sf -H "${AUTH}" "${BASE_URL}/machines?type=rotavator&limit=1" \
  | python3 -c "import sys,json; print(json.load(sys.stdin)['items'][0]['id'])")
OP_ID=$(curl -sf -H "${AUTH}" "${BASE_URL}/operators?limit=1" \
  | python3 -c "import sys,json; print(json.load(sys.stdin)['items'][0]['id'])")

FARMER_ID=$(curl -sf -X POST "${BASE_URL}/farmers" -H "${AUTH}" \
  -H "Content-Type: application/json" \
  -d "{\"name\":\"GeoDemo Farmer\",\"phone\":\"+919826888001\",\"village_id\":\"${VA_ID}\"}" \
  | python3 -c "import sys,json; print(json.load(sys.stdin)['id'])")
FA_ID=$(curl -sf -X POST "${BASE_URL}/fields" -H "${AUTH}" \
  -H "Content-Type: application/json" \
  -d "{\"farmer_id\":\"${FARMER_ID}\",\"village_id\":\"${VA_ID}\",\"name\":\"Demo Plot A\",\"entered_value\":1,\"entered_unit\":\"acre\",\"crop\":\"soybean\"}" \
  | python3 -c "import sys,json; print(json.load(sys.stdin)['id'])")
FB_ID=$(curl -sf -X POST "${BASE_URL}/fields" -H "${AUTH}" \
  -H "Content-Type: application/json" \
  -d "{\"farmer_id\":\"${FARMER_ID}\",\"village_id\":\"${VB_ID}\",\"name\":\"Demo Plot B\",\"entered_value\":1,\"entered_unit\":\"acre\",\"crop\":\"soybean\"}" \
  | python3 -c "import sys,json; print(json.load(sys.stdin)['id'])")

REQ_DATE=$(python3 -c "from datetime import date, timedelta; print((date.today()+timedelta(days=5)).isoformat())")
B1=$(curl -sf -X POST "${BASE_URL}/bookings" -H "${AUTH}" \
  -H "Content-Type: application/json" \
  -d "{\"farmer_id\":\"${FARMER_ID}\",\"field_id\":\"${FA_ID}\",\"service_id\":\"${SERVICE_ID}\",\"requested_date\":\"${REQ_DATE}\"}" \
  | python3 -c "import sys,json; print(json.load(sys.stdin)['id'])")
B2=$(curl -sf -X POST "${BASE_URL}/bookings" -H "${AUTH}" \
  -H "Content-Type: application/json" \
  -d "{\"farmer_id\":\"${FARMER_ID}\",\"field_id\":\"${FB_ID}\",\"service_id\":\"${SERVICE_ID}\",\"requested_date\":\"${REQ_DATE}\"}" \
  | python3 -c "import sys,json; print(json.load(sys.stdin)['id'])")

echo "==> 1. Schedule Job 1 in Village A: 09:00 -> 10:00 IST"
curl -sf -X POST "${BASE_URL}/bookings/${B1}/schedule" -H "${AUTH}" \
  -H "Content-Type: application/json" \
  -d "{\"start\":\"${REQ_DATE}T09:00:00+05:30\",\"machine_ids\":[\"${TRACTOR_ID}\",\"${ROTA_ID}\"],\"operator_id\":\"${OP_ID}\"}" \
  | python3 -m json.tool

echo "==> 2. Attempt Job 2 in Village B at 10:15 IST (expect HTTP 409 TRAVEL_INFEASIBLE)"
STATUS=$(curl -s -o /tmp/geo_demo_409.json -w "%{http_code}" \
  -X POST "${BASE_URL}/bookings/${B2}/schedule" -H "${AUTH}" \
  -H "Content-Type: application/json" \
  -d "{\"start\":\"${REQ_DATE}T10:15:00+05:30\",\"machine_ids\":[\"${TRACTOR_ID}\",\"${ROTA_ID}\"],\"operator_id\":\"${OP_ID}\"}")
echo "HTTP ${STATUS}"
cat /tmp/geo_demo_409.json | python3 -m json.tool
rm -f /tmp/geo_demo_409.json

echo "==> 3. Schedule Job 2 in Village B at 10:40 IST (succeeds!)"
curl -sf -X POST "${BASE_URL}/bookings/${B2}/schedule" -H "${AUTH}" \
  -H "Content-Type: application/json" \
  -d "{\"start\":\"${REQ_DATE}T10:40:00+05:30\",\"machine_ids\":[\"${TRACTOR_ID}\",\"${ROTA_ID}\"],\"operator_id\":\"${OP_ID}\"}" \
  | python3 -m json.tool

echo "==> 4. Inspect day plan for tractor"
curl -sf -H "${AUTH}" "${BASE_URL}/geo/day-plan?date=${REQ_DATE}&resource_id=${TRACTOR_ID}" \
  | python3 -m json.tool
echo "==> GeoRoute demo complete!"
