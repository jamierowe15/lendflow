"""API request/response schemas. Validation happens here, at the edge."""

from __future__ import annotations

import re
from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

POSTAL_RE = re.compile(r"^[A-Za-z]\d[A-Za-z][ -]?\d[A-Za-z]\d$")


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=128)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int


class ApplicationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")  # reject unexpected fields

    amount: Decimal = Field(gt=0, le=Decimal("50000"), decimal_places=2,
                            description="Requested loan amount in CAD")
    term_months: Literal[12, 24, 36, 48, 60]
    annual_income: Decimal = Field(gt=0, le=Decimal("10000000"), decimal_places=2)
    monthly_debt_payments: Decimal = Field(ge=0, le=Decimal("1000000"), decimal_places=2)
    date_of_birth: date
    postal_code: str

    @field_validator("postal_code")
    @classmethod
    def valid_postal(cls, v: str) -> str:
        if not POSTAL_RE.match(v):
            raise ValueError("must be a Canadian postal code, e.g. M3J 1P3")
        return v.upper()

    @field_validator("date_of_birth")
    @classmethod
    def adult(cls, v: date) -> date:
        today = date.today()
        age = today.year - v.year - ((today.month, today.day) < (v.month, v.day))
        if age < 18:
            raise ValueError("applicant must be at least 18 years old")
        if age > 120:
            raise ValueError("date_of_birth is not plausible")
        return v


class UnderwriterDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: Literal["APPROVED", "DECLINED"]
    note: str = Field(min_length=5, max_length=500)


class ApplicationOut(BaseModel):
    """Response model. Note what is NOT here: date of birth and full postal code
    are never sent back out (data minimization)."""

    id: str
    owner: str
    status: str
    amount: Decimal
    term_months: int
    postal_area: str
    credit_score: int | None
    apr: Decimal | None
    monthly_payment: Decimal | None
    debt_to_income: Decimal | None
    reasons: list[str]
    created_at: str
    updated_at: str

    @classmethod
    def from_row(cls, row: dict) -> "ApplicationOut":
        cents = lambda v: None if v is None else (Decimal(v) / 100).quantize(Decimal("0.01"))  # noqa: E731
        return cls(
            id=row["id"], owner=row["owner"], status=row["status"],
            amount=cents(row["amount_cents"]), term_months=row["term_months"],
            postal_area=row["postal_code"][:3],
            credit_score=row["credit_score"],
            apr=Decimal(row["apr"]) if row["apr"] else None,
            monthly_payment=cents(row["monthly_payment_cents"]),
            debt_to_income=Decimal(row["dti"]) if row["dti"] else None,
            reasons=row["reasons"], created_at=row["created_at"], updated_at=row["updated_at"],
        )
