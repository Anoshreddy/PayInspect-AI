# PayInspect AI

PayInspect AI is a payment reliability workbench for an authorised ChaiCart demo store. It runs deterministic checkout scenarios, records evidence, reconciles payment state and explains findings. The repository includes a Next.js interface and a FastAPI service.

<p><img src="frontend/public/brand/svg/logo-primary.svg" alt="PayInspect AI — PI-02 Interlocking" width="240"></p>

The interface uses the official PI-02 Interlocking identity supplied in the brand kit: Manrope for headings, Inter for interface text and JetBrains Mono for technical data. The supplied light/dark SVG lockups, symbol, favicon, app icons and token files are integrated without recolouring or redrawing the artwork. ChaiCart remains an independent consumer-facing experience.

The dashboard and ChaiCart require the FastAPI service for live data; they show a disconnected state instead of silently loading fixtures. Demonstration data is available only through an explicitly labelled preview mode. Local checkout defaults to a separate Razorpay-compatible mock gateway, whose activity is labelled `SYNTHETIC` or `FAULT_INJECTED` and is never presented as Razorpay activity. Genuine Razorpay Test Mode remains available through environment configuration.

## Verified application screenshots

| Light dashboard | Dark dashboard |
|---|---|
| ![Light dashboard](docs/screenshots/dashboard-light.png) | ![Dark dashboard](docs/screenshots/dashboard-dark.png) |

![Documentation](docs/screenshots/documentation.png)

![Responsive dashboard](docs/screenshots/dashboard-mobile.png)

## What is included

- Deterministic payment reliability scenarios with observed browser, HTTP, transaction and webhook evidence.
- A persistent ChaiCart demo store with products, cart, checkout, order and payment state.
- A local Razorpay-compatible Mock Sandbox with controlled delays, failures, duplicate events and out-of-order webhooks.
- Gemini evidence-grounded investigation and a bounded observe-decide-act Playwright checkout agent.
- Transaction integrity, transparency, retesting, reports, evaluation analytics and blind-bug benchmarking.
- Explicit disconnected and preview states; preview data is never presented as a live audit.

## Architecture

```mermaid
flowchart LR
    UI[Next.js Dashboard + ChaiCart<br/>localhost:3001]
    API[FastAPI Orchestration API<br/>localhost:8000]
    PW[Playwright Chromium<br/>browser-observed execution]
    MOCK[Payment Gateway & Sandbox<br/>Razorpay-shaped synthetic HTTP]
    RZP[Optional Razorpay Test Mode<br/>credential-dependent]
    GEM[Gemini REST Adapter<br/>genuine AI calls]
    RULES[Deterministic Assertions<br/>evidence + findings]
    DB[(Neon PostgreSQL<br/>public + store schemas)]
    REPORT[Reports, Retesting<br/>Evaluation + Exports]

    UI -->|HTTP / CORS| API
    API --> PW
    PW -->|authorised local target| UI
    API --> MOCK
    API -. optional .-> RZP
    API --> GEM
    API --> RULES
    API <--> DB
    RULES --> REPORT
    DB --> REPORT
```

## Technology stack

Next.js 15, React 19, TypeScript, FastAPI, Python, SQLAlchemy, psycopg, PostgreSQL/Neon, Playwright Chromium, Gemini REST API and a Razorpay-compatible local mock gateway. SQLite is retained only for explicitly requested local tests and is never selected silently.

## Project structure

```text
.
├── backend/app/          FastAPI, database, store, payment, AI and browser modules
├── backend/tests/        Backend, integration, Playwright and UI tests
├── database/migrations/  Versioned PostgreSQL migrations and product seed
├── frontend/app/         Dashboard, ChaiCart, docs, landing and metadata
├── frontend/public/      Official PI-02 brand assets and application icons
├── docs/                 API, deployment, status, demo script and screenshots
├── .env.example          Safe configuration template only
└── README.md
```

## Verified status

The current local verification includes Neon persistence, 15 browser scenarios, 14 configurable defect cases, genuine Gemini agent/investigator calls, mock-gateway HTTP exchanges and the seeded defect FAIL-to-PASS transition. The final backend regression suite run against the port-3001 setup passed **13 tests**. Frontend TypeScript verification and the production build passed. See [`docs/IMPLEMENTATION_STATUS.md`](docs/IMPLEMENTATION_STATUS.md) for the detailed matrix and evidence.

