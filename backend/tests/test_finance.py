from datetime import date, timedelta

import numpy as np
import pytest

from app.analytics import backtest, drawdown, indicators, ml_analysis, risk_summary, sentiment
from app.market import simulated_history


def bars():
    return simulated_history("RELIANCE", date(2025, 6, 30), 365)


def test_deterministic_and_valid_prices():
    first = simulated_history("BTC", date(2025, 6, 30), 90)
    assert first == simulated_history("BTC", date(2025, 6, 30), 90)
    assert len(first) == 90
    assert all(row["high"] >= max(row["open"], row["close"]) and row["low"] <= min(row["open"], row["close"]) for row in first)


def test_indicators_and_volume():
    candles = bars()
    value = indicators(candles)
    assert value["sma"][18] is None
    assert value["sma"][19] == pytest.approx(np.mean([row["close"] for row in candles[:20]]), abs=.000001)
    assert value["atr"][-1] > 0
    assert 0 <= value["rsi"][-1] <= 100
    assert value["vwap"][-1] > 0
    assert all(row is None for row in indicators([{**bar, "volume": None} for bar in candles])["vwap"])


def test_rsi_flat_and_drawdown():
    values = [{"time": (date(2024, 1, 1) + timedelta(days=i)).isoformat(), "open": 10, "high": 10, "low": 10, "close": 10, "volume": None} for i in range(45)]
    assert indicators(values)["rsi"][-1] == 50
    assert drawdown([100, 120, 90, 110]) == pytest.approx(-.25)


@pytest.mark.parametrize("strategy", ["sma", "rsi", "macd", "bollinger"])
def test_backtest_next_bar_and_benchmark(strategy):
    candles = bars()
    result = backtest(candles, strategy, 100000, 10, 5)
    dates = [row["time"] for row in candles]
    for trade in result["trades"]:
        assert dates.index(trade["time"]) - dates.index(trade["signal_time"]) == 1
        assert trade["fee"] > 0
    assert len(result["equity"]) == len(candles)
    assert result["benchmark_return"] == pytest.approx(candles[-1]["close"] / candles[0]["close"] - 1)
    assert result["max_drawdown"] <= 0


def test_backtest_prefix_independent_of_future():
    candles = bars()
    beginning = backtest(candles[:100], "sma", 100000, 10, 5)
    full = backtest(candles, "sma", 100000, 10, 5)
    assert beginning["trades"] == [trade for trade in full["trades"] if trade["time"] <= candles[99]["time"]]
    assert beginning["equity"] == full["equity"][:100]


def test_model_holdout_and_baseline():
    result = ml_analysis(bars())
    assert result["train_through"] < result["test_through"]
    assert result["rmse"] >= result["mae"] >= 0
    assert result["baseline_rmse"] >= result["baseline_mae"] >= 0
    assert result["forecast"] > 0
    assert sum(result["features"].values()) == pytest.approx(1)
    assert 0 <= result["accuracy"] <= 1


def test_risk_and_sentiment():
    portfolio = {"performance": [{"value": 100000 - 350 * i} for i in range(30)],
                 "equity": "89850", "invested": "60000", "holdings": [{"symbol": "TCS", "value": "60000"}], "effective_holdings": 1}
    result = risk_summary(portfolio)
    assert result["var_95"] > 0
    assert result["max_drawdown"] < 0
    assert result["warnings"]
    assert sentiment("A strong rally and record gains")["label"] == "positive"
    assert sentiment("Shares slump after losses")["label"] == "negative"
    assert sentiment("Results due Tuesday")["label"] == "neutral"
