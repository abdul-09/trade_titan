import json

import pytest

from app.agents.bull_agent import BullAgent
from app.config import settings
from app.schemas.agent_output import AgentOutput, Indicator, MarketSnapshot
from datetime import datetime, timezone


@pytest.fixture
def snapshot() -> MarketSnapshot:
    return MarketSnapshot(
        symbol="AAPL",
        as_of=datetime.now(timezone.utc),
        price=190.0,
        prev_close=185.0,
        change_pct=2.7,
        volume=50_000_000,
        avg_volume_20d=40_000_000,
        volume_ratio=1.25,
        volatility_20d=0.3,
        indicators=[Indicator(name="RSI_14", value=62.0, interpretation="neutral")],
        news_headlines=["Apple beats earnings expectations"],
        data_quality="ok",
    )


@pytest.mark.asyncio
async def test_agent_returns_valid_output_in_mock_mode(snapshot, monkeypatch):
    monkeypatch.setattr(settings, "use_mock_agents", True)
    agent = BullAgent()
    result = await agent.run(snapshot)
    assert isinstance(result, AgentOutput)
    assert result.agent == "bull"
    assert result.decision in {"BUY", "SELL", "HOLD", "NO_TRADE"}


@pytest.mark.asyncio
async def test_agent_falls_back_on_malformed_json(snapshot, monkeypatch):
    monkeypatch.setattr(settings, "use_mock_agents", True)
    agent = BullAgent()
    result = await agent.run(snapshot, mock_response="not valid json {{{")
    assert result.is_fallback is True
    assert result.decision == "NO_TRADE"
    assert result.confidence == 0


@pytest.mark.asyncio
async def test_agent_falls_back_on_schema_violation(snapshot, monkeypatch):
    monkeypatch.setattr(settings, "use_mock_agents", True)
    agent = BullAgent()
    bad_payload = json.dumps({"decision": "MAYBE", "confidence": 999, "thesis": "x"})
    result = await agent.run(snapshot, mock_response=bad_payload)
    assert result.is_fallback is True
