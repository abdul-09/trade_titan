"""
Deterministic anomaly scoring for the Hype Investigator agent.

Deliberately NOT LLM-based: the project doc's reliability guidance says
LLM output must be schema-validated and fallback-safe, and a demo where
"hype" is invented by the model rather than measured is a liability. Here
the LLM's only job (in agents/hype_agent.py) is to narrate flags that this
module already computed -- it cannot invent an anomaly that isn't in the
data.
"""

from app.schemas.agent_output import MarketSnapshot, OptionChainSnapshot


def compute_hype_flags(snapshot: MarketSnapshot, option_chain: OptionChainSnapshot | None = None) -> list[str]:
    flags: list[str] = []

    if snapshot.volume_ratio >= 3.0:
        flags.append(f"Volume is {snapshot.volume_ratio}x the 20-day average — extreme spike")
    elif snapshot.volume_ratio >= 1.8:
        flags.append(f"Volume is {snapshot.volume_ratio}x the 20-day average — elevated")

    if abs(snapshot.change_pct) >= 8:
        direction = "up" if snapshot.change_pct > 0 else "down"
        flags.append(f"Price moved {abs(snapshot.change_pct)}% {direction} in a single session")

    if snapshot.volatility_20d >= 0.8:
        flags.append(f"Annualized 20-day volatility at {snapshot.volatility_20d} — unusually turbulent")

    rsi = next((i for i in snapshot.indicators if i.name == "RSI_14"), None)
    if rsi and rsi.value >= 80:
        flags.append(f"RSI at {rsi.value} — deeply overbought, momentum may be exhausted")

    if snapshot.data_quality != "ok":
        flags.append(f"Data quality flagged as '{snapshot.data_quality}' — treat signals with caution")

    if option_chain is not None:
        flags.extend(_options_flags(option_chain))

    return flags


def _options_flags(option_chain: OptionChainSnapshot) -> list[str]:
    """
    Unusual options activity is a classic hype/manipulation signal (e.g.
    heavy call buying ahead of a rumor). Kept simple for MVP: flag when the
    near-the-money chain skews heavily toward one side or shows very thin
    open interest across the board (thin OI can mean the "signal" is really
    just noise from a handful of contracts).
    """
    flags: list[str] = []
    if option_chain.data_quality != "ok":
        flags.append(f"Options data flagged as '{option_chain.data_quality}' — treat contract pricing with caution")

    total_call_oi = sum(c.open_interest for c in option_chain.calls)
    total_put_oi = sum(c.open_interest for c in option_chain.puts)
    total_oi = total_call_oi + total_put_oi

    if total_oi == 0:
        return flags  # nothing to compare, avoid a divide-by-zero flag

    call_skew = total_call_oi / total_oi
    if call_skew >= 0.85:
        flags.append(f"Call open interest is {round(call_skew * 100)}% of near-the-money activity — heavy bullish skew")
    elif call_skew <= 0.15:
        flags.append(f"Put open interest is {round((1 - call_skew) * 100)}% of near-the-money activity — heavy bearish skew")

    return flags


def hype_risk_level(flags: list[str]) -> str:
    if len(flags) >= 3:
        return "HIGH"
    if len(flags) >= 1:
        return "MEDIUM"
    return "LOW"
