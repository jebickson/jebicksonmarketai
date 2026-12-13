# JebiTrade AI

**Real-Time Financial Trading & Analytics Platform**  
Developed by **Jebickson** · [Portfolio](https://jebickson.vercel.app) · [GitHub](https://github.com/jebickson)

JebiTrade AI is a financial research and paper-trading terminal. It combines provider-labelled quotes and charts, a private INR paper portfolio, strategy backtesting, news and experimental ML. Every paper account starts with ₹100,000 in virtual capital. Anonymous demo workspaces seed several positions, transactions and a watchlist.

## What you can demonstrate

1. Open the dashboard and search for BTC or NIFTY50. Inspect source, timestamp and data mode. Switch among candles, line and area, compare assets, and overlay technical indicators.
2. Place a simulated market buy or a pending limit order, review the execution ledger, then open portfolio allocation, P&L and the Nifty 50 comparison.
3. Run one of four strategies. Review close-to-next-open fills, fees, equity, benchmark, drawdown and win rate.
4. Run an experimental ML analysis. Compare MAE and RMSE with the current-close baseline and classification with the training-majority baseline. Review data provenance and limitations.
5. Set a simulated price alert, check alerts, mark the notification as read, and export a portfolio or risk report as CSV or PDF.

## Architecture

```mermaid
flowchart LR
  Web[Next.js terminal] -->|Same-origin REST| API[FastAPI]
  Web <-->|Market snapshots| WS[WebSocket]
  Web <-->|Email confirmation and sessions| Auth[Supabase Auth]
  API -->|Verify access token and email| Auth
  API -->|Atomic paper ledger and user data| PG[(PostgreSQL / local SQLite)]
  API -->|Cached requests| Providers[Finnhub / Alpha Vantage / CoinGecko]
  API --> Research[Pandas / NumPy / scikit-learn]
  API --> PDF[CSV / PDF reports]
  Providers -.-> Redis[(Optional Redis cache)]
  WS --> Providers
  API -.-> Monitor[Optional alerts and order monitor]
```

| Layer | Stack |
| --- | --- |
| Web | Next.js App Router, TypeScript, Tailwind, shadcn/ui button primitive, Framer Motion, Lightweight Charts, Recharts, Lucide, TanStack Query, Zustand |
| API | FastAPI, Pydantic, SQLAlchemy, HTTPX, Uvicorn, WebSockets |
| Data | PostgreSQL on Supabase, SQLite for local demo, optional Redis |
| Analytics | Pandas, NumPy, Linear Regression, Random Forest, Isolation Forest |
| Delivery | Vercel, Render Blueprint, Docker Compose, GitHub Actions |

## Run locally on Windows

Install Node.js 22.18+ and Python 3.14 with pip, or use [uv](https://docs.astral.sh/uv/getting-started/installation/) to install Python. The default setup uses SQLite and simulated market data.

From the project root, install dependencies:

```powershell
uv python install 3.14
uv venv --python 3.14
uv pip install -r backend/requirements-dev.txt
Set-Location frontend
npm.cmd ci --no-audit
Set-Location ..
```

In terminal 1, start the backend:

```powershell
Set-Location backend
..\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

In terminal 2, start the frontend:

```powershell
Set-Location frontend
npm.cmd run dev -- --hostname 127.0.0.1
```

- Frontend and demo: [http://localhost:3000](http://localhost:3000)
- FastAPI: [http://127.0.0.1:8000](http://127.0.0.1:8000)
- Swagger: [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)
- Health: [http://127.0.0.1:8000/health](http://127.0.0.1:8000/health)

Open **Explore the demo** with no API keys. The browser stores an anonymous bearer token for up to 48 hours. Set a stable local `DEMO_SECRET` to preserve that token across API restarts. Sessions do not renew automatically. Clearing browser storage or starting a new browser profile creates a separate demo workspace.

### Docker Compose and PostgreSQL

```powershell
powershell -ExecutionPolicy Bypass -File scripts/setup-compose.ps1
docker compose up --build --wait
```

The setup script creates a local root `.env` with generated secrets. Compose starts PostgreSQL, applies the SQL migration and exposes ports 3000 and 8000 on loopback. To use Redis, set `REDIS_URL=redis://redis:6379/0` in the root `.env`, then use `docker compose --profile redis up --build --wait`. Use `docker compose stop` to stop services and preserve the database volume.

To point a native backend at PostgreSQL, copy `backend/.env.example` to `backend/.env` and set `DATABASE_URL`. Run `..\.venv\Scripts\python.exe -m app.migrate` from `backend` before starting Uvicorn. The migration runner serializes and records migrations. Keep credentials and generated database files out of Git.

## Environment

| Variable | Where | When needed |
| --- | --- | --- |
| `BACKEND_URL` | Next.js server/build | API base URL. Defaults to `http://127.0.0.1:8000`. Build again after changing it. |
| `NEXT_PUBLIC_BACKEND_WS` | Next.js build | WebSocket origin, e.g. `wss://your-api.onrender.com`. Browser polls when the socket is unavailable. |
| `NEXT_PUBLIC_SITE_URL` | Next.js build | Canonical frontend origin for email redirects. |
| `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY` | Next.js build | Required for email accounts. Both values are public client configuration. |
| `APP_ENV`, `DATABASE_URL`, `FRONTEND_ORIGINS` | API | Production requires PostgreSQL and explicit HTTPS frontend origins. |
| `ENABLE_DEMO`, `DEMO_SECRET` | API | Demo access toggle and signing key. Production demo requires at least 32 characters. |
| `SUPABASE_URL`, `SUPABASE_PUBLISHABLE_KEY` | API | Verify Supabase access tokens and confirmed email. Match the frontend project. |
| `ADMIN_USER_IDS` | API | Optional comma-separated verified Supabase Auth UUIDs. |
| `FINNHUB_API_KEY`, `FINNHUB_LIVE_ENTITLEMENT` | API | Optional US equity quotes, upstream trade streaming, fundamentals and news. Set the entitlement flag only when the feed licence permits live display. |
| `ALPHA_VANTAGE_API_KEY` | API | Optional US daily history and fallback stock/FX quotes. Coverage and history depend on plan. |
| `COINGECKO_DEMO_API_KEY` | API | Optional cryptocurrency quotes and available OHLC history. |
| `BACKGROUND_MONITOR`, `MONITOR_SECONDS` | API | Pending order / one-shot alert monitoring. Defaults to disabled and 60 seconds. Manual refresh is always available. |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM` | API | Optional SSL SMTP delivery of paper alerts for verified accounts with email alerts enabled. Default port 465. This is separate from Supabase authentication email. |
| `REDIS_URL` | API | Optional shared provider response cache. |

## Verification

Run backend tests with the SQLite fixture, including a mocked Supabase verification endpoint. Run the same suite against an isolated migrated PostgreSQL database by setting `JEBITRADE_TEST_DATABASE_URL`. Use a dedicated test database.

```powershell
Set-Location backend
..\.venv\Scripts\python.exe -m pytest -q
Set-Location ../frontend
npm.cmd test
npm.cmd run typecheck
npm.cmd run build
npx.cmd playwright install chromium
npm.cmd run test:e2e
```

Keep the backend running during Playwright tests. To use installed Chrome instead of installing Chromium, run `$env:PLAYWRIGHT_CHANNEL='chrome'`. GitHub Actions runs the SQLite and PostgreSQL suites, TypeScript, production build and desktop, tablet and mobile browser checks.

## Deployment and ownership

Follow the [deployment guide](docs/deployment.md) for the dedicated repository push, Supabase email configuration and migration, Render and Vercel. Neither cloud service is provisioned by local setup.

## Security and data handling

- Supabase Auth verifies account JWTs and email status. FastAPI checks ownership and administrator authorization independently of the UI. Demo JWTs have a distinct issuer and signing secret.
- Private API operations use the Authorization header. The server does not accept an ambient authentication cookie as API authorization. The auth callback exchanges a one-time PKCE code and has fixed destinations.
- PostgreSQL migrations enable RLS and revoke direct anon, authenticated and service-role grants on application tables. FastAPI uses the database connection server-side and explicitly scopes account queries by verified user ID. Do not publish the server connection string.
- Paper balance, positions, executions and ledger writes share one transaction. PostgreSQL serializes account mutations using the portfolio row lock. SQLite uses an immediate transaction. Idempotency keys apply per account.
- Provider requests have timeouts, retries and rate-limit backoff. API rate limits and error summaries are per process. Audit rows record trading requests and administrative changes. Next.js and FastAPI send security headers and avoid exposing secrets in error bodies.

## Known limitations and next improvements

- The curated universe ships with deterministic simulation for Indian instruments and indices. An Indian provider adapter, exchange holiday calendars and broader symbol discovery are future work.
- Provider data can be delayed, unavailable or limited by subscription and coverage. Missing fundamentals remain unavailable. The Redis or process cache serves provider data. The market snapshot tables support future durable ingestion. Choose **Simulated** as the history source when a provider returns too few bars for a backtest or ML holdout.
- The paper engine uses simulated marks and FX conversions throughout. Conditional orders are long-only and pending orders do not reserve cash or shares. A condition can trigger and then be rejected if funds or holdings are no longer available. Free Render instances can sleep, pausing background work and streaming.
- Indicator VWAP is cumulative across the selected volume-bearing bars and is not an intraday reset. Analytics operate on available daily price bars without dividend adjustments, exchange-specific market events or liquidity modelling.
- The assistant explains a curated set of concepts. Forecasts use one chronological holdout without calibrated intervals. Current risk estimates describe a simulated portfolio path. News sentiment uses a transparent headline lexicon.
- Email alert delivery is best effort. A failed email does not roll back an in-app notification. Demo account records remain isolated after expiry. Add scheduled retention and a durable email outbox before operating a large public demo.
- Account confirmation, reset delivery, provider entitlements and hosted deployment require external configuration. Review market data redistribution and news licence terms for your deployment.

## Financial risk disclosure

JebiTrade AI is for education and research. It does not transmit orders to a broker. Simulated performance and experimental projections cannot predict investment outcomes. Real trading can lead to losses.
