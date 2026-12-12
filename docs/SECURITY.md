# Security boundaries

- Test Mode only; reject live-mode key IDs.
- ChaiCart is the sole authorised target.
- No plaintext gateway secrets in the browser or database.
- Raw-body HMAC verification for webhook intake.
- Browser actions should remain within the restricted target allowlist.
- Synthetic customer and payment data only.
- Bug flags are isolated demo controls, not detection inputs.
- Findings are deterministic; AI is explanatory and evidence-constrained.
- Evidence artifacts should be private in production with a retention policy.
