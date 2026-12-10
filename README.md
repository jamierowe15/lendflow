<a id="readme-top"></a>

<!-- polish:hero:start -->
<p align="center"><img src=".github/assets/banner.svg" alt="LendFlow" width="100%"></p>
<p align="center">
  <a href="https://github.com/jamierowe15/lendflow/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/jamierowe15/lendflow/actions/workflows/ci.yml/badge.svg"></a>
  <img alt="Top language" src="https://img.shields.io/github/languages/top/jamierowe15/lendflow?style=flat-square">
  <img alt="Last commit" src="https://img.shields.io/github/last-commit/jamierowe15/lendflow?style=flat-square">
  <a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-blue?style=flat-square"></a>
</p>
<p align="center"><b>Loan application processing microservices - FastAPI + Go, JWT auth, decision engine, circuit breaker, audit trail, Prometheus metrics</b></p>
<p align="center"><code>Python</code> · <code>FastAPI</code> · <code>pytest</code> · <code>Go</code> · <code>Docker</code> · <code>GitHub Actions</code></p>
<!-- polish:hero:end -->

# LendFlow — Loan Application Processing Microservices

A small but production-minded backend for **personal-loan applications**: an applicant
submits an application, the system pulls a credit report from a **third-party partner API**,
a **decision engine** approves, declines, or refers it to a human underwriter, and every step
is **authenticated, validated, audited, logged, and measured**.

Two services, two languages:

| Service | Language | Role |
|---|---|---|
| `application-service` | Python 3.12 · FastAPI | Public API: auth, applications, decisioning, underwriting |
| `credit-bureau` | Go 1.22 · standard library | Mock external partner (credit bureau) with API-key auth and injectable failures |

```mermaid
flowchart LR
    A[Applicant] -- JWT --> API[application-service<br/>FastAPI]
    U[Underwriter] -- JWT --> API
    API -- "X-Partner-Key<br/>timeout · retry · circuit breaker" --> B[credit-bureau<br/>Go]
    API --> DB[(SQLite<br/>applications + audit_events)]
    API -. /metrics .-> M[Prometheus]
```

<!-- polish:demo:start -->
<p align="center"><img src=".github/assets/demo.svg" alt="Live run of this lab" width="90%"></p>
<p align="center"><sub>Real output, recorded automatically by GitHub Actions on every change (<a href=".github/workflows/demo.yml">demo workflow</a>)</sub></p>
<!-- polish:demo:end -->

<!-- polish:toc:start -->
## 📑 Contents

