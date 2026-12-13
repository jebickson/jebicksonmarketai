# Deployment guide

The current workspace may be a subdirectory of a different repository. Publish this project as the root of a dedicated GitHub repository. Run the following commands inside the `jebicksontradeai` directory.

## 1. Push the dedicated GitHub repository

Create an empty repository named `jebicksontradeai` under `jebickson`. Leave the initial README, license and gitignore options off. Then run:

```powershell
git init -b main
git rev-parse --show-toplevel
git add --all
git status --short
git commit -m "Build JebiTrade AI financial terminal"
git remote add origin https://github.com/jebickson/jebicksontradeai.git
git push -u origin main
```

Verify the root printed by Git ends in `jebicksontradeai`. Only examples such as `.env.example` belong in the commit.

## 2. Configure Supabase

1. Create or select an authorized Supabase project. In **Project Settings → API Keys**, copy the project URL and publishable key. The publishable key is used on the frontend and backend. Keep privileged keys out of the application.
2. Open **Connect** and use the **Session pooler** connection string on port 5432 where IPv4 access is needed. Keep the username and project reference from Supabase, replace the password placeholder with the URL-encoded database password, and append `?sslmode=require` when no query string is present. Save it as `DATABASE_URL` in Render. The connection account must own or be able to create the application tables because startup applies migrations.
3. Open **Authentication → Providers → Email**, enable the provider and turn on **Confirm email**.
4. Open **Authentication → URL Configuration**. Set **Site URL** to your canonical frontend origin. Add these exact redirect URLs for local and production, substituting your deployment hostname:

   - `http://localhost:3000/auth/callback`
   - `http://localhost:3000/auth/callback?flow=recovery`
   - `https://YOUR-FRONTEND.vercel.app/auth/callback`
   - `https://YOUR-FRONTEND.vercel.app/auth/callback?flow=recovery`

   Keep the default confirmation and password reset email links to use PKCE from the original browser. If users need to open on another device, set the confirmation template link to `{{ .SiteURL }}/verify-email?token_hash={{ .TokenHash }}` and the recovery link to `{{ .SiteURL }}/reset-password?token_hash={{ .TokenHash }}`. Those pages complete verification on form submission.
5. Configure custom SMTP under Supabase Authentication for public email delivery. Send a registration and reset email from the canonical deployment and check each link’s final route.
6. After registering an administrator and confirming their email, copy their Auth user UUID into Render’s `ADMIN_USER_IDS`. Restart/redeploy the service. Account roles come from this server setting.

The checked-in Supabase-compatible SQL is in `database/migrations`. Render runs `python -m app.migrate` before Uvicorn. To apply manually, use the same runner rather than pasting the initial SQL and bypassing migration tracking:

```powershell
Set-Location backend
# Put the Supabase connection in backend/.env as DATABASE_URL first.
..\.venv\Scripts\python.exe -m app.migrate
```

[Supabase redirect URL guide](https://supabase.com/docs/guides/auth/redirect-urls) · [Email templates](https://supabase.com/docs/guides/auth/auth-email-templates) · [PostgreSQL connections](https://supabase.com/docs/guides/database/connecting-to-postgres) · [Database timeouts](https://supabase.com/docs/guides/database/postgres/timeouts)

## 3. Create the Render backend

1. Open Render Dashboard → **New → Blueprint**. Connect `jebickson/jebicksontradeai`, branch `main`, Blueprint path `render.yaml`.
2. Enter `DATABASE_URL`, `SUPABASE_URL`, `SUPABASE_PUBLISHABLE_KEY` and `FRONTEND_ORIGINS`. Use the intended canonical Vercel URL for the origin and update it after import if Vercel assigns a different hostname. Use a comma-separated list for several exact authorized origins.
3. Review resource and pricing settings before applying. The provided Blueprint uses Render's free web-service plan and does not create a database. A generated signing secret supports persistent demo JWTs across service restarts. Optional API keys, SMTP and admin UUIDs go in the service's **Environment** settings.
4. Wait for the deployment and open `https://YOUR-API.onrender.com/health` and `/docs`. Inspect logs for migration or connection errors. Enable background monitoring only if the expected process uptime supports it.
5. The Docker production command runs `python -m app.migrate` followed by `uvicorn app.main:app --host 0.0.0.0 --port $PORT --no-access-log`. No additional Render start-command override is required.

[Render Blueprints](https://render.com/docs/blueprint-spec) · [Render health checks](https://render.com/docs/health-checks)

## 4. Import the frontend into Vercel

1. Open Vercel Dashboard → **Add New → Project**, then import the dedicated GitHub repository.
2. Select the **Next.js** preset and set **Root Directory** to `frontend`. Leave the framework's default output directory. The checked-in Vercel config runs `npm ci --no-audit` and `npm run build`.
3. Set these environment values for **Production** before deploying:

   | Name | Value |
   | --- | --- |
   | `BACKEND_URL` | `https://YOUR-API.onrender.com` |
   | `NEXT_PUBLIC_BACKEND_WS` | `wss://YOUR-API.onrender.com` |
   | `NEXT_PUBLIC_SITE_URL` | `https://YOUR-FRONTEND.vercel.app` |
   | `NEXT_PUBLIC_SUPABASE_URL` | Your Supabase project URL |
   | `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY` | Your Supabase publishable key |

4. Deploy after reviewing the project settings. If the deployment hostname differs from the intended origin, update Vercel’s canonical URL, Render’s `FRONTEND_ORIGINS` and Supabase’s URL configuration, then redeploy changed services.
5. Open the frontend and confirm demo data loads, place a simulated trade, and inspect the report export. Test registration, email confirmation, login, logout and recovery with an account you control before sharing the app.

[Vercel monorepo settings](https://vercel.com/docs/monorepos) · [Next.js on Vercel](https://vercel.com/docs/frameworks/full-stack/nextjs)

## Troubleshooting

| Symptom | Check |
| --- | --- |
| Home loads while API requests fail | Confirm `BACKEND_URL` and open the Render health endpoint. Restart after changing it, and allow for a free-tier cold start. |
| Render startup fails | Verify the Supabase password is URL-encoded, the session pooler username includes the project reference, the port is 5432, and the migration role can create tables. |
| Verification or reset returns to an unexpected page | Check canonical origin, exact redirect allow-list, Supabase mail settings and the original browser for PKCE. |
| Stream stays disconnected | Check `NEXT_PUBLIC_BACKEND_WS` uses WSS and the browser origin exactly matches a backend allowed origin. Watch for Render idle events. The ticker falls back to polling. |
| Provider data appears simulated | Check API keys, the provider entitlement, quota and the requested asset. Each returned dataset identifies its actual source. |
| Alerts are waiting | Use **Check alerts**. Verify `BACKGROUND_MONITOR` and process uptime if scheduled checks are expected. |
| Admin redirects to login or shows restricted access | Verify email confirmation, sign in on the canonical frontend, and confirm the project's Auth UUID appears in `ADMIN_USER_IDS`. |
| Docker build stops during a dependency download | Confirm Docker Desktop is running, check available disk space and registry connectivity, then retry `docker compose up --build --wait`. The PowerShell setup in the README also runs the full demo without Docker. |
