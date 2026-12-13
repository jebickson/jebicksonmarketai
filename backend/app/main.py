import asyncio
from collections import Counter, deque
from contextlib import asynccontextmanager, suppress
from datetime import datetime, timezone
import logging
from threading import Lock
from time import monotonic
from uuid import uuid4

from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from starlette.exceptions import HTTPException

from . import account_routes, market_routes, research_routes
from .auth import Auth
from .config import settings as default_settings
from .db import Database
from .errors import ApiError
from .market import CATALOG, Market
from .models import Asset, Base
from .services import monitor
from .stream import QuoteStream

log = logging.getLogger("jebitrade")
logging.basicConfig(level=logging.INFO)
logging.getLogger("httpx").setLevel(logging.WARNING)


class Telemetry:
    def __init__(self):
        self.lock = Lock()
        self.metrics = Counter()
        self.errors = deque(maxlen=50)
        self.rates = {}
        self.window = -1

    def allowed(self, key, budget):
        tick = int(monotonic() // 60)
        with self.lock:
            if tick != self.window:
                self.rates.clear()
                self.window = tick
            if key not in self.rates and len(self.rates) > 20000:
                return False
            used = self.rates[key] = self.rates.get(key, 0) + 1
            return used <= budget

    def track(self, request_id, status, route):
        with self.lock:
            self.metrics[f"{status // 100}xx"] += 1
            if status >= 500:
                self.errors.appendleft({"request_id": request_id, "route": route, "status": status,
                                        "timestamp": datetime.now(timezone.utc).isoformat()})

    def snapshot(self):
        with self.lock:
            return {"responses": dict(self.metrics), "errors": list(self.errors), "scope": "current API process"}


def error(status, code, message, request_id=None, headers=None):
    if status == 401:
        headers = {**(headers or {}), "WWW-Authenticate": "Bearer"}
    return JSONResponse({"error": {"code": code, "message": message, "request_id": request_id}}, status_code=status, headers=headers)


def provision_assets(db):
    with db.transaction(write=True) as session:
        insert = sqlite_insert if db.sqlite else pg_insert
        entries = [{"symbol": a.symbol, "name": a.name, "kind": a.kind, "sector": a.sector, "currency": a.currency} for a in CATALOG.values()]
        session.execute(insert(Asset).values(entries).on_conflict_do_nothing(index_elements=["symbol"]))


def create_app(settings=default_settings):
    db = Database(settings.database_url)

    async def monitor_loop():
        while True:
            await asyncio.to_thread(monitor, db, settings)
            await asyncio.sleep(settings.monitor_seconds)

    @asynccontextmanager
    async def lifespan(app):
        if db.sqlite:
            await asyncio.to_thread(Base.metadata.create_all, db.engine)
        await asyncio.to_thread(provision_assets, db)
        app.state.stream = QuoteStream(app.state.market, settings)
        stream = asyncio.create_task(app.state.stream.run())
        watch = asyncio.create_task(monitor_loop()) if settings.background_monitor else None
        try:
            yield
        finally:
            for task in (stream, watch):
                if task:
                    task.cancel()
                    with suppress(asyncio.CancelledError):
                        await task
            app.state.market.close()
            app.state.auth.http.close()
            db.engine.dispose()

    app = FastAPI(title="JebiTrade AI", version="1.0.0", description="Financial research and INR paper trading API. All executions are simulated.", lifespan=lifespan,
                  swagger_ui_parameters={"persistAuthorization": False})
    app.state.db = db
    app.state.market = Market(settings)
    app.state.auth = Auth(settings)
    app.state.settings = settings
    app.state.telemetry = Telemetry()
    app.add_middleware(CORSMiddleware, allow_origins=settings.origins, allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
                       allow_headers=["Authorization", "Content-Type", "Idempotency-Key"], expose_headers=["X-Request-ID", "Content-Disposition"])

    @app.middleware("http")
    async def request_middleware(request: Request, call_next):
        request_id = str(uuid4())
        request.state.request_id = request_id
        path = request.url.path
        host = request.client.host if request.client else "unknown"
        budget = 35 if path == "/v1/auth/demo" else 360
        bucket = "demo" if path == "/v1/auth/demo" else "api"
        if path.startswith("/v1") and not app.state.telemetry.allowed((host, bucket), budget):
            response = error(429, "rate_limited", "Too many requests. Retry in a minute.", request_id, {"Retry-After": "60"})
        elif request.headers.get("content-length", "0").isdigit() and int(request.headers.get("content-length", "0")) > 128_000:
            response = error(413, "body_too_large", "The request body is too large.", request_id)
        else:
            try:
                response = await call_next(request)
            except Exception as exc:
                log.error("Request %s failed (%s)", request_id, type(exc).__name__)
                response = error(500, "internal_error", "The request could not be completed.", request_id)
        route = getattr(request.scope.get("route"), "path", "unmatched")
        app.state.telemetry.track(request_id, response.status_code, route)
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        if path.startswith("/v1"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(ApiError)
    async def api_error(request: Request, exc: ApiError):
        return error(exc.status, exc.code, exc.message, request.state.request_id)

    @app.exception_handler(RequestValidationError)
    async def invalid(request: Request, exc: RequestValidationError):
        issues = exc.errors()
        field = ".".join(str(part) for part in issues[0]["loc"] if part not in {"body", "query", "path", "header"})
        message = "Invalid request data" + (" for " + field if field else "") + "."
        return error(422, "validation_error", message, request.state.request_id)

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, exc: HTTPException):
        return error(exc.status_code, "http_error", "Route not found." if exc.status_code == 404 else "Request not allowed.", request.state.request_id)

    @app.get("/health", tags=["Operations"])
    def health():
        with db.transaction() as session:
            session.execute(text("SELECT 1"))
        return {"status": "ok", "database": "ok"}

    @app.get("/v1/auth/status", tags=["Operations"])
    def auth_status():
        return {"demo_enabled": settings.enable_demo, "supabase_configured": bool(settings.supabase_url)}

    @app.websocket("/ws/markets")
    async def market_ws(socket: WebSocket):
        if socket.headers.get("origin") not in settings.origins or not app.state.stream.available():
            await socket.close(code=1008)
            return
        await socket.accept()
        try:
            await app.state.stream.subscribe(socket)
        except (WebSocketDisconnect, RuntimeError, TimeoutError):
            pass

    for router in (market_routes.router, account_routes.router, research_routes.router):
        app.include_router(router, prefix="/v1")
    return app


app = create_app()
