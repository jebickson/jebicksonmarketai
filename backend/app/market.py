from dataclasses import asdict, dataclass
from datetime import date, datetime, time, timedelta, timezone
from functools import lru_cache
from hashlib import blake2b
import json
import logging
import math
from threading import Lock, RLock
import time as clock
from zoneinfo import ZoneInfo

import httpx
import redis

from .errors import ApiError

log = logging.getLogger("jebitrade.market")


@dataclass(frozen=True)
class Instrument:
    symbol: str
    name: str
    kind: str
    sector: str | None
    currency: str
    anchor: float
    external_id: str | None = None


CATALOG = {a.symbol: a for a in (
    Instrument("NIFTY50", "Nifty 50", "index", None, "INR", 24160),
    Instrument("SENSEX", "BSE Sensex", "index", None, "INR", 79450),
    Instrument("SPX", "S&P 500", "index", None, "USD", 5835),
    Instrument("BTC", "Bitcoin", "crypto", None, "USD", 68250, "bitcoin"),
    Instrument("ETH", "Ethereum", "crypto", None, "USD", 3560, "ethereum"),
    Instrument("USDINR", "US Dollar / Indian Rupee", "forex", None, "INR", 84.3, "USD"),
    Instrument("RELIANCE", "Reliance Industries", "stock", "Energy", "INR", 1360),
    Instrument("TCS", "Tata Consultancy Services", "stock", "Technology", "INR", 3780),
    Instrument("INFY", "Infosys", "stock", "Technology", "INR", 1635),
    Instrument("HDFCBANK", "HDFC Bank", "stock", "Financials", "INR", 1640),
    Instrument("ICICIBANK", "ICICI Bank", "stock", "Financials", "INR", 1275),
    Instrument("TATAMOTORS", "Tata Motors", "stock", "Consumer discretionary", "INR", 715),
    Instrument("SBIN", "State Bank of India", "stock", "Financials", "INR", 795),
    Instrument("SUNPHARMA", "Sun Pharmaceutical", "stock", "Healthcare", "INR", 1775),
    Instrument("ITC", "ITC", "stock", "Consumer staples", "INR", 447),
    Instrument("AAPL", "Apple", "stock", "Technology", "USD", 204, "AAPL"),
    Instrument("MSFT", "Microsoft", "stock", "Technology", "USD", 421, "MSFT"),
    Instrument("NVDA", "NVIDIA", "stock", "Technology", "USD", 124, "NVDA"),
    Instrument("AMZN", "Amazon", "stock", "Consumer discretionary", "USD", 198, "AMZN"),
    Instrument("SOL", "Solana", "crypto", None, "USD", 169, "solana"),
    Instrument("XRP", "XRP", "crypto", None, "USD", .59, "ripple"),
    Instrument("EURUSD", "Euro / US Dollar", "forex", None, "USD", 1.08, "EUR"),
    Instrument("GBPUSD", "Pound Sterling / US Dollar", "forex", None, "USD", 1.29, "GBP"),
    Instrument("USDJPY", "US Dollar / Japanese Yen", "forex", None, "JPY", 151.5, "USD"),
)}


def instrument(symbol):
    asset = CATALOG.get(symbol.upper())
    if asset is None:
        raise ApiError(404, "asset_not_found", "Asset not found.")
    return asset


def stable(seed):
    return int.from_bytes(blake2b(seed.encode(), digest_size=6).digest(), "big") / (2**48 - 1)


def synthetic_close(asset, day):
    tick = day.toordinal()
    phase = stable(asset.symbol) * 6.283
    scale = .5 if asset.kind == "forex" else 1.75 if asset.kind == "crypto" else 1
    move = .137 * math.sin(tick / 53 + phase) + .077 * math.sin(tick / 19 + phase * 2)
    move += .039 * math.sin(tick / 7 + phase) + .022 * (stable(f"{asset.symbol}:{tick}") - .5)
    return round(asset.anchor * (1 + scale * move), 6)


def session_day(asset, day):
    return asset.kind == "crypto" or day.weekday() < 5


def previous_session(asset, day):
    day -= timedelta(days=1)
    while not session_day(asset, day):
        day -= timedelta(days=1)
    return day


