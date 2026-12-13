from collections import defaultdict
from datetime import datetime, time, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import Literal

from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select

from .errors import ApiError
from .market import CATALOG, instrument, previous_session, session_day, simulated_quote, synthetic_close
from .models import Holding, Order, Portfolio, Trade, Transaction, UserSettings, Watchlist, WatchlistItem, now, utc

D = Decimal
PAISE = D("0.01")
TICK = D("0.00000001")
ZERO = D("0")


def rupees(value):
    return D(value).quantize(PAISE, rounding=ROUND_HALF_UP)


def paper_price(symbol, at=None):
    asset = instrument(symbol)
    quote = D(str(simulated_quote(asset, at)["price"]))
    if asset.currency == "USD":
        quote *= D(str(simulated_quote(CATALOG["USDINR"], at)["price"]))
    elif asset.currency == "JPY":
        quote *= D(str(simulated_quote(CATALOG["USDINR"], at)["price"])) / D(str(simulated_quote(CATALOG["USDJPY"], at)["price"]))
    return quote.quantize(TICK, rounding=ROUND_HALF_UP)


def historical_inr(symbol, day):
    asset = instrument(symbol)
    fx = CATALOG["USDINR"]
    mark_day = day if session_day(asset, day) else previous_session(asset, day)
    fx_day = day if session_day(fx, day) else previous_session(fx, day)
    quote = D(str(synthetic_close(asset, mark_day)))
    if asset.currency == "USD":
        quote *= D(str(synthetic_close(fx, fx_day)))
    elif asset.currency == "JPY":
        quote *= D(str(synthetic_close(fx, fx_day))) / D(str(synthetic_close(CATALOG["USDJPY"], fx_day)))
    return quote


class OrderInput(BaseModel):
    symbol: str = Field(min_length=1, max_length=24)
    quantity: Decimal = Field(gt=0, le=100000, max_digits=14, decimal_places=8)
    side: Literal["buy", "sell"]
    kind: Literal["market", "limit", "stop_loss", "take_profit"] = "market"
    trigger_price: Decimal | None = Field(default=None, gt=0, le=100000000, max_digits=16, decimal_places=8)

    @model_validator(mode="after")
    def validate_order(self):
        self.symbol = self.symbol.upper()
        if (self.kind == "market") != (self.trigger_price is None):
            raise ValueError("Conditional orders require a trigger price. Market orders use the current simulated price.")
        if self.kind in {"stop_loss", "take_profit"} and self.side != "sell":
            raise ValueError("Protective orders apply to existing long holdings.")
        if instrument(self.symbol).kind == "index":
            raise ValueError("Index levels cannot be traded directly.")
        return self


def locked_portfolio(session, user_id):
    return session.scalar(select(Portfolio).where(Portfolio.user_id == user_id).with_for_update())


def serialize_order(order):
    return {"id": order.id, "symbol": order.symbol, "side": order.side, "kind": order.kind,
            "status": order.status, "quantity": order.quantity, "trigger_price": order.trigger_price,
            "execution_price": order.execution_price, "fee": order.fee,
            "created_at": utc(order.created_at), "filled_at": utc(order.filled_at), "mode": "simulated"}


def is_triggered(order, spot):
    if order.kind == "market":
        return True
    lower = order.kind == "stop_loss" or (order.kind == "limit" and order.side == "buy")
    return spot <= order.trigger_price if lower else spot >= order.trigger_price


def fill_numbers(order, spot):
    slip = D(order.slippage_bps) / D("10000")
    price = spot * (1 + slip if order.side == "buy" else 1 - slip)
    if order.kind in {"limit", "take_profit"}:
        price = min(price, order.trigger_price) if order.side == "buy" else max(price, order.trigger_price)
    price = price.quantize(TICK, rounding=ROUND_HALF_UP)
    notional = rupees(order.quantity * price)
    fee = min(D("20"), max(PAISE, rupees(notional * D(".0003"))))
    return price, notional, fee


