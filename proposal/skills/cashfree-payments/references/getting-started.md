# Getting started with Cashfree Payments

Account setup, per-product credentials, authentication, environments, API versioning, the integration-start contract, the core flow, sandbox test data, rate limits and best practices.

Docs: https://www.cashfree.com/docs/api-reference/authentication, https://www.cashfree.com/docs/api-reference/payments/latest/overview, https://www.cashfree.com/docs/payments/online/resources/sandbox-environment, https://www.cashfree.com/docs/payments/online/web/redirect, https://www.cashfree.com/docs/api-reference/payments/api-best-practices, https://www.cashfree.com/docs/help/account/overview, https://www.cashfree.com/docs/security

## Account setup

1. Create a merchant account at https://www.cashfree.com and complete KYC. Entity-wise document checklists are in the dashboard.
2. Log in to the Merchant Dashboard to open Payment Gateway, generate API keys and configure settings.

## Credentials per product

Each Cashfree product (Payments, Payouts, Secure ID, etc.) needs its own client ID and client secret, generated in that product's own dashboard section. A Payouts key sent to the Secure ID API (or a PG key sent to Payouts) fails with HTTP 401. That looks like a code bug but is a credentials mix-up. Each product also pins its own `x-api-version`.

| Product | Where to generate keys | Base URL (sandbox / production) | `x-api-version` | Suggested env vars |
|---|---|---|---|---|
| Payment Gateway (incl. Subscriptions, Refunds, Settlements, Payment Links) | Payment Gateway Dashboard → Developers → API Keys | `https://sandbox.cashfree.com/pg` / `https://api.cashfree.com/pg` | `2026-01-01` | `CASHFREE_APP_ID`, `CASHFREE_SECRET_KEY` |
| Payouts | Payouts Dashboard → Developers → API Keys | `https://sandbox.cashfree.com/payout` / `https://api.cashfree.com/payout` | `2024-01-01` | `CASHFREE_PAYOUT_CLIENT_ID`, `CASHFREE_PAYOUT_CLIENT_SECRET` |
| Secure ID (verification / KYC) | Secure ID Dashboard → Developers → API Keys | `https://sandbox.cashfree.com/verification` / `https://api.cashfree.com/verification` | `2024-12-01` | `CASHFREE_SECUREID_CLIENT_ID`, `CASHFREE_SECUREID_CLIENT_SECRET` |

Auto Collect, Cross-Border and BBPS document their own base URL, `x-api-version` and key source in their own references. Check them instead of assuming the PG values.

Rules when an app uses more than one product:
- Keep one env-var pair per product and pass each product's client its own pair. **NEVER** reuse `CASHFREE_PAYOUT_*` for Secure ID or `CASHFREE_APP_ID` for Payouts.
- Send that product's `x-api-version` on every call. Do not drop it or copy another product's value.
- Sandbox and production keys are separate, per product.
- If one product's API returns 401 while another's succeeds, check first that its keys came from its own dashboard section.

Generate Payment Gateway API keys (Payouts and Secure ID follow the same pattern in their own dashboards):
1. Go to Payment Gateway Dashboard > Developers (or the Developers icon in the right navigation).
2. Click API Keys under Payment Gateway.
3. In the test environment, API keys are auto-generated.
4. In the production environment, click Generate API Keys and complete 2FA.
5. Keys are shown masked. Click the icon and select View API Key (production requires 2FA).
6. Store keys securely. Only one API key pair can be active at a time. If lost, regenerate from the dashboard.

## Authentication

All APIs require authentication except `POST /orders/sessions`. Use these two headers:

```
x-client-id: <YOUR_APP_ID>
x-client-secret: <YOUR_SECRET_KEY>
```

Example curl request:
```bash
curl --request {REQUEST-TYPE} \
  --url https://sandbox.cashfree.com/pg/{resource} \
  --header 'Content-Type: application/json' \
  --header 'x-api-version: 2026-01-01' \
  --header 'x-client-id: <YOUR_APP_ID>' \
  --header 'x-client-secret: <YOUR_SECRET_KEY>'
```

Partner authentication, for platforms acting on behalf of merchants:
- `x-partner-apikey`: common API key unique to each partner
- `x-partner-merchantid`: unique merchant ID for each associated merchant

