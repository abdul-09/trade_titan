"""
Shared contracts. These are the schemas everything else in the service
revolves around:

- MarketSnapshot: the single source of truth about a symbol that all four
  agents reason over. Built once per council run by market_intel/normalizer.py.
- AgentOutput: the structured shape every agent (Bull/Bear/Hype/Challenger)
  must return. .NET and Angular both depend on this exact shape, so treat it
  as an API contract, not an implementation detail.
- OptionContract / OptionChainSnapshot: options-chain data pulled alongside
  the equity snapshot, added for the options-trading requirement.
- InstrumentDecision: the NEW small step added after the council debate.
  Bull/Bear/Hype/Challenger are unchanged -- they still only argue direction
  and confidence on the underlying stock. This model is where that verdict
  gets translated into "buy the stock" vs "buy a call/put option", per the
  team's decision to keep options as an addition to the existing council
  rather than a separate system.

If you change any of these, tell your .NET dev — Angular's council and
trade-detail cards render directly off these fields.
"""

from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field


class Indicator(BaseModel):
    name: str
    value: float
    interpretation: Optional[str] = None


class MarketSnapshot(BaseModel):
    symbol: str
    as_of: datetime
    price: float
    prev_close: float
    change_pct: float
    volume: float
    avg_volume_20d: float
    volume_ratio: float  # volume / avg_volume_20d
    volatility_20d: float  # annualized stdev of daily returns
    indicators: list[Indicator] = Field(default_factory=list)
    news_headlines: list[str] = Field(default_factory=list)
    data_quality: Literal["ok", "stale", "missing"] = "ok"


class AgentOutput(BaseModel):
    """
    The contract in the project doc, section 5. Every agent (Bull, Bear,
    Hype, Challenger) must return exactly this shape. base_agent.py enforces
    it by validating the LLM's JSON response against this model before it
    ever leaves the service.
    """

    agent: str  # e.g. "bull", "bear", "hype", "challenger"
    decision: Literal["BUY", "SELL", "HOLD", "NO_TRADE"]
    confidence: int = Field(ge=0, le=100)
    thesis: str
    evidence: list[str] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)
    invalidators: list[str] = Field(default_factory=list)
    questions_for_other_agents: list[str] = Field(default_factory=list)
    is_fallback: bool = False  # true if LLM call failed and this is the deterministic fallback


class OptionContract(BaseModel):
    """One tradeable options contract, as pulled from Alpaca's options chain."""

    symbol: str  # OCC-style option symbol, e.g. "AAPL260116C00190000"
    underlying: str  # e.g. "AAPL"
    contract_type: Literal["CALL", "PUT"]
    strike: float
    expiration: str  # "YYYY-MM-DD"
    bid: float
    ask: float
    last_price: Optional[float] = None
    open_interest: int = 0
    implied_volatility: Optional[float] = None
    days_to_expiration: int = 0

    @property
    def mid_price(self) -> float:
        if self.bid and self.ask:
            return round((self.bid + self.ask) / 2, 4)
        return self.last_price or 0.0

    @property
    def spread_pct(self) -> float:
        """Bid-ask spread as a % of mid price. Wide spread = poor liquidity."""
        mid = self.mid_price
        if not mid:
            return 0.0
        return round(((self.ask - self.bid) / mid) * 100, 2)


class OptionChainSnapshot(BaseModel):
    """
    Options-chain context for a symbol, built alongside MarketSnapshot.
    Kept as a small, curated slice (near-the-money contracts only) rather
    than the full chain -- the council doesn't need every strike, and a
    smaller payload is easier for both the LLM prompt and Angular to handle.
    """

    underlying: str
    as_of: datetime
    calls: list[OptionContract] = Field(default_factory=list)
    puts: list[OptionContract] = Field(default_factory=list)
    data_quality: Literal["ok", "stale", "missing"] = "ok"


class OptionLegDetails(BaseModel):
    """Populated only when InstrumentDecision.instrument == 'OPTION'."""

    contract_type: Literal["CALL", "PUT"]
    contract_symbol: str
    strike: float
    expiration: str
    contracts: int
    estimated_premium_per_contract: float
    estimated_total_premium: float
    max_loss: float  # defined-risk (long options only): equals total premium
    breakeven_price: float
    days_to_expiration: int


class InstrumentDecision(BaseModel):
    """
    The new step in the flow: takes the Challenger's verdict and picks HOW
    to express it -- buy/sell the stock directly, or buy a single-leg long
    call/put. This is deliberately simple rule-based logic, not another LLM
    debate round; the council already did the arguing.

    MVP scope: single-leg long calls/puts only (defined risk = premium
    paid). No naked options, no multi-leg spreads -- those are stretch
    goals, not required for the hackathon submission.
    """

    symbol: str
    instrument: Literal["EQUITY", "OPTION"]
    action: Literal["BUY", "SELL", "HOLD", "NO_TRADE"]
    rationale: str
    option_details: Optional[OptionLegDetails] = None
    rejected_reason: Optional[str] = None  # set when a valid option existed but was rejected on liquidity/risk grounds


class CouncilRunResult(BaseModel):
    """Full output of one debate round, this is what the /council/run endpoint returns."""

    symbol: str
    snapshot: MarketSnapshot
    option_chain: Optional[OptionChainSnapshot] = None
    bull: AgentOutput
    bear: AgentOutput
    hype: AgentOutput
    challenger: AgentOutput
    instrument_decision: Optional[InstrumentDecision] = None
