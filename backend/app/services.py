import csv
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from html import escape
from io import BytesIO, StringIO
import logging
import smtplib
from urllib.parse import urlparse

from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy import func, select

from .analytics import sentiment
from .market import CATALOG, simulated_quote
from .models import AuditLog, BacktestResult, Notification, Order, PriceAlert, Profile, UserSettings, Watchlist, WatchlistItem, now
from .trading import ledger, locked_portfolio, paper_price, portfolio_summary, process_pending, serialize_transaction

log = logging.getLogger("jebitrade.services")


def audit(session, actor_id, action, target, detail=None):
    session.add(AuditLog(actor_id=actor_id, action=action, target=target, detail=detail))


def demo_news():
    items = [
        ("market", None, "Simulated session recap: growth stocks lead gains", "Illustrative market breadth and index movement."),
        ("company", "TCS", "Sample earnings scenario: TCS reports a revenue beat", "Fictional earnings coverage for testing company filters."),
        ("crypto", "BTC", "Bitcoin simulation records a decline after volatile trading", "Synthetic market commentary for the demo feed."),
        ("company", "RELIANCE", "Sample energy desk update: Reliance outlines investment plans", "An illustrative company headline."),
        ("crypto", "ETH", "Ethereum demo snapshot shows steady trading volume", "Illustrative coverage of spot volumes."),
    ]
    date = now().replace(hour=8, minute=0, second=0, microsecond=0)
    return [{"id": f"sim-{index}", "category": kind, "symbol": symbol, "title": headline, "summary": summary,
             "source": "JebiTrade demo desk", "published_at": (date - timedelta(days=index)).isoformat(),
             "url": None, "mode": "simulated", "sentiment": sentiment(headline)}
            for index, (kind, symbol, headline, summary) in enumerate(items)]


def news_feed(market, category, symbol):
    if market.settings.finnhub_api_key:
        def load():
            if category == "company" and symbol and symbol in CATALOG and CATALOG[symbol].external_id:
                date = now().date()
                rows = market.finnhub("company-news", {"symbol": CATALOG[symbol].external_id, "from": str(date - timedelta(days=7)), "to": str(date)})
            elif category == "company":
                return []
            else:
                rows = market.finnhub("news", {"category": "crypto" if category == "crypto" else "general"})
            articles = []
            for row in rows[:100]:
                url = urlparse(row.get("url", ""))
                if not (url.scheme == "https" and url.hostname and not url.username and not url.password):
                    continue
                headline = str(row.get("headline", ""))[:280]
                if not headline:
                    continue
                if symbol and category != "company":
                    related = str(row.get("related") or "").upper().replace(" ", "").split(",")
                    name = CATALOG[symbol].name.lower()
                    if symbol not in related and name not in headline.lower():
                        continue
                articles.append({"id": "fh-" + str(row["id"]), "category": category, "symbol": symbol, "title": headline,
                                 "summary": "", "source": str(row.get("source", "Finnhub"))[:80], "url": url.geturl(),
                                 "published_at": datetime.fromtimestamp(row["datetime"], timezone.utc).isoformat(),
                                 "mode": "provider", "sentiment": sentiment(headline)})
            return articles
        data = market.cached(f"news:{category}:{symbol}", 300, load)
        if data:
            return data
    return [item for item in demo_news() if (category == "all" or item["category"] == category) and (not symbol or item["symbol"] == symbol)]


def list_symbols(session, user_id):
    return list(session.scalars(select(WatchlistItem.symbol).join(Watchlist).where(Watchlist.user_id == user_id).order_by(WatchlistItem.created_at)))


def evaluate_alerts(session, user_id, settings):
    profile = session.get(Profile, user_id)
    if not profile or not profile.active:
        return []
    locked_portfolio(session, user_id)
    alerts = session.scalars(select(PriceAlert).where(PriceAlert.user_id == user_id, PriceAlert.triggered_at.is_(None)).with_for_update()).all()
    preferences = session.get(UserSettings, user_id)
    watchlist = set(list_symbols(session, user_id)) if alerts else set()
    emails = []
    for alert in alerts:
        asset = CATALOG[alert.symbol]
        data = simulated_quote(asset)
        price = paper_price(alert.symbol)
        threshold = float(alert.threshold)
        if alert.condition == "above":
            triggered = price >= alert.threshold
        elif alert.condition == "below":
            triggered = price <= alert.threshold
        elif alert.condition == "change":
            triggered = abs(data["change"]) >= threshold
        else:
            triggered = data["volume"] is not None and data["volume"] >= threshold
        if not triggered:
            continue
        alert.triggered_at = now()
        message = f"{alert.symbol} hit your simulated {alert.condition} threshold of {alert.threshold.normalize():f}."
        if alert.symbol in watchlist:
            message = "Watchlist · " + message
        session.add(Notification(user_id=user_id, alert_id=alert.id, message=message))
        if preferences.email_alerts and profile.email and settings.smtp_host:
            emails.append((profile.email, message))
    return emails


