from datetime import datetime, timezone

from app.agents.options_strategist import MIN_CONFIDENCE_FOR_OPTIONS, decide_instrument
from app.schemas.agent_output import AgentOutput, OptionChainSnapshot, OptionContract


def _challenger_output(decision="BUY", confidence=75) -> AgentOutput:
    return AgentOutput(
        agent="challenger",
        decision=decision,
        confidence=confidence,
        thesis="test thesis",
    )


def _good_call(strike=190.0) -> OptionContract:
    return OptionContract(
        symbol="TEST260116C00190000",
        underlying="TEST",
        contract_type="CALL",
        strike=strike,
        expiration="2026-11-01",
        bid=4.9,
        ask=5.1,
        last_price=5.0,
        open_interest=500,
        implied_volatility=0.3,
        days_to_expiration=21,
    )


def _good_put(strike=190.0) -> OptionContract:
    c = _good_call(strike)
    c.contract_type = "PUT"
    c.symbol = "TEST260116P00190000"
    return c


def _chain(calls=None, puts=None) -> OptionChainSnapshot:
    return OptionChainSnapshot(
        underlying="TEST",
        as_of=datetime.now(timezone.utc),
        calls=calls or [],
        puts=puts or [],
        data_quality="ok",
    )


def test_hold_verdict_stays_equity_no_position():
    result = decide_instrument(_challenger_output("HOLD"), _chain(), portfolio_value=100_000)
    assert result.instrument == "EQUITY"
    assert result.action == "HOLD"
    assert result.option_details is None


def test_low_confidence_defaults_to_equity():
    result = decide_instrument(
        _challenger_output("BUY", confidence=MIN_CONFIDENCE_FOR_OPTIONS - 1),
        _chain(calls=[_good_call()]),
        portfolio_value=100_000,
    )
    assert result.instrument == "EQUITY"


def test_buy_with_confidence_and_liquid_call_picks_option():
    result = decide_instrument(
        _challenger_output("BUY", confidence=80),
        _chain(calls=[_good_call()]),
        portfolio_value=100_000,
    )
    assert result.instrument == "OPTION"
    assert result.option_details.contract_type == "CALL"
    assert result.option_details.max_loss == result.option_details.estimated_total_premium
    assert result.option_details.contracts >= 1


def test_sell_with_confidence_and_liquid_put_picks_option():
    result = decide_instrument(
        _challenger_output("SELL", confidence=80),
        _chain(puts=[_good_put()]),
        portfolio_value=100_000,
    )
    assert result.instrument == "OPTION"
    assert result.option_details.contract_type == "PUT"


def test_no_eligible_contracts_falls_back_to_equity():
    illiquid = _good_call()
    illiquid.open_interest = 1  # fails min open interest check
    result = decide_instrument(
        _challenger_output("BUY", confidence=80),
        _chain(calls=[illiquid]),
        portfolio_value=100_000,
    )
    assert result.instrument == "EQUITY"
    assert result.rejected_reason is not None


def test_prefer_options_false_forces_equity():
    result = decide_instrument(
        _challenger_output("BUY", confidence=90),
        _chain(calls=[_good_call()]),
        portfolio_value=100_000,
        prefer_options=False,
    )
    assert result.instrument == "EQUITY"


def test_tiny_portfolio_cant_afford_a_contract():
    result = decide_instrument(
        _challenger_output("BUY", confidence=90),
        _chain(calls=[_good_call()]),
        portfolio_value=10,  # way too small to buy even 1 contract
    )
    assert result.instrument == "EQUITY"
    assert result.rejected_reason == "position_sizing_zero_contracts"
