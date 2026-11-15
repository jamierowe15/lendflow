import jwt

from app.observability import metrics
from tests.conftest import VALID_APPLICATION, login

# ---------- authentication & authorization ----------

def test_login_rejects_bad_password(client):
    r = client.post("/auth/token", json={"username": "alice", "password": "wrong"})
    assert r.status_code == 401


def test_endpoints_require_a_token(client):
    assert client.get("/v1/applications").status_code == 401
    assert client.post("/v1/applications", json=VALID_APPLICATION).status_code == 401


def test_tampered_token_is_rejected(client):
    forged = jwt.encode({"sub": "alice", "role": "underwriter", "exp": 9999999999,
                         "iss": "lendflow-application-service"},
                        "attacker-guessed-secret-0123456789abcdef", algorithm="HS256")
    r = client.get("/v1/applications", headers={"Authorization": f"Bearer {forged}"})
    assert r.status_code == 401


def test_underwriter_cannot_submit_applications(client):
    r = client.post("/v1/applications", json=VALID_APPLICATION, headers=login(client, "uma"))
    assert r.status_code == 403


def test_applicant_cannot_see_someone_elses_application(client):
    app_id = client.post("/v1/applications", json=VALID_APPLICATION, headers=login(client, "alice")).json()["id"]
    r = client.get(f"/v1/applications/{app_id}", headers=login(client, "bob"))
    assert r.status_code == 404  # not 403: don't confirm the ID exists


# ---------- validation ----------

def test_rejects_invalid_input(client):
    h = login(client, "alice")
    bad_cases = [
        {**VALID_APPLICATION, "amount": "-5"},
        {**VALID_APPLICATION, "amount": "999999"},
        {**VALID_APPLICATION, "term_months": 7},
        {**VALID_APPLICATION, "postal_code": "90210"},
        {**VALID_APPLICATION, "date_of_birth": "2015-01-01"},   # minor
        {**VALID_APPLICATION, "sin": "123456789"},               # unexpected field
    ]
    for body in bad_cases:
        assert client.post("/v1/applications", json=body, headers=h).status_code == 422, body


# ---------- happy paths & decisioning ----------

def test_strong_applicant_is_approved_and_pii_is_not_returned(client):
    r = client.post("/v1/applications", json=VALID_APPLICATION, headers=login(client, "alice"))
    assert r.status_code == 201
    body = r.json()
    assert body["status"] == "APPROVED"
    assert body["apr"] == "6.99"
    assert body["postal_area"] == "M3J"
    assert "date_of_birth" not in body and "postal_code" not in body
    assert r.headers["X-Correlation-ID"]


def test_referred_application_can_be_approved_by_underwriter(client, fake_bureau):
    fake_bureau.score = 660
    app_id = client.post("/v1/applications", json=VALID_APPLICATION, headers=login(client, "alice")).json()["id"]
    uw = login(client, "uma")

    queue = client.get("/v1/applications?status=REFERRED", headers=uw).json()
    assert [a["id"] for a in queue] == [app_id]

    r = client.post(f"/v1/applications/{app_id}/decision", headers=uw,
                    json={"decision": "APPROVED", "note": "Stable employment verified"})
    assert r.status_code == 200 and r.json()["status"] == "APPROVED"

    # Final decisions can't be changed.
    r = client.post(f"/v1/applications/{app_id}/decision", headers=uw,
                    json={"decision": "DECLINED", "note": "changed my mind"})
    assert r.status_code == 409

    events = [e["event"] for e in client.get(f"/v1/applications/{app_id}/audit", headers=uw).json()]
    assert events == ["CREATED", "AUTO_REFERRED", "MANUAL_APPROVED"]


def test_idempotency_key_prevents_duplicate_applications(client, fake_bureau):
    h = {**login(client, "alice"), "Idempotency-Key": "abc-123"}
    first = client.post("/v1/applications", json=VALID_APPLICATION, headers=h)
    second = client.post("/v1/applications", json=VALID_APPLICATION, headers=h)
    assert first.status_code == 201 and second.status_code == 200
    assert first.json()["id"] == second.json()["id"]
    assert fake_bureau.calls == 1
    assert len(client.get("/v1/applications", headers=h).json()) == 1


# ---------- resilience ----------

def test_transient_bureau_failure_is_retried_transparently(client, fake_bureau):
    fake_bureau.fail_next = 2   # client makes 3 attempts
    r = client.post("/v1/applications", json=VALID_APPLICATION, headers=login(client, "alice"))
    assert r.json()["status"] == "APPROVED"
    assert fake_bureau.calls == 3


def test_bureau_outage_parks_application_and_retry_recovers(client, fake_bureau):
    fake_bureau.fail_next = 3
    h = login(client, "alice")
    body = client.post("/v1/applications", json=VALID_APPLICATION, headers=h).json()
    assert body["status"] == "PENDING_BUREAU"

    r = client.post(f"/v1/applications/{body['id']}/retry", headers=h)
    assert r.json()["status"] == "APPROVED"

    # Retrying a completed application is a conflict, not a silent no-op.
    assert client.post(f"/v1/applications/{body['id']}/retry", headers=h).status_code == 409


def test_circuit_breaker_fails_fast_during_outage(client, fake_bureau):
    fake_bureau.fail_next = 100
    h = login(client, "alice")
    for _ in range(2):   # breaker threshold is 2 in tests
        client.post("/v1/applications", json=VALID_APPLICATION, headers=h)
    calls_before = fake_bureau.calls
    r = client.post("/v1/applications", json=VALID_APPLICATION, headers=h)
    assert r.json()["status"] == "PENDING_BUREAU"
    assert fake_bureau.calls == calls_before   # partner was not called
    assert client.get("/readyz").json()["bureau_circuit"] == "open"


# ---------- observability ----------

def test_metrics_endpoint_reports_decisions(client):
    client.post("/v1/applications", json=VALID_APPLICATION, headers=login(client, "alice"))
    text = client.get("/metrics").text
    assert 'application_decisions_total{status="APPROVED"} 1' in text
    assert 'path="/v1/applications"' in text
    assert metrics.get("bureau_calls_total", outcome="success") == 1