def deliver_alerts(settings, emails):
    if not emails:
        return
    try:
        with smtplib.SMTP_SSL(settings.smtp_host, settings.smtp_port, timeout=5) as service:
            if settings.smtp_user:
                service.login(settings.smtp_user, settings.smtp_password)
            for address, text in emails:
                message = EmailMessage()
                message["From"] = settings.smtp_from
                message["To"] = address
                message["Subject"] = "JebiTrade paper alert"
                message.set_content(text)
                service.send_message(message)
    except (OSError, smtplib.SMTPException):
        log.warning("Alert email delivery failed")


def monitor(db, settings):
    with db.transaction() as session:
        open_orders = select(Order.user_id).join(Profile, Profile.id == Order.user_id).where(Order.status == "pending", Profile.active.is_(True))
        open_alerts = select(PriceAlert.user_id).join(Profile, Profile.id == PriceAlert.user_id).where(PriceAlert.triggered_at.is_(None), Profile.active.is_(True))
        accounts = list(session.scalars(open_orders.union(open_alerts)))
    for user_id in accounts:
        try:
            with db.transaction(write=True) as session:
                process_pending(session, user_id)
                emails = evaluate_alerts(session, user_id, settings)
            deliver_alerts(settings, emails)
        except Exception:
            log.error("Monitoring transaction failed")


def safe_cell(value):
    output = str(value) if value is not None else ""
    return "'" + output if isinstance(value, str) and output.startswith(("=", "+", "-", "@", "\t", "\r")) else output


def csv_bytes(headers, rows):
    text = StringIO(newline="")
    writer = csv.writer(text)
    writer.writerow(headers)
    writer.writerows([safe_cell(cell) for cell in row] for row in rows)
    return text.getvalue().encode("utf-8-sig")


def report_rows(session, user_id, kind):
    if kind == "transactions":
        entries = [serialize_transaction(row) for row in ledger(session, user_id, limit=2500)]
        keys = ("created_at", "symbol", "kind", "quantity", "price", "amount", "fee")
        return list(keys), [[entry[key] for key in keys] for entry in entries]
    if kind == "backtests":
        items = session.scalars(select(BacktestResult).where(BacktestResult.user_id == user_id).order_by(BacktestResult.created_at.desc()).limit(200))
        return ["Date UTC", "Asset", "Strategy", "Return", "Drawdown", "Source"], [
            [item.created_at.date(), item.symbol, item.strategy, item.metrics["total_return"], item.metrics["max_drawdown"], item.metrics.get("mode")] for item in items
        ]
    portfolio = portfolio_summary(session, user_id)
    if kind == "portfolio":
        return ["Asset", "Shares", "Average cost INR", "Mark INR", "Value INR", "P&L INR"], [
            [item[key] for key in ("symbol", "quantity", "average_price", "price", "value", "pnl")] for item in portfolio["holdings"]
        ] + [["CASH", "", "", "", portfolio["cash"], ""]]
    if kind == "performance":
        return ["Date UTC", "Portfolio INR", "Benchmark INR"], [[item["time"], item["value"], item["benchmark"]] for item in portfolio["performance"]]
    if kind == "pnl":
        return ["Metric", "Value INR"], [[name, portfolio[key]] for name, key in (("Daily", "daily_pnl"), ("Total", "pnl"), ("Realized", "realized_pnl"), ("Unrealized", "unrealized_pnl"))]
    from .analytics import risk_summary
    result = risk_summary(portfolio)
    return ["Metric", "Value"], [[key.replace("_", " ").title(), result[key]] for key in (
        "classification", "score", "volatility", "max_drawdown", "var_95", "concentration", "effective_holdings", "observations")]


def pdf_bytes(title, headers, rows):
    buffer = BytesIO()
    document = SimpleDocTemplate(buffer, rightMargin=30, leftMargin=30, topMargin=34, bottomMargin=32)
    styles = getSampleStyleSheet()
    body = styles["BodyText"].clone("table")
    body.fontSize = 8
    body.leading = 11
    table_rows = [[Paragraph(escape(str(cell)) if cell is not None else "", body) for cell in row] for row in [headers, *rows]]
    table = Table(table_rows, colWidths=[document.width / len(headers)] * len(headers), repeatRows=1)
    table.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#c6eee1")),
                               ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#edf3f8")]),
                               ("VALIGN", (0, 0), (-1, -1), "TOP")]))
    subtitle = "Paper trading and research. Generated " + now().strftime("%Y-%m-%d %H:%M UTC") + "."
    document.build([Paragraph(escape(title), styles["Title"]), Paragraph(subtitle, styles["Normal"]), Spacer(1, 15), table])
    return buffer.getvalue()


def count(session, model, *conditions):
    return session.scalar(select(func.count()).select_from(model).where(*conditions))
