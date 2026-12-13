from concurrent.futures import ThreadPoolExecutor
from datetime import date
from typing import Literal

import numpy as np
from fastapi import APIRouter, Query, Request, Response
from pydantic import BaseModel, Field

from .analytics import explain, indicators, sentiment
from .market import CATALOG, instrument, market_sessions
from .services import csv_bytes, news_feed

router = APIRouter(tags=["Market data and research"])


def quotes(market, symbols):
    with ThreadPoolExecutor(max_workers=8) as executor:
        return list(executor.map(market.quote, symbols))


def augmented(market, quote):
    if quote["mode"] != "simulated":
        quote = {**quote, **market.fundamentals(quote["symbol"])}
    trend = market.history(quote["symbol"], 90, simulated=quote["mode"] == "simulated")
    if quote["mode"] != "simulated" and trend["mode"] == "simulated":
        return {**quote, "rsi": None, "volatility": None}
    candles = trend["candles"]
    rsi = indicators(candles)["rsi"][-1] if candles else None
    close = np.array([bar["close"] for bar in candles])
    changes = close[1:] / close[:-1] - 1
    periods = 365 if quote["kind"] == "crypto" else 252
    vol = float(np.std(changes, ddof=1) * np.sqrt(periods) * 100) if len(changes) > 1 else None
    return {**quote, "rsi": rsi, "volatility": vol}


@router.get("/markets")
def markets(request: Request, q: str = Query("", max_length=80), kind: Literal["stock", "crypto", "forex", "index"] | None = None,
            offset: int = Query(0, ge=0, le=1000), limit: int = Query(30, ge=1, le=100)):
    market = request.app.state.market
    term = q.strip().lower()
    assets = [asset for asset in CATALOG.values() if (not kind or kind == asset.kind)
              and (not term or term in asset.symbol.lower() or term in asset.name.lower())]
    return {"items": quotes(market, [asset.symbol for asset in assets[offset:offset + limit]]), "total": len(assets)}


@router.get("/markets/status")
def status():
    return {"sessions": market_sessions()}


@router.get("/markets/{symbol}/quote")
def quote(symbol: str, request: Request):
    return request.app.state.market.quote(symbol)


@router.get("/markets/{symbol}/history")
def history(symbol: str, request: Request, days: int = Query(180, ge=1, le=1826), start: date | None = None, end: date | None = None,
            simulated: bool = False):
    return request.app.state.market.history(symbol, days, start, end, simulated)


@router.get("/markets/{symbol}/indicators")
def technicals(symbol: str, request: Request, days: int = Query(180, ge=35, le=1826), simulated: bool = False):
    data = request.app.state.market.history(symbol, days, simulated=simulated)
    return {"mode": data["mode"], "source": data["source"], **indicators(data["candles"])}


@router.get("/screener")
def screener(request: Request, sector: str = Query("", max_length=50), min_price: float | None = Query(None, ge=0),
             max_price: float | None = Query(None, ge=0), min_volume: float | None = Query(None, ge=0),
             min_market_cap: float | None = Query(None, ge=0), min_change: float | None = Query(None, ge=-100, le=100000),
             max_pe: float | None = Query(None, ge=0), min_rsi: float | None = Query(None, ge=0, le=100),
             max_rsi: float | None = Query(None, ge=0, le=100), max_volatility: float | None = Query(None, ge=0),
             min_dividend_yield: float | None = Query(None, ge=0, le=100),
             sort: Literal["symbol", "price", "change", "rsi", "volume", "market_cap", "pe", "volatility", "dividend_yield"] = "symbol",
             descending: bool = False, offset: int = Query(0, ge=0), limit: int = Query(15, ge=1, le=100),
             export: Literal["csv"] | None = None):
    market = request.app.state.market
    stocks = [asset.symbol for asset in CATALOG.values() if asset.kind == "stock" and (not sector or asset.sector == sector)]
    with ThreadPoolExecutor(max_workers=8) as executor:
        items = list(executor.map(lambda item: augmented(market, item), quotes(market, stocks)))
    lower = {"price": min_price, "volume": min_volume, "market_cap": min_market_cap, "change": min_change,
             "rsi": min_rsi, "dividend_yield": min_dividend_yield}
    upper = {"price": max_price, "pe": max_pe, "rsi": max_rsi, "volatility": max_volatility}
    items = [row for row in items if
             all(bound is None or row.get(key) is not None and row[key] >= bound for key, bound in lower.items()) and
             all(bound is None or row.get(key) is not None and row[key] <= bound for key, bound in upper.items())]
    available = sorted((row for row in items if row.get(sort) is not None), key=lambda row: row[sort], reverse=descending)
    items = available + [row for row in items if row.get(sort) is None]
    if export:
        columns = ("symbol", "name", "currency", "price", "change", "volume", "market_cap", "pe", "rsi", "sector", "volatility", "dividend_yield", "source", "mode", "timestamp")
        return Response(csv_bytes(columns, [[row[key] for key in columns] for row in items]), media_type="text/csv",
                        headers={"Content-Disposition": 'attachment; filename="screener.csv"'})
    return {"items": items[offset:offset + limit], "total": len(items)}


@router.get("/news")
def news(request: Request, category: Literal["all", "market", "company", "crypto"] = "all", symbol: str | None = Query(None, max_length=24),
         q: str = Query("", max_length=100), offset: int = Query(0, ge=0), limit: int = Query(25, ge=1, le=100),
         mood: Literal["positive", "negative", "neutral"] | None = None):
    symbol = instrument(symbol).symbol if symbol else None
    items = news_feed(request.app.state.market, category, symbol)
    term = q.strip().lower()
    filtered = [article for article in items if term in (article["title"] + " " + article["source"]).lower()
                and (not mood or article["sentiment"]["label"] == mood)]
    return {"items": filtered[offset:offset + limit], "total": len(filtered)}


class TextInput(BaseModel):
    text: str = Field(min_length=1, max_length=1500)


@router.post("/ai/sentiment")
def news_sentiment(data: TextInput):
    return sentiment(data.text)


@router.post("/ai/assistant")
def assistant(data: TextInput):
    return explain(data.text)
