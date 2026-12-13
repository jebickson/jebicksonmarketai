from math import sqrt

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest, RandomForestClassifier
from sklearn.linear_model import LinearRegression
from sklearn.metrics import accuracy_score, mean_absolute_error, mean_squared_error

from .errors import ApiError


def frame(candles):
    if not candles:
        raise ApiError(422, "missing_history", "No sessions are available in this date range.")
    return pd.DataFrame(candles).sort_values("time").reset_index(drop=True)


def studies(data):
    close = data.close
    change = close.diff()
    gain = change.clip(lower=0).ewm(alpha=1 / 14, adjust=False, min_periods=14).mean()
    loss = -change.clip(upper=0).ewm(alpha=1 / 14, adjust=False, min_periods=14).mean()
    rsi = (100 - 100 / (1 + gain / loss)).mask(gain.eq(0) & loss.eq(0), 50)
    sma = close.rolling(20).mean()
    bands = close.rolling(20).std(ddof=0) * 2
    macd = close.ewm(span=12, adjust=False, min_periods=12).mean() - close.ewm(span=26, adjust=False, min_periods=26).mean()
    prior = close.shift()
    true_range = pd.concat([data.high - data.low, (data.high - prior).abs(), (data.low - prior).abs()], axis=1).max(axis=1)
    volume = pd.to_numeric(data.volume, errors="coerce")
    typical = (data.high + data.low + close) / 3
    vwap = (typical * volume).cumsum() / volume.cumsum().where(volume.cumsum() > 0)
    return pd.DataFrame({"sma": sma, "ema": close.ewm(span=20, adjust=False, min_periods=20).mean(),
                         "rsi": rsi, "macd": macd, "macd_signal": macd.ewm(span=9, adjust=False, min_periods=9).mean(),
                         "bollinger_upper": sma + bands, "bollinger_lower": sma - bands,
                         "atr": true_range.ewm(alpha=1 / 14, adjust=False, min_periods=14).mean(),
                         "vwap": vwap, "support": data.low.rolling(20).min(), "resistance": data.high.rolling(20).max()})


def indicators(candles):
    data = frame(candles)
    values = studies(data)
    return {"time": data.time.tolist(), **{key: [round(float(value), 6) if pd.notna(value) and np.isfinite(value) else None
                                               for value in values[key]] for key in values}}


def signals(data, strategy):
    close = data.close
    values = studies(data)
    if strategy == "sma":
        fast = close.rolling(10).mean()
        slow = values.sma
        return fast.gt(slow), fast.lt(slow)
    if strategy == "rsi":
        return values.rsi.lt(30), values.rsi.gt(70)
    if strategy == "macd":
        return values.macd.gt(values.macd_signal), values.macd.lt(values.macd_signal)
    if strategy == "bollinger":
        return close.lt(values.bollinger_lower), close.gt(values.sma)
    raise ApiError(422, "invalid_strategy", "Choose SMA, RSI, MACD or Bollinger Bands.")


def drawdown(values):
    series = np.asarray(values, dtype=float)
    if not len(series) or max(series) <= 0:
        return 0.0
    return float(np.min(series / np.maximum.accumulate(series) - 1))


def annualized_sharpe(returns, periods):
    if len(returns) < 2 or np.std(returns, ddof=1) < 1e-10:
        return None
    return float(np.mean(returns) / np.std(returns, ddof=1) * sqrt(periods))


