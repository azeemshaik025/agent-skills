---
name: cashfree-payouts
description: Cashfree Payouts integration for disbursing funds to bank accounts, UPI, cards and wallets. Use for payout, transfer, beneficiary, batch transfer, Cashgram, payout webhook and signature verification, IMPS/NEFT/RTGS/UPI payouts, payout 2FA and IP whitelist, vendor payment, salary disbursement, and Payouts SDK versions. Backend-only; needs separate Payouts API keys.
---

# Cashfree Payouts

Cashfree Payouts sends money to bank accounts, UPI IDs, cards and wallets. It is backend-only (no frontend SDK). It needs its own Payouts client ID and secret from the Payouts Dashboard: PG or Secure ID keys return HTTP 401. Related products: Payouts Dashboard (approval workflows), One Escrow (conditional disbursals), Cashgram (payout links), Payout Protect (risk control).

## Before you start

Follow "Before you start" in `../cashfree-payments/SKILL.md`: ask for the App ID, then run `start-integration` with `--flow payouts` and keep the printed `cid`.

## Core flow

1. Generate Payouts API keys (Dashboard, Developers, API Keys). Keep them in env vars, separate from PG keys.
2. For production, set up 2FA: IP whitelisting or the `X-Cf-Signature` RSA signature.
3. Add a beneficiary: `POST /payout/beneficiary`.
4. Initiate a transfer: `POST /payout/transfers` with a unique `transfer_id`, or `POST /payout/transfers/batch`.
5. Treat `RECEIVED` as "accepted", not "paid". Take the final status from the webhook or `GET /payout/transfers?transfer_id=`.
6. Verify the webhook signature, then route by `type`: `TRANSFER_SUCCESS`, `TRANSFER_ACKNOWLEDGED`, `TRANSFER_FAILED`, `TRANSFER_REVERSED`, `TRANSFER_REJECTED`.

Base URLs: `https://api.cashfree.com/payout` (production), `https://sandbox.cashfree.com/payout` (sandbox). Send `x-api-version: 2024-01-01` on every V2 call.

## Rules

- **NEVER expose `x-client-secret` in frontend code.** Keep credentials in environment variables, never hardcoded.
- **NEVER retry on a 5XX response** before checking transfer status. Duplicate transfers are hard to reverse.
- **ALWAYS verify webhook signatures** before processing an event, with the oldest active client secret.
- Use the V2 nested transfer body (`beneficiary_details`, `transfer_amount`). There are no flat `amount`/`remarks` fields.
- Check status by query parameter, not a path segment.
- `SUCCESS` is not final: it can become `REVERSED`.
- Use V2, not the V1 legacy APIs (`/payout/v1/*`), which are being retired.

## Where to look

| Task | File |
|---|---|
| Auth, 2FA, beneficiaries, transfers, batch, webhooks, status codes, V1 legacy | `references/payouts.md` |
| API and SDK versions, Java SDK rename, breaking changes | `references/versions.md` |
| Credentials per product | `../cashfree-payments/references/getting-started.md` |

## When done

Read `../cashfree-payments/references/feedback.md`.
