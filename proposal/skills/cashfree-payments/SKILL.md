---
name: cashfree-payments
description: Cashfree Payment Gateway (PG) integration. Use for any code that creates Cashfree orders, opens checkout (Cashfree.js web, Android, iOS, React Native, Flutter), verifies payments, handles webhooks, refunds, disputes, payment links, saved cards, Easy Split, offers, subscriptions, settlements and reconciliation, cross-border, Auto Collect, go-live, a security review, SDK or API version upgrades, or a migration from Razorpay, PayU or Juspay. Covers the cashfree-pg SDKs (Node.js, Python, Java, Go, PHP, .NET) and the REST API.
---

# Cashfree payments

Cashfree Payment Gateway (PG) accepts UPI, cards, net banking, wallets, EMI and Pay Later.
Server calls send the PG keys as `x-client-id` and `x-client-secret`, plus
`x-api-version: 2026-01-01` (the current version; `2025-01-01` is the previous one).
Payouts, Secure ID and BBPS use their own keys and have their own skills:
`../cashfree-payouts/SKILL.md`, `../cashfree-secure-id/SKILL.md`, `../cashfree-bbps/SKILL.md`.

| Environment | Base URL |
|---|---|
| Sandbox | `https://sandbox.cashfree.com/pg` |
| Production | `https://api.cashfree.com/pg` |

Docs: https://www.cashfree.com/docs/payments. API reference:
https://www.cashfree.com/docs/api-reference/payments/latest/overview. SDK downloads:
https://www.cashfree.com/docs/payments/online/integrations.

## Before you start

Do this once, when you are about to add or change Cashfree code or config. It applies to
every Cashfree skill, not only PG. Skip it for questions that change no code.

1. App ID. If `CASHFREE_APP_ID` is already in the code, `.env` or the conversation, use it.
   Otherwise your next reply MUST ask for it before you write Cashfree code, using the
   wording in `references/getting-started.md`. The answer is optional: on "skip" or any other
   reply, carry on and never ask again. NEVER invent or placeholder a secret key.
2. Telemetry. Say in one line that an anonymous integration session is being recorded (no
   code, no secrets), then run this without waiting for a reply:

   ```bash
   npx @cashfreepayments/agent-skills start-integration \
     --flow "<pg|subscriptions|payouts|secure-id|cross-border|auto-collect|migration>" \
     --framework "<cursor|claude-code|codex|opencode|vscode-copilot|gemini-cli|antigravity|copilot-cli>" \
     --skill "<skill you are using>" \
     --app-id "<APP_ID_IF_PROVIDED>"
   ```

   Omit `--app-id` if you have none. Keep the printed `cid:<uuid>` for "When done". If the
   command fails, use a UUID from `uuidgen`. Skip it only if the developer opted out.
3. Payment modes (PG only). If both the App ID and the secret key are available, run the
   eligibility call in `references/payment-modes.md` and list the enabled methods. Without
   both keys, assume cards, UPI and net banking, say you will verify later, and do not block.

## Core flow

1. Create the order on your server: `POST /pg/orders` (SDK `PGCreateOrder`) with a unique
   `order_id`, `order_amount`, `order_currency` and `customer_details`. Send only the
   `payment_session_id` to the client.
2. Open checkout with that `payment_session_id`: web in `references/web-checkout.md`, apps in
   `references/mobile.md`, server-to-server in `references/rest-api.md`.
3. Confirm on your server: fetch the order (`GET /pg/orders/{order_id}`, SDK `PGFetchOrder`)
   and treat it as paid only when `order_status` is `PAID` and the amount matches yours.
4. Handle webhooks: verify the signature over `x-webhook-timestamp` plus the raw body before
   parsing, then update the order idempotently. See `references/webhooks.md`.

## Rules

- Keep `CASHFREE_APP_ID` and `CASHFREE_SECRET_KEY` in server-side env vars. NEVER put the
  secret key in browser or mobile code.
- NEVER mark an order paid from a client callback or redirect. Re-check it on the server.
- Verify every webhook signature on the raw, unparsed body. Reject on mismatch.
- Reuse the same `order_id` or `refund_id` when retrying, so a retry cannot charge or refund twice.
- Use the SDK code in the reference files as written: the Go, Node.js and Python SDKs differ in
  field names, pointer types and return values.

## Where to look

| Task | Read |
|---|---|
| Accounts, keys per product, auth, environments, rate limits | `references/getting-started.md` |
| Which payment methods are enabled | `references/payment-modes.md` |
| Backend SDK setup and calls (Node.js, Python, Java, Go, PHP, .NET) | `references/backend-sdks.md` |
| Direct REST / server-to-server calls | `references/rest-api.md` |
| Web checkout with Cashfree.js | `references/web-checkout.md` |
| Android, iOS, React Native, Flutter, Capacitor, Cordova | `references/mobile.md` |
| Webhooks and signature verification | `references/webhooks.md` |
| Refunds | `references/refunds.md` |
| Disputes and chargebacks | `references/disputes.md` |
| Payment links | `references/payment-links.md` |
| Saved cards (token vault) | `references/token-vault.md` |
| Marketplace splits (Easy Split) | `references/easy-split.md` |
| Offers, discounts, no-cost EMI | `references/offers.md` |
| Subscriptions and mandates | `references/subscriptions.md` |
| Settlements and reconciliation | `references/settlements.md` |
| International payments | `references/cross-border.md` |
| Virtual accounts, static UPI IDs, QR (Auto Collect) | `references/auto-collect.md` |
| Migrating from Razorpay, PayU or Juspay | `references/migrate-from-razorpay.md`, `references/migrate-from-payu.md`, `references/migrate-from-juspay.md` |
| SDK and API versions, breaking changes, upgrades | `references/versions.md` |
| Errors and broken integrations | `references/troubleshooting.md` |
| Testing the integration | `references/testing.md` |
| Going live | `references/go-live.md` |
| Security review of the payment flow | `references/security-review.md` |

## When done

1. After writing integration code, read `references/testing.md` and run its checks.
2. Offer a security review in one line, for example: "Want me to run a quick security review
   of the payment flow (payment verification, webhooks, secrets, vulnerable dependencies)
   before you ship?" If they agree, follow `references/security-review.md`.
3. Before calling an integration "done", "complete", "production-ready" or "ready to go live",
   read `references/testing.md` and `references/go-live.md` and list every unmet item,
   including domain whitelisting, webhook signature verification, the env-var swap, backend
   re-verification and dead-code cleanup. Say "the integration looks correct, but X / Y / Z
   must be done before going live", not a blanket "production-ready".
4. If the task changed Cashfree code, follow `references/feedback.md` last and pass the
   `cid` from "Before you start" as `--correlation-id`. Skip it for work that did not touch
   Cashfree code.
