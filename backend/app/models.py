from datetime import datetime, timezone
from decimal import Decimal
from uuid import uuid4

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Index, Integer, JSON, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def now():
    return datetime.now(timezone.utc)


def utc(value):
    if value is None or value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc) if value is not None else None
    return value.astimezone(timezone.utc)


def uid():
    return str(uuid4())


Money = Numeric(20, 2)
Quantity = Numeric(20, 8)
Price = Numeric(20, 8)


class Base(DeclarativeBase):
    pass


class Record:
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, nullable=False)


class Owned:
    user_id: Mapped[str] = mapped_column(ForeignKey("profiles.id", ondelete="CASCADE"), index=True)


class Profile(Record, Base):
    __tablename__ = "profiles"
    display_name: Mapped[str] = mapped_column(String(80), default="Trader")
    email: Mapped[str | None] = mapped_column(String(254))
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    last_seen: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, index=True)


class UserSettings(Owned, Base):
    __tablename__ = "user_settings"
    user_id: Mapped[str] = mapped_column(ForeignKey("profiles.id", ondelete="CASCADE"), primary_key=True)
    theme: Mapped[str] = mapped_column(String(8), default="dark")
    slippage_bps: Mapped[int] = mapped_column(Integer, default=5)
    email_alerts: Mapped[bool] = mapped_column(Boolean, default=False)


