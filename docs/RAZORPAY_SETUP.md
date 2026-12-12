# Razorpay Test Mode

1. Create a Razorpay test-mode key pair.
2. Set `RAZORPAY_KEY_ID` to a value beginning with `rzp_test_`.
3. Set the secret and webhook secret only in the backend environment.
4. Configure the webhook endpoint to the backend `/api/v1/ingest/webhook` through a protected staging URL.
5. Verify the raw request body with the webhook secret; never parse and re-serialise before verification.

The frontend must receive only the public test key ID. The MVP rejects all non-test keys by configuration contract and keeps the UI in an unconfigured state until the test key is present. No real financial transactions are supported.
