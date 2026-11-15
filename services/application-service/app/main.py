"""LendFlow application-service: personal-loan application API.

Flow:  applicant submits -> credit bureau (partner API) -> decision engine
       -> APPROVED / DECLINED / REFERRED (to underwriter) / PENDING_BUREAU (retry)
"""

from __future__ import annotations

import logging
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request, Response, status
from fastapi.responses import JSONResponse, PlainTextResponse

from . import auth
from .auth import Role, User
from .bureau_client import BureauClient, BureauError, BureauUnavailable
from .config import Settings
from .db import Repository
from .decision import DecisionInput, Status, can_transition, decide
from .models import ApplicationCreate, ApplicationOut, LoginRequest, TokenResponse, UnderwriterDecision
from .observability import configure_logging, correlation_id_var, mask_postal, metrics

log = logging.getLogger("lendflow.api")


def create_app(settings: Settings | None = None, bureau: BureauClient | None = None) -> FastAPI:
    settings = settings or Settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        configure_logging()
        app.state.settings = settings
        app.state.repo = Repository(settings.db_path)
        app.state.bureau = bureau or BureauClient(
            settings.bureau_url, settings.bureau_api_key,
            timeout_s=settings.bureau_timeout_s, max_attempts=settings.bureau_max_attempts)
        yield
        app.state.bureau.close()

    app = FastAPI(title="LendFlow Application Service", version="1.0.0", lifespan=lifespan)

    # ---------- middleware: correlation ID, access log, request metrics ----------
    @app.middleware("http")
    async def observe(request: Request, call_next):
        cid = request.headers.get("X-Correlation-ID") or str(uuid.uuid4())
        token = correlation_id_var.set(cid)
        start = time.perf_counter()
        try:
            response = await call_next(request)
            route = request.scope.get("route")
            path = getattr(route, "path", "unmatched")  # template, not raw path -> bounded label cardinality
            metrics.inc("http_requests_total", method=request.method, path=path,
                        status=str(response.status_code))
            response.headers["X-Correlation-ID"] = cid
            log.info("request", extra={"method": request.method, "path": path,
                                       "status": response.status_code,
                                       "duration_ms": round((time.perf_counter() - start) * 1000, 1)})
            return response
        finally:
            correlation_id_var.reset(token)

    @app.exception_handler(Exception)
    async def unhandled(request: Request, exc: Exception):
        log.exception("unhandled error")
        # Never leak stack traces or internals to clients.
        return JSONResponse({"detail": "internal error", "correlation_id": correlation_id_var.get()},
                            status_code=500)

    def repo(request: Request) -> Repository:
        return request.app.state.repo

    # ---------- core processing ----------
    def process(request: Request, row: dict, actor: str) -> dict:
        r: Repository = request.app.state.repo
        client: BureauClient = request.app.state.bureau
        try:
            report = client.get_report(row["owner"], row["date_of_birth"], row["postal_code"],
                                       correlation_id=correlation_id_var.get())
        except BureauUnavailable as exc:
            log.warning("bureau unavailable; parking application",
                        extra={"application_id": row["id"], "error": str(exc)})
            metrics.inc("application_decisions_total", status=Status.PENDING_BUREAU.value)
            return r.update(row["id"], actor, "BUREAU_UNAVAILABLE",
                            status=Status.PENDING_BUREAU.value, reasons=["BUREAU_UNAVAILABLE"])
        except BureauError:
            log.error("bureau rejected request", extra={"application_id": row["id"]})
            raise HTTPException(status.HTTP_502_BAD_GATEWAY, "credit bureau rejected the request") from None

        d = decide(DecisionInput(
            credit_score=report.score, delinquencies=report.delinquencies,
            amount_cents=row["amount_cents"], term_months=row["term_months"],
            annual_income_cents=row["annual_income_cents"], monthly_debt_cents=row["monthly_debt_cents"]))

        metrics.inc("application_decisions_total", status=d.status.value)
        log.info("decision", extra={"application_id": row["id"], "decision": d.status.value,
                                    "postal_area": mask_postal(row["postal_code"])})
        return r.update(row["id"], actor, f"AUTO_{d.status.value}", status=d.status.value,
                        credit_score=report.score, apr=str(d.apr),
                        monthly_payment_cents=d.monthly_payment_cents, dti=str(d.dti), reasons=d.reasons)

    def load_visible(r: Repository, app_id: str, user: User) -> dict:
        row = r.get(app_id)
        # 404 (not 403) for other people's applications, so IDs can't be probed.
        if row is None or (user.role is Role.APPLICANT and row["owner"] != user.username):
            raise HTTPException(status.HTTP_404_NOT_FOUND, "application not found")
        return row

    # ---------- routes ----------
    @app.get("/healthz", tags=["ops"])
    def health():
        return {"status": "ok"}

    @app.get("/readyz", tags=["ops"])
    def ready(request: Request):
        ok = request.app.state.repo.ping()
        breaker = request.app.state.bureau.breaker.state
        return JSONResponse({"database": "ok" if ok else "down", "bureau_circuit": breaker},
                            status_code=200 if ok else 503)

    @app.get("/metrics", tags=["ops"], response_class=PlainTextResponse)
    def get_metrics():
        return metrics.render()

    @app.post("/auth/token", response_model=TokenResponse, tags=["auth"])
    def login(body: LoginRequest, request: Request):
        user = auth.authenticate(body.username, body.password)
        if user is None:
            metrics.inc("auth_failures_total")
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid credentials")
        s: Settings = request.app.state.settings
        return TokenResponse(access_token=auth.issue_token(user, s.jwt_secret, s.jwt_ttl_minutes),
                             expires_in=s.jwt_ttl_minutes * 60)

    @app.post("/v1/applications", response_model=ApplicationOut, status_code=201, tags=["applications"])
    def submit(body: ApplicationCreate, request: Request, response: Response,
               user: User = Depends(auth.require_role(Role.APPLICANT)),
               r: Repository = Depends(repo),
               idempotency_key: str | None = Header(default=None, max_length=64)):
        # Idempotency: a client retrying after a network blip must not create a
        # second loan application.
        if idempotency_key:
            existing = r.find_by_idempotency_key(user.username, idempotency_key)
            if existing:
                response.status_code = status.HTTP_200_OK
                return ApplicationOut.from_row(existing)

        to_cents = lambda d: int((d * 100).to_integral_value())  # noqa: E731
        row = r.create({
            "id": f"APP-{uuid.uuid4().hex[:12].upper()}",
            "owner": user.username,
            "idempotency_key": idempotency_key,
            "status": Status.SUBMITTED.value,
            "amount_cents": to_cents(body.amount),
            "term_months": body.term_months,
            "annual_income_cents": to_cents(body.annual_income),
            "monthly_debt_cents": to_cents(body.monthly_debt_payments),
            "date_of_birth": body.date_of_birth.isoformat(),
            "postal_code": body.postal_code,
        }, actor=user.username)
        return ApplicationOut.from_row(process(request, row, actor="system"))

    @app.get("/v1/applications", response_model=list[ApplicationOut], tags=["applications"])
    def list_applications(user: User = Depends(auth.current_user), r: Repository = Depends(repo),
                          status_filter: Status | None = Query(default=None, alias="status"),
                          limit: int = Query(default=20, ge=1, le=100),
                          offset: int = Query(default=0, ge=0)):
        owner = user.username if user.role is Role.APPLICANT else None
        rows = r.list(owner=owner, status=status_filter.value if status_filter else None,
                      limit=limit, offset=offset)
        return [ApplicationOut.from_row(x) for x in rows]

    @app.get("/v1/applications/{app_id}", response_model=ApplicationOut, tags=["applications"])
    def get_application(app_id: str, user: User = Depends(auth.current_user), r: Repository = Depends(repo)):
        return ApplicationOut.from_row(load_visible(r, app_id, user))

    @app.get("/v1/applications/{app_id}/audit", tags=["applications"])
    def audit(app_id: str, user: User = Depends(auth.require_role(Role.UNDERWRITER)),
              r: Repository = Depends(repo)):
        load_visible(r, app_id, user)
        return r.audit_trail(app_id)

    @app.post("/v1/applications/{app_id}/retry", response_model=ApplicationOut, tags=["applications"])
    def retry(app_id: str, request: Request, user: User = Depends(auth.current_user),
              r: Repository = Depends(repo)):
        row = load_visible(r, app_id, user)
        if row["status"] != Status.PENDING_BUREAU.value:
            raise HTTPException(status.HTTP_409_CONFLICT, f"cannot retry an application in {row['status']}")
        return ApplicationOut.from_row(process(request, row, actor=user.username))

    @app.post("/v1/applications/{app_id}/decision", response_model=ApplicationOut, tags=["underwriting"])
    def underwriter_decision(app_id: str, body: UnderwriterDecision,
                             user: User = Depends(auth.require_role(Role.UNDERWRITER)),
                             r: Repository = Depends(repo)):
        row = load_visible(r, app_id, user)
        current, new = Status(row["status"]), Status(body.decision)
        if not can_transition(current, new):
            raise HTTPException(status.HTTP_409_CONFLICT, f"cannot move from {current.value} to {new.value}")
        metrics.inc("application_decisions_total", status=f"MANUAL_{new.value}")
        updated = r.update(app_id, user.username, f"MANUAL_{new.value}", status=new.value,
                           reasons=[*row["reasons"], f"UNDERWRITER_NOTE: {body.note}"])
        return ApplicationOut.from_row(updated)

    return app


app = create_app()
