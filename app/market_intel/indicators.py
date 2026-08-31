"""
A small, deliberately non-exhaustive set of indicators. The project doc
warns against over-building here — four or five solid signals that the
Bull/Bear agents can cite as concrete evidence beat fifteen shallow ones
for a demo.
"""

import numpy as np
import pandas as pd


def rsi(closes: pd.Series, period: int = 14) -> float:
    delta = closes.diff().dropna()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)
    avg_gain = gain.rolling(period).mean().iloc[-1]
    avg_loss = loss.rolling(period).mean().iloc[-1]
    if avg_loss == 0:
        return 100.0
    rs = avg_gain / avg_loss
    return round(100 - (100 / (1 + rs)), 2)


def sma(closes: pd.Series, period: int) -> float:
    return round(closes.rolling(period).mean().iloc[-1], 2)


def volatility_20d(closes: pd.Series) -> float:
    """Annualized stdev of daily log returns over the trailing 20 sessions."""
    log_returns = np.log(closes / closes.shift(1)).dropna()
    window = log_returns.tail(20)
    if len(window) < 2:
        return 0.0
    return round(float(window.std() * np.sqrt(252)), 4)


def volume_ratio(volumes: pd.Series, period: int = 20) -> float:
    """Today's volume vs the trailing average. >1.5-2x is a common hype flag."""
    avg = volumes.rolling(period).mean().iloc[-1]
    if avg == 0 or pd.isna(avg):
        return 1.0
    return round(float(volumes.iloc[-1] / avg), 2)


def macd_signal(closes: pd.Series) -> tuple[float, float]:
    ema12 = closes.ewm(span=12, adjust=False).mean()
    ema26 = closes.ewm(span=26, adjust=False).mean()
    macd_line = ema12 - ema26
    signal_line = macd_line.ewm(span=9, adjust=False).mean()
    return round(float(macd_line.iloc[-1]), 4), round(float(signal_line.iloc[-1]), 4)
