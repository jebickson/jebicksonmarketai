from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Header, Query, Request, Response
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import delete, select, update

from .auth import Identity, ensure_account
from .dependencies import Admin, CurrentUser
from .errors import ApiError
from .market import instrument
from .models import AuditLog, NewsBookmark, Notification, Order, PriceAlert, Profile, Transaction, UserSettings, Watchlist, WatchlistItem, uid, utc
from .services import audit, count, deliver_alerts, evaluate_alerts, list_symbols, news_feed
from .trading import OrderInput, cancel_order, ledger, locked_portfolio, paper_price, place_order, portfolio_summary, process_pending, seed_demo, serialize_order, serialize_transaction

router = APIRouter(tags=["Accounts and paper trading"])


def db(request):
    return request.app.state.db


class ProfileInput(BaseModel):
    display_name: str = Field(min_length=2, max_length=80)

    @field_validator("display_name")
    @classmethod
    def clean(cls, value):
        value = value.strip()
        if len(value) < 2 or not value.isprintable():
            raise ValueError("Enter a printable display name.")
        return value


class SettingsInput(BaseModel):
    theme: Literal["light", "dark"] = "dark"
    slippage_bps: int = Field(default=5, ge=0, le=500)
    email_alerts: bool = False


class SymbolInput(BaseModel):
    symbol: str = Field(min_length=1, max_length=24)


class AlertInput(SymbolInput):
    condition: Literal["above", "below", "change", "volume"]
    threshold: Decimal = Field(gt=0, le=100000000000, max_digits=19, decimal_places=8)


class BookmarkInput(BaseModel):
    article_id: str = Field(max_length=80)
    category: Literal["all", "market", "company", "crypto"] = "all"
    symbol: str | None = Field(default=None, max_length=24)


@router.post("/auth/demo", status_code=201)
def demo(request: Request):
    if not request.app.state.settings.enable_demo:
        raise ApiError(403, "demo_disabled", "Demo sessions are disabled.")
    user_id = uid()
    with db(request).transaction(write=True) as session:
        ensure_account(session, Identity(user_id, demo=True))
        seed_demo(session, user_id)
    return {"token": request.app.state.auth.issue_demo(user_id), "mode": "simulated", "expires_in": 172800}


@router.get("/profile")
def profile(request: Request, who: CurrentUser):
    with db(request).transaction() as session:
        row = session.get(Profile, who.id)
        return {"id": row.id, "display_name": row.display_name, "email": row.email, "demo": row.is_demo,
                "administrator": who.admin, "created_at": utc(row.created_at)}


@router.patch("/profile")
def update_profile(data: ProfileInput, request: Request, who: CurrentUser):
    with db(request).transaction(write=True) as session:
        session.get(Profile, who.id).display_name = data.display_name
        audit(session, who.id, "profile.update", who.id)
    return {"display_name": data.display_name}


@router.get("/settings")
def settings(request: Request, who: CurrentUser):
    with db(request).transaction() as session:
        row = session.get(UserSettings, who.id)
        return {"theme": row.theme, "slippage_bps": row.slippage_bps, "email_alerts": row.email_alerts,
                "email_configured": bool(request.app.state.settings.smtp_host and who.email)}


@router.put("/settings")
def update_settings(data: SettingsInput, request: Request, who: CurrentUser):
    if data.email_alerts and not (request.app.state.settings.smtp_host and who.email):
        raise ApiError(422, "email_not_configured", "Email alerts require a verified account and a configured email service.")
    with db(request).transaction(write=True) as session:
        row = session.get(UserSettings, who.id)
        for key, value in data.model_dump().items():
            setattr(row, key, value)
    return data


@router.get("/paper/{symbol}/price")
def indicative_price(symbol: str, who: CurrentUser):
    return {"symbol": instrument(symbol).symbol, "price": paper_price(symbol), "currency": "INR", "mode": "simulated"}


