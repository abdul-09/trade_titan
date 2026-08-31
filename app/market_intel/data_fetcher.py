"""
Pulls raw bars from Alpaca's market data API. Kept deliberately separate
from indicators.py / normalizer.py so the rest of the service doesn't care
where the data came from.

Demo-safety note (see project doc section 13, "Reliability & Demo
Protection"): if the Alpaca call fails or is slow, get_recent_bars falls
back to a cached CSV snapshot so the council can still run during the demo.
Seed that cache ahead of time with save_seed_snapshot().
"""

from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd
from alpaca.data.historical import StockHistoricalDataClient
from alpaca.data.requests import StockBarsRequest
from alpaca.data.timeframe import TimeFrame

from app.config import settings

SEED_DIR = Path(__file__).parent / "seed_data"
SEED_DIR.mkdir(exist_ok=True)


def _client() -> StockHistoricalDataClient:
    return StockHistoricalDataClient(settings.alpaca_api_key, settings.alpaca_secret_key)


def get_recent_bars(symbol: str, lookback_days: int = 30) -> pd.DataFrame:
    """
    Returns a DataFrame of daily bars indexed by timestamp with columns:
    open, high, low, close, volume.

    Falls back to a cached seed CSV (data_quality gets flagged downstream
    in normalizer.py) if the live call fails, so a flaky connection during
    the demo doesn't take down the whole council.
    """
    try:
        client = _client()
        req = StockBarsRequest(
            symbol_or_symbols=symbol,
            timeframe=TimeFrame.Day,
            start=datetime.utcnow() - timedelta(days=lookback_days),
        )
        bars = client.get_stock_bars(req).df
        if bars.empty:
            raise ValueError("Alpaca returned no bars")
        # alpaca-py returns a multi-index (symbol, timestamp) frame
        if isinstance(bars.index, pd.MultiIndex):
            bars = bars.xs(symbol, level=0)
        return bars[["open", "high", "low", "close", "volume"]]
    except Exception:
        return _load_seed(symbol)


def _load_seed(symbol: str) -> pd.DataFrame:
    path = SEED_DIR / f"{symbol.upper()}.csv"
    if not path.exists():
        raise FileNotFoundError(
            f"No live data and no seed snapshot for {symbol}. "
            f"Run save_seed_snapshot('{symbol}') ahead of the demo."
        )
    df = pd.read_csv(path, index_col=0, parse_dates=True)
    return df


def save_seed_snapshot(symbol: str, lookback_days: int = 30) -> Path:
    """
    Run this manually a day before the demo (or add to a setup script) to
    freeze a known-good dataset per project doc section 13: 'Cache or seed
    a known-good market scenario for the demo.'
    """
    client = _client()
    req = StockBarsRequest(
        symbol_or_symbols=symbol,
        timeframe=TimeFrame.Day,
        start=datetime.utcnow() - timedelta(days=lookback_days),
    )
    bars = client.get_stock_bars(req).df
    if isinstance(bars.index, pd.MultiIndex):
        bars = bars.xs(symbol, level=0)
    path = SEED_DIR / f"{symbol.upper()}.csv"
    bars[["open", "high", "low", "close", "volume"]].to_csv(path)
    return path