def execute(session, portfolio, order, spot, filled_at=None):
    holding = session.get(Holding, (order.user_id, order.symbol))
    price, notional, fee = fill_numbers(order, spot)
    realized = ZERO
    if notional < PAISE:
        raise ApiError(422, "order_too_small", "The order value must be at least one paisa.")
    if order.side == "buy":
        total = notional + fee
        if total > portfolio.cash:
            raise ApiError(409, "insufficient_cash", "Insufficient virtual cash for this order.")
        if holding is None:
            holding = Holding(user_id=order.user_id, symbol=order.symbol, quantity=ZERO, cost=ZERO)
            session.add(holding)
        portfolio.cash -= total
        holding.quantity += order.quantity
        holding.cost += total
        amount = -total
    else:
        if holding is None or holding.quantity < order.quantity:
            raise ApiError(409, "insufficient_quantity", "The sale exceeds your current holdings.")
        amount = notional - fee
        cost_basis = rupees(holding.cost * order.quantity / holding.quantity)
        realized = amount - cost_basis
        holding.quantity -= order.quantity
        holding.cost -= cost_basis
        portfolio.cash += amount
        portfolio.realized_pnl += realized
        if holding.quantity == ZERO:
            session.delete(holding)
    trade_time = filled_at or now()
    order.execution_price = price
    order.fee = fee
    order.status = "filled"
    order.filled_at = trade_time
    trade = Trade(user_id=order.user_id, order_id=order.id, symbol=order.symbol, side=order.side,
                  quantity=order.quantity, price=price, fee=fee, realized_pnl=realized, created_at=trade_time)
    session.add(trade)
    session.flush()
    session.add(Transaction(user_id=order.user_id, trade_id=trade.id, symbol=order.symbol, kind=order.side,
                            quantity=order.quantity, price=price, amount=amount, fee=fee, created_at=trade_time))


def place_order(session, user_id, request, key, *, spot=None, created_at=None):
    portfolio = locked_portfolio(session, user_id)
    order = session.scalar(select(Order).where(Order.user_id == user_id, Order.idempotency_key == key))
    if order:
        if any(getattr(order, field) != getattr(request, field) for field in ("symbol", "quantity", "side", "kind", "trigger_price")):
            raise ApiError(409, "idempotency_conflict", "This idempotency key has already been used for a different order.")
        return order
    settings = session.get(UserSettings, user_id)
    order = Order(**request.model_dump(), user_id=user_id, idempotency_key=key, status="pending",
                  slippage_bps=settings.slippage_bps, created_at=created_at or now())
    spot = paper_price(order.symbol) if spot is None else spot
    match = is_triggered(order, spot)
    if not match and order.side == "sell":
        holding = session.get(Holding, (user_id, order.symbol))
        if holding is None or holding.quantity < order.quantity:
            raise ApiError(409, "insufficient_quantity", "The sale exceeds your current holdings.")
    if not match and order.side == "buy" and sum(fill_numbers(order, order.trigger_price)[1:]) > portfolio.cash:
        raise ApiError(409, "insufficient_cash", "Insufficient virtual cash at the limit price.")
    session.add(order)
    session.flush()
    if match:
        execute(session, portfolio, order, spot, created_at)
    return order


def process_pending(session, user_id):
    portfolio = locked_portfolio(session, user_id)
    pending = session.scalars(select(Order).where(Order.user_id == user_id, Order.status == "pending").order_by(Order.created_at, Order.id)).all()
    for order in pending:
        spot = paper_price(order.symbol)
        if is_triggered(order, spot):
            try:
                execute(session, portfolio, order, spot)
            except ApiError:
                order.status = "rejected"


def cancel_order(session, user_id, order_id):
    locked_portfolio(session, user_id)
    order = session.scalar(select(Order).where(Order.user_id == user_id, Order.id == order_id))
    if not order:
        raise ApiError(404, "order_not_found", "Order not found.")
    if order.status == "cancelled":
        return order
    if order.status != "pending":
        raise ApiError(409, "order_closed", "Only pending orders can be cancelled.")
    order.status = "cancelled"
    return order