@router.post("/orders", status_code=201)
def new_order(data: OrderInput, request: Request, who: CurrentUser,
              idempotency_key: str = Header(min_length=8, max_length=80, pattern=r"^[A-Za-z0-9_.:-]+$")):
    with db(request).transaction(write=True) as session:
        order = place_order(session, who.id, data, idempotency_key)
        if not session.scalar(select(AuditLog.id).where(AuditLog.actor_id == who.id, AuditLog.action == "paper.order", AuditLog.target == order.id)):
            audit(session, who.id, "paper.order", order.id)
        return serialize_order(order)


@router.get("/orders")
def orders(request: Request, who: CurrentUser, offset: int = Query(0, ge=0), limit: int = Query(25, ge=1, le=100)):
    with db(request).transaction() as session:
        criteria = Order.user_id == who.id
        rows = session.scalars(select(Order).where(criteria).order_by(Order.created_at.desc(), Order.id.desc()).offset(offset).limit(limit))
        return {"items": [serialize_order(row) for row in rows], "total": count(session, Order, criteria)}


@router.post("/orders/{order_id}/cancel")
def cancel(order_id: str, request: Request, who: CurrentUser):
    with db(request).transaction(write=True) as session:
        order = cancel_order(session, who.id, order_id)
        audit(session, who.id, "paper.cancel", order.id)
        return serialize_order(order)


@router.post("/paper/refresh")
def refresh(request: Request, who: CurrentUser):
    with db(request).transaction(write=True) as session:
        process_pending(session, who.id)
        emails = evaluate_alerts(session, who.id, request.app.state.settings)
    deliver_alerts(request.app.state.settings, emails)
    return {"processed": True}


@router.get("/portfolio")
def portfolio(request: Request, who: CurrentUser, days: int = Query(30, ge=2, le=365)):
    with db(request).transaction() as session:
        return portfolio_summary(session, who.id, days=days)


@router.get("/transactions")
def transactions(request: Request, who: CurrentUser, offset: int = Query(0, ge=0), limit: int = Query(25, ge=1, le=100)):
    with db(request).transaction() as session:
        return {"items": [serialize_transaction(item) for item in ledger(session, who.id, offset, limit)],
                "total": count(session, Transaction, Transaction.user_id == who.id)}


@router.get("/watchlist")
def watchlist(request: Request, who: CurrentUser):
    with db(request).transaction() as session:
        symbols = list_symbols(session, who.id)
    from .market_routes import quotes
    return {"items": quotes(request.app.state.market, symbols)}


@router.post("/watchlist")
def add_watchlist(data: SymbolInput, request: Request, who: CurrentUser):
    symbol = instrument(data.symbol).symbol
    with db(request).transaction(write=True) as session:
        locked_portfolio(session, who.id)
        row = session.scalar(select(Watchlist).where(Watchlist.user_id == who.id))
        if session.get(WatchlistItem, (row.id, symbol)) is None:
            if count(session, WatchlistItem, WatchlistItem.watchlist_id == row.id) >= 40:
                raise ApiError(409, "watchlist_full", "This watchlist holds up to 40 assets.")
            session.add(WatchlistItem(watchlist_id=row.id, symbol=symbol))
    return {"symbol": symbol}


@router.delete("/watchlist/{symbol}", status_code=204)
def delete_watchlist(symbol: str, request: Request, who: CurrentUser):
    with db(request).transaction(write=True) as session:
        row = session.scalar(select(Watchlist).where(Watchlist.user_id == who.id))
        session.execute(delete(WatchlistItem).where(WatchlistItem.watchlist_id == row.id, WatchlistItem.symbol == symbol.upper()))
    return Response(status_code=204)


def serialize_alert(row):
    return {"id": row.id, "symbol": row.symbol, "condition": row.condition, "threshold": row.threshold,
            "triggered_at": utc(row.triggered_at), "created_at": utc(row.created_at), "mode": "simulated"}


@router.get("/alerts")
def alerts(request: Request, who: CurrentUser):
    with db(request).transaction() as session:
        rows = session.scalars(select(PriceAlert).where(PriceAlert.user_id == who.id).order_by(PriceAlert.created_at.desc()))
        return {"items": [serialize_alert(row) for row in rows], "monitoring": request.app.state.settings.background_monitor,
                "interval": request.app.state.settings.monitor_seconds}


