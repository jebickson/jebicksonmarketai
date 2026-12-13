import asyncio
from datetime import datetime, timezone
import json
import logging
import time

from websockets.asyncio.client import connect

from .market import CATALOG

log = logging.getLogger("jebitrade.stream")
SYMBOLS = ("NIFTY50", "SENSEX", "SPX", "BTC", "ETH", "USDINR", "AAPL", "MSFT", "NVDA", "AMZN")


class QuoteStream:
    def __init__(self, market, settings):
        self.market = market
        self.settings = settings
        self.connections = 0
        self.trades = {}
        self.snapshot_lock = asyncio.Lock()
        self.snapshot_at = 0.0
        self.latest_rows = []

    def available(self):
        return self.connections < 120

    async def run(self):
        if not self.settings.finnhub_api_key:
            return
        wait = 2
        stocks = [slug for slug in SYMBOLS if CATALOG[slug].kind == "stock"]
        while True:
            try:
                uri = "wss://ws.finnhub.io?token=" + self.settings.finnhub_api_key
                async with connect(uri, open_timeout=5, ping_interval=20, max_size=131072) as upstream:
                    for symbol in stocks:
                        await upstream.send(json.dumps({"type": "subscribe", "symbol": symbol}))
                    wait = 2
                    async for packet in upstream:
                        for item in json.loads(packet).get("data") or []:
                            if item.get("s") in stocks and item.get("p", 0) > 0 and item.get("t", 0) > 0:
                                self.trades[item["s"]] = item
            except Exception as exc:
                log.info("Finnhub stream reconnecting (%s)", type(exc).__name__)
            await asyncio.sleep(wait)
            wait = min(wait * 2, 60)

    async def subscribe(self, socket):
        self.connections += 1
        try:
            while True:
                async with self.snapshot_lock:
                    if not self.latest_rows or time.monotonic() - self.snapshot_at > 10:
                        self.latest_rows = await asyncio.to_thread(self.snapshot)
                        self.snapshot_at = time.monotonic()
                    rows = self.latest_rows
                await asyncio.wait_for(socket.send_json({"type": "snapshot", "items": rows}), timeout=5)
                try:
                    event = await asyncio.wait_for(socket.receive(), timeout=15)
                    if event["type"] == "websocket.disconnect":
                        break
                except TimeoutError:
                    continue
        finally:
            self.connections -= 1

    def snapshot(self):
        rows = []
        for symbol in SYMBOLS:
            base = self.market.quote(symbol)
            trade = self.trades.get(symbol)
            if trade and 0 <= time.time() - trade["t"] / 1000 < 90:
                timestamp = datetime.fromtimestamp(trade["t"] / 1000, timezone.utc).isoformat()
                change = None
                if base["mode"] != "simulated" and base.get("change") is not None:
                    prior = base["price"] / (1 + base["change"] / 100) if base["change"] > -100 else None
                    if prior:
                        change = (trade["p"] / prior - 1) * 100
                base = {**base, "price": trade["p"], "timestamp": timestamp, "change": change, "stale": False,
                        "source": "Finnhub trade stream", "mode": "live" if self.settings.finnhub_live_entitlement else "delayed",
                        "volume": None}
            rows.append(base)
        return rows
