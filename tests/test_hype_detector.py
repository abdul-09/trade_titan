from datetime import datetime, timezone

from app.schemas.agent_output import Indicator, MarketSnapshot, OptionChainSnapshot, OptionContract
from app.sentiment.hype_detector import compute_hype_flags, hype_risk_level


def _snapshot(**overrides) -> MarketSnapshot:
    base = dict(
        symbol="TEST",
        as_of=datetime.now(timezone.utc),
        price=100,
        prev_close=100,
        change_pct=0.0,
        volume=1_000_000,
        avg_volume_20d=1_000_000,
        volume_ratio=1.0,
        volatility_20d=0.2,
        indicators=[Indicator(name="RSI_14", value=50.0)],
        news_headlines=[],
        data_quality="ok",
    )
    base.update(overrides)
    return MarketSnapshot(**base)


def test_no_flags_on_calm_market():
    snap = _snapshot()
    flags = compute_hype_flags(snap)
    assert flags == []
    assert hype_risk_level(flags) == "LOW"


def test_flags_volume_spike_and_price_move():
    snap = _snapshot(volume_ratio=3.5, change_pct=12.0, volatility_20d=0.9)
    flags = compute_hype_flags(snap)
    assert any("Volume" in f for f in flags)
    assert any("Price moved" in f for f in flags)
    assert any("volatility" in f for f in flags)
    assert hype_risk_level(flags) == "HIGH"


def test_flags_overbought_rsi():
    snap = _snapshot(indicators=[Indicator(name="RSI_14", value=85.0)])
    flags = compute_hype_flags(snap)
    assert any("RSI" in f for f in flags)


def _option_contract(contract_type, open_interest) -> OptionContract:
    return OptionContract(
        symbol=f"TEST260116{contract_type[0]}00190000",
        underlying="TEST",
        contract_type=contract_type,
        strike=190.0,
        expiration="2026-11-01",
        bid=4.9,
        ask=5.1,
        open_interest=open_interest,
        days_to_expiration=21,
    )


def test_flags_heavy_call_skew_in_options_chain():
    chain = OptionChainSnapshot(
        underlying="TEST",
        as_of=datetime.now(timezone.utc),
        calls=[_option_contract("CALL", 900)],
        puts=[_option_contract("PUT", 50)],
        data_quality="ok",
    )
    flags = compute_hype_flags(_snapshot(), chain)
    assert any("Call open interest" in f for f in flags)


def test_no_options_flag_on_balanced_chain():
    chain = OptionChainSnapshot(
        underlying="TEST",
        as_of=datetime.now(timezone.utc),
        calls=[_option_contract("CALL", 500)],
        puts=[_option_contract("PUT", 500)],
        data_quality="ok",
    )
    flags = compute_hype_flags(_snapshot(), chain)
    assert not any("skew" in f for f in flags)
