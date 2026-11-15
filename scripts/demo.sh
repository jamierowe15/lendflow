#!/usr/bin/env bash
# End-to-end walkthrough against a running stack (docker compose up).
set -euo pipefail
API=${API:-http://localhost:8080}
PY=$(command -v python3 || command -v python || command -v py)
j() { "$PY" -c "import sys,json; print(json.load(sys.stdin)$1)"; }

echo "== 1. Applicant logs in"
ALICE=$(curl -sf -X POST "$API/auth/token" -H 'Content-Type: application/json' \
  -d '{"username":"alice","password":"alice-pass"}' | j "['access_token']")

echo "== 2. Applicant submits a loan application (with an Idempotency-Key)"
APP=$(curl -sf -X POST "$API/v1/applications" \
  -H "Authorization: Bearer $ALICE" -H 'Content-Type: application/json' \
  -H 'Idempotency-Key: demo-001' -H 'X-Correlation-ID: demo-trace-1' \
  -d '{"amount":"15000.00","term_months":36,"annual_income":"85000.00",
       "monthly_debt_payments":"400.00","date_of_birth":"1988-07-15","postal_code":"M3J 1P3"}')
echo "$APP" | "$PY" -m json.tool
ID=$(echo "$APP" | j "['id']")
STATUS=$(echo "$APP" | j "['status']")

if [ "$STATUS" = "PENDING_BUREAU" ]; then
  echo "== 2b. Bureau was down - retrying"
  STATUS=$(curl -sf -X POST "$API/v1/applications/$ID/retry" -H "Authorization: Bearer $ALICE" | j "['status']")
  echo "now: $STATUS"
fi

echo "== 3. Same request again -> same application, no duplicate"
curl -s -o /dev/null -w "HTTP %{http_code}\n" -X POST "$API/v1/applications" \
  -H "Authorization: Bearer $ALICE" -H 'Content-Type: application/json' -H 'Idempotency-Key: demo-001' \
  -d '{"amount":"15000.00","term_months":36,"annual_income":"85000.00",
       "monthly_debt_payments":"400.00","date_of_birth":"1988-07-15","postal_code":"M3J 1P3"}'

echo "== 4. Another applicant cannot see it"
BOB=$(curl -sf -X POST "$API/auth/token" -H 'Content-Type: application/json' \
  -d '{"username":"bob","password":"bob-pass"}' | j "['access_token']")
curl -s -o /dev/null -w "HTTP %{http_code}\n" "$API/v1/applications/$ID" -H "Authorization: Bearer $BOB"

echo "== 5. Underwriter views the audit trail"
UMA=$(curl -sf -X POST "$API/auth/token" -H 'Content-Type: application/json' \
  -d '{"username":"uma","password":"uma-pass"}' | j "['access_token']")
curl -sf "$API/v1/applications/$ID/audit" -H "Authorization: Bearer $UMA" | "$PY" -m json.tool

if [ "$STATUS" = "REFERRED" ]; then
  echo "== 5b. Underwriter approves the referred application"
  curl -sf -X POST "$API/v1/applications/$ID/decision" -H "Authorization: Bearer $UMA" \
    -H 'Content-Type: application/json' -d '{"decision":"APPROVED","note":"Income verified via T4"}' \
    | j "['status']"
fi

echo "== 6. Metrics"
curl -sf "$API/metrics"