Measured results:

- **15/15** clean payment scenarios passed.
- **14/14** controlled defects were detected.
- **0/15** observed clean-store false positives.
- **13/13** backend tests passed.
- **9** Gemini agent decisions were accepted.
- Deterministic replay made **zero additional AI calls**.
- Production build and TypeScript verification passed.

The browser, Neon and Gemini results are genuine local executions. Payment order, capture and webhook activity is synthetic Mock Sandbox activity and is labelled accordingly.

## Current limitations

- Default payment activity is synthetic Mock Sandbox activity; it is not a Razorpay transaction.
- Genuine Razorpay Test Mode is implemented but remains unverified until `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET` and `RAZORPAY_WEBHOOK_SECRET` are supplied.
- Gemini and Neon require credentials/configuration in the server-only root `.env`.
- The authorised browser target is the local ChaiCart demo; production targets are not supported.

## Public-repository security

Copy `.env.example` to `.env` and fill in local values. Never commit `.env`, database URLs, Gemini keys, Razorpay secrets, mock secrets, logs, databases, browser artifacts, `node_modules`, `.venv` or `.next`. The repository ignore rules cover these files and the example environment file contains placeholders only.

## Quick start

From the repository root:

```powershell
$Project = (Get-Location).Path
python -m venv .venv
& "$Project\.venv\Scripts\python.exe" -m pip install -r "$Project\backend\requirements.txt"
& "$Project\.venv\Scripts\python.exe" -m playwright install chromium
Set-Location "$Project\frontend"
npm ci
Set-Location $Project
Copy-Item .env.example .env
```

Edit `.env` with Neon and Gemini credentials, apply migrations, then use the independent startup commands below. The dashboard is served at `http://localhost:3001`; ChaiCart is served at `/chaicart`. The UI shows a disconnected state when the backend is unavailable and never silently substitutes seed data.

### Independent local startup on Windows

Use two terminals from Antigravity, VS Code or PowerShell. The backend loads the root `.env`, including Neon, Gemini and mock-gateway configuration.

Terminal 1 — FastAPI:

```powershell
$Project = (Get-Location).Path
$Python = "$Project\.venv\Scripts\python.exe"
Set-Location "$Project\backend"
$env:API_BASE_URL = "http://localhost:8000"
$env:CHAICART_BASE_URL = "http://localhost:3001/chaicart"
& $Python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Terminal 2 — Next.js:

```powershell
$Project = (Get-Location).Path
Set-Location "$Project\frontend"
$env:NEXT_PUBLIC_API_BASE_URL = "http://localhost:8000"
npm run dev -- -p 3001
```

Open `http://localhost:3001/`. Confirm the dashboard says `API connected`; ChaiCart should show connected store state instead of Preview Mode. The backend health endpoint is `http://localhost:8000/api/v1/health`.

The API exposes `/api/v1/health`, scenario catalogue, persistent store/cart/order/payment endpoints, audit execution, findings, integrity, transparency, retesting and report endpoints. Configure Neon PostgreSQL using `DATABASE_URL` with `sslmode=require`; SQLite is available only for explicit local testing (`ALLOW_SQLITE=true` or an explicit `sqlite:///...` URL). The service reports persistence health and does not claim a run is persisted when the database is unavailable.

Key API endpoints:

| Endpoint | Purpose |
|---|---|
| `GET /api/v1/health` | Reports Neon, payment provider, Gemini and Playwright state |
| `GET /api/v1/scenarios` | Returns the 15-scenario catalogue |
| `POST /api/v1/runs` / `GET /api/v1/runs` | Executes and lists persisted audits |
| `GET /api/v1/runs/{id}` | Returns run results, findings, observations and evidence |
| `GET /api/v1/runs/{id}/integrity` | Returns deterministic transaction assertions |
| `GET /api/v1/runs/{id}/transparency` | Returns the amount and disclosure timeline |
| `POST /api/v1/runs/{id}/retest` | Runs a linked intelligent retest |
| `POST /api/v1/findings/{id}/investigate` | Runs evidence-grounded Gemini investigation |
| `GET/PUT /api/v1/bugs` | Reads or updates isolated defect controls |
| `POST /api/v1/mock-gateway/v1/orders` | Creates a synthetic mock-gateway order |
| `POST /api/v1/mock-gateway/v1/orders/{id}/payments` | Creates synthetic payment/webhook activity |
| `GET /api/v1/ai/calls` | Returns redacted AI telemetry |