@router.post("/alerts", status_code=201)
def create_alert(data: AlertInput, request: Request, who: CurrentUser):
    asset = instrument(data.symbol)
    if data.condition == "volume" and asset.kind in {"index", "forex"}:
        raise ApiError(422, "volume_unavailable", "Volume is unavailable for this asset.")
    with db(request).transaction(write=True) as session:
        locked_portfolio(session, who.id)
        current = session.scalar(select(PriceAlert).where(PriceAlert.user_id == who.id, PriceAlert.symbol == asset.symbol,
                                  PriceAlert.condition == data.condition, PriceAlert.threshold == data.threshold))
        if current:
            return serialize_alert(current)
        if count(session, PriceAlert, PriceAlert.user_id == who.id) >= 100:
            raise ApiError(409, "too_many_alerts", "Delete an existing alert before creating another.")
        row = PriceAlert(user_id=who.id, symbol=asset.symbol, condition=data.condition, threshold=data.threshold)
        session.add(row)
        session.flush()
        return serialize_alert(row)


@router.delete("/alerts/{alert_id}", status_code=204)
def delete_alert(alert_id: str, request: Request, who: CurrentUser):
    with db(request).transaction(write=True) as session:
        locked_portfolio(session, who.id)
        session.execute(delete(PriceAlert).where(PriceAlert.user_id == who.id, PriceAlert.id == alert_id))
    return Response(status_code=204)


@router.get("/notifications")
def notifications(request: Request, who: CurrentUser, limit: int = Query(30, ge=1, le=100), offset: int = Query(0, ge=0)):
    with db(request).transaction() as session:
        own = Notification.user_id == who.id
        items = session.scalars(select(Notification).where(own).order_by(Notification.created_at.desc()).offset(offset).limit(limit))
        return {"items": [{"id": row.id, "message": row.message, "read": row.read, "created_at": utc(row.created_at)} for row in items],
                "unread": count(session, Notification, own, Notification.read.is_(False)), "total": count(session, Notification, own)}


@router.post("/notifications/{notification_id}/read", status_code=204)
def read_notification(notification_id: str, request: Request, who: CurrentUser):
    with db(request).transaction(write=True) as session:
        rule = Notification.user_id == who.id
        if notification_id != "all":
            rule = rule & (Notification.id == notification_id)
        session.execute(update(Notification).where(rule).values(read=True))
    return Response(status_code=204)


@router.get("/news/bookmarks")
def bookmarks(request: Request, who: CurrentUser):
    with db(request).transaction() as session:
        return {"items": list(session.scalars(select(NewsBookmark.article).where(NewsBookmark.user_id == who.id).order_by(NewsBookmark.created_at.desc())))}


@router.post("/news/bookmarks", status_code=201)
def add_bookmark(data: BookmarkInput, request: Request, who: CurrentUser):
    symbol = instrument(data.symbol).symbol if data.symbol else None
    source = news_feed(request.app.state.market, data.category, symbol)
    article = next((item for item in source if item["id"] == data.article_id), None)
    if not article:
        raise ApiError(404, "article_not_found", "The article is no longer available in this feed.")
    with db(request).transaction(write=True) as session:
        locked_portfolio(session, who.id)
        if not session.scalar(select(NewsBookmark.id).where(NewsBookmark.user_id == who.id, NewsBookmark.article_id == article["id"])):
            if count(session, NewsBookmark, NewsBookmark.user_id == who.id) >= 200:
                raise ApiError(409, "bookmarks_full", "Remove a saved article before adding another.")
            session.add(NewsBookmark(user_id=who.id, article_id=article["id"], article=article))
    return article


@router.delete("/news/bookmarks/{article_id}", status_code=204)
def remove_bookmark(article_id: str, request: Request, who: CurrentUser):
    with db(request).transaction(write=True) as session:
        session.execute(delete(NewsBookmark).where(NewsBookmark.user_id == who.id, NewsBookmark.article_id == article_id))
    return Response(status_code=204)
