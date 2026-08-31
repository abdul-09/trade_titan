"""
Deterministic, code-enforced options rules -- same philosophy as the
project doc's Risk Guardian section: "Do not rely on free-form LLM text
for risk authorization... code should enforce the limits."

This module is the Python-side version used by options_strategist.py to
decide whether a candidate contract is even eligible to propose. Your
.NET Risk Guardian should implement the SAME rules as its final, binding
check before any order reaches Alpaca -- this module doesn't replace that,
it just stops the Python service from proposing obviously-bad contracts in
the first place (defense in depth, not a substitute for the .NET veto).
"""

from app.schemas.agent_output import OptionContract

# Hackathon MVP policy -- deliberately conservative, tune with your team.
MAX_SPREAD_PCT = 15.0       # reject if bid-ask spread > 15% of mid price
MIN_OPEN_INTEREST = 50       # reject if fewer than 50 contracts of open interest
MIN_DAYS_TO_EXPIRATION = 7   # avoid near-expiry pin/assignment risk in a demo
MAX_DAYS_TO_EXPIRATION = 45  # avoid tying up the paper account in far-dated contracts
MAX_PREMIUM_PCT_OF_PORTFOLIO = 5.0  # single options position <= 5% of paper portfolio


def check_contract_eligibility(contract: OptionContract) -> tuple[bool, str | None]:
    """
    Returns (is_eligible, rejection_reason). Pure function, no side effects,
    so it's trivial to unit test and trivial for a .NET dev to port 1:1 if
    they'd rather keep all veto logic co-located in Risk Guardian.
    """
    if contract.days_to_expiration < MIN_DAYS_TO_EXPIRATION:
        return False, f"Expires in {contract.days_to_expiration}d, below minimum {MIN_DAYS_TO_EXPIRATION}d"
    if contract.days_to_expiration > MAX_DAYS_TO_EXPIRATION:
        return False, f"Expires in {contract.days_to_expiration}d, above maximum {MAX_DAYS_TO_EXPIRATION}d"
    if contract.open_interest < MIN_OPEN_INTEREST:
        return False, f"Open interest {contract.open_interest} below minimum {MIN_OPEN_INTEREST}"
    if contract.spread_pct > MAX_SPREAD_PCT:
        return False, f"Bid-ask spread {contract.spread_pct}% exceeds maximum {MAX_SPREAD_PCT}%"
    if contract.mid_price <= 0:
        return False, "No valid price data for this contract"
    return True, None


def max_contracts_for_portfolio(premium_per_contract: float, portfolio_value: float) -> int:
    """
    How many contracts (of 100 shares each) fit inside the max-premium-spend
    rule. Options premiums are quoted per share, so total cost per contract
    is premium * 100.
    """
    if premium_per_contract <= 0 or portfolio_value <= 0:
        return 0
    max_spend = portfolio_value * (MAX_PREMIUM_PCT_OF_PORTFOLIO / 100)
    cost_per_contract = premium_per_contract * 100
    return max(int(max_spend // cost_per_contract), 0)