See [`docs/API.md`](docs/API.md) for the complete endpoint reference.

### Neon PostgreSQL setup

1. Create a Neon project and database, then copy the pooled connection string from the Neon dashboard.
2. Set `DATABASE_URL` to the `postgresql+psycopg://...neon.tech/...` form with `sslmode=require` and `channel_binding=require`.
3. Install backend dependencies and run `python -m app.migrate`; this applies all versioned migrations and seeds the eight ChaiCart products. Alternatively, apply every SQL file in `database/migrations/` in order using the Neon SQL Editor or `psql`.
4. Start the API and confirm `/api/v1/health` reports `database.dialect=postgresql` and `database.persistent=true`.

The public schema stores audit records; the separate `store` schema stores carts, orders, payment attempts and bug configuration. Do not commit the Neon password or expose the pooled connection string.

### Gemini AI integration

Set `GEMINI_API_KEY` only in the root `.env`. The default model is the verified `gemini-flash-lite-latest` alias, selected for cost-efficient bounded agent and investigation calls; override with `LLM_MODEL` when evaluating another supported model. `AI_AGENT_ENABLED=true` enables the bounded Gemini observe-decide-act Playwright explorer. Gemini calls use structured JSON responses, evidence-ID validation, one retry for invalid/ungrounded responses, and redacted telemetry at `GET /api/v1/ai/calls` containing model, latency, response ID and token usage only.

### Payment provider modes

The default local provider is the persisted mock gateway:

```text
PAYMENT_PROVIDER=mock
MOCK_GATEWAY_URL=http://127.0.0.1:8000/api/v1/mock-gateway
MOCK_GATEWAY_SECRET=<local-only-secret>
MOCK_WEBHOOK_URL=http://127.0.0.1:8000/api/v1/webhooks/razorpay
```

It performs real HTTP order/payment/webhook exchanges and supports success, failure, signatures, delayed callbacks, duplicates and out-of-order events. Its Razorpay-shaped IDs are synthetic. To use genuine Test Mode later, set `PAYMENT_PROVIDER=razorpay` and provide `RAZORPAY_KEY_ID` beginning with `rzp_test_`, `RAZORPAY_KEY_SECRET` and `RAZORPAY_WEBHOOK_SECRET`. No personal PAN onboarding is needed for the local provider.

SQLite is never selected automatically. Use it only for explicit local tests by setting `ALLOW_SQLITE=true` or an explicit `sqlite:///...` `DATABASE_URL`.

## Final verification commands

With both services running:

```powershell
$Project = (Get-Location).Path
$Python = "$Project\.venv\Scripts\python.exe"

Set-Location "$Project\frontend"
npx tsc --noEmit
npm run build

Set-Location "$Project\backend"
$env:RUN_AI = "1"
$env:RUN_E2E = "1"
$env:RUN_UI = "1"
$env:RUN_BRAND_UI = "1"
$env:UI_BASE_URL = "http://127.0.0.1:3001"
$env:CHAICART_BASE_URL = "http://127.0.0.1:3001/chaicart"
$env:API_BASE_URL = "http://127.0.0.1:8000"
& $Python -m pytest -q tests
```

Latest result: **13 passed**. The clean browser benchmark separately recorded 15/15 passing scenarios, 14/14 detected controlled defects and 0/15 observed clean-store false positives.

## Product boundaries

- Only ChaiCart is an authorised target.
- Payment Gateway & Sandbox supports the local Razorpay-compatible Mock Sandbox by default. Genuine Razorpay Test Mode is an optional adapter selected with `PAYMENT_PROVIDER=razorpay` and remains credential-dependent.
- Synthetic and fault-injected evidence is labelled in the UI and report.
- No production payment credentials or real customer data are accepted.

See [docs/IMPLEMENTATION_STATUS.md](docs/IMPLEMENTATION_STATUS.md) for the current delivery state and [docs/DEMO_SCRIPT.md](docs/DEMO_SCRIPT.md) for the five-minute walkthrough.