@lru_cache(maxsize=256)
def simulated_history(symbol, end: date, days: int):
    asset = instrument(symbol)
    start = end - timedelta(days=days - 1)
    values = []
    for offset in range(days):
        day = start + timedelta(days=offset)
        if not session_day(asset, day):
            continue
        opening = synthetic_close(asset, previous_session(asset, day))
        closing = synthetic_close(asset, day)
        spread = asset.anchor * (.002 + stable(f"spread:{symbol}:{day}") * (.004 if asset.kind == "forex" else .012))
        volume = None if asset.kind in {"index", "forex"} else round(300_000 + stable(f"volume:{symbol}:{day}") * 9_000_000)
        values.append({"time": day.isoformat(), "open": opening, "high": round(max(opening, closing) + spread, 6),
                       "low": round(min(opening, closing) - spread, 6), "close": closing, "volume": volume})
    return values


def simulated_quote(asset, at=None):
    at = at or datetime.now(timezone.utc)
    bucket = int(at.timestamp() // 300)
    day = at.date()
    if not session_day(asset, day):
        day = previous_session(asset, day)
    prior = synthetic_close(asset, previous_session(asset, day))
    price = synthetic_close(asset, day)
    if day == at.date():
        price *= 1 + .003 * math.sin(bucket / 3 + stable(asset.symbol) * 6.283)
    volume = simulated_history(asset.symbol, day, 1)[-1]["volume"]
    timestamp = datetime.fromtimestamp(bucket * 300, timezone.utc) if day == at.date() else datetime.combine(day, time(23, 59), timezone.utc)
    return {"price": round(price, 6), "change": round((price / prior - 1) * 100, 3), "volume": volume,
            "source": "JebiTrade simulation", "mode": "simulated", "timestamp": timestamp.isoformat(), "market_cap": None}


class ProviderError(Exception):
    pass


class Market:
    def __init__(self, settings):
        self.settings = settings
        self.http = httpx.Client(timeout=httpx.Timeout(3, connect=2), follow_redirects=False)
        self.cache = {}
        self.last_good = {}
        self.cooldown = {}
        self.status = {}
        self.lock = RLock()
        self.fetch_locks = {}
        self.shared_cache = redis.Redis.from_url(settings.redis_url, socket_connect_timeout=.3, socket_timeout=.3) if settings.redis_url else None

    def close(self):
        self.http.close()
        if self.shared_cache:
            self.shared_cache.close()

    def cached(self, key, ttl, loader):
        if self.shared_cache:
            try:
                hit = self.shared_cache.get("jebitrade:" + key)
                if hit:
                    return json.loads(hit)
            except (redis.RedisError, ValueError):
                pass
        with self.lock:
            mutex = self.fetch_locks.setdefault(key, Lock())
        with mutex:
            instant = clock.monotonic()
            hit = self.cache.get(key)
            if hit and hit[0] > instant:
                return hit[1]
            try:
                result = loader()
            except (ProviderError, ValueError, KeyError, IndexError, TypeError, OverflowError):
                result = None
                ttl = min(ttl, 90)
            self.cache[key] = (instant + ttl, result)
            if result is not None:
                self.last_good[key] = (instant, result)
            if self.shared_cache and result is not None:
                try:
                    self.shared_cache.setex("jebitrade:" + key, ttl, json.dumps(result))
                except redis.RedisError:
                    pass
            return result

    def request(self, provider, endpoint, params=None, headers=None):
        if self.cooldown.get(provider, 0) > clock.monotonic():
            raise ProviderError()
        for attempt in range(2):
            try:
                response = self.http.get(endpoint, params=params, headers=headers)
                if response.status_code == 429:
                    try:
                        retry = min(3600, max(60, int(response.headers.get("Retry-After", "90"))))
                    except ValueError:
                        retry = 90
                    self.cooldown[provider] = clock.monotonic() + retry
                    self.status[provider] = "rate limited"
                    raise ProviderError()
                response.raise_for_status()
                payload = response.json()
                if isinstance(payload, dict) and ("Note" in payload or "Information" in payload):
                    self.cooldown[provider] = clock.monotonic() + 120
                    self.status[provider] = "restricted or rate limited"
                    raise ProviderError()
                self.status[provider] = "reachable"
                return payload
            except httpx.HTTPStatusError as exc:
                self.status[provider] = "unavailable"
                if exc.response.status_code < 500 or attempt:
                    raise ProviderError() from None
            except (httpx.RequestError, ValueError):
                self.status[provider] = "unavailable"
                if attempt:
                    raise ProviderError() from None
            clock.sleep(.2)
        raise ProviderError()

    def finnhub(self, path, params=None):
        return self.request("Finnhub", "https://finnhub.io/api/v1/" + path, params,
                            {"X-Finnhub-Token": self.settings.finnhub_api_key})

    def alpha(self, function, **params):
        return self.request("Alpha Vantage", "https://www.alphavantage.co/query",
                            {"function": function, "apikey": self.settings.alpha_vantage_api_key, **params})

    def gecko(self, path, **params):
        return self.request("CoinGecko", "https://api.coingecko.com/api/v3/" + path, params,
                            {"x-cg-demo-api-key": self.settings.coingecko_demo_api_key})

    def quote(self, symbol, allow_provider=True):
        asset = instrument(symbol)
        result = self.provider_quote(asset) if allow_provider else None
        result = dict(result or simulated_quote(asset))
        age = datetime.now(timezone.utc) - datetime.fromisoformat(result["timestamp"])
        stale = result["mode"] != "simulated" and age > timedelta(minutes=90 if asset.kind == "crypto" else 1440)
        data = {key: value for key, value in asdict(asset).items() if key not in {"anchor", "external_id"}}
        return {**data, **result, "stale": stale, "pe": None, "dividend_yield": None}

    def provider_quote(self, asset):
        if not asset.external_id:
            return None
        if asset.kind == "crypto" and self.settings.coingecko_demo_api_key:
            key = "crypto-quotes"
            def load():
                ids = ",".join(item.external_id for item in CATALOG.values() if item.kind == "crypto")
                return self.gecko("coins/markets", vs_currency="usd", ids=ids)
            result = self.cached(key, 90, load) or self.stale(key)
            if result:
                for item in result:
                    if item.get("id") == asset.external_id and (item.get("current_price") or 0) > 0 and item.get("last_updated"):
                        return {"price": item["current_price"], "change": item.get("price_change_percentage_24h"),
                                "volume": item.get("total_volume"), "market_cap": item.get("market_cap"), "mode": "delayed", "source": "CoinGecko", "timestamp": item["last_updated"].replace("Z", "+00:00")}
        if asset.kind == "stock" and self.settings.finnhub_api_key:
            key = f"quote:finnhub:{asset.symbol}"
            data = self.cached(key, 90, lambda: self.finnhub("quote", {"symbol": asset.external_id})) or self.stale(key)
            if data and data.get("c", 0) > 0 and data.get("t", 0) > 0:
                timestamp = datetime.fromtimestamp(data["t"], timezone.utc).isoformat()
                return {"price": data["c"], "change": data.get("dp"), "volume": None, "source": "Finnhub",
                        "mode": "delayed", "market_cap": None, "timestamp": timestamp}
        if self.settings.alpha_vantage_api_key and asset.kind == "stock":
            key = f"quote:alpha:{asset.symbol}"
            def load():
                item = self.alpha("GLOBAL_QUOTE", symbol=asset.external_id)["Global Quote"]
                timestamp = datetime.combine(date.fromisoformat(item["07. latest trading day"]), time(16), ZoneInfo("America/New_York"))
                return {"price": float(item["05. price"]), "change": float(item["10. change percent"].rstrip("%")),
                        "volume": int(item["06. volume"]), "timestamp": timestamp.isoformat(), "market_cap": None, "mode": "delayed", "source": "Alpha Vantage"}
            return self.cached(key, 900, load) or self.stale(key)
        if self.settings.alpha_vantage_api_key and asset.kind == "forex":
            key = f"quote:fx:{asset.symbol}"
            def load():
                item = self.alpha("CURRENCY_EXCHANGE_RATE", from_currency=asset.external_id, to_currency=asset.currency)["Realtime Currency Exchange Rate"]
                timestamp = datetime.fromisoformat(item["6. Last Refreshed"]).replace(tzinfo=timezone.utc)
                return {"price": float(item["5. Exchange Rate"]), "change": None, "volume": None,
                        "timestamp": timestamp.isoformat(), "market_cap": None, "mode": "delayed", "source": "Alpha Vantage"}
            return self.cached(key, 900, load) or self.stale(key)
        return None

    def stale(self, key):
        entry = self.last_good.get(key)
        return entry[1] if entry and clock.monotonic() - entry[0] < 86400 else None

    def history(self, symbol, days=180, start=None, end=None, simulated=False):
        asset = instrument(symbol)
        today = datetime.now(timezone.utc).date()
        end = min(end or (today - timedelta(days=1)), today - timedelta(days=1))
        start = start or end - timedelta(days=days - 1)
        horizon = (end - start).days + 1
        if not 1 <= horizon <= 1826:
            raise ApiError(422, "invalid_range", "Choose a date range of up to five years ending in the past.")
        series, source = None, "JebiTrade simulation"
        if not simulated and asset.external_id and asset.kind == "stock" and self.settings.alpha_vantage_api_key:
            source = "Alpha Vantage"
            def load():
                data = self.alpha("TIME_SERIES_DAILY", symbol=asset.external_id, outputsize="compact")["Time Series (Daily)"]
                return [{"time": day, "open": float(row["1. open"]), "high": float(row["2. high"]),
                         "low": float(row["3. low"]), "close": float(row["4. close"]), "volume": int(row["5. volume"])}
                        for day, row in sorted(data.items())]
            series = self.cached("daily:" + asset.symbol, 3600, load)
        if not simulated and asset.external_id and asset.kind == "crypto" and self.settings.coingecko_demo_api_key:
            source = "CoinGecko"
            def load():
                points = self.gecko(f"coins/{asset.external_id}/ohlc", vs_currency="usd", days=30)
                candles = {}
                for tick, opening, high, low, close in sorted(points):
                    day = (datetime.fromtimestamp(tick / 1000, timezone.utc) - timedelta(seconds=1)).date().isoformat()
                    candle = candles.setdefault(day, {"time": day, "open": opening, "high": high, "low": low, "close": close, "volume": None, "samples": 0})
                    candle["high"] = max(candle["high"], high)
                    candle["low"] = min(candle["low"], low)
                    candle["close"] = close
                    candle["samples"] += 1
                return [{key: value for key, value in row.items() if key != "samples"} for row in candles.values() if row["samples"] == 6]
            series = self.cached("ohlc:" + asset.symbol, 3600, load)
        if series:
            candles = [item for item in series if start.isoformat() <= item["time"] <= end.isoformat()]
            if candles:
                return {"candles": candles, "source": source, "mode": "historical", "currency": asset.currency}
        return {"candles": simulated_history(asset.symbol, end, horizon), "source": "JebiTrade simulation", "mode": "simulated", "currency": asset.currency}

    def provider_status(self):
        return {provider: self.status.get(provider, "configured; awaiting request") if bool(value) else "unconfigured"
                for provider, value in (("Finnhub", self.settings.finnhub_api_key), ("Alpha Vantage", self.settings.alpha_vantage_api_key),
                                        ("CoinGecko", self.settings.coingecko_demo_api_key))}

    def fundamentals(self, symbol):
        asset = instrument(symbol)
        if not (asset.kind == "stock" and asset.external_id and self.settings.finnhub_api_key):
            return {}

        def load():
            metric = self.finnhub("stock/metric", {"symbol": asset.external_id, "metric": "all"})["metric"]
            fields = {"market_cap": "marketCapitalization", "pe": "peTTM", "dividend_yield": "currentDividendYieldTTM"}
            result = {}
            for output, field in fields.items():
                value = metric.get(field)
                if isinstance(value, (int, float)) and math.isfinite(value):
                    result[output] = value * 1_000_000 if output == "market_cap" else value
            return result

        return self.cached("fundamentals:" + symbol, 3600, load) or {}


def market_sessions():
    sessions = []
    for name, zone, opening, closing in (
        ("NSE / BSE", "Asia/Kolkata", time(9, 15), time(15, 30)),
        ("NYSE / Nasdaq", "America/New_York", time(9, 30), time(16)),
    ):
        local = datetime.now(ZoneInfo(zone))
        sessions.append({"name": name, "open": local.weekday() < 5 and opening <= local.time() < closing, "timezone": zone,
                         "basis": "Regular hours estimate, excluding holiday calendars"})
    sessions.append({"name": "Crypto", "open": True, "timezone": "UTC", "basis": "Continuous market convention"})
    return sessions
