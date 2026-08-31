"""
Turns raw Alpaca bars into the single MarketSnapshot object that every
agent downstream reasons over. This is the "one shared set of facts" the
project doc emphasizes -- Bull, Bear, Hype and Challenger should all be
arguing about the same numbers, not independently fetched ones.
"""

from datetime import datetime, timezone

import pandas as pd

from app.market_intel import indicators as ind
from app.schemas.agent_output import Indicator, MarketSnapshot


def build_snapshot(symbol: str, bars: pd.DataFrame, news_headlines: list[str] | None = None) -> MarketSnapshot:
    if bars is None or bars.empty or len(bars) < 5:
        return MarketSnapshot(
            symbol=symbol,
            as_of=datetime.now(timezone.utc),
            price=0,
            prev_close=0,
            change_pct=0,
            volume=0,
            avg_volume_20d=0,
            volume_ratio=1.0,
            volatility_20d=0.0,
            indicators=[],
            news_headlines=news_headlines or [],
            data_quality="missing",
        )

    closes = bars["close"]
    volumes = bars["volume"]

    price = float(closes.iloc[-1])
    prev_close = float(closes.iloc[-2])
    change_pct = round(((price - prev_close) / prev_close) * 100, 2) if prev_close else 0.0

    avg_volume_20d = float(volumes.rolling(20).mean().iloc[-1]) if len(volumes) >= 20 else float(volumes.mean())
    vol_ratio = ind.volume_ratio(volumes)
    volatility = ind.volatility_20d(closes)

    macd_line, macd_sig = ind.macd_signal(closes) if len(closes) >= 26 else (0.0, 0.0)

    computed_indicators = [
        Indicator(name="RSI_14", value=ind.rsi(closes) if len(closes) >= 15 else 50.0,
                  interpretation=_interpret_rsi(ind.rsi(closes) if len(closes) >= 15 else 50.0)),
        Indicator(name="SMA_20", value=ind.sma(closes, 20) if len(closes) >= 20 else price),
        Indicator(name="MACD", value=macd_line),
        Indicator(name="MACD_signal", value=macd_sig),
    ]

    # Flag stale data: if the most recent bar is more than 4 days old
    # (accounts for a weekend), treat this snapshot as untrustworthy so
    # Risk Guardian can veto on it.
    latest_ts = bars.index[-1]
    if hasattr(latest_ts, "to_pydatetime"):
        latest_ts = latest_ts.to_pydatetime()
    if latest_ts.tzinfo is None:
        latest_ts = latest_ts.replace(tzinfo=timezone.utc)
    age_days = (datetime.now(timezone.utc) - latest_ts).days
    data_quality = "stale" if age_days > 4 else "ok"

    return MarketSnapshot(
        symbol=symbol.upper(),
        as_of=datetime.now(timezone.utc),
        price=price,
        prev_close=prev_close,
        change_pct=change_pct,
        volume=float(volumes.iloc[-1]),
        avg_volume_20d=avg_volume_20d,
        volume_ratio=vol_ratio,
        volatility_20d=volatility,
        indicators=computed_indicators,
        news_headlines=news_headlines or [],
        data_quality=data_quality,
    )


def _interpret_rsi(value: float) -> str:
    if value >= 70:
        return "overbought"
    if value <= 30:
        return "oversold"
    return "neutral"