def backtest(candles, strategy, capital, fee_bps, slip_bps, periods=252):
    data = frame(candles)
    if len(data) < 40:
        raise ApiError(422, "insufficient_history", "Backtests require at least 40 available bars.")
    enter, exit_signal = signals(data, strategy)
    fee = fee_bps / 10_000
    slip = slip_bps / 10_000
    cash, quantity = capital, 0.0
    trades, equity, closed = [], [], []
    for index, row in enumerate(data.itertuples()):
        if index and quantity == 0 and enter.iloc[index - 1]:
            price = row.open * (1 + slip)
            quantity = cash / (price * (1 + fee))
            fees = quantity * price * fee
            entry_value = cash
            cash = 0.0
            trades.append({"time": row.time, "side": "buy", "price": price, "quantity": quantity,
                           "fee": fees, "signal_time": data.time.iloc[index - 1]})
        elif index and quantity and exit_signal.iloc[index - 1]:
            price = row.open * (1 - slip)
            fees = quantity * price * fee
            cash = quantity * price - fees
            closed.append(cash > entry_value)
            trades.append({"time": row.time, "side": "sell", "price": price, "quantity": quantity,
                           "fee": fees, "signal_time": data.time.iloc[index - 1]})
            quantity = 0.0
        equity.append({"time": row.time, "value": cash + quantity * row.close,
                       "benchmark": capital * row.close / data.close.iloc[0]})
    values = np.array([row["value"] for row in equity])
    returns = values[1:] / values[:-1] - 1
    return {"equity": equity, "trades": trades, "total_return": float(values[-1] / capital - 1),
            "benchmark_return": float(data.close.iloc[-1] / data.close.iloc[0] - 1),
            "max_drawdown": drawdown(values), "sharpe": annualized_sharpe(returns, periods),
            "win_rate": sum(closed) / len(closed) if closed else None, "closed_trades": len(closed),
            "open_position": quantity > 0, "final_equity": float(values[-1]),
            "method": "Long-only, fractional position. Signal at bar close, fill at the next open. Open positions are marked at the final close. Benchmark is passive from first close, before fees.",
            "limitations": "Daily bars do not model liquidity, corporate actions, taxes or intraday fills. Historical performance does not guarantee future results."}


def ml_analysis(candles, periods=252):
    data = frame(candles)
    if len(data) < 75:
        raise ApiError(422, "insufficient_history", "Model evaluation requires at least 75 available bars.")
    close = data.close
    ret = close.pct_change()
    features = pd.DataFrame({"return_1d": ret, "return_5d": close.pct_change(5),
                             "ma_gap": close / close.rolling(10).mean() - 1,
                             "volatility": ret.rolling(10).std(), "range": (data.high - data.low) / close})
    valid = features.dropna()
    labeled = valid.iloc[:-1]
    split = int(len(labeled) * .75)
    train, test = labeled.iloc[:split], labeled.iloc[split:]
    next_return = ret.shift(-1)
    baseline = close.loc[test.index].to_numpy()
    actual = close.shift(-1).loc[test.index].to_numpy()
    regression = LinearRegression().fit(train, next_return.loc[train.index])
    predictions = baseline * (1 + regression.predict(test))
    mae = float(mean_absolute_error(actual, predictions))
    rmse = float(sqrt(mean_squared_error(actual, predictions)))
    base_mae = float(mean_absolute_error(actual, baseline))
    base_rmse = float(sqrt(mean_squared_error(actual, baseline)))
    direction = (next_return > 0).astype(int)
    forest = RandomForestClassifier(n_estimators=100, max_depth=5, min_samples_leaf=4, random_state=31)
    forest.fit(train, direction.loc[train.index])
    accuracy = accuracy_score(direction.loc[test.index], forest.predict(test))
    majority = int(direction.loc[train.index].mean() >= .5)
    last = valid.iloc[[-1]]
    anomaly = IsolationForest(n_estimators=80, contamination=.05, random_state=31).fit(train)
    next_vol_model = LinearRegression().fit(train, features.volatility.shift(-1).loc[train.index])
    next_vol = max(0.0, float(next_vol_model.predict(last)[0])) * sqrt(periods)
    test_vol = next_vol_model.predict(test).clip(0) * sqrt(periods)
    actual_vol = features.volatility.shift(-1).loc[test.index].to_numpy() * sqrt(periods)
    estimated = float(close.iloc[-1] * (1 + regression.predict(last)[0]))
    return {"latest_close": float(close.iloc[-1]), "forecast": estimated, "baseline": float(close.iloc[-1]),
            "mae": mae, "rmse": rmse, "baseline_mae": base_mae, "baseline_rmse": base_rmse,
            "direction": "Up" if forest.predict(last)[0] else "Flat or down", "accuracy": float(accuracy),
            "direction_baseline": float(accuracy_score(direction.loc[test.index], np.full(len(test), majority))),
            "anomaly": bool(anomaly.predict(last)[0] == -1), "anomaly_score": float(anomaly.decision_function(last)[0]),
            "volatility": next_vol, "volatility_mae": float(mean_absolute_error(actual_vol, test_vol)),
            "features": {key: float(value) for key, value in zip(features.columns, forest.feature_importances_)},
            "linear_coefficients": {key: float(value) for key, value in zip(features.columns, regression.coef_)},
            "train_samples": len(train), "test_samples": len(test), "train_through": data.time.iloc[train.index[-1] + 1],
            "test_through": data.time.iloc[test.index[-1] + 1], "forecast_date_basis": data.time.iloc[-1],
            "limitations": "Experimental next-bar estimates. The last 25% of labeled bars is a chronological holdout. A current-close forecast and training-majority direction serve as baselines. Feature importance is associative. No calibrated prediction interval is available."}