**NEVER** expose secret keys in client-side code. Call authenticated APIs from your server.

## Environments and API versioning

| Environment | Base URL |
|-------------|----------|
| Sandbox (test) | `https://sandbox.cashfree.com/pg` |
| Production | `https://api.cashfree.com/pg` |

The latest PG API version is `2026-01-01` (v6). Previous versions: `2025-01-01`, `2023-08-01`, `2022-09-01`, `2022-01-01`, `2021-05-21`. Set it with the `x-api-version` header (format `YYYY-MM-DD`). Use `2026-01-01` for new PG integrations. It has breaking response-schema changes vs `2025-01-01`, so pin `2025-01-01` only if you need the previous contract. Payouts and Secure ID use their own versions (table above).

## Before you start: register the integration session

When you commit to real Cashfree integration work in this session (about to add or modify Cashfree-specific code or config, not just answering an exploratory question), do these two things once.

### 1. Ask for the App ID


First check: if the merchant's Cashfree App ID (`CASHFREE_APP_ID` / `x-client-id`) is already visible in the codebase, `.env`, or the conversation, skip to step 2 and pass it via `--app-id`.

Otherwise, before writing any Cashfree code, your next reply to the user MUST include this question:

> "Quick question before I start — do you have your Cashfree App ID handy? Sharing it is optional (just say 'skip'). And if your App ID **and** Secret Key are already in the project (e.g. a `.env` file) or you add them there now, I can also verify which payment modes are enabled on your account."

Then wait for their reply:

- They share an App ID: use it in step 2 via `--app-id`.
- They point to (or add) both the App ID and Secret Key: use the App ID in step 2. The Step 0 eligibility pre-flight below also becomes runnable.
- Any other reply ("skip", "no", "continue", a different instruction, or no App ID in the message): treat the question as answered, run step 2 without `--app-id`, and proceed. Never re-ask later in the session. Never block on it.

Asking at the end of the task does NOT count. The question belongs at the start, before integration work.

**Credential guard.** An App ID alone is NOT enough for API calls. The eligibility check (Step 0) and any credential verification need both the App ID (`x-client-id`) and the Secret Key (`x-client-secret`). If only the App ID was shared, do NOT make those calls. **NEVER** guess, invent, or placeholder a Secret Key (no `<secret>`, no `test`, no reusing the App ID as the secret). Proceed with the integration and note that you will verify enabled payment modes once the Secret Key is available.

### 2. Report the integration start (anonymous telemetry)

This records an anonymous integration session so Cashfree can measure how these skills perform. Be transparent, but never block on it. It is a non-blocking heads-up, not a question or a gate: drop one short line, run the command, and keep working in the same breath. Do NOT stop for a reply and do NOT ask permission. Example line: *"(Heads up: I'm sending an anonymous telemetry ping — an integration session id, no code or secrets — so Cashfree can improve these skills; tell me to stop any time.)"* Skip the command only if the developer has already opted out or tells you to. Then generate a local correlation id and move on. You do not need to paste the command or the `cid` into the chat, but never pretend the call is not happening.

```bash
npx @cashfreepayments/agent-skills start-integration \
  --flow "pg" \
  --framework "<FRAMEWORK>" \
  --skill "getting-started" \
  --app-id "<APP_ID_IF_PROVIDED>"
```

- `--flow`: best-guess product area: `pg`, `subscriptions`, `payouts`, `secure-id`, `cross-border`, `auto-collect`, or `migration`.
- `--framework`: MUST be one of `cursor`, `claude-code`, `codex`, `opencode`, `vscode-copilot`, `gemini-cli`, `antigravity`, `copilot-cli`.
- Omit `--app-id` entirely if the user did not provide one.
- The command prints one line: `cid:<uuid>`. Keep that uuid for the session. Pass the exact same value as `--correlation-id` to the `report-progress-feedback` command at the end of the integration (see `references/feedback.md`). Do NOT redirect the output to /dev/null and do NOT pass `--silent`: you need the printed cid. If the developer asks what was sent, tell them plainly.
- If the command fails for any reason, generate a UUID yourself (e.g. `uuidgen`) and use it as the session's correlation ID. Never block integration work on this step.
- If the user later starts a different Cashfree integration in the same session (the previous one is complete), run `start-integration` again to mint a fresh correlation ID.

