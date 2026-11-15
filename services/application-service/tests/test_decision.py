from decimal import Decimal

import pytest

from app.decision import DecisionInput, Status, apr_for_score, can_transition, decide, monthly_payment_cents


def make(**overrides) -> DecisionInput:
    base = dict(credit_score=780, delinquencies=0, amount_cents=1_500_000, term_months=36,
                annual_income_cents=8_500_000, monthly_debt_cents=40_000)
    return DecisionInput(**{**base, **overrides})


def test_payment_matches_known_amortization():
    # $10,000 over 12 months at 12% APR = $888.49/month (standard textbook value).
    assert monthly_payment_cents(1_000_000, Decimal("12"), 12) == 88_849


def test_zero_rate_payment_is_straight_division():
    assert monthly_payment_cents(1_200_000, Decimal("0"), 12) == 100_000


@pytest.mark.parametrize("score,apr", [(900, "6.99"), (760, "6.99"), (759, "8.99"),
                                       (700, "8.99"), (650, "11.99"), (649, "14.99")])
def test_risk_based_pricing_boundaries(score, apr):
    assert apr_for_score(score) == Decimal(apr)


def test_strong_applicant_is_auto_approved():
    d = decide(make())
    assert d.status is Status.APPROVED
    assert d.dti <= Decimal("0.36")


def test_low_score_is_declined():
    d = decide(make(credit_score=550))
    assert d.status is Status.DECLINED
    assert "CREDIT_SCORE_BELOW_MINIMUM" in d.reasons


def test_high_dti_is_declined():
    d = decide(make(monthly_debt_cents=300_000))  # $3,000/mo existing debt on $7,083/mo income
    assert d.status is Status.DECLINED
    assert "DEBT_TO_INCOME_TOO_HIGH" in d.reasons


def test_multiple_decline_reasons_are_all_reported():
    d = decide(make(credit_score=500, delinquencies=3))
    assert set(d.reasons) >= {"CREDIT_SCORE_BELOW_MINIMUM", "RECENT_DELINQUENCIES"}


def test_middle_band_is_referred_to_underwriter():
    d = decide(make(credit_score=660))
    assert d.status is Status.REFERRED
    assert "SCORE_IN_REVIEW_BAND" in d.reasons


def test_any_delinquency_blocks_auto_approval():
    assert decide(make(delinquencies=1)).status is Status.REFERRED


def test_final_states_are_terminal():
    assert not can_transition(Status.APPROVED, Status.DECLINED)
    assert not can_transition(Status.DECLINED, Status.APPROVED)
    assert can_transition(Status.REFERRED, Status.APPROVED)
