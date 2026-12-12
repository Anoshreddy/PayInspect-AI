# Scenarios

The catalogue uses `PAY-001` through `PAY-015`. The eight primary demo scenarios are `PAY-001`, `PAY-006`, `PAY-007`, `PAY-008`, `PAY-009`, `PAY-012`, `PAY-013` and `PAY-014`; the remaining scenarios broaden payment, retry and amount-mismatch coverage. Results are `PASS`, `FAIL`, `INCONCLUSIVE`, `SKIPPED` or `HARNESS_ERROR`.

Every execution produces an evidence ID and a provenance classification. The local MVP uses `SYNTHETIC` for fixture observations and `FAULT_INJECTED` when an isolated defect is enabled. Genuine Razorpay results must be produced by the configured Test Mode adapter before being labelled `GENUINE`.
