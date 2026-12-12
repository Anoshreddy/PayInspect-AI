# Architecture

The MVP uses two applications and one safe orchestration boundary:

```text
Next.js dashboard ───────┐
                         ├── FastAPI /api/v1 ── deterministic scenario engine
Next.js ChaiCart store ──┘                         ├── integrity rules
                                                    ├── transparency rules
                                                    ├── evidence/provenance
                                                    └── Genuine Razorpay Test Mode adapter (optional)
```

Only the `chaicart-demo` target is accepted by the API. The browser-facing store is a separate route and never exposes secrets. Bug configuration is an isolated demo control and is not used as an input to integrity assertions.

The current service uses process memory to keep local setup friction low. The entity boundaries map directly to the requested `runs`, `executions`, `evidence`, `findings`, `root_causes`, `retests`, `reports`, `run_events` and ChaiCart store tables for a PostgreSQL migration.
