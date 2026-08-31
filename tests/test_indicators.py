import pandas as pd
import pytest

from app.market_intel import indicators as ind
from app.market_intel.normalizer import build_snapshot


@pytest.fixture
def sample_bars():
    dates = pd.date_range(end=pd.Timestamp.utcnow().normalize(), periods=40, freq="D")
    closes = pd.Series([100 + i * 0.5 for i in range(40)], index=dates)
    volumes = pd.Series([1_000_000] * 39 + [3_500_000], index=dates)  # spike on last day
    df = pd.DataFrame(
        {
            "open": closes - 0.2,
            "high": closes + 0.5,
            "low": closes - 0.5,
            "close": closes,
            "volume": volumes,
        }
    )
    return df


def test_rsi_in_range(sample_bars):
    value = ind.rsi(sample_bars["close"])
    assert 0 <= value <= 100


def test_volume_ratio_detects_spike(sample_bars):
    ratio = ind.volume_ratio(sample_bars["volume"])
    assert ratio > 2.0  # last-day spike should be well above the 20d average


def test_build_snapshot_ok_quality(sample_bars):
    snap = build_snapshot("TEST", sample_bars)
    assert snap.symbol == "TEST"
    assert snap.data_quality == "ok"
    assert snap.price == pytest.approx(sample_bars["close"].iloc[-1])


def test_build_snapshot_missing_data():
    empty = pd.DataFrame(columns=["open", "high", "low", "close", "volume"])
    snap = build_snapshot("EMPTY", empty)
    assert snap.data_quality == "missing"
