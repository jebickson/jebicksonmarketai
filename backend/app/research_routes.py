from datetime import date, timedelta
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Query, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import select

from .analytics import backtest, ml_analysis, risk_summary
from .dependencies import Admin, CurrentUser
from .errors import ApiError
from .market import instrument
from .models import AIPrediction, AuditLog, BacktestResult, Profile, Trade, now, utc
from .services import audit, count, csv_bytes, pdf_bytes, report_rows
from .trading import portfolio_summary

router = APIRouter(tags=["Analytics, reports and administration"])


class ResearchInput(BaseModel):
    symbol: str = Field(min_length=1, max_length=24)
    days: int = Field(default=365, ge=75, le=1826)
    start: date | None = None
    end: date | None = None
    simulated: bool = False


class BacktestInput(ResearchInput):
    strategy: Literal["sma", "rsi", "macd", "bollinger"] = "sma"
    capital: float = Field(default=100000, gt=0, le=1e9)
    fee_bps: float = Field(default=10, ge=0, le=500)
    slippage_bps: float = Field(default=5, ge=0, le=500)


def get_history(request, data):
    asset = instrument(data.symbol)
    return asset, request.app.state.market.history(asset.symbol, data.days, data.start, data.end, data.simulated)


@router.post("/ai/predictions")
def predictions(data: ResearchInput, request: Request, who: CurrentUser):
    asset, series = get_history(request, data)
    result = ml_analysis(series["candles"], periods=365 if asset.kind == "crypto" else 252)
    result.update({key: series[key] for key in ("mode", "source", "currency")})
    with request.app.state.db.transaction(write=True) as session:
        entry = AIPrediction(user_id=who.id, symbol=asset.symbol, results=result)
        session.add(entry)
        session.flush()
        return {"id": entry.id, **result}


@router.post("/backtests")
def run_backtest(data: BacktestInput, request: Request, who: CurrentUser):
    asset, series = get_history(request, data)
    result = backtest(series["candles"], data.strategy, data.capital, data.fee_bps, data.slippage_bps, periods=365 if asset.kind == "crypto" else 252)
    result.update({key: series[key] for key in ("mode", "source", "currency")})
    with request.app.state.db.transaction(write=True) as session:
        entry = BacktestResult(user_id=who.id, symbol=asset.symbol, strategy=data.strategy, metrics=result)
        session.add(entry)
        session.flush()
        return {"id": entry.id, **result}


@router.get("/backtests")
def saved_backtests(request: Request, who: CurrentUser, limit: int = Query(20, ge=1, le=50)):
    with request.app.state.db.transaction() as session:
        rows = session.scalars(select(BacktestResult).where(BacktestResult.user_id == who.id).order_by(BacktestResult.created_at.desc()).limit(limit))
        return {"items": [{"id": row.id, "symbol": row.symbol, "strategy": row.strategy, "created_at": utc(row.created_at),
                           "total_return": row.metrics["total_return"], "mode": row.metrics["mode"]} for row in rows]}


@router.get("/backtests/{result_id}")
def saved_backtest(result_id: UUID, request: Request, who: CurrentUser):
    with request.app.state.db.transaction() as session:
        row = session.scalar(select(BacktestResult).where(BacktestResult.id == str(result_id), BacktestResult.user_id == who.id))
        if row is None:
            raise ApiError(404, "backtest_not_found", "Backtest not found.")
        return {"id": row.id, "symbol": row.symbol, "strategy": row.strategy, **row.metrics}


@router.get("/risk")
def risk(request: Request, who: CurrentUser):
    with request.app.state.db.transaction() as session:
        return risk_summary(portfolio_summary(session, who.id, days=90))


@router.get("/reports/{kind}")
def reports(kind: Literal["performance", "portfolio", "transactions", "pnl", "risk", "backtests"], request: Request,
            who: CurrentUser, format: Literal["json", "csv", "pdf"] = "json"):
    with request.app.state.db.transaction() as session:
        headers, rows = report_rows(session, who.id, kind)
    if format == "json":
        return {"columns": headers, "rows": rows, "mode": "paper trading and research"}
    payload = csv_bytes(headers, rows) if format == "csv" else pdf_bytes("JebiTrade " + kind.title(), headers, rows)
    media = "text/csv" if format == "csv" else "application/pdf"
    return Response(payload, media_type=media, headers={"Content-Disposition": f'attachment; filename="jebitrade-{kind}.{format}"'})


@router.get("/admin/stats")
def stats(request: Request, who: Admin):
    with request.app.state.db.transaction() as session:
        registered = Profile.is_demo.is_(False)
        active = Profile.active.is_(True) & (Profile.last_seen >= now() - timedelta(days=30))
        return {"users": count(session, Profile, registered), "active": count(session, Profile, registered, active),
                "demo_workspaces": count(session, Profile, Profile.is_demo.is_(True)), "trades": count(session, Trade),
                "providers": request.app.state.market.provider_status(), "usage": request.app.state.telemetry.snapshot(),
                "system": {"database": "reachable", "background_monitor": request.app.state.settings.background_monitor}}


@router.get("/admin/users")
def users(request: Request, who: Admin, offset: int = Query(0, ge=0), limit: int = Query(25, ge=1, le=100)):
    with request.app.state.db.transaction() as session:
        registered = Profile.is_demo.is_(False)
        rows = session.scalars(select(Profile).where(registered).order_by(Profile.created_at.desc()).offset(offset).limit(limit))
        return {"items": [{"id": row.id, "display_name": row.display_name, "active": row.active, "last_seen": utc(row.last_seen)}
                          for row in rows], "total": count(session, Profile, registered)}


class UserAccess(BaseModel):
    active: bool


@router.patch("/admin/users/{user_id}")
def user_access(user_id: UUID, data: UserAccess, request: Request, who: Admin):
    user_id = str(user_id)
    if user_id in request.app.state.settings.admins:
        raise ApiError(409, "protected_account", "Administrator access is controlled by deployment configuration.")
    with request.app.state.db.transaction(write=True) as session:
        profile = session.get(Profile, user_id)
        if profile is None or profile.is_demo:
            raise ApiError(404, "user_not_found", "User not found.")
        profile.active = data.active
        audit(session, who.id, "admin.user_access", user_id, "enabled" if data.active else "disabled")
    return {"active": data.active}


@router.get("/admin/audit")
def audits(request: Request, who: Admin, offset: int = Query(0, ge=0), limit: int = Query(30, ge=1, le=100)):
    with request.app.state.db.transaction() as session:
        rows = session.scalars(select(AuditLog).order_by(AuditLog.created_at.desc()).offset(offset).limit(limit))
        return {"items": [{"id": row.id, "actor_id": row.actor_id, "action": row.action, "target": row.target,
                           "detail": row.detail, "created_at": utc(row.created_at)} for row in rows], "total": count(session, AuditLog)}
