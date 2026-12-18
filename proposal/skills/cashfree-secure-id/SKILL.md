---
name: cashfree-secure-id
description: Cashfree Secure ID (Verification API) for identity verification, KYC and KYB. Use for PAN, Aadhaar via DigiLocker, bank account verification (penny drop, BAV), GSTIN, CIN, Udyam, face match and liveness, name match, Smart OCR, e-sign, Video KYC, KYC links, 1-click onboarding, Mobile 360, webhook signature verification and verification SDK versions. Backend-first; needs separate Secure ID API keys.
---

# Cashfree Secure ID

Cashfree Secure ID is a suite of verification REST APIs: bank account, PAN, GSTIN and other KYC/KYB checks, OCR, biometrics, DigiLocker, e-sign, Video KYC and 1-click onboarding. It is a backend integration; only DigiLocker (React Native), Video KYC and 1-Click Onboarding have frontend SDKs. It needs its own Secure ID client ID and secret from the Secure ID Dashboard: PG or Payouts keys return HTTP 401.

## Before you start

Follow "Before you start" in `../cashfree-payments/SKILL.md`: ask for the App ID, then run `start-integration` with `--flow secure-id` and keep the printed `cid`.

## Core flow

1. Generate Secure ID API keys (Dashboard, Developers, API Keys). Keep them in env vars, separate from PG and Payouts keys.
2. For production, set up 2FA: IP whitelisting (IPv4) or the `X-Cf-Signature` RSA signature.
3. Call the endpoint on `https://api.cashfree.com/verification` (sandbox `https://sandbox.cashfree.com/verification`) from your server, with `x-api-version: 2024-12-01`.
4. For async flows (bulk BAV, RPD, DigiLocker, e-sign, KYC links, Video KYC), keep the `reference_id` and take the result from the webhook or the status endpoint.
5. Verify the webhook signature, then act on `event_type`.

## Rules

- **NEVER call Secure ID APIs from frontend code.** Route them through your backend.
- **NEVER expose `X-Client-Secret`** in client code or version control. Keep credentials in environment variables.
- **ALWAYS verify webhook signatures** before processing.
- Send `x-api-version: 2024-12-01` on every call.
- "Penny drop" or "verify a bank account" means BAV (`POST /bank-account/sync`, or `/bank-account/async` for bulk). **NEVER use `/reverse-penny-drop` to validate a beneficiary**: it is for user self-verification.
- **NEVER treat an async submission response as the verification result.** Wait for the webhook or poll.
- Sandbox DigiLocker needs real Aadhaar numbers.

## Where to look

| Task | File |
|---|---|
| Auth, 2FA, BAV, PAN, GSTIN, DigiLocker, all endpoints, webhooks and payloads, status codes, frontend SDKs | `references/secure-id.md` |
| API and SDK versions, v1 to v2 migration, breaking changes | `references/versions.md` |
| Credentials per product | `../cashfree-payments/references/getting-started.md` |
| Paying out after verifying a beneficiary | `../cashfree-payouts/references/payouts.md` |

## When done

Read `../cashfree-payments/references/feedback.md`.
