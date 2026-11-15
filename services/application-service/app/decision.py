"""Credit decision engine.

Pure functions with no I/O, so every rule can be unit tested in isolation.
Money is handled with Decimal and stored as integer cents — never floats.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from enum import Enum

MIN_SCORE = 600
MAX_DTI = Decimal("0.44")         # hard decline above this
AUTO_APPROVE_DTI = Decimal("0.36")
AUTO_APPROVE_SCORE = 700
MAX_DELINQUENCIES = 3


class Status(str, Enum):
    SUBMITTED = "SUBMITTED"
    PENDING_BUREAU = "PENDING_BUREAU"   # partner was down; safe to retry
    REFERRED = "REFERRED"               # needs a human underwriter
    APPROVED = "APPROVED"
    DECLINED = "DECLINED"


# Allowed state transitions. Anything not listed is rejected.
TRANSITIONS: dict[Status, set[Status]] = {
    Status.SUBMITTED: {Status.PENDING_BUREAU, Status.REFERRED, Status.APPROVED, Status.DECLINED},
    Status.PENDING_BUREAU: {Status.PENDING_BUREAU, Status.REFERRED, Status.APPROVED, Status.DECLINED},
    Status.REFERRED: {Status.APPROVED, Status.DECLINED},
    Status.APPROVED: set(),
    Status.DECLINED: set(),
}


def can_transition(current: Status, new: Status) -> bool:
    return new in TRANSITIONS[current]


@dataclass(frozen=True)
class DecisionInput:
    credit_score: int
    delinquencies: int
    amount_cents: int
    term_months: int
    annual_income_cents: int
    monthly_debt_cents: int


@dataclass(frozen=True)
class Decision:
    status: Status
    apr: Decimal
    monthly_payment_cents: int
    dti: Decimal
    reasons: list[str] = field(default_factory=list)


def apr_for_score(score: int) -> Decimal:
    """Risk-based pricing: better credit, lower rate."""
    if score >= 760:
        return Decimal("6.99")
    if score >= 700:
        return Decimal("8.99")
    if score >= 650:
        return Decimal("11.99")
    return Decimal("14.99")


def monthly_payment_cents(principal_cents: int, apr: Decimal, term_months: int) -> int:
    """Standard amortized payment: P * r / (1 - (1 + r)^-n)."""
    principal = Decimal(principal_cents)
    r = apr / Decimal(100) / Decimal(12)
    if r == 0:
        payment = principal / term_months
    else:
        payment = principal * r / (1 - (1 + r) ** -term_months)
    return int(payment.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def decide(inp: DecisionInput) -> Decision:
    apr = apr_for_score(inp.credit_score)
    payment = monthly_payment_cents(inp.amount_cents, apr, inp.term_months)
    monthly_income = Decimal(inp.annual_income_cents) / 12
    dti = ((Decimal(inp.monthly_debt_cents) + payment) / monthly_income).quantize(Decimal("0.0001"))

    decline_reasons = []
    if inp.credit_score < MIN_SCORE:
        decline_reasons.append("CREDIT_SCORE_BELOW_MINIMUM")
    if inp.delinquencies >= MAX_DELINQUENCIES:
        decline_reasons.append("RECENT_DELINQUENCIES")
    if dti > MAX_DTI:
        decline_reasons.append("DEBT_TO_INCOME_TOO_HIGH")
    if decline_reasons:
        return Decision(Status.DECLINED, apr, payment, dti, decline_reasons)

    if inp.credit_score >= AUTO_APPROVE_SCORE and dti <= AUTO_APPROVE_DTI and inp.delinquencies == 0:
        return Decision(Status.APPROVED, apr, payment, dti, ["MEETS_AUTO_APPROVAL_CRITERIA"])

    refer_reasons = []
    if inp.credit_score < AUTO_APPROVE_SCORE:
        refer_reasons.append("SCORE_IN_REVIEW_BAND")
    if dti > AUTO_APPROVE_DTI:
        refer_reasons.append("DTI_IN_REVIEW_BAND")
    if inp.delinquencies > 0:
        refer_reasons.append("HAS_DELINQUENCIES")
    return Decision(Status.REFERRED, apr, payment, dti, refer_reasons)
