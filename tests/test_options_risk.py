from app.market_intel.options_risk import (
    MAX_DAYS_TO_EXPIRATION,
    MAX_SPREAD_PCT,
    MIN_DAYS_TO_EXPIRATION,
    MIN_OPEN_INTEREST,
    check_contract_eligibility,
    max_contracts_for_portfolio,
)
from app.schemas.agent_output import OptionContract


def _contract(**overrides) -> OptionContract:
    base = dict(
        symbol="TEST260116C00190000",
        underlying="TEST",
        contract_type="CALL",
        strike=190.0,
        expiration="2026-11-01",
        bid=4.90,
        ask=5.10,
        last_price=5.0,
        open_interest=500,
        implied_volatility=0.3,
        days_to_expiration=21,
    )
    base.update(overrides)
    return OptionContract(**base)


def test_eligible_contract_passes():
    c = _contract()
    eligible, reason = check_contract_eligibility(c)
    assert eligible is True
    assert reason is None


def test_rejects_too_soon_expiration():
    c = _contract(days_to_expiration=MIN_DAYS_TO_EXPIRATION - 1)
    eligible, reason = check_contract_eligibility(c)
    assert eligible is False
    assert "Expires" in reason


def test_rejects_too_far_expiration():
    c = _contract(days_to_expiration=MAX_DAYS_TO_EXPIRATION + 1)
    eligible, reason = check_contract_eligibility(c)
    assert eligible is False
    assert "Expires" in reason


def test_rejects_low_open_interest():
    c = _contract(open_interest=MIN_OPEN_INTEREST - 1)
    eligible, reason = check_contract_eligibility(c)
    assert eligible is False
    assert "Open interest" in reason


def test_rejects_wide_spread():
    # mid = 5.0, spread pct needs to exceed MAX_SPREAD_PCT
    c = _contract(bid=3.0, ask=7.0)  # spread 4 / mid 5 = 80%
    eligible, reason = check_contract_eligibility(c)
    assert eligible is False
    assert "spread" in reason


def test_max_contracts_for_portfolio_respects_cap():
    # premium 5.0/share -> $500/contract. 5% of $100k = $5000 -> 10 contracts max
    n = max_contracts_for_portfolio(premium_per_contract=5.0, portfolio_value=100_000)
    assert n == 10


def test_max_contracts_zero_on_bad_input():
    assert max_contracts_for_portfolio(0, 100_000) == 0
    assert max_contracts_for_portfolio(5.0, 0) == 0
