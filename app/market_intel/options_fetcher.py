"""
Pulls a curated slice of the options chain from Alpaca's market data API:
near-the-money calls and puts only, for the nearest valid expiration that
meets our minimum days-to-expiration rule. We deliberately don't pull the
full chain -- the council only needs a handful of realistic candidate
strikes, and a smaller payload keeps the LLM prompt (in options_strategist)
and the Angular payload manageable.

Same demo-safety pattern as data_fetcher.py: if the live call fails, fall
back to a cached seed snapshot so a flaky connection doesn't take down the
whole council run.
"""

import json
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from alpaca.data.historical.option import OptionHistoricalDataClient
from alpaca.data.requests import OptionChainRequest

from app.config import settings
from app.schemas.agent_output import OptionChainSnapshot, OptionContract

SEED_DIR = Path(__file__).parent / "seed_data"
SEED_DIR.mkdir(exist_ok=True)

# MVP scope knobs -- keep these conservative for a hackathon demo.
MIN_DAYS_TO_EXPIRATION = 7
MAX_DAYS_TO_EXPIRATION = 45
STRIKES_EACH_SIDE = 3  # how many strikes above/below the current price to keep


def _client() -> OptionHistoricalDataClient:
    return OptionHistoricalDataClient(settings.alpaca_api_key, settings.alpaca_secret_key)


def get_option_chain(symbol: str, current_price: float) -> OptionChainSnapshot:
    """
    Returns a curated OptionChainSnapshot: near-the-money calls and puts,
    nearest expiration inside [MIN_DAYS_TO_EXPIRATION, MAX_DAYS_TO_EXPIRATION].
    Falls back to a cached seed file on any failure.
    """
    try:
        client = _client()
        req = OptionChainRequest(underlying_symbol=symbol)
        # Bound the live Alpaca call the same way base_agent.py bounds LLM
        # calls (project doc section 13: "add timeouts and fallbacks for
        # Python/LLM calls") -- a hanging options request shouldn't stall
        # the whole council run.
        with ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(client.get_option_chain, req)
            chain = future.result(timeout=settings.market_data_timeout_seconds)
        contracts = _parse_alpaca_chain(symbol, chain)
        if not contracts:
            raise ValueError("Alpaca returned an empty options chain")
        return _curate(symbol, contracts, current_price)
    except Exception:
        return _load_seed(symbol, current_price)


def _parse_alpaca_chain(symbol: str, chain: dict) -> list[OptionContract]:
    contracts: list[OptionContract] = []
    today = date.today()
    for occ_symbol, data in chain.items():
        try:
            details = data.get("details") if isinstance(data, dict) else None
            quote = data.get("latest_quote") if isinstance(data, dict) else None
            trade = data.get("latest_trade") if isinstance(data, dict) else None
            greeks = data.get("greeks") if isinstance(data, dict) else None

            # OCC symbol format: {SYMBOL}{YYMMDD}{C|P}{STRIKE}. The type char
            # sits right after the 6-digit date, so index it directly rather
            # than checking "C" is anywhere in the date+type slice.
            contract_type = "CALL" if occ_symbol[len(symbol) + 6] == "C" else "PUT"
            strike = float(getattr(details, "strike_price", 0) or 0)
            expiration = str(getattr(details, "expiration_date", ""))
            if not strike or not expiration:
                continue

            exp_date = datetime.strptime(expiration, "%Y-%m-%d").date()
            dte = (exp_date - today).days

            contracts.append(
                OptionContract(
                    symbol=occ_symbol,
                    underlying=symbol,
                    contract_type=contract_type,
                    strike=strike,
                    expiration=expiration,
                    bid=float(getattr(quote, "bid_price", 0) or 0),
                    ask=float(getattr(quote, "ask_price", 0) or 0),
                    last_price=float(getattr(trade, "price", 0)) if trade else None,
                    open_interest=int(getattr(details, "open_interest", 0) or 0),
                    implied_volatility=float(getattr(greeks, "implied_volatility", 0)) if greeks else None,
                    days_to_expiration=dte,
                )
            )
        except Exception:
            continue  # skip malformed individual contracts rather than failing the whole chain
    return contracts


def _curate(symbol: str, contracts: list[OptionContract], current_price: float) -> OptionChainSnapshot:
    eligible = [
        c for c in contracts
        if MIN_DAYS_TO_EXPIRATION <= c.days_to_expiration <= MAX_DAYS_TO_EXPIRATION
    ]
    if not eligible:
        eligible = contracts  # fall back to whatever we have rather than returning nothing

    # Pick the nearest eligible expiration, then keep strikes closest to ATM.
    nearest_expiration = min(eligible, key=lambda c: c.days_to_expiration).expiration
    same_exp = [c for c in eligible if c.expiration == nearest_expiration]

    calls = sorted(
        [c for c in same_exp if c.contract_type == "CALL"],
        key=lambda c: abs(c.strike - current_price),
    )[:STRIKES_EACH_SIDE * 2]
    puts = sorted(
        [c for c in same_exp if c.contract_type == "PUT"],
        key=lambda c: abs(c.strike - current_price),
    )[:STRIKES_EACH_SIDE * 2]

    return OptionChainSnapshot(
        underlying=symbol.upper(),
        as_of=datetime.now(timezone.utc),
        calls=calls,
        puts=puts,
        data_quality="ok",
    )


def _load_seed(symbol: str, current_price: float) -> OptionChainSnapshot:
    path = SEED_DIR / f"{symbol.upper()}_options.json"
    if not path.exists():
        return OptionChainSnapshot(
            underlying=symbol.upper(),
            as_of=datetime.now(timezone.utc),
            calls=[],
            puts=[],
            data_quality="missing",
        )
    raw = json.loads(path.read_text())
    contracts = [OptionContract(**c) for c in raw]
    snapshot = _curate(symbol, contracts, current_price)
    snapshot.data_quality = "stale"  # seed data is a fallback, always flag it as such
    return snapshot


def save_seed_snapshot(symbol: str, current_price: float) -> Path:
    """
    Run manually ahead of the demo, same idea as data_fetcher.save_seed_snapshot:
    freezes a known-good options chain so a live-API hiccup doesn't take
    down the demo.
    """
    client = _client()
    req = OptionChainRequest(underlying_symbol=symbol)
    chain = client.get_option_chain(req)
    contracts = _parse_alpaca_chain(symbol, chain)
    path = SEED_DIR / f"{symbol.upper()}_options.json"
    path.write_text(json.dumps([c.model_dump() for c in contracts], indent=2))
    return path
