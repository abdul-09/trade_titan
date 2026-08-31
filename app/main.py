"""
FastAPI entrypoint. ASP.NET Core's orchestrator calls this service over
HTTP -- it never talks to Alpaca market data or the LLM directly, per the
architecture in the project doc (Python owns market data + AI/analytics,
.NET owns orchestration + Risk Guardian + broker execution).

Run locally:
    uvicorn app.main:app --reload --port 8000
"""

import logging

from fastapi import FastAPI, HTTPException

from app.agents.bear_agent import BearAgent
from app.agents.bull_agent import BullAgent
from app.agents.challenger_agent import ChallengerAgent
from app.agents.hype_agent import HypeAgent
from app.agents.options_strategist import decide_instrument
from app.market_intel.data_fetcher import get_recent_bars
from app.market_intel.normalizer import build_snapshot
from app.market_intel.options_fetcher import get_option_chain
from app.schemas.agent_output import CouncilRunResult, MarketSnapshot, OptionChainSnapshot

logging.basicConfig(level=logging.INFO)

app = FastAPI(title="Trade Titans - AI/Analytics Service", version="0.1.0")

bull = BullAgent()
bear = BearAgent()
hype = HypeAgent()
challenger = ChallengerAgent()


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/market/snapshot/{symbol}", response_model=MarketSnapshot)
def market_snapshot(symbol: str) -> MarketSnapshot:
    """Market Intelligence output on its own -- useful for the dashboard's
    Command Center screen without running a full (slower) council debate."""
    bars = get_recent_bars(symbol)
    return build_snapshot(symbol, bars)


@app.get("/market/options/{symbol}", response_model=OptionChainSnapshot)
def market_options(symbol: str) -> OptionChainSnapshot:
    """Curated near-the-money options chain -- separate endpoint so the
    dashboard (or a quick sanity check) can inspect it without running a
    full council debate."""
    bars = get_recent_bars(symbol)
    snapshot = build_snapshot(symbol, bars)
    return get_option_chain(symbol, snapshot.price)


@app.post("/council/run/{symbol}", response_model=CouncilRunResult)
async def run_council(symbol: str, portfolio_value: float = 100_000.0, use_options: bool = True) -> CouncilRunResult:
    """
    Runs the full Bull -> Bear -> Hype -> Challenger debate chain for one
    symbol, then (new) an Options Strategist step that decides whether the
    Challenger's verdict should be expressed as an equity trade or a
    single-leg long call/put. Returns every agent's structured output plus
    the final instrument decision.

    This is what ASP.NET Core's orchestrator calls before handing the
    bundle to Risk Guardian and Chief Trader. Risk Guardian still has final
    say -- the options eligibility checks here (market_intel/options_risk.py)
    are a first pass, not a substitute for .NET's binding veto.

    portfolio_value: current paper portfolio value, used for options
    position sizing. Chief Trader/.NET should pass the real figure; this
    defaults to a placeholder for local testing.
    use_options: set false to force equity-only instrument decisions
    (e.g. for symbols you don't want options exposure on).
    """
    bars = get_recent_bars(symbol)
    snapshot = build_snapshot(symbol, bars)

    if snapshot.data_quality == "missing":
        raise HTTPException(status_code=422, detail=f"No market data available for {symbol}")

    option_chain = get_option_chain(symbol, snapshot.price) if use_options else None

    bull_out = await bull.run(snapshot)
    bear_out = await bear.run(snapshot, bull_out)
    hype_out = await hype.run(snapshot, option_chain)
    challenger_out = await challenger.run(snapshot, bull_out, bear_out, hype_out)

    instrument_decision = decide_instrument(
        challenger_output=challenger_out,
        option_chain=option_chain,
        portfolio_value=portfolio_value,
        prefer_options=use_options,
    )

    return CouncilRunResult(
        symbol=snapshot.symbol,
        snapshot=snapshot,
        option_chain=option_chain,
        bull=bull_out,
        bear=bear_out,
        hype=hype_out,
        challenger=challenger_out,
        instrument_decision=instrument_decision,
    )
