# Server-to-server REST API

Direct HTTP integration with the Payment Gateway API (no SDK, no Cashfree frontend SDK): core flow, payment method objects, advanced workflows, idempotency, rate limits and errors. Use it for languages without an official SDK (Ruby, PHP, Rust, Elixir, etc.) or when the developer wants raw HTTP (cURL, Postman, `fetch`, `axios`, `http.client`). For Node.js, Python, Java or Go, prefer `references/backend-sdks.md`. Checkout JS / Drop-in is in `references/web-checkout.md`.

Links: [API Reference — Order Pay](https://www.cashfree.com/docs/api-reference/payments/latest/payments/pay), [Cashfree Dev Studio](https://www.cashfree.com/devstudio), [GitHub SDKs](https://github.com/cashfree/), [Webhook Signature Verification](https://www.cashfree.com/docs/payments/online/webhooks/signature-verification). Errors: https://www.cashfree.com/docs/api-reference/payments/errors

## Core objects

| Object | Description |
|---|---|
| Order | Top-level entity. Has `order_id`, `order_amount`, `order_currency`, `customer_details`. Created via `POST /orders`. Returns `payment_session_id`. |
| Payment Session | Short-lived token (`payment_session_id`) required to start payment via the Order Pay API. |
| Payment | A payment attempt against an order, identified by `cf_payment_id`. An order can have multiple attempts. |
| Refund | A reversal of a successful payment, identified by `refund_id`. |
| Webhook | Async server-to-server notification from Cashfree on a payment event. |

## Authentication

Base URLs and key sources: `references/getting-started.md`. Every call except Order Pay needs:

```
x-client-id: <Your App ID>
x-client-secret: <Your Secret Key>
x-api-version: 2026-01-01
Content-Type: application/json
```

`2026-01-01` is the current PG REST API version. Pin `2025-01-01` for the previous response contract. Credentials come from the [Merchant Dashboard](https://merchant.cashfree.com/auth/login/pg/developers/api-keys?env=prod). Order Pay (`POST /orders/sessions`) does NOT need `x-client-id`/`x-client-secret`: it authenticates via `payment_session_id`. Send only `x-api-version` and `Content-Type` to it.

## Endpoints

| Step | Endpoint | Purpose |
|---|---|---|
| Create Order | `POST /orders` | Create a payment order, get `payment_session_id` |
| Pay Order | `POST /orders/sessions` | Submit payment details for a specific method |
| Authenticate (OTP) | `POST /orders/pay/authenticate/{cf_payment_id}` | Submit or resend OTP (Native OTP flow) |
| Get Order | `GET /orders/{order_id}` | Check order status |
| Get Payments | `GET /orders/{order_id}/payments` | List all payment attempts for an order |
| Get Payment by ID | `GET /orders/{order_id}/payments/{cf_payment_id}` | Get one payment attempt |
| Create Refund | `POST /orders/{order_id}/refunds` | Initiate a refund |
| Get Refund | `GET /orders/{order_id}/refunds/{refund_id}` | Check refund status |
| Authorize/Capture | `POST /orders/{order_id}/authorization` | Capture or void a pre-authorized payment |

## Core flow: create order, pay, verify

Standard flow for Card, Netbanking, Wallet, EMI, Paylater.

Prerequisites:
- S2S flag enabled on your Cashfree account.
- API credentials from the Merchant Dashboard.
- A webhook endpoint configured in Dashboard > Developers > Webhooks.
- Domain whitelisted in the Merchant Dashboard.

### Step 1: create order

```
POST /orders
Headers: x-client-id, x-client-secret, x-api-version: 2026-01-01, Content-Type: application/json
```

```json
{
    "order_id": "unique_order_id",
    "order_amount": 100.00,
    "order_currency": "INR",
    "customer_details": {
        "customer_id": "customer_123",
        "customer_phone": "9999999999",
        "customer_email": "customer@example.com",
        "customer_name": "John Doe"
    },
    "order_meta": {
        "return_url": "https://yoursite.com/return",
        "notify_url": "https://yoursite.com/webhook",
        "payment_methods": "cc,dc,upi,nb"
    },
    "order_expiry_time": "2025-07-02T10:20:12+05:30",
    "order_note": "Optional order note"
}
```

Required: `order_amount`, `order_currency`, `customer_details.customer_id`, `customer_details.customer_phone`.

`return_url`: Cashfree appends `?order_id=ORDER_ID` to the URL you supply. Keep it a static path (`https://yoursite.com/return`) and read `order_id` from the query string. Cashfree also substitutes a literal `{order_id}` token (`"https://yoursite.com/return/{order_id}"`), but prefer to skip it. In a Python f-string, escape it as `{{order_id}}`. Localhost URLs and route placeholders that Flask/Express try to match against the literal string `{order_id}` are a common production-breaking bug.

Response: extract and store `payment_session_id`.

```json
{
    "cf_order_id": "2149460581",
    "order_id": "order_123",
    "order_status": "ACTIVE",
    "payment_session_id": "session_xxx..."
}
```

### Step 2: call Order Pay

```
POST /orders/sessions
Headers: x-api-version: 2026-01-01, Content-Type: application/json
```

```json
{
    "payment_session_id": "<from Step 1>",
    "payment_method": {
        "<method_key>": { }
    }
}
```

The `payment_method` object per method is in "Payment method reference" below.

Response (`PayOrderEntity`):

```json
{
    "action": "link | post | custom | form",
    "cf_payment_id": "string",
    "data": {
        "url": "redirect URL or OTP/form submission URL",
        "payload": { },
        "content_type": "application/x-www-form-urlencoded",
        "method": "POST",
        "redirect_to_bank": "fallback bank redirect URL (Native OTP only)"
    }
}
```

Handle every `action`:

- `"link"`: redirect the customer to `data.url`.
- `"post"`: Native OTP flow. Render an OTP input UI and POST the OTP to `data.url` (Workflow B).
- `"form"`: `data.payload` is an object of key/value pairs. Build a form with those fields and submit it (using `data.method` / `data.content_type`) to `data.url`.
- `"custom"`: poll `GET /orders/{order_id}/payments` every 3–5 seconds (UPI collect, bank transfer).

### Step 3: verify payment (MANDATORY)

Verify from your backend before fulfilling. **NEVER** rely only on frontend callbacks.

```
GET /orders/{order_id}
Headers: x-client-id, x-client-secret, x-api-version: 2026-01-01
```

| Status | Meaning |
|---|---|
| `PAID` | Payment completed, safe to fulfill |
| `ACTIVE` | Still awaiting payment |
| `EXPIRED` | Expired with no successful payment |

Payment-level status: `GET /orders/{order_id}/payments/{cf_payment_id}`. Values: `SUCCESS`, `FAILED`, `PENDING`, `NOT_ATTEMPTED`, `USER_DROPPED`, `VOID`, `CANCELLED`.

### Step 4: process webhooks

Cashfree sends async notifications to your `notify_url`. Events: `PAYMENT_SUCCESS_WEBHOOK`, `PAYMENT_FAILED_WEBHOOK`, `PAYMENT_USER_DROPPED_WEBHOOK`, `REFUND_STATUS_WEBHOOK`, and the settlement events `SETTLEMENT_INITIATED`, `SETTLEMENT_SUCCESS`, `SETTLEMENT_FAILED`, `SETTLEMENT_REVERSED`. Payloads, setup and retries: `references/webhooks.md`.

Signature verification is REQUIRED. **NEVER** skip it:

1. Extract `x-webhook-timestamp` from headers.
2. Concatenate `timestamp + rawBody` (raw body, NOT parsed JSON).
3. Generate HMAC-SHA256 using your `x-client-secret`.
4. Base64-encode and compare with the `x-webhook-signature` header.

```javascript
// Node.js
const crypto = require("crypto");
function verifyWebhookSignature(timestamp, rawBody, signature, secretKey) {
    const computed = crypto.createHmac("sha256", secretKey).update(timestamp + rawBody).digest("base64");
    return computed === signature;
}
```

```python
# Python
import base64, hashlib, hmac
def verify_webhook_signature(timestamp, raw_body, signature, secret_key):
    message = (timestamp + raw_body).encode('utf-8')
    computed = base64.b64encode(hmac.new(secret_key.encode('utf-8'), message, digestmod=hashlib.sha256).digest()).decode('utf-8')
    return computed == signature
```

```go
// Go
func VerifySignature(signature, timestamp, rawBody, secretKey string) bool {
    h := hmac.New(sha256.New, []byte(secretKey))
    h.Write([]byte(timestamp + rawBody))
    return base64.StdEncoding.EncodeToString(h.Sum(nil)) == signature
}
```

Return HTTP 200. Implement idempotency. Process long-running work async.

## Security rules

- **NEVER** expose `x-client-secret` in frontend/client-side code.
- **NEVER** fulfill an order based only on frontend callbacks or `return_url` parameters. Verify via `GET /orders/{order_id}`.
- **NEVER** process a webhook without verifying its signature.
- Always use the raw request body for webhook verification, not parsed JSON.

## Testing

- Sandbox: `https://sandbox.cashfree.com/pg`
- Test card: `4111111111111111` (Visa)
- Test UPI VPA: `testsuccess@gocash`
- Verify webhook delivery in Dashboard > Developers > Webhooks.

## Rate limits

Production:

| API | Limit/min | Type |
|---|---|---|
| Create Order | 200 | Account |
| Get Order | 400 | Account |
| Pay Order | 100 | IP |
| Get Payments | 100 | Account |
| Get Payment by ID | 130 | Account |
| Get Settlements | 30 | Account |
| Initiate Refund | 100 | Account |
| Get Refund | 30 | Account |

Sandbox:

| API | Limit/min | Type |
|---|---|---|
| Create Order | 30 | Account |
| Get Order | 60 | Account |
| Pay Order | 30 | IP |
| Get Payments | 30 | Account |
| Get Settlements | 20 | Account |
| Initiate Refund | 30 | Account |
| Get Refund | 60 | Account |

Response headers:

| Header | Description |
|---|---|
| `x-ratelimit-limit` | Max calls per minute |
| `x-ratelimit-remaining` | Remaining calls in the current minute |
| `x-ratelimit-retry` | Seconds to wait when rate limited |
| `x-ratelimit-type` | `app_id` or `ip` |

Raise limits via Merchant Dashboard > Payment Gateway > Developers > Rate Limits.

## Payment method reference

The `payment_method` object for `POST /orders/sessions`. Examples show only the `payment_method` field.

### Card (plain, requires PCI DSS)

```json
"payment_method": {
    "card": {
        "channel": "link",
        "card_number": "4111111111111111",
        "card_holder_name": "John Doe",
        "card_expiry_mm": "06",
        "card_expiry_yy": "25",
        "card_cvv": "900"
    }
}
```

| Field | Required | Notes |
|---|---|---|
| `channel` | Yes | `"link"` for redirect, `"post"` for Native OTP |
| `card_number` | Yes* | Full card number |
| `card_holder_name` | No | Name on card |
| `card_expiry_mm` | Yes* | 2-digit month |
| `card_expiry_yy` | Yes* | 2-digit year |
| `card_cvv` | Yes* | Min 3 chars; optional for saved card |
| `instrument_id` | No | Saved card Token Vault ID, used instead of card details |
| `emi_tenure` | No | Required for EMI payments |
| `card_bank_name` | No | Required for EMI: `hdfc`, `icici`, `kotak`, `rbl`, `bob`, `axis`, `standard chartered`, `au`, `yes`, `sbi`, `fed`, `hsbc`, `citi`, `amex`, `onecard`, `idfc` |

*Required for plain card. Not needed with `instrument_id`.

### Card (saved, Token Vault)

```json
"payment_method": {
    "card": { "channel": "link", "instrument_id": "54deabb4-ba45-4a60-9e6a-9c016fe7ab10" }
}
```

### Card (international, address required)

```json
"payment_method": {
    "card": {
        "channel": "link",
        "card_number": "4111111111111111",
        "card_holder_name": "John Doe",
        "card_expiry_mm": "06",
        "card_expiry_yy": "25",
        "card_cvv": "900",
        "address_line_one": "123 Main St",
        "city": "Minnehaha",
        "zip_code": "57109",
        "country": "United States",
        "country_code": "US",
        "state": "South Dakota",
        "state_code": "SD"
    }
}
```

### UPI

| Channel | Use case | Required fields |
|---|---|---|
| `"collect"` | Send a collect request to the customer's UPI app | `upi_id` (VPA) |
| `"link"` | Generate a UPI intent deep link (mobile) | None beyond `channel` |
| `"qrcode"` | Generate a UPI QR code | None beyond `channel` |

```json
// UPI Collect
"payment_method": { "upi": { "channel": "collect", "upi_id": "customer@upi", "upi_expiry_minutes": 10 } }

// UPI Intent
"payment_method": { "upi": { "channel": "link" } }

// UPI QR Code
"payment_method": { "upi": { "channel": "qrcode" } }
```

| Field | Required | Notes |
|---|---|---|
| `channel` | Yes | `"collect"`, `"link"`, `"qrcode"` |
| `upi_id` | Yes (collect only) | Customer's UPI VPA |
| `upi_expiry_minutes` | No | Min 5, max 15, default 5 |
| `authorize_only` | No | For a one-time UPI mandate. Only with `collect` channel |

### Netbanking

```json
"payment_method": {
    "netbanking": { "channel": "link", "netbanking_bank_code": 3021 }
}
```

- `channel` is always `"link"`.
- Use `netbanking_bank_code` (4-digit int) or `netbanking_bank_name` (5-char string, e.g. `"TESTR"`). One is required.
- Response has `action: "link"`: redirect to `data.url`.

### Wallet / app

```json
"payment_method": {
    "app": { "provider": "phonepe", "channel": "link", "phone": "8474090589" }
}
```

| Field | Required | Notes |
|---|---|---|
| `channel` | Yes | Typically `"link"` |
| `provider` | Yes | `gpay`, `phonepe`, `ola`, `paytm`, `amazon`, `airtel`, `freecharge`, `mobikwik`, `jio` |
| `phone` | Yes | Customer phone number |

### Card EMI

```json
"payment_method": {
    "emi": {
        "channel": "link",
        "card_number": "4748461111111111",
        "card_expiry_mm": "12",
        "card_expiry_yy": "24",
        "card_cvv": "123",
        "card_bank_name": "ICICI",
        "emi_tenure": 3
    }
}
```

All fields required. Supported banks: `hdfc`, `kotak`, `icici`, `rbl`, `bob`, `standard chartered`, `axis`, `au`, `yes`, `sbi`, `fed`, `hsbc`, `citi`, `amex`.

### Cardless EMI

```json
"payment_method": {
    "cardless_emi": { "channel": "link", "provider": "kotak", "phone": "7768913241", "emi_tenure": 3 }
}
```

| Field | Required | Notes |
|---|---|---|
| `channel` | Yes | Always `"link"` |
| `provider` | Yes | `flexmoney`, `zestmoney`, `hdfc`, `icici`, `cashe`, `idfc`, `kotak`, `snapmint`, `bharatx` |
| `phone` | Yes | Customer phone number |
| `emi_tenure` | Conditional | Required for `hdfc`, `icici`, `cashe`, `idfc`, `kotak` |

### Paylater

```json
"payment_method": {
    "paylater": { "channel": "link", "provider": "lazypay", "phone": "7789112345" }
}
```

`provider` options: `kotak`, `flexipay`, `zestmoney`, `lazypay`, `olapostpaid`, `simpl`, `freechargepaylater`

### Bank transfer

```json
"payment_method": {
    "banktransfer": { "channel": "link" }
}
```

The response returns virtual account details (`account_number`, `ifsc`, `virtual_vpa`). Display them to the customer and poll for status.

## Advanced workflows

### Workflow B: card payment with Native OTP (headless, zero redirect)

Collects the OTP on your own UI. Prerequisites: Native OTP enabled for the account, PCI DSS compliance flag enabled.

1. Create Order, as in Step 1.

2. Call Order Pay with `channel: "post"`:

```json
{
    "payment_session_id": "session_xxx",
    "payment_method": {
        "card": { "channel": "post", "card_number": "4111111111111111", "card_expiry_mm": "03", "card_expiry_yy": "25", "card_cvv": "326", "card_holder_name": "John Doe" }
    }
}
```

Set a 10-second max timeout. Response time depends on bank ACS load.

3. Handle the response:
   - `action: "post"` + `channel: "post"`: Native OTP supported. Render the OTP UI and submit to `data.url`. Provide the `data.redirect_to_bank` fallback.
   - `action: "link"` + `channel: "post"`: Native OTP NOT supported. Redirect to `data.url`.

4. Submit OTP:

```
POST /orders/pay/authenticate/{cf_payment_id}
Headers: x-api-version: 2026-01-01, Content-Type: application/json
```

```json
{ "action": "SUBMIT_OTP", "otp": "123456" }
// To resend:
{ "action": "RESEND_OTP" }
```

OTP rules: resend is allowed twice, enabled after 30 seconds each. 5-minute session timeout. Always show the `redirect_to_bank` fallback.

5. Verify payment, as in Step 3.

### Workflow C: UPI collect (async, polling)

1. Create Order, as in Step 1.

2. Call Order Pay:
```json
{
    "payment_session_id": "session_xxx",
    "payment_method": { "upi": { "channel": "collect", "upi_id": "customer@upi", "upi_expiry_minutes": 10 } }
}
```

3. The response has `action: "custom"`: poll for status.

4. Poll every 3–5 seconds:
```
GET /orders/{order_id}/payments
```
Continue until a terminal status: `SUCCESS`, `FAILED`, or `USER_DROPPED`.

5. Verify the final status, as in Step 3.

### Workflow D: refund a payment

```
POST /orders/{order_id}/refunds
Headers: x-client-id, x-client-secret, x-api-version: 2026-01-01, Content-Type: application/json
```

```json
{ "refund_amount": 50.00, "refund_id": "refund_001", "refund_note": "Customer requested refund" }
```

Check status: `GET /orders/{order_id}/refunds/{refund_id}`. Listen for `REFUND_STATUS_WEBHOOK` for async updates.

### Workflow E: pre-authorization (hold and capture)

Prerequisite: pre-auth enabled for the account.

1. Create Order and Pay (Steps 1–2). The payment is authorized (held).

2. Capture:
```
POST /orders/{order_id}/authorization
```
```json
{ "action": "CAPTURE", "amount": 100.00 }
```

3. Or void:
```json
{ "action": "VOID" }
```

Authorization status values: `SUCCESS`, `PENDING`.

## Idempotency: `x-idempotency-key`

An optional request header on any write call (Create Order, Create Refund, Authorization, Terminate Order, etc.). It lets you retry after a network timeout, HTTP 5xx or DNS failure without creating a duplicate order, refund or capture.

| Scenario | Cashfree behaviour |
|---|---|
| First request with key `k` | Processes normally. Response includes `x-idempotency-key: k`. |
| Retry with the same key and same body within 24h | Returns the original response verbatim. Response includes `x-idempotency-replayed: true`. No side effects run twice. |
| Retry with the same key but different body | Returns `422` with `type: "idempotency_error"`. Reuse the original body or mint a fresh key. |
| Retry after 24h | Treated as a fresh request, no replay. |

Keys are scoped per endpoint and per credential set (sandbox and production are separate namespaces).

Key format:
- Opaque UUIDv4 or ULID, 32–64 chars, URL-safe characters only.
- Derive the key deterministically from the business operation, not randomly per attempt. Example: `order:<order_id>:v1` or `refund:<refund_id>:v1`. With the same key on retry, Cashfree deduplicates even across process restarts.
- If you use a random UUID generated at request time, store it in durable state (DB / KV store) before the HTTP call so retries reuse it.

Safe retry for Create Order:

```javascript
// Node.js
const idempotencyKey = `order:${orderId}:v1`;      // deterministic from business key

async function createOrderWithRetry(payload) {
    for (let attempt = 1; attempt <= 3; attempt++) {
        try {
            const res = await fetch("https://api.cashfree.com/pg/orders", {
                method: "POST",
                headers: {
                    "x-client-id": APP_ID,
                    "x-client-secret": SECRET_KEY,
                    "x-api-version": "2026-01-01",
                    "x-idempotency-key": idempotencyKey,
                    "Content-Type": "application/json",
                },
                body: JSON.stringify(payload),
            });
            if (res.ok || (res.status >= 400 && res.status < 500)) return res;
            // 5xx — backoff and retry with the same key
            await sleep(500 * 2 ** attempt);
        } catch (_networkErr) {
            await sleep(500 * 2 ** attempt);
        }
    }
    throw new Error("create order failed after retries");
}
```

The header is accepted on all write endpoints in the PG API. Most important:

| Endpoint | Why it matters |
|---|---|
| `POST /pg/orders` | Without it, a retry on network timeout can create a duplicate order and an extra `payment_session_id` |
| `POST /pg/orders/sessions` (Order Pay S2S) | A retry can double-debit the customer |
| `POST /pg/orders/{order_id}/refunds` | `refund_id` already dedupes; the header is an extra safety net at no cost |
| `POST /pg/orders/{order_id}/authorization` | Duplicate `CAPTURE` requests without the header can cause `409` |
| `POST /pg/disputes/{dispute_id}/contest` | Duplicate evidence submission is rejected; idempotency prevents retries from logging extra events |
| `PATCH /pg/orders/{order_id}` (Terminate) | Rare, but retrying a terminate is safer with the header |

The name overlaps with the webhook header, but they are unrelated:

| Header | Direction | Meaning |
|---|---|---|
| `x-idempotency-key` on your request | Client → Cashfree | Safe-retry tag for your write call |
| `x-idempotency-key` on a webhook | Cashfree → you | Dedupe tag for webhook deliveries |

Use both.

| Mistake | Consequence | Fix |
|---|---|---|
| Random UUID per retry attempt | Each is a new request; duplicates | Derive the key from the business operation and persist before the first call |
| Reusing a key with a different body | `422 idempotency_error` | Mint a new key or send the original body |
| No network-level retry cap | Infinite retries can still cause issues on Cashfree's side | Cap retries (3 attempts with backoff is standard) |
| Mixing sandbox and production keys in one namespace | Test requests do not replay in prod | Scope keys by environment in your storage |

## Errors

Error response format:

```json
{
    "message": "descriptive error message",
    "code": "error_code",
    "type": "invalid_request_error | authentication_error | api_error"
}
```

| Code | HTTP | Meaning |
|---|---|---|
| `channel_missing` | 400 | `channel` field is required |
| `phone_invalid` | 400 | Phone must be a valid 10-digit Indian number |
| `card_number_invalid` | 400 | Invalid card number |
| `card_cvv_missing` | 400 | CVV required for plain card |
| `card_bank_name_missing` | 400 | Bank name required for EMI |
| `emi_tenure_missing` | 400 | EMI tenure required |
| `netbanking_bank_code_invalid` | 400 | Invalid bank code |
| `payment_method_invalid` | 400 | Unrecognized payment method |
| `order_amount_invalid` | 400 | Amount below minimum (`1.00`) or above your MID's configured per-transaction limit (no fixed `1,000,000` cap) |
| `orderpay_not_found` | 404 | Order is no longer active |
| `request_failed` | 400 | Payment mode not configured for account |
| `request_invalid` | 400 | Indian cards cannot be used for non-INR transactions |
| `bank_processing_failure` | 502 | Transaction failed at banking partner |
| `version_missing` | 400 | API version header missing or invalid |

### Payment-failure `error_details`

When a payment fails (as opposed to a request being rejected), the order/payment object and the webhook carry an `error_details` object. Branch on the codes/enums below. **NEVER** branch on `error_description`: it is human-facing text that gets reworded across API and SDK versions (see `references/troubleshooting.md`, C4).

```json
"error_details": {
  "error_code": "issuer_declined",
  "error_description": "The card issuer declined the transaction",
  "error_reason": "bank_declined",
  "error_source": "bank"
}
```

| Field | Branch on it? | What it carries |
|---|---|---|
| `error_code` | Yes, precise machine code | e.g. `issuer_declined`, `instrument_id_expired`, `cryptogram_expired`, `tokenization_service_unavailable`, `bank_processing_failure` |
| `error_reason` | Yes, category bucket | e.g. `bank_declined`, `insufficient_funds`, `invalid_card`, `auth_failed`, `transaction_timeout` |
| `error_source` | Yes, origin (decides retryability) | `bank` · `cashfree` · `user` · `gateway` |
| `error_description` | No, display/log only | Free text. Do not string-match or branch on it |

- `error_source === "user"` (e.g. wrong OTP, cancelled): safe to let the user retry.
- `error_reason === "insufficient_funds"`: prompt a smaller amount or a different instrument.
- `error_code === "instrument_id_expired"`: token rotated, re-collect the card.
- `error_source === "bank"` / `"gateway"` with a generic reason: transient. Offer retry or an alternate method.

The full decline-code list is large and maintained by Cashfree. Do NOT hardcode an exhaustive list from memory. Treat the codes above as the stable shape and look up specifics at https://www.cashfree.com/docs/api-reference/payments/errors

## Common mistakes

| Mistake | Consequence | Fix |
|---|---|---|
| Sending `x-client-id`/`x-client-secret` to Order Pay | Ignored; unnecessary | Send only `x-api-version` + `Content-Type` to `POST /orders/sessions` |
| Not storing `payment_session_id` after Create Order | Cannot proceed to Order Pay | Persist `payment_session_id` |
| Parsed JSON body for webhook verification | Signature mismatch | Use the raw request body string exactly as received |
| Not handling all `action` types | Payment flow breaks | Handle `link`, `post`, `custom`, `form` |
| UPI expiry outside 5–15 minutes | API error | Keep `upi_expiry_minutes` between 5 and 15 |
| Plain card payments without the PCI DSS flag | API rejects the request | Request PCI DSS enablement via the Support Form |
| Indian cards used for non-INR transactions | Rejected with `request_invalid` | Indian cards are INR only |
| No 10-second timeout for Native OTP | Request hangs | Set a 10-second HTTP client timeout |
| Polling too fast for UPI collect | Rate limit hit | Poll every 3–5 seconds |
| No `redirect_to_bank` fallback for Native OTP | User stuck if OTP fails | Always show `data.redirect_to_bank` |
