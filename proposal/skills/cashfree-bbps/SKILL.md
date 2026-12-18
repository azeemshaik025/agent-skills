---
name: cashfree-bbps
description: Cashfree BBPS COU (Bharat Bill Payment System, CentralOU) for fetching and paying bills as an Agent Institution. Use for bill fetch, bill payment, billers and categories, biller logos, customer_params, support tickets and disputes, agent wallet balance and ledger, BBPS webhooks and signature verification. Covers electricity, gas, water, broadband, DTH, insurance and loan billers. Separate from the payment gateway.
---

# Cashfree BBPS COU

BBPS COU lets a merchant, acting as an Agent Institution, fetch and pay customer bills across BBPS-registered billers. It is a separate product from the payment gateway, with its own credentials (`x-client-id`, `x-client-secret`) issued per Agent Institution in the BBPS dashboard, and base URL `https://api.cashfree.com/bbps/cou` (sandbox `https://sandbox.cashfree.com/bbps/cou`). The bill itself is paid through a Cashfree PG order carrying a `bbps` block.

## Before you start

Follow "Before you start" in `../cashfree-payments/SKILL.md`: ask for the App ID and run `start-integration`. `--flow` is required and its listed values have no BBPS entry, so pass your best-guess product area. Keep the printed `cid`.

## Core flow

1. Optional: `GET /v1/billers/categories`, then `POST /v1/billers/info` for the biller's input params, payment modes and `fetch_requirement`. Cache both.
2. Work out the flow from the biller config: `FETCH_AND_PAY`, `VALIDATE_AND_PAY` or `DIRECT_PAY`.
3. Unless `DIRECT_PAY`: `POST /v1/billers/request/bill-fetch`, keep `ref_id` and `flow`, then poll `POST /v1/billers/response/bill-fetch`.
4. Create a PG order with `bbps` (`bill_fetch_ref_id`, `biller_id`, `agent_id`). The customer pays through PG.
5. `POST /v1/billers/request/bill-payment` with `bill_fetch_ref_id` and the echoed fetch data. Keep `transaction_ref_id`, then poll `POST /v1/billers/response/bill-payment`.
6. Optional: raise a ticket for a completed transaction and poll its status.

## Rules

- Handle both HTTP 202 (poll) and HTTP 200 (final, read `data.result`) on bill fetch and bill payment. Use a client timeout of at least 30 seconds.
- **NEVER resend a bill payment request** after a timeout or a 202: it can pay twice. Poll the status API.
- Poll with backoff 5s, 15s, 30s, 1 min, 3 min. Poll bill payment on `message`, not `data.status`.
- Skip bill fetch for `DIRECT_PAY` billers: it returns a validation error.
- Echo `biller_response`, `bill_details` and `additional_info` exactly as fetched. Amounts are rupees (`"1200.00"`), currency is `"356"`.
- `payment_information` and the `quick_pay`, `split_pay`, `off_us_pay` flags are required.
- Tickets use disposition codes D11 to D32, never free text, and only for completed transactions.
- All APIs allow 100 requests per 60 seconds (HTTP 429 beyond); the logo API allows 20.
- **ALWAYS verify BBPS webhooks** with the raw body: HMAC-SHA256 of `<X-Webhook-Timestamp>.<raw body>` keyed with the PG client secret. Respond 2xx fast, process async, dedupe on `webhook_id` + `status`, and keep polling as the fallback.
- The wallet `{agentId}` is the Agent Institution ID (for example `AI15`), not the channel `agent_id`.

## Where to look

| Task | File |
|---|---|
| Endpoints, schemas, flows, polling, tickets, wallet, logos, error codes, webhooks | `references/bbps-cou.md` |
| PG order creation and checkout for the `bbps` block | `../cashfree-payments/SKILL.md` |
| Paying vendors or beneficiaries instead | `../cashfree-payouts/SKILL.md` |

## When done

Read `../cashfree-payments/references/feedback.md`.
