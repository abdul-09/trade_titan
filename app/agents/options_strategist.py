"""
The one new step in the flow. Sits AFTER Challenger, BEFORE Chief Trader
(which stays in .NET). Bull/Bear/Hype/Challenger are unchanged -- they
still only argue direction and confidence on the underlying stock. This
module takes their verdict and decides HOW to express the trade: buy the
stock directly, or buy a single-leg long call/put.

Options are only proposed when Challenger confidence is >= MIN_CONFIDENCE_FOR_OPTIONS
(default 60). Below that threshold, the trade is expressed as equity instead.

Deliberately rule-based, not another LLM debate -- the council already did
the arguing. This keeps the new piece small, fast, and easy to demo/explain
to judges, per the team's decision to fold options into the existing
council rather than build a second system.

MVP scope: long calls (bullish) / long puts (bearish) only. Max loss is
always the premium paid -- no naked options, no spreads. That's a stretch
goal, not required for the hackathon submission.
"""

from app.market_intel.options_risk import check_contract_eligibility, max_contracts_for_portfolio
from app.schemas.agent_output import (
    AgentOutput,
    InstrumentDecision,
    OptionChainSnapshot,
    OptionContract,
    OptionLegDetails,
)

# Below this confidence, don't bother with options at all -- go equity or
# no-trade. Options amplify both gains and losses, so low-conviction ideas
# shouldn't get the leveraged instrument.
MIN_CONFIDENCE_FOR_OPTIONS = 60


def decide_instrument(
    challenger_output: AgentOutput,
    option_chain: OptionChainSnapshot | None,
    portfolio_value: float,
    prefer_options: bool = True,
) -> InstrumentDecision:
    """
    prefer_options: if True (default), a BUY/SELL verdict with sufficient
    confidence is expressed as an option when a liquid contract exists;
    falls back to equity otherwise. Set False to always trade equity
    (useful for symbols where you don't want options exposure).
    """
    symbol = _extract_symbol(option_chain)
    decision = challenger_output.decision
    confidence = challenger_output.confidence

    if decision in ("HOLD", "NO_TRADE"):
        return InstrumentDecision(
            symbol=symbol,
            instrument="EQUITY",
            action=decision,
            rationale=f"Challenger verdict was {decision}; no position to size.",
        )

    if not prefer_options or confidence < MIN_CONFIDENCE_FOR_OPTIONS or option_chain is None:
        return InstrumentDecision(
            symbol=symbol,
            instrument="EQUITY",
            action=decision,
            rationale=(
                f"Confidence {confidence} below options threshold ({MIN_CONFIDENCE_FOR_OPTIONS}) "
                f"or no option chain available; defaulting to equity."
                if confidence < MIN_CONFIDENCE_FOR_OPTIONS
                else "Options not preferred for this run; using equity."
            ),
        )

    contract_type = "CALL" if decision == "BUY" else "PUT"
    candidates = option_chain.calls if contract_type == "CALL" else option_chain.puts

    if not candidates:
        return InstrumentDecision(
            symbol=symbol,
            instrument="EQUITY",
            action=decision,
            rationale=f"No {contract_type} contracts available in the curated chain; defaulting to equity.",
            rejected_reason="empty_chain",
        )

    chosen, rejection_reasons = _select_eligible_contract(candidates)

    if chosen is None:
        return InstrumentDecision(
            symbol=symbol,
            instrument="EQUITY",
            action=decision,
            rationale=(
                f"All {len(candidates)} candidate {contract_type} contracts failed liquidity/risk "
                f"checks; defaulting to equity. Reasons: {'; '.join(rejection_reasons[:3])}"
            ),
            rejected_reason="; ".join(rejection_reasons[:3]),
        )

    num_contracts = max_contracts_for_portfolio(chosen.mid_price, portfolio_value)
    if num_contracts < 1:
        return InstrumentDecision(
            symbol=symbol,
            instrument="EQUITY",
            action=decision,
            rationale=(
                f"Selected {contract_type} {chosen.strike} strike but portfolio sizing rules "
                f"allow 0 contracts at this premium; defaulting to equity."
            ),
            rejected_reason="position_sizing_zero_contracts",
        )

    total_premium = round(chosen.mid_price * 100 * num_contracts, 2)
    breakeven = (
        chosen.strike + chosen.mid_price if contract_type == "CALL" else chosen.strike - chosen.mid_price
    )

    return InstrumentDecision(
        symbol=symbol,
        instrument="OPTION",
        action=decision,
        rationale=(
            f"Challenger verdict {decision} at {confidence}% confidence expressed as a "
            f"long {contract_type.lower()}: strike {chosen.strike}, exp {chosen.expiration}, "
            f"{num_contracts} contract(s). Max loss capped at premium paid (${total_premium})."
        ),
        option_details=OptionLegDetails(
            contract_type=contract_type,
            contract_symbol=chosen.symbol,
            strike=chosen.strike,
            expiration=chosen.expiration,
            contracts=num_contracts,
            estimated_premium_per_contract=chosen.mid_price,
            estimated_total_premium=total_premium,
            max_loss=total_premium,
            breakeven_price=round(breakeven, 2),
            days_to_expiration=chosen.days_to_expiration,
        ),
    )


def _select_eligible_contract(
    candidates: list[OptionContract],
) -> tuple[OptionContract | None, list[str]]:
    """Picks the first near-the-money candidate that passes risk/liquidity checks."""
    rejection_reasons: list[str] = []
    for contract in candidates:
        eligible, reason = check_contract_eligibility(contract)
        if eligible:
            return contract, []
        rejection_reasons.append(f"{contract.strike} {contract.contract_type}: {reason}")
    return None, rejection_reasons


def _extract_symbol(option_chain: OptionChainSnapshot | None) -> str:
    return option_chain.underlying if option_chain else ""
