from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from uuid import uuid4

import httpx
import jwt
import pytest
from sqlalchemy import func, select

from app.models import AuditLog, Order, Trade


def json_body(response):
    assert response.is_success, response.text
    return response.json()


def order(client, demo, key=None, **overrides):
    return client.post("/v1/orders", headers={**demo, "Idempotency-Key": key or str(uuid4())},
                       json={"symbol": "RELIANCE", "quantity": "1", "side": "buy", **overrides})


def test_public_markets_and_schema(client):
    assert client.get("/health").json()["status"] == "ok"
    assert "/v1/orders" in client.get("/openapi.json").json()["paths"]
    listed = json_body(client.get("/v1/markets?q=bitcoin"))
    assert [item["symbol"] for item in listed["items"]] == ["BTC"]
    assert listed["items"][0]["mode"] == "simulated"
    assert listed["items"][0]["timestamp"]
    assert client.get("/v1/markets/DOESNOTEXIST/quote").status_code == 404
    assert client.get("/v1/markets/BTC/history?start=2025-01-15&end=2025-01-12").status_code == 422


def test_seed_and_decimal_ledger(client, demo):
    before = json_body(client.get("/v1/portfolio", headers=demo))
    assert len(before["holdings"]) == 4
    assert Decimal(str(before["cash"])) < 100000
    filled = json_body(order(client, demo, quantity="2.5"))
    assert filled["status"] == "filled"
    after = json_body(client.get("/v1/portfolio", headers=demo))
    results = json_body(client.get("/v1/transactions", headers=demo))
    cost = Decimal(str(before["cash"])) - Decimal(str(after["cash"]))
    assert cost == -Decimal(str(results["items"][0]["amount"]))
    assert Decimal(str(after["pnl"])) == Decimal(str(after["equity"])) - 100000
    assert Decimal(str(after["unrealized_pnl"])) + Decimal(str(after["realized_pnl"])) == Decimal(str(after["pnl"]))
    assert after["effective_holdings"] > 1


def test_idempotent_duplicate_and_conflict(client, demo):
    key = str(uuid4())
    first = json_body(order(client, demo, key))
    second = json_body(order(client, demo, key))
    assert first == second
    assert order(client, demo, key, quantity="3").status_code == 409


def test_concurrent_orders_are_atomic(client, application, demo):
    account = json_body(client.get("/v1/profile", headers=demo))["id"]
    key = str(uuid4())
    with ThreadPoolExecutor(max_workers=4) as pool:
        duplicates = list(pool.map(lambda _: order(client, demo, key), range(4)))
    assert {entry.status_code for entry in duplicates} == {201}
    assert len({entry.json()["id"] for entry in duplicates}) == 1
    with application.state.db.transaction() as session:
        assert session.scalar(select(func.count()).select_from(Order).where(Order.user_id == account)) == 5
        assert session.scalar(select(func.count()).select_from(Trade).where(Trade.user_id == account)) == 5
        assert session.scalar(select(func.count()).select_from(AuditLog).where(AuditLog.actor_id == account, AuditLog.action == "paper.order")) == 1
    cash = Decimal(str(json_body(client.get("/v1/portfolio", headers=demo))["cash"]))
    price = Decimal(str(json_body(client.get("/v1/paper/RELIANCE/price", headers=demo))["price"]))
    quantity = (cash / price * Decimal(".65")).quantize(Decimal(".001"))
    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(lambda _: order(client, demo, quantity=str(quantity)), range(2)))
    assert sorted(entry.status_code for entry in outcomes) == [201, 409]
    assert Decimal(str(json_body(client.get("/v1/portfolio", headers=demo))["cash"])) >= 0


@pytest.mark.parametrize("quantity", ["0", "-1", "NaN", "0.000000001"])
def test_invalid_quantities(client, demo, quantity):
    response = order(client, demo, quantity=quantity)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


def test_pending_limit_cancel_and_triggered_protection(client, demo):
    pending = json_body(order(client, demo, kind="limit", trigger_price="1"))
    assert pending["status"] == "pending"
    cancelled = json_body(client.post(f"/v1/orders/{pending['id']}/cancel", headers=demo))
    assert cancelled["status"] == "cancelled"
    take = json_body(order(client, demo, side="sell", kind="take_profit", trigger_price="1"))
    assert take["status"] == "filled"
    assert Decimal(str(take["execution_price"])) >= 1
    stop = json_body(order(client, demo, side="sell", kind="stop_loss", trigger_price="10000000"))
    assert stop["status"] == "filled"
    assert order(client, demo, side="sell", quantity="10000").status_code == 409