class Asset(Base):
    __tablename__ = "assets"
    symbol: Mapped[str] = mapped_column(String(24), primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    kind: Mapped[str] = mapped_column(String(12), index=True)
    sector: Mapped[str | None] = mapped_column(String(50), index=True)
    currency: Mapped[str] = mapped_column(String(3))


class MarketQuote(Record, Base):
    __tablename__ = "market_quotes"
    symbol: Mapped[str] = mapped_column(ForeignKey("assets.symbol"), index=True)
    source: Mapped[str] = mapped_column(String(40))
    mode: Mapped[str] = mapped_column(String(16))
    price: Mapped[Decimal] = mapped_column(Price)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    __table_args__ = (UniqueConstraint("symbol", "source", "timestamp"),)


class HistoricalPrice(Record, Base):
    __tablename__ = "historical_prices"
    symbol: Mapped[str] = mapped_column(ForeignKey("assets.symbol"), index=True)
    source: Mapped[str] = mapped_column(String(40))
    mode: Mapped[str] = mapped_column(String(16))
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    open: Mapped[Decimal] = mapped_column(Price)
    high: Mapped[Decimal] = mapped_column(Price)
    low: Mapped[Decimal] = mapped_column(Price)
    close: Mapped[Decimal] = mapped_column(Price)
    volume: Mapped[Decimal | None] = mapped_column(Quantity)
    __table_args__ = (UniqueConstraint("symbol", "source", "timestamp"),)


class Portfolio(Owned, Base):
    __tablename__ = "portfolios"
    user_id: Mapped[str] = mapped_column(ForeignKey("profiles.id", ondelete="CASCADE"), primary_key=True)
    cash: Mapped[Decimal] = mapped_column(Money, default=Decimal("100000.00"))
    capital: Mapped[Decimal] = mapped_column(Money, default=Decimal("100000.00"))
    realized_pnl: Mapped[Decimal] = mapped_column(Money, default=Decimal("0"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (CheckConstraint("cash >= 0", name="portfolio_cash_nonnegative"),)


class Holding(Owned, Base):
    __tablename__ = "holdings"
    user_id: Mapped[str] = mapped_column(ForeignKey("profiles.id", ondelete="CASCADE"), primary_key=True)
    symbol: Mapped[str] = mapped_column(ForeignKey("assets.symbol"), primary_key=True)
    quantity: Mapped[Decimal] = mapped_column(Quantity)
    cost: Mapped[Decimal] = mapped_column(Money)
    __table_args__ = (CheckConstraint("quantity >= 0 AND cost >= 0", name="holding_nonnegative"),)


class Order(Record, Owned, Base):
    __tablename__ = "orders"
    symbol: Mapped[str] = mapped_column(ForeignKey("assets.symbol"))
    side: Mapped[str] = mapped_column(String(4))
    kind: Mapped[str] = mapped_column(String(12))
    status: Mapped[str] = mapped_column(String(12))
    quantity: Mapped[Decimal] = mapped_column(Quantity)
    trigger_price: Mapped[Decimal | None] = mapped_column(Price)
    execution_price: Mapped[Decimal | None] = mapped_column(Price)
    fee: Mapped[Decimal] = mapped_column(Money, default=Decimal("0"))
    slippage_bps: Mapped[int] = mapped_column(Integer)
    idempotency_key: Mapped[str] = mapped_column(String(80))
    filled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    __table_args__ = (UniqueConstraint("user_id", "idempotency_key"), Index("ix_orders_user_status", "user_id", "status"), CheckConstraint("quantity > 0", name="order_positive_quantity"))


class Trade(Record, Owned, Base):
    __tablename__ = "trades"
    order_id: Mapped[str] = mapped_column(ForeignKey("orders.id", ondelete="CASCADE"), unique=True)
    symbol: Mapped[str] = mapped_column(ForeignKey("assets.symbol"))
    side: Mapped[str] = mapped_column(String(4))
    quantity: Mapped[Decimal] = mapped_column(Quantity)
    price: Mapped[Decimal] = mapped_column(Price)
    fee: Mapped[Decimal] = mapped_column(Money)
    realized_pnl: Mapped[Decimal] = mapped_column(Money)


class Transaction(Record, Owned, Base):
    __tablename__ = "transactions"
    trade_id: Mapped[str] = mapped_column(ForeignKey("trades.id", ondelete="CASCADE"), unique=True)
    symbol: Mapped[str] = mapped_column(ForeignKey("assets.symbol"))
    kind: Mapped[str] = mapped_column(String(4))
    quantity: Mapped[Decimal] = mapped_column(Quantity)
    price: Mapped[Decimal] = mapped_column(Price)
    amount: Mapped[Decimal] = mapped_column(Money)
    fee: Mapped[Decimal] = mapped_column(Money)
    __table_args__ = (Index("ix_transactions_user_time", "user_id", "created_at"),)


class Watchlist(Record, Owned, Base):
    __tablename__ = "watchlists"
    name: Mapped[str] = mapped_column(String(50), default="My watchlist")
    __table_args__ = (UniqueConstraint("user_id", "name"),)


class WatchlistItem(Base):
    __tablename__ = "watchlist_items"
    watchlist_id: Mapped[str] = mapped_column(ForeignKey("watchlists.id", ondelete="CASCADE"), primary_key=True)
    symbol: Mapped[str] = mapped_column(ForeignKey("assets.symbol"), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class PriceAlert(Record, Owned, Base):
    __tablename__ = "price_alerts"
    symbol: Mapped[str] = mapped_column(ForeignKey("assets.symbol"))
    condition: Mapped[str] = mapped_column(String(16))
    threshold: Mapped[Decimal] = mapped_column(Price)
    triggered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    __table_args__ = (UniqueConstraint("user_id", "symbol", "condition", "threshold"), Index("ix_alerts_pending", "user_id", "triggered_at"))


class Notification(Record, Owned, Base):
    __tablename__ = "notifications"
    alert_id: Mapped[str | None] = mapped_column(ForeignKey("price_alerts.id", ondelete="SET NULL"), unique=True)
    message: Mapped[str] = mapped_column(String(280))
    read: Mapped[bool] = mapped_column(Boolean, default=False)
    __table_args__ = (Index("ix_notifications_user_read", "user_id", "read"),)


class NewsBookmark(Record, Owned, Base):
    __tablename__ = "news_bookmarks"
    article_id: Mapped[str] = mapped_column(String(80))
    article: Mapped[dict] = mapped_column(JSON)
    __table_args__ = (UniqueConstraint("user_id", "article_id"),)


class BacktestResult(Record, Owned, Base):
    __tablename__ = "backtest_results"
    symbol: Mapped[str] = mapped_column(ForeignKey("assets.symbol"))
    strategy: Mapped[str] = mapped_column(String(16))
    metrics: Mapped[dict] = mapped_column(JSON)


class AIPrediction(Record, Owned, Base):
    __tablename__ = "ai_predictions"
    symbol: Mapped[str] = mapped_column(ForeignKey("assets.symbol"))
    results: Mapped[dict] = mapped_column(JSON)


class AuditLog(Record, Base):
    __tablename__ = "audit_logs"
    actor_id: Mapped[str | None] = mapped_column(ForeignKey("profiles.id", ondelete="SET NULL"), index=True)
    action: Mapped[str] = mapped_column(String(50), index=True)
    target: Mapped[str] = mapped_column(String(80))
    detail: Mapped[str | None] = mapped_column(Text)