def risk_summary(portfolio):
    values = np.array([item["value"] for item in portfolio["performance"]])
    returns = values[1:] / values[:-1] - 1
    volatility = float(np.std(returns, ddof=1) * sqrt(365)) if len(returns) > 1 else 0.0
    draw = drawdown(values)
    equity = float(portfolio["equity"])
    var = max(0.0, -float(np.quantile(returns, .05)) * equity) if len(returns) >= 20 else None
    invested = float(portfolio["invested"])
    weights = [{"name": row["symbol"], "value": float(row["value"]) / equity} for row in portfolio["holdings"]] if equity else []
    concentration = max((row["value"] for row in weights), default=0)
    score = min(100, round(40 * min(volatility / .35, 1) + 35 * min(concentration / .6, 1) + 25 * min(-draw / .2, 1)))
    warnings = []
    if concentration >= .25:
        warnings.append("One position accounts for at least 25% of portfolio equity.")
    if invested and portfolio["effective_holdings"] < 3:
        warnings.append("The invested portion has fewer than three effective holdings.")
    return {"volatility": volatility, "max_drawdown": draw, "var_95": var, "observations": len(returns),
            "concentration": concentration, "effective_holdings": portfolio["effective_holdings"], "score": score,
            "classification": "High" if score >= 60 else "Moderate" if score >= 30 else "Low", "weights": weights,
            "warnings": warnings, "method": "Score weights annualized calendar-day volatility at 40%, largest equity weight at 35%, and drawdown at 25%. Historical 95% VaR uses the observed 5th percentile. The path includes simulated marks and an intentionally short window."}


LEXICON = {"gain": 1, "gains": 1, "rise": 1, "rises": 1, "beat": 1, "growth": 1, "surge": 2, "record": 1, "rally": 2,
           "loss": -1, "losses": -1, "fall": -1, "falls": -1, "miss": -1, "decline": -1, "slump": -2, "cuts": -1, "selloff": -2}


def sentiment(text):
    import re
    words = re.findall(r"[a-z]+", text.lower())
    contributions = [word for word in words if word in LEXICON]
    score = sum(LEXICON[word] for word in contributions)
    return {"label": "positive" if score > 0 else "negative" if score < 0 else "neutral", "score": score,
            "matched_terms": contributions, "method": "Finance headline lexicon. Context, negation and sarcasm can change meaning."}


CONCEPTS = {
    "drawdown": "Drawdown measures the percentage decline from a previous equity peak. Maximum drawdown is the deepest such decline in the observed period.",
    "sharpe": "The Sharpe ratio divides average excess return by return volatility and annualizes the result. This backtester assumes a zero risk-free rate.",
    "rsi": "RSI summarizes recent gains relative to recent losses on a 0–100 scale. An extreme reading can persist through a trend.",
    "vwap": "VWAP weights price by traded volume. The displayed calculation uses typical price across the selected bars and requires valid volume.",
    "var": "Value at Risk estimates a loss threshold for a chosen horizon and confidence level. Losses can exceed VaR. This workspace uses the fifth percentile of observed daily returns.",
    "allocation": "Asset allocation is the share of equity attributed to each holding or to cash. Weights move with marked prices and trades.",
    "slippage": "Slippage is the difference between the reference price and the execution price. The paper engine applies configurable basis points, bounded by a limit price when one applies.",
    "pnl": "Realized P&L records returns on sold quantities after costs. Unrealized P&L compares open holdings with their cost basis.",
    "limit": "A buy limit caps the execution price and a sell limit sets a minimum execution price. A limit order may remain pending.",
    "volatility": "Volatility measures return dispersion over a period. Annualization scales the standard deviation by the square root of the number of periods in a year.",
}


def explain(question):
    matches = [value for key, value in CONCEPTS.items() if key in question.lower()]
    return {"answer": " ".join(matches) if matches else "I can explain drawdown, Sharpe ratio, RSI, VWAP, VaR, allocation, slippage, P&L, limit orders and volatility. Choose a term or ask about one of these measurements.",
            "method": "Curated financial concept assistant"}
