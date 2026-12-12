# PayInspect AI

### Detect payment failures before your customers do.

AI-powered payment reliability testing platform.

Built for Razorpay AI Buildathon 2026 | Open Track

## Overview

PayInspect AI helps developers identify payment and checkout issues before their customers experience them. It combines autonomous AI agents, automated browser testing, controlled fault injection and deterministic validation to detect payment integration defects.

PayInspect AI is not a payment gateway. It is a platform designed to test payment integrations.

## Problem Statement

Traditional payment testing often focuses on successful transactions, leaving critical issues unnoticed.

- Successful payments without order confirmation.
- Duplicate orders and fulfilment.
- Incorrect transaction amounts.
- Invalid payment signatures.
- Duplicate and out-of-order webhooks.
- Inconsistent payment and order statuses.

PayInspect AI helps developers detect these issues before deployment.

## Key Features

### Autonomous AI Checkout Agent

Uses Gemini AI and Playwright to explore checkout journeys, interact with web elements and learn reusable checkout flows.

### Payment Chaos Engine

Introduces controlled payment failures using 14 configurable defects across 15 payment testing scenarios.

### Transaction Integrity Monitor

Validates transaction amounts, payment statuses, order states, webhook events and fulfilment consistency.

### Transparency Audit

Tracks transaction amounts throughout the customer journey, from product selection to payment confirmation.

### AI Root Cause Investigator

Uses recorded test evidence to generate explanations, possible root causes and recommended corrective actions.

### Intelligent Retesting

Allows developers to rerun failed scenarios after corrections and compare previous and updated results.

### Audit Reports

Generates structured reports containing test results, findings, transaction evidence and execution details.

## How It Works

**Explore → Break → Detect → Explain → Verify**

1. Gemini explores the checkout journey.
2. The Payment Chaos Engine introduces controlled failures.
3. Deterministic assertions identify transaction defects.
4. Gemini investigates the collected evidence.
5. Retesting verifies whether the issue has been resolved.

**AI investigates. Deterministic rules decide.**

## System Architecture

PayInspect AI consists of the following components:

- Next.js dashboard for audit configuration and result visualisation.
- FastAPI backend for audit orchestration and API services.
- Gemini AI for autonomous checkout exploration and root cause investigation.
- Playwright for real browser execution.
- ChaiCart as an authorised e-commerce testing environment.
- Razorpay-compatible mock gateway for controlled payment simulations.
- Deterministic integrity engine for transaction validation.
- Neon PostgreSQL for persistent audit records and evidence.

## Technology Stack

| Category | Technology |
|---|---|
| Frontend | Next.js, TypeScript, Tailwind CSS |
| Backend | Python, FastAPI |
| Database | Neon PostgreSQL |
| Artificial Intelligence | Google Gemini |
| Browser Automation | Playwright |
| Payment Simulation | Razorpay-compatible Mock Gateway |
| API Communication | REST APIs |
| Version Control | Git and GitHub |

## Verified Results

| Evaluation Metric | Result |
|---|---|
| Payment testing scenarios | 15 |
| Configurable defects | 14 |
| Controlled defects detected | 14/14 |
| Clean-store scenarios passed | 15/15 |
| Observed false positives | 0/15 |
| Automated backend tests passed | 12/12 |
| Accepted Gemini agent decisions | 9 |
| Additional AI calls during deterministic replay | 0 |
| Frontend production build | Passed |
| Desktop and mobile UI verification | Passed |

These results were obtained in a controlled ChaiCart testing environment. They do not represent real-world defect detection accuracy.

## ChaiCart — Testing Environment

ChaiCart is a demonstration e-commerce application developed to provide an authorised environment for payment reliability testing.

It includes product discovery, shopping cart functionality, checkout, simulated payments, order management and configurable payment defects.

The environment allows PayInspect AI to test payment failures safely without involving real money or external merchant systems.

## Payment Gateway

PayInspect AI currently uses a Razorpay-compatible mock payment gateway that supports:

- Simulated order creation.
- Successful and failed payments.
- HMAC signature verification.
- Duplicate webhook delivery.
- Delayed and out-of-order webhook events.
- Transaction state validation.
- Fulfilment consistency checks.

All mock payment transactions are synthetic and are explicitly identified as such.

A genuine Razorpay Test Mode adapter has been implemented but has not been verified against Razorpay's APIs.

## Build Challenges

During development, I faced challenges with payment failure simulation, AI response reliability, database connectivity, browser automation and transaction state management.

I implemented a mock payment gateway to simulate different payment situations, combined AI reasoning with deterministic validation rules and improved backend transaction handling to prevent inconsistent order states.

Repeated testing and debugging helped verify the platform's functionality.

## Security and Responsible Testing

- Testing is restricted to authorised environments.
- No real money is involved in mock payment transactions.
- Sensitive credentials are managed through environment variables.
- AI-generated explanations are validated against recorded evidence.
- Synthetic and fault-injected results are explicitly labelled.
- AI-generated recommendations do not automatically modify application source code.

## Getting Started

Refer to the repository's installation and environment configuration instructions to run the frontend, backend, database migrations and browser automation locally.

The project requires Node.js, Python, PostgreSQL connectivity, Playwright and a Gemini API key for AI-powered features.

## Current Limitations

- Testing is currently focused on the authorised ChaiCart environment.
- Payment transactions use a mock gateway.
- Genuine Razorpay Test Mode execution remains unverified.
- Benchmark results are limited to controlled testing conditions.

## Future Scope

- Genuine payment gateway validation.
- Support for authorised merchant applications.
- Multi-gateway compatibility.
- CI/CD payment regression testing.
- Continuous payment reliability monitoring.
- Expanded checkout exploration capabilities.

## Developer

**M. Anosh Reddy**

Built for Razorpay AI Buildathon 2026.

---

**PayInspect AI — Detect payment failures before your customers do.**
