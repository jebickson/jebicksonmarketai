from datetime import date, datetime, timedelta, timezone

import httpx

from app.config import Settings
from app.market import Market


def with_transport(handler, **keys):
    market = Market(Settings(_env_file=None, app_env="test", **keys))
    market.http.close()
    market.http = httpx.Client(transport=httpx.MockTransport(handler))
    return market


def test_finnhub_quote_caching_entitlement_and_fundamentals():
    paths = []
    def handler(request):
        paths.append(request.url.path)
        assert request.headers["X-Finnhub-Token"] == "test-fixture"
        assert request.url.params["symbol"] == "AAPL"
        if request.url.path.endswith("/quote"):
            return httpx.Response(200, json={"c": 201.25, "dp": 1.1, "t": int(datetime.now(timezone.utc).timestamp())})
        return httpx.Response(200, json={"metric": {"marketCapitalization": 12, "peTTM": 18.4, "currentDividendYieldTTM": 1.3}})
    market = with_transport(handler, finnhub_api_key="test-fixture")
    try:
        quote = market.quote("AAPL")
        assert quote["price"] == 201.25
        assert quote["mode"] == "delayed"
        assert not quote["stale"]
        assert market.quote("AAPL") == quote
        assert market.fundamentals("AAPL") == {"market_cap": 12_000_000, "pe": 18.4, "dividend_yield": 1.3}
        assert len(paths) == 2
    finally:
        market.close()


def test_rate_limited_finnhub_falls_back_and_backs_off():
    calls = 0
    def handler(request):
        nonlocal calls
        calls += 1
        return httpx.Response(429, headers={"Retry-After": "120"})
    market = with_transport(handler, finnhub_api_key="test-fixture")
    try:
        for symbol in ("AAPL","AAPL","MSFT"):
            row = market.quote(symbol)
            assert row["mode"] == "simulated"
            assert row["source"] == "JebiTrade simulation"
        assert calls == 1
        assert market.provider_status()["Finnhub"] == "rate limited"
    finally:
        market.close()


def test_alpha_daily_history_and_explicit_demo_selection():
    candle = {"1. open": "10", "2. high": "12", "3. low": "9", "4. close": "11", "5. volume": "1000"}
    def handler(request):
        assert request.url.params["function"] == "TIME_SERIES_DAILY"
        return httpx.Response(200, json={"Time Series (Daily)": {"2025-01-10": candle}})
    market = with_transport(handler, alpha_vantage_api_key="test-fixture")
    try:
        result = market.history("AAPL", start=date(2025, 1, 1), end=date(2025, 1, 15))
        assert result["mode"] == "historical"
        assert result["candles"] == [{"time": "2025-01-10", "open": 10.0, "high": 12.0, "low": 9.0, "close": 11.0, "volume": 1000}]
        assert market.history("AAPL", days=30, simulated=True)["mode"] == "simulated"
    finally:
        market.close()


def test_coingecko_retains_completed_daily_ohlc_and_no_fabricated_volume():
    start = datetime(2025, 1, 10, tzinfo=timezone.utc)
    points = [[(start + timedelta(hours=4 * offset)).timestamp() * 1000, 100 + offset, 110 + offset, 90 - offset, 100 + offset] for offset in range(1, 8)]
    def handler(request):
        assert request.headers["x-cg-demo-api-key"] == "test-fixture"
        return httpx.Response(200, json=points)
    market = with_transport(handler, coingecko_demo_api_key="test-fixture")
    try:
        result = market.history("BTC", start=date(2025, 1, 9), end=date(2025, 1, 11))
        assert result["mode"] == "historical"
        assert result["candles"] == [{"time": "2025-01-10", "open": 101, "high": 116, "low": 84, "close": 106, "volume": None}]
    finally:
        market.close()
