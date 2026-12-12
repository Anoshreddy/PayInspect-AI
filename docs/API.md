# API

Base URL: `http://localhost:8000/api/v1`

| Endpoint | Purpose |
|---|---|
| `GET /health` | Reports Payment Gateway & Sandbox provider, Neon persistence, Playwright and Gemini configuration state. |
| `GET /targets` | Returns the authorised ChaiCart target. |
| `GET /scenarios` | Returns the 15 scenario catalogue. |
| `POST /runs` | Executes a controlled run for ChaiCart. |
| `GET /runs` | Lists runs. |
| `GET /runs/{id}` | Returns executions, findings and evidence. |
| `GET /runs/{id}/events` | Streams run events as SSE. |
| `GET /runs/{id}/integrity` | Returns deterministic integrity assertions and ledger. |
| `GET /runs/{id}/transparency` | Returns transparency assertions and amount timeline. |
| `POST /runs/{id}/retest` | Executes and compares a retest. |
| `POST /findings/{id}/investigate` | Returns evidence-grounded investigation output. |
| `GET/PUT /bugs` | Reads or updates isolated ChaiCart defect flags. |
| `POST /ingest/webhook` | Accepts only HMAC-authenticated webhook bodies. |