def seed_demo(session, user_id):
    symbols = ("RELIANCE", "INFY", "TCS", "BTC", "NIFTY50")
    watchlist = session.scalar(select(Watchlist).where(Watchlist.user_id == user_id))
    session.add_all(WatchlistItem(watchlist_id=watchlist.id, symbol=symbol) for symbol in symbols)
    today = now().date()
    samples = [("RELIANCE", "10", 26), ("TCS", "4", 22), ("INFY", "8", 17), ("BTC", ".0015", 12)]
    for symbol, quantity, days in samples:
        day = today - timedelta(days=days)
        timestamp = datetime.combine(day, time(12), timezone.utc)
        place_order(session, user_id, OrderInput(symbol=symbol, quantity=D(quantity), side="buy"),
                    "demo-seed-" + symbol, spot=historical_inr(symbol, day), created_at=timestamp)


def ledger(session, user_id, offset=0, limit=50):
    return session.scalars(select(Transaction).where(Transaction.user_id == user_id)
                           .order_by(Transaction.created_at.desc(), Transaction.id.desc()).offset(offset).limit(limit)).all()


def serialize_transaction(row):
    return {"id": row.id, "symbol": row.symbol, "kind": row.kind, "quantity": row.quantity, "price": row.price,
            "amount": row.amount, "fee": row.fee, "created_at": utc(row.created_at), "mode": "simulated"}


def portfolio_summary(session, user_id, days=30):
    portfolio = session.get(Portfolio, user_id)
    rows = session.scalars(select(Holding).where(Holding.user_id == user_id).order_by(Holding.symbol)).all()
    holdings, sectors, allocation = [], defaultdict(Decimal), []
    unrealized = ZERO
    for row in rows:
        price = paper_price(row.symbol)
        value = rupees(price * row.quantity)
        pnl = value - row.cost
        asset = instrument(row.symbol)
        sector = asset.sector or asset.kind.title()
        unrealized += pnl
        sectors[sector] += value
        allocation.append({"name": row.symbol, "value": float(value)})
        holdings.append({"symbol": row.symbol, "name": asset.name, "sector": sector, "quantity": row.quantity,
                         "average_price": (row.cost / row.quantity).quantize(TICK), "price": price, "value": value,
                         "pnl": pnl, "return_pct": float(pnl / row.cost * 100) if row.cost else 0.0})
    invested = sum((item["value"] for item in holdings), ZERO)
    equity = portfolio.cash + invested
    pnl = equity - portfolio.capital
    allocation.append({"name": "Cash", "value": float(portfolio.cash)})
    performance = portfolio_history(session, user_id, portfolio.capital, days, equity)
    effective = 0
    if invested:
        concentration = sum(float(item["value"] / invested) ** 2 for item in holdings)
        effective = 1 / concentration
    return {"cash": portfolio.cash, "equity": equity, "invested": invested, "pnl": pnl,
            "realized_pnl": portfolio.realized_pnl, "unrealized_pnl": unrealized,
            "daily_pnl": rupees(equity - D(str(performance[-2]["value"]))),
            "return_pct": float(pnl / portfolio.capital * 100), "holdings": holdings, "allocation": allocation,
            "sectors": [{"name": key, "value": float(value)} for key, value in sectors.items()], "performance": performance,
            "effective_holdings": effective, "mode": "simulated", "benchmark": "Simulated NIFTY50, rebased to starting curve value"}


def portfolio_history(session, user_id, capital, days, current_equity):
    today = now().date()
    start = today - timedelta(days=days - 1)
    trades = iter(session.scalars(select(Transaction).where(Transaction.user_id == user_id)
                                 .order_by(Transaction.created_at, Transaction.id)))
    next_trade = next(trades, None)
    quantities = defaultdict(Decimal)
    cash = capital
    benchmark_base = historical_inr("NIFTY50", start)
    result = []
    for step in range(days):
        day = start + timedelta(days=step)
        while next_trade and utc(next_trade.created_at).date() <= day:
            cash += next_trade.amount
            quantities[next_trade.symbol] += next_trade.quantity if next_trade.kind == "buy" else -next_trade.quantity
            next_trade = next(trades, None)
        value = current_equity if day == today else cash + sum(qty * historical_inr(symbol, day) for symbol, qty in quantities.items() if qty)
        benchmark_capital = D(str(result[0]["value"])) if result else value
        result.append({"time": str(day), "value": float(rupees(value)),
                       "benchmark": float(rupees(benchmark_capital * historical_inr("NIFTY50", day) / benchmark_base))})
    return result