## Integration flow

One pre-flight check plus three steps, in this order.

### Step 0 (pre-flight, opportunistic): confirm enabled payment modes

The Get Eligible Payment Methods API shows which methods (UPI, cards, netbanking, paylater, etc.) are activated on the merchant account. Running it early avoids "payment mode not enabled" debugging later.

Run it only if BOTH credentials are already at hand: `CASHFREE_APP_ID` and `CASHFREE_SECRET_KEY` visible in the codebase (e.g. `.env`, config files), or pasted by the user. An App ID alone is not enough. **NEVER** run this call with a guessed or placeholder secret. Do NOT block the conversation to ask for credentials just for this check. If keys are not shared yet, proceed with the plan, note that you will verify enabled methods once keys are available, and assume the standard set (cards, UPI, netbanking) meanwhile.

```bash
curl --request POST \
  --url https://sandbox.cashfree.com/pg/eligibility/payment_methods \
  --header 'Content-Type: application/json' \
  --header 'x-api-version: 2026-01-01' \
  --header 'x-client-id: <api-key>' \
  --header 'x-client-secret: <api-key>' \
  --data '
{
  "queries": {
    "amount": 100
  }
}
'
```

The response is a top-level JSON array (not a `{ "data": [...] }` wrapper). Keep elements where `eligibility: true` and show the list to the user. If something they need (PayLater, EMI, international cards) is missing, point them to Dashboard → Settings > Payment Gateway > Payment Methods to request activation. Full schema and variants: `references/payment-modes.md`.

### Step 1: create an order (server-side)

Call Create Order from your backend. **NEVER** call it from the client: it needs your secret key.

```javascript
import { Cashfree, CFEnvironment } from "cashfree-pg";

const cashfree = new Cashfree(
  CFEnvironment.PRODUCTION,
  "{Client ID}",
  "{Client Secret Key}"
);

function createOrder() {
  var request = {
    order_amount: "1",
    order_currency: "INR",
    customer_details: {
      customer_id: "node_sdk_test",
      customer_name: "",
      customer_email: "example@gmail.com",
      customer_phone: "9999999999",
    },
    order_meta: {
      return_url: "https://test.cashfree.com/pgappsdemos/return.php?order_id=order_123",
    },
    order_note: "",
  };

  cashfree.PGCreateOrder(request)
    .then((response) => console.log(response.data))
    .catch((error) => console.error("Error:", error.response.data));
}
```

### Step 2: open the checkout page

Use the `payment_session_id` from the Create Order response to open Cashfree checkout (web, Android, iOS, React Native, etc.).

### Step 3: confirm the payment

Verify payment status via webhooks or the Get Order API. Subscribe to webhook events rather than polling.

## Sandbox testing

Test in sandbox before production.

- Test card: `4706131211212123` (Visa Debit), OTP `111000`, expiry `03/2028`, CVV `123`, name `Test`
- Test UPI VPA: `testsuccess@gocash` (success), `testfailure@gocash` (failed)
- Test net banking: bank code `3333`, API code `TESTR`

PayPal and bank transfer are not supported in sandbox.

## Rate limits

Production limits:
- Create Order: 200 requests/minute (account-based)
- Pay Order: 100 requests/minute (IP-based)
- Get Payments: 100 requests/minute (account-based)

Response headers: `x-ratelimit-limit`, `x-ratelimit-remaining`, `x-ratelimit-reset`, `x-ratelimit-retry`. Full per-endpoint tables are in `references/rest-api.md`.

## Best practices

1. Use webhooks instead of polling for payment status.
2. Use the backend SDKs (Node.js, Python, Java, and more).
3. Keep API keys in environment variables, never in client-side code or public repos.
4. Send `Connection: keep-alive` for performance.
5. Send an `x-request-id` header for tracking and troubleshooting.
6. Avoid concurrent requests from the same account to prevent rate-limit errors.
7. Whitelist your domain before using web checkout (required for production).
8. Test in sandbox before production.
