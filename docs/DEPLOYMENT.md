# Deployment

For production-like deployment, run the API on a persistent service with Playwright/Chromium support, the frontend on Vercel or a Node host, ChaiCart behind access control, and Neon PostgreSQL with private artifact storage. Use `docker-compose.yml` for a local container baseline. Do not deploy the intentionally vulnerable demo controls publicly or add paid infrastructure without review.

## Neon configuration

Set these API environment variables:

```text
DATABASE_URL=postgresql+psycopg://USER:PASSWORD@ep-example-123456.us-east-2.aws.neon.tech/neondb?sslmode=require&channel_binding=require
DATABASE_SSLMODE=require
DATABASE_POOL_SIZE=5
DATABASE_MAX_OVERFLOW=5
DATABASE_POOL_TIMEOUT=30
DATABASE_POOL_RECYCLE=1800
```

Run the migration runner from `backend` (it also seeds the eight products):

```powershell
python -m app.migrate
```

Or run every SQL migration in order through the Neon SQL Editor or `psql`:

```powershell
psql "$env:DATABASE_URL" -f database/migrations/001_initial.sql
psql "$env:DATABASE_URL" -f database/migrations/002_indexes.sql
psql "$env:DATABASE_URL" -f database/migrations/003_seed_products.sql
```

Migration `001` creates the public audit tables and the separate `store` schema. Migration `002` adds indexes. Verify the deployment with `GET /api/v1/health`; it must report PostgreSQL and `persistent=true`. SQLite is retained only for explicit local testing by setting `ALLOW_SQLITE=true` or supplying an explicit `sqlite:///...` URL; there is no silent SQLite fallback.

## Payment provider configuration

For credential-free local demonstrations, use the persisted mock gateway. It makes actual HTTP calls through the API and labels all events `SYNTHETIC` or `FAULT_INJECTED`:

```text
PAYMENT_PROVIDER=mock
MOCK_GATEWAY_URL=http://127.0.0.1:8000/api/v1/mock-gateway
MOCK_GATEWAY_SECRET=<local-only-secret>
MOCK_WEBHOOK_URL=http://127.0.0.1:8000/api/v1/webhooks/razorpay
```

When genuine Razorpay Test Mode credentials are available, switch providers without changing the store flow:

```text
PAYMENT_PROVIDER=razorpay
RAZORPAY_KEY_ID=rzp_test_...
RAZORPAY_KEY_SECRET=...
RAZORPAY_WEBHOOK_SECRET=...
```

The genuine adapter rejects non-test keys and keeps secrets server-side. The mock gateway must never be described as a genuine Razorpay transaction. Keep `.env` outside Git; `.gitignore` already excludes it.

## Gemini configuration

```text
GEMINI_API_KEY=<server-only-key>
LLM_MODEL=gemini-flash-lite-latest
AI_AGENT_ENABLED=true
```

The key is sent in the `x-goog-api-key` request header and is never returned to the browser or stored in AI telemetry. `GET /api/v1/ai/calls` exposes only redacted request outcome, model, latency, response ID and usage metadata.

On the audited Windows host, the working interpreter is `C:\Users\anosh\Downloads\PayInspect-AI\.venv\Scripts\python.exe`; the Microsoft Store `python.exe`/`py.exe` aliases were unavailable. A deployment should use its own managed virtual environment and run `python -m pip check` before starting the API.
