from __future__ import annotations

import httpx
import pytest
from fastapi.testclient import TestClient

from app.bureau_client import BureauClient, CircuitBreaker
from app.config import Settings
from app.main import create_app
from app.observability import metrics


class FakeBureau:
    """Programmable stand-in for the partner API, plugged in via httpx.MockTransport."""

    def __init__(self):
        self.score = 780
        self.delinquencies = 0
        self.fail_next = 0          # number of upcoming calls that return 503
        self.calls = 0

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.calls += 1
        if request.headers.get("X-Partner-Key") != "test-key":
            return httpx.Response(401, json={"code": "UNAUTHORIZED"})
        if self.fail_next > 0:
            self.fail_next -= 1
            return httpx.Response(503, json={"code": "BUREAU_UNAVAILABLE"})
        return httpx.Response(200, json={
            "report_id": "CR-TEST", "applicant_id": "x", "score": self.score,
            "open_tradelines": 3, "delinquencies_24m": self.delinquencies,
            "generated_at": "2026-01-01T00:00:00Z"})


@pytest.fixture
def fake_bureau() -> FakeBureau:
    return FakeBureau()


@pytest.fixture
def client(tmp_path, fake_bureau):
    metrics.reset()
    settings = Settings(db_path=str(tmp_path / "test.db"), jwt_secret="test-secret-0123456789abcdef0123",
                        bureau_url="http://bureau", bureau_api_key="test-key")
    bureau = BureauClient("http://bureau", "test-key", max_attempts=3,
                          transport=httpx.MockTransport(fake_bureau.handler),
                          breaker=CircuitBreaker(failure_threshold=2), sleep=lambda s: None)
    with TestClient(create_app(settings, bureau)) as c:
        yield c


def login(client: TestClient, username: str) -> dict[str, str]:
    resp = client.post("/auth/token", json={"username": username, "password": f"{username}-pass"})
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


VALID_APPLICATION = {
    "amount": "15000.00",
    "term_months": 36,
    "annual_income": "85000.00",
    "monthly_debt_payments": "400.00",
    "date_of_birth": "1995-04-12",
    "postal_code": "m3j 1p3",
}