- [Application lifecycle](#-application-lifecycle)
- [Learning guide](#-learning-guide)
- [Quick start](#-quick-start)
- [API](#-api)
- [Testing](#-testing)
- [CI/CD](#-cicd)
- [Design decisions](#-design-decisions)
- [What I'd do next in production](#-what-id-do-next-in-production)
- [Project layout](#-project-layout)
- [License](#-license)
<!-- polish:toc:end -->

## ⚙️ Application lifecycle

```mermaid
stateDiagram-v2
    [*] --> SUBMITTED
    SUBMITTED --> APPROVED: auto (score ≥ 700, DTI ≤ 36%, no delinquencies)
    SUBMITTED --> DECLINED: auto (score < 600, DTI > 44%, or 3+ delinquencies)
    SUBMITTED --> REFERRED: in-between
    SUBMITTED --> PENDING_BUREAU: partner unavailable
    PENDING_BUREAU --> APPROVED: retry
    PENDING_BUREAU --> DECLINED: retry
    PENDING_BUREAU --> REFERRED: retry
    REFERRED --> APPROVED: underwriter
    REFERRED --> DECLINED: underwriter
    APPROVED --> [*]
    DECLINED --> [*]
```

Transitions are enforced in code (`decision.TRANSITIONS`). A final decision can't be changed,
and an invalid move returns `409 Conflict`.

## 📚 Learning guide

New to the code? [docs/LECTURES.md](docs/LECTURES.md) explains every file from a beginner level.

## 🚀 Quick start

```bash
docker compose up --build          # bureau on :8081, API on :8080
./scripts/demo.sh                  # end-to-end walkthrough
open http://localhost:8080/docs    # interactive OpenAPI docs
```

The compose file sets the bureau to fail **20% of calls** with 150 ms latency, so the retry
logic runs on every demo.

**Without Docker**

```bash
# terminal 1
cd services/credit-bureau && go run .
# terminal 2
cd services/application-service
pip install -r requirements-dev.txt
uvicorn app.main:app --port 8080
```

Demo users: `alice` / `alice-pass` and `bob` / `bob-pass` (applicants), `uma` / `uma-pass` (underwriter).

## 🔌 API

| Method | Path | Who | Purpose |
|---|---|---|---|
| POST | `/auth/token` | anyone | Exchange credentials for a 15-min JWT |
| POST | `/v1/applications` | applicant | Submit (supports `Idempotency-Key` header) |
| GET | `/v1/applications?status=&limit=&offset=` | both | Applicants see their own; underwriters see all |
| GET | `/v1/applications/{id}` | both | Fetch one (404 if not yours) |
| POST | `/v1/applications/{id}/retry` | both | Re-run a `PENDING_BUREAU` application |
| POST | `/v1/applications/{id}/decision` | underwriter | Approve/decline a `REFERRED` application |
| GET | `/v1/applications/{id}/audit` | underwriter | Full audit trail |
| GET | `/healthz`, `/readyz`, `/metrics` | ops | Liveness, readiness (DB + circuit state), Prometheus metrics |

## 🧪 Testing

```bash
cd services/application-service && pytest --cov=app     # 33 tests, ~98% coverage
cd services/credit-bureau && go test -race -cover ./... # table-driven tests
```

- **Unit tests:** decision rules and their boundaries, amortization math (checked against a
  textbook value), state transitions.
- **Integration tests:** the full HTTP API, with the partner simulated through
  `httpx.MockTransport` so tests are fast and deterministic. No network or sleeps.
- **Resilience tests:** retry on 5xx/timeout, no retry on 4xx, circuit opens and fails fast,
  outage → `PENDING_BUREAU` → retry recovers.
- **Security tests:** missing/forged JWT, wrong role, cross-user access, unexpected fields
  (e.g. a `sin` field is rejected).

## ☁️ CI/CD

`.github/workflows/ci.yml` runs on every push and PR:
1. **Go:** `gofmt` check → `go vet` → `go test -race` → build
2. **Python:** `ruff` lint → `pytest` with a **90% coverage gate**
3. **Docker:** builds both images once the test jobs pass

## 🏗️ Design decisions

**Security**
- Passwords are hashed with PBKDF2-SHA256 and a per-user salt, and compared in constant time.
  Unknown usernames still pay the hashing cost, so response timing doesn't reveal which
  usernames exist.
- The JWT algorithm is pinned (`HS256`) and `exp`/`sub`/`role` are required, which blocks
  `alg: none` and token-confusion attacks.
- The partner API key is compared with `crypto/subtle.ConstantTimeCompare`.
- **Authorization returns 404, not 403**, for other users' applications, so IDs can't be
  probed.
- **Data minimization:** date of birth and full postal code are stored but never returned by
  the API. Logs carry only the postal *area* (`M3J ***`).
- Input is validated at the edge: amount limits, allowed terms, Canadian postal code format,
  18+ age check, and `extra="forbid"` to reject unexpected fields. The Go service also caps
  body size and disallows unknown JSON fields.
- All SQL is parameterized. Containers run as non-root users, and the Go image is distroless.

**Reliability (partner integration)**
- Every partner call has a **timeout**. Without one, a slow partner could tie up all of the
  service's workers.
- **Retries with exponential backoff and jitter** cover timeouts, 5xx and 429 responses.
  4xx errors are **not** retried, because they will fail the same way again.
- A **circuit breaker** (closed → open → half-open) stops calling a partner that is clearly
  down, and `/readyz` reports its state.
- **Graceful degradation:** when the partner is down, the application is saved as
  `PENDING_BUREAU` and can be retried later. It is never lost.
- An **`Idempotency-Key`** stops a client that retries after a network blip from creating
  two loan applications.

**Correctness**
- Money is stored as **integer cents** and calculated with `Decimal`, never floats.
- The decision engine is pure (no I/O), so every rule is unit-testable.
- Every state change writes an `audit_events` row in the **same transaction** as the update.

**Observability**
- JSON structured logs in both services.
- **Correlation IDs** pass from the client through the API to the partner, so one request
  can be traced across both services' logs.
- Prometheus counters for requests (labelled by route *template*, which keeps label
  cardinality bounded), decisions, partner call outcomes, and auth failures.

## 🗺️ What I'd do next in production
- Replace local users with OIDC (e.g. Microsoft Entra ID), and use asymmetric (RS256) tokens
  verified against a JWKS endpoint.
- Move to PostgreSQL with migrations (Alembic). The repository layer keeps that change contained.
- Process bureau calls asynchronously through a queue (e.g. Azure Service Bus / Kafka), with a
  worker that retries `PENDING_BUREAU` applications automatically.
- Add OpenTelemetry tracing, rate limiting on `/auth/token`, and secrets from a vault
  (Azure Key Vault).
- Deploy to Kubernetes (AKS) using the existing health and readiness probes.

## 📁 Project layout

```
lendflow/
├── .github/workflows/ci.yml
├── docker-compose.yml
├── scripts/demo.sh
└── services/
    ├── application-service/        # Python / FastAPI
    │   ├── app/
    │   │   ├── main.py             # routes, middleware, orchestration
    │   │   ├── auth.py             # password hashing, JWT, role checks
    │   │   ├── decision.py         # credit rules, pricing, amortization, state machine
    │   │   ├── bureau_client.py    # timeout / retry / circuit breaker
    │   │   ├── db.py               # repository + audit trail (SQLite)
    │   │   ├── models.py           # request/response validation
    │   │   └── observability.py    # JSON logs, correlation IDs, metrics
    │   └── tests/
    └── credit-bureau/              # Go
        ├── main.go                 # config, graceful shutdown
        ├── server.go               # handlers, API-key auth, failure injection
        └── server_test.go
```

## 📄 License

[MIT](LICENSE) © 2026 Jamie Rowe

<!-- polish:footer:start -->
---

<p align="center">Built by <a href="https://github.com/jamierowe15">Jamie Rowe</a> · <a href="https://github.com/jamierowe15?tab=repositories">More projects</a> · <a href="#readme-top">Back to top ↑</a></p>
<!-- polish:footer:end -->