def test_account_and_authorization(client, application, demo):
    assert client.get("/v1/portfolio").status_code == 401
    assert client.get("/v1/admin/stats", headers=demo).status_code == 403
    assert client.get("/v1/profile", headers={"Authorization": "Bearer invalid"}).status_code == 401
    other = {"Authorization": "Bearer " + json_body(client.post("/v1/auth/demo"))["token"]}
    pending = json_body(order(client, demo, kind="limit", trigger_price="1"))
    assert client.post(f"/v1/orders/{pending['id']}/cancel", headers=other).status_code == 404
    assert all(row["id"] != pending["id"] for row in json_body(client.get("/v1/orders", headers=other))["items"])
    assert client.patch("/v1/profile", json={"display_name": "Isolated user"}, headers=other).status_code == 200
    assert json_body(client.get("/v1/profile", headers=demo))["display_name"] != "Isolated user"


def test_supabase_verification_and_admin(client, application):
    user_id, admin_id, unverified = [str(uuid4()) for _ in range(3)]
    tokens = {jwt.encode({"sub": value, "iss": "https://auth.example.test/auth/v1"}, "test-secret-" * 4, algorithm="HS256"): value
              for value in (user_id, admin_id, unverified)}
    application.state.settings.admin_user_ids = admin_id
    auth = application.state.auth
    def identity(request):
        value = tokens.get(request.headers.get("authorization", "").split()[-1])
        if value:
            return httpx.Response(200, json={"id": value, "email": "trader@example.test", "email_confirmed_at": None if value == unverified else "2026-12-01T10:00:00Z"})
        return httpx.Response(401)
    auth.http.close()
    auth.http = httpx.Client(transport=httpx.MockTransport(identity))
    user, admin, invalid = [{"Authorization": "Bearer " + token} for token in tokens]
    assert client.get("/v1/profile", headers=invalid).status_code == 401
    assert Decimal(str(json_body(client.get("/v1/portfolio", headers=user))["cash"])) == 100000
    assert client.get("/v1/admin/stats", headers=user).status_code == 403
    assert json_body(client.get("/v1/profile", headers=admin))["administrator"] is True
    assert client.get("/v1/admin/stats", headers=admin).status_code == 200
    assert client.patch("/v1/admin/users/" + user_id, headers=admin, json={"active": False}).status_code == 200
    assert client.get("/v1/portfolio", headers=user).status_code == 403


def test_alert_notification_and_watchlist(client, demo):
    payload = {"symbol": "RELIANCE", "condition": "above", "threshold": "1"}
    first = json_body(client.post("/v1/alerts", json=payload, headers=demo))
    second = json_body(client.post("/v1/alerts", json=payload, headers=demo))
    assert first["id"] == second["id"]
    for _ in range(2):
        assert client.post("/v1/paper/refresh", headers=demo).is_success
    inbox = json_body(client.get("/v1/notifications", headers=demo))
    assert inbox["unread"] == 1
    assert inbox["items"][0]["message"].startswith("Watchlist")
    assert client.post("/v1/notifications/all/read", headers=demo).status_code == 204
    assert json_body(client.get("/v1/notifications", headers=demo))["unread"] == 0


def test_research_reports_exports_and_bookmarks(client, demo):
    backtest = json_body(client.post("/v1/backtests", json={"symbol": "NIFTY50"}, headers=demo))
    assert backtest["mode"] == "simulated"
    assert client.get("/v1/backtests/" + backtest["id"], headers=demo).status_code == 200
    assert json_body(client.post("/v1/ai/predictions", json={"symbol": "NIFTY50"}, headers=demo))["test_samples"] > 0
    assert client.get("/v1/risk", headers=demo).status_code == 200
    csv = client.get("/v1/reports/transactions?format=csv", headers=demo)
    assert csv.is_success and "RELIANCE" in csv.text
    pdf = client.get("/v1/reports/performance?format=pdf", headers=demo)
    assert pdf.is_success and pdf.content.startswith(b"%PDF")
    rows = json_body(client.get("/v1/screener?min_market_cap=1"))
    assert rows["items"] == []
    article = json_body(client.get("/v1/news"))["items"][0]
    assert client.post("/v1/news/bookmarks", json={"article_id": article["id"]}, headers=demo).status_code == 201
    assert len(json_body(client.get("/v1/news/bookmarks", headers=demo))["items"]) == 1


def test_websocket_snapshot_and_origin(client):
    with client.websocket_connect("/ws/markets", headers={"Origin": "http://localhost:3000"}) as socket:
        data = socket.receive_json()
        assert data["type"] == "snapshot"
        assert data["items"][0]["mode"] == "simulated"
