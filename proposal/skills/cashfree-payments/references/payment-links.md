# Payment links

Collect a payment without an integrated checkout by creating a hosted, shareable URL (SMS, email, WhatsApp, QR): endpoints, schema, `PAYMENT_LINK_EVENT`, partial payments, reminders, refunds and troubleshooting.

Use payment links for one-off or ad-hoc collection (SMB, tuition, freelancers, B2B invoices, event tickets, rent, dealer collections). Routing:

- Integrated website/app checkout or high-volume checkout: `rest-api.md`, `backend-sdks.md`, `web-checkout.md`.
- Recurring billing or mandates: `subscriptions.md`. A link is one-shot and stores no mandate.
- Bulk disbursement: `../cashfree-payouts/references/payouts.md`.
- Refunding a link payment: refund the underlying `order_id` (`refunds.md`).

Environments and headers: `refunds.md`. Headers on every call: `x-client-id`, `x-client-secret`, `x-api-version: 2026-01-01`, `Content-Type: application/json`.

## Objects

| Object | Description |
|---|---|
| Payment link | Hosted, shareable URL. Identified by your `link_id` (merchant-provided, unique) and Cashfree's `cf_link_id`. |
| `link_url` | The URL you share. Redirects the customer to a Cashfree-hosted checkout. |
| `link_qrcode` | Base64-encoded PNG of a QR pointing to `link_url`. For counter-side / offline collection. |
| Underlying orders | When a customer pays, Cashfree creates regular PG orders under the link. Fetched with `GET /pg/links/{link_id}/orders`. |

## Endpoints

| Method | Path | Purpose | SDK method |
|---|---|---|---|
| POST | `/pg/links` | Create a new link | `PGCreateLink` |
| GET | `/pg/links/{link_id}` | Fetch link state | `PGFetchLink` |
| POST | `/pg/links/{link_id}/cancel` | Cancel an active link | `PGCancelLink` |
| GET | `/pg/links/{link_id}/orders` | List underlying PG orders | `PGLinkFetchOrders` |

Webhook: `PAYMENT_LINK_EVENT`, fired on every link state transition. Rate limits are shared with the general PG bucket: about 30–60/min per account for reads, about 100/min for writes. Respect `x-ratelimit-retry` on `429`.

### link_status

| `link_status` | Meaning |
|---|---|
| `ACTIVE` | Live and accepting payments |
| `PAID` | Fully paid (no partial payments, or `link_amount_paid == link_amount`) |
| `PARTIALLY_PAID` | `link_partial_payments: true`, at least one instalment paid, `link_amount_paid < link_amount` |
| `EXPIRED` | `link_expiry_time` passed without full payment |
| `CANCELLED` | Merchant cancelled via API or Dashboard |

`PAID`, `CANCELLED` and `EXPIRED` are terminal. The link cannot be paid further.

## Create a link

```
POST /pg/links
Headers: x-client-id, x-client-secret, x-api-version: 2026-01-01, Content-Type: application/json
```

```json
{
    "link_id": "invoice_4402_2026",
    "link_amount": 5000.00,
    "link_currency": "INR",
    "link_purpose": "Invoice 4402 — consulting retainer April 2026",
    "customer_details": {
        "customer_phone": "9999999999",
        "customer_email": "client@acme.com",
        "customer_name": "Acme Corp"
    },
    "link_expiry_time": "2026-04-30T23:59:59+05:30",
    "link_auto_reminders": true,
    "link_notify": { "send_sms": true, "send_email": true },
    "link_meta": {
        "return_url":  "https://app.example.com/invoice/{link_id}/thanks",
        "notify_url":  "https://app.example.com/webhook/cashfree",
        "upi_intent":  "true",
        "payment_methods": "cc,dc,upi,nb"
    },
    "link_notes": { "invoice_id": "4402", "project": "retainer" }
}
```

Required: `link_amount` (rupees, decimal), `link_currency`, `link_purpose` (max 500 chars), `customer_details.customer_phone`.

Optional: `link_id` (omitted means Cashfree generates one; prefer merchant-generated for idempotency), `link_expiry_time` (default 30 days), `link_auto_reminders`, `link_notify` (`send_sms` / `send_email`), `link_partial_payments` + `link_minimum_partial_amount`, `link_notes` (up to 5 key/value pairs).

Full schema:

```
POST /pg/links
```

```jsonc
{
    "link_id": "invoice_4402_2026",                     // optional; 50 chars, [a-zA-Z0-9_-]
    "link_amount": 5000.00,                              // required; rupees, decimal
    "link_currency": "INR",                              // required; default INR
    "link_purpose": "Invoice 4402 - consulting retainer",// required; max 500 chars
    "customer_details": {                                // required
        "customer_phone":  "9999999999",                 // required; 10-digit IN
        "customer_email":  "client@acme.com",            // optional
        "customer_name":   "Acme Corp",                  // optional
        "customer_bank_account_number": "",              // optional; for bank-transfer prefill
        "customer_bank_ifsc": "",                        // optional
        "customer_bank_code": null                       // optional; enum of IFSC codes
    },
    "link_partial_payments": true,                       // optional; default false
    "link_minimum_partial_amount": 1000.00,              // optional; < link_amount
    "link_expiry_time": "2026-04-30T23:59:59+05:30",    // optional; default 30 days
    "link_auto_reminders": true,                         // optional; default false
    "link_notify": {                                     // optional
        "send_sms":   true,                              // production only
        "send_email": true
    },
    "link_meta": {                                       // optional
        "return_url":       "https://app.ex.com/thanks/{link_id}",  // max 250 chars
        "notify_url":       "https://app.ex.com/webhook",            // HTTPS required
        "upi_intent":       "true",                                  // string "true"/"false"
        "payment_methods":  "cc,dc,upi,nb"                           // comma-list: cc,dc,ccc,ppc,nb,upi,paypal,app
    },
    "link_notes": {                                      // optional; max 5 key/value pairs
        "invoice_id": "4402",
        "project":    "retainer"
    },
    "order_splits": [                                    // optional; Easy-Split accounts only
        { "vendor_id": "vendor_01", "amount": 4500.00 }
    ],
    "enable_invoice": false                              // optional; invoice generation toggle
}
```

Field notes:

- `link_id`: pattern `invoice_{invoice_id}_{version}` (for example `invoice_4402_v1`).
- `link_amount`: up to 2 decimal places. Max typically 1,000,000. Reject zero and negative values in your own layer.
- `link_partial_payments` + `link_minimum_partial_amount`: with partials on and no minimum, Cashfree defaults to ₹1. Set a minimum (for example 10% of `link_amount`) to avoid spam payments.
- `link_expiry_time`: ISO-8601 with timezone. Default 30 days. Past times are rejected with 400.
- `link_notify.send_sms`: SMS fires only in **production**. Sandbox emits the webhook and marks the link `PAID`, but sends no SMS.
- `link_meta.upi_intent`: string `"true"` opens a UPI intent on mobile browsers as the default tab; `"false"` shows the full payment-method selector.
- `link_meta.payment_methods`: comma-separated codes `cc` (credit card), `dc` (debit card), `ccc` (credit card EMI), `ppc` (paylater), `nb` (netbanking), `upi`, `paypal`, `app` (wallet).

### Response

Extract and share `link_url`:

```json
{
    "cf_link_id": 55566677,
    "link_id": "invoice_4402_2026",
    "link_url": "https://payments.cashfree.com/links/abcXYZ123",
    "link_qrcode": "iVBORw0KGgoAAAANS...base64PNG...",
    "link_status": "ACTIVE",
    "link_amount": 5000.00,
    "link_amount_paid": 0.00,
    "link_currency": "INR",
    "link_purpose": "Invoice 4402 — consulting retainer April 2026",
    "link_expiry_time": "2026-04-30T23:59:59+05:30",
    "link_created_at": "2026-04-19T10:00:00+05:30",
    "customer_details": { ... },
    "link_meta": { ... },
    "link_notify": { "send_sms": true, "send_email": true },
    "link_auto_reminders": true
}
```

Share `link_url` through your own channel, or set `link_notify.send_sms` / `send_email` to `true` so Cashfree notifies the customer. SMS fires only in production. Always copy `link_url` from the response; never construct it.

`LinkEntity` response schema:

```jsonc
{
    "cf_link_id": 55566677,
    "link_id": "invoice_4402_2026",
    "link_url": "https://payments.cashfree.com/links/abcXYZ123",
    "link_qrcode": "iVBORw0KGgoAAAANS...",       // base64-encoded PNG
    "link_status": "ACTIVE",                     // ACTIVE | PAID | PARTIALLY_PAID | EXPIRED | CANCELLED
    "link_currency": "INR",
    "link_amount": 5000.00,
    "link_amount_paid": 0.00,
    "link_partial_payments": true,
    "link_minimum_partial_amount": 1000.00,
    "link_purpose": "Invoice 4402 ...",
    "link_expiry_time": "2026-04-30T23:59:59+05:30",
    "link_created_at": "2026-04-19T10:00:00+05:30",
    "link_auto_reminders": true,
    "customer_details": { ... },
    "link_meta": { ... },
    "link_notify": { "send_sms": true, "send_email": true },
    "link_notes": { "invoice_id": "4402", "project": "retainer" },
    "order_splits": []
}
```

Render the QR in a browser:

```html
<img src="data:image/png;base64,{{link_qrcode}}" alt="Scan to pay" />
```

## Fetch, cancel, list orders

```
GET /pg/links/{link_id}
```

Returns the link object with current `link_status` and `link_amount_paid`. Use it for an "is this link paid?" button or as a check before sending a reminder.

```
POST /pg/links/{link_id}/cancel
```

Only while `link_status` is `ACTIVE` or `PARTIALLY_PAID`. After cancellation no further payment is collected. Payments already made are **not** auto-refunded; refund each underlying order (`refunds.md`).

```
GET /pg/links/{link_id}/orders?status=ALL
```

Returns the PG orders created by the link as **order headers**: `cf_order_id`, `order_id`, `order_status`, `order_amount`, `payment_session_id`, `customer_details`, etc.

- The default `status` filter is `PAID`: without `?status=ALL` only fully-paid orders are returned and active/attempted orders are excluded. For reconciliation, or to see partial or abandoned attempts, pass **`status=ALL`**. The only accepted values are `ALL` and `PAID`.
- The list does NOT include `cf_payment_id` or payment details. For payment id, instrument and charges, re-fetch: `GET /pg/orders/{order_id}` then `GET /pg/orders/{order_id}/payments`. All regular PG endpoints apply.

## PAYMENT_LINK_EVENT webhook

Subscribe in Dashboard → PG → Developers → Webhooks. The event fires on every status transition (`ACTIVE → PAID`, `→ PARTIALLY_PAID`, `→ EXPIRED`, `→ CANCELLED`). The signature is `Base64(HMAC-SHA256(x-webhook-timestamp + rawBody, CASHFREE_SECRET_KEY))`; verification details are in `webhooks.md`.

```json
{
    "data": {
        "cf_link_id": 55566677,
        "link_id": "invoice_4402_2026",
        "link_status": "PARTIALLY_PAID",
        "link_currency": "INR",
        "link_amount": "5000.00",
        "link_amount_paid": "1000.00",
        "link_partial_payments": true,
        "link_minimum_partial_amount": "1000.00",
        "link_purpose": "Invoice 4402 ...",
        "link_created_at": "2026-04-19T10:00:00+05:30",
        "link_expiry_time": "2026-04-30T23:59:59+05:30",
        "link_url": "https://payments.cashfree.com/links/abcXYZ123",
        "link_notes": { "invoice_id": "4402" },
        "link_auto_reminders": true,
        "customer_details": { "customer_phone": "9999999999", "customer_email": "client@acme.com", "customer_name": "Acme Corp" },
        "link_meta": { "notify_url": "https://app.example.com/webhook" },
        "link_notify": { "send_sms": true, "send_email": true },
        "order": {
            "order_id": "CFPay_U1mgll3c0e9g_ehdcjjbtckf",
            "order_amount": "1000.00",
            "order_expiry_time": "2026-04-20T08:34:50+05:30",
            "order_hash": "Gb2gC7z0tILhGbZUIeds",
            "transaction_id": 1021206,
            "transaction_status": "SUCCESS"
        }
    },
    "type": "PAYMENT_LINK_EVENT",
    "version": 1,
    "event_time": "2026-04-20T08:30:00+05:30"
}
```

Payload shape:

- Link fields are **flat under `data`**. There is **no `data.link` wrapper**.
- `data.order` is the order that triggered the event. It is **`null` for `CANCELLED` / `EXPIRED`** transitions. It carries **`transaction_id` / `transaction_status`**, not `cf_payment_id` / `payment_status`.
- Amounts arrive as **strings**. Compare numerically; do not `===` against a number.
- The envelope carries `type`, `version` and `event_time`.

Handler:

```javascript
// Node.js — already did raw-body + HMAC verify (see references/webhooks.md)
if (event.type === "PAYMENT_LINK_EVENT") {
    // The link fields are FLAT under `data` — there is NO `data.link` wrapper.
    const data = event.data;
    await db.paymentLinks.upsert({
        cf_link_id: data.cf_link_id,
        link_id: data.link_id,
        link_status: data.link_status,
        link_amount: data.link_amount,
        link_amount_paid: data.link_amount_paid,
        link_url: data.link_url,
    });

    // `data.order` is the order that triggered this event. It is NULL for
    // CANCELLED / EXPIRED transitions, and it carries transaction_id /
    // transaction_status — NOT cf_payment_id / payment_status.
    if (data.link_status === "PAID") {
        await closeInvoice(data.link_notes?.invoice_id);
    } else if (data.link_status === "PARTIALLY_PAID") {
        await notifyFinance("Partial payment received on link " + data.link_id);
    } else if (data.link_status === "EXPIRED" || data.link_status === "CANCELLED") {
        await markInvoiceOpen(data.link_notes?.invoice_id);
    }
}
```

Dedupe on `(cf_link_id, link_status, link_amount_paid)`: delivery is at-least-once. For v2025-01-01+ use the `x-idempotency-key` header if your storage supports it.

Each underlying payment also fires the standard `PAYMENT_SUCCESS_WEBHOOK` / `PAYMENT_FAILED_WEBHOOK` with the `order.order_id` shown above. Branch your handler on `type`, and dedupe by key. Subscribe to both: the link event serves invoicing, the payment event serves fulfilment.

## Partial payments

Set `link_partial_payments: true` and optionally `link_minimum_partial_amount`. The customer can pay several times until `link_amount_paid == link_amount`, when status flips to `PAID`. Each partial payment is a distinct PG order with its own `order_id`. `link_amount_paid` is the cumulative sum over the underlying `order_status: "PAID"` orders. Examples: tuition in two halves, B2B advance + balance, rent across two weeks.

| Transition | Webhook |
|---|---|
| First partial payment lands | `PAYMENT_LINK_EVENT` with `link_status: "PARTIALLY_PAID"` |
| Subsequent partial | `PAYMENT_LINK_EVENT` again with updated `link_amount_paid` |
| Final payment completes it | `PAYMENT_LINK_EVENT` with `link_status: "PAID"` |

## Auto-reminders

With `link_auto_reminders: true`, Cashfree sends SMS/email nudges (per `link_notify`) before `link_expiry_time`: typically 1 day before expiry for short-dated links, plus mid-cycle for longer ones.

- Reminders stop once `link_status` is not `ACTIVE` / `PARTIALLY_PAID`.
- SMS reminders are disabled in sandbox (email still sends). Do not verify reminders in sandbox alone.
- Merchants can disable the `NOTIFY_URL` reminder channel in Dashboard → Payment Links → Settings.
- A reminder can fire after payment if scheduled before the payment arrived. This is benign; the job double-checks at send time.

## Rules

- **NEVER treat `link_url` or a customer click as proof of payment.** Wait for `PAYMENT_LINK_EVENT` with `link_status: "PAID"`, and re-fetch `GET /pg/links/{link_id}` before closing an invoice or shipping goods.
- **NEVER send `x-client-secret` to the client.** Link creation is a backend concern.
- NEVER hard-code a `link_id` without a uniqueness guarantee. Reuse returns `409 link_already_exists`. Derive it from your invoice id plus a version suffix (`invoice_4402_v1`).
- ALWAYS verify webhook signatures with the raw body and `x-webhook-timestamp` (`webhooks.md`).

## Refund a link payment

The link is not refundable; refund the underlying order.

1. `GET /pg/links/{link_id}/orders?status=ALL` and find the `order_id`(s) with `order_status: "PAID"`. For the payment id, re-fetch with `GET /pg/orders/{order_id}/payments`.
2. `POST /pg/orders/{order_id}/refunds` with your own `refund_id`.
3. Listen for `REFUND_STATUS_WEBHOOK` (`refunds.md`).

For partial-payment links, each instalment is a separate refundable order. Link payments appear in settlement recon like any order (`settlements.md`).

## Idempotency

- `link_id` is a natural idempotency key: a collision returns `409 link_already_exists` instead of silently duplicating.
- Send `x-idempotency-key` on create for network timeouts, derived deterministically: `link:invoice_{invoice_id}:v1`. Key it by a versioned `link_id`, not a random UUID; a random key replays stale links. Semantics: `rest-api.md`.

## SDK code

### Node.js

```javascript
import { Cashfree, CFEnvironment } from "cashfree-pg";
const cashfree = new Cashfree(CFEnvironment.SANDBOX, process.env.CASHFREE_APP_ID, process.env.CASHFREE_SECRET_KEY);

// Create
const created = await cashfree.PGCreateLink({
    link_id: `invoice_${invoiceId}_v1`,
    link_amount: 5000.0,
    link_currency: "INR",
    link_purpose: `Invoice ${invoiceId}`,
    customer_details: { customer_phone: customer.phone },
    link_expiry_time: expiry.toISOString(),
    link_auto_reminders: true,
    link_notify: { send_sms: true, send_email: true },
    link_meta: {
        return_url: `https://app.example.com/invoice/${invoiceId}/thanks`,
        notify_url: "https://app.example.com/webhook",
    },
});

// Fetch
const current = await cashfree.PGFetchLink(linkId);

// Cancel
await cashfree.PGCancelLink(linkId);

// Underlying orders — HEADER list only (no cf_payment_id). Default status is PAID;
// pass "ALL" to enumerate every order. Signature:
//   PGLinkFetchOrders(link_id, x_request_id?, x_idempotency_key?, status?)
const orders = await cashfree.PGLinkFetchOrders(linkId, undefined, undefined, "ALL");
// For payment id / instrument / charge details, re-fetch each order:
//   const payments = await cashfree.PGOrderFetchPayments(order.order_id);
```

### Python (v6+)

```python
from cashfree_pg.api_client import Cashfree
from cashfree_pg.models.create_link_request import CreateLinkRequest
from cashfree_pg.models.link_customer_details_entity import LinkCustomerDetailsEntity
from cashfree_pg.models.link_meta_entity import LinkMetaEntity

cashfree = Cashfree(
    XEnvironment=Cashfree.SANDBOX,
    XClientId=os.environ["CASHFREE_APP_ID"],
    XClientSecret=os.environ["CASHFREE_SECRET_KEY"],
)

req = CreateLinkRequest(
    link_id=f"invoice_{invoice_id}_v1",
    link_amount=5000.0,
    link_currency="INR",
    link_purpose=f"Invoice {invoice_id}",
    customer_details=LinkCustomerDetailsEntity(customer_phone=phone),
    link_auto_reminders=True,
    link_notify={"send_sms": True, "send_email": True},
    link_meta=LinkMetaEntity(
        return_url=f"https://app.example.com/invoice/{invoice_id}/thanks",
        notify_url="https://app.example.com/webhook",
    ),
)
created = cashfree.PGCreateLink(req, None, None)
fetched = cashfree.PGFetchLink(link_id, None, None)
cashfree.PGCancelLink(link_id, None, None)
```

### Java

```java
var req = new CreateLinkRequest()
    .linkId("invoice_" + invoiceId + "_v1")
    .linkAmount(5000.0)
    .linkCurrency("INR")
    .linkPurpose("Invoice " + invoiceId)
    .customerDetails(new LinkCustomerDetailsEntity().customerPhone(phone))
    .linkAutoReminders(true);

Cashfree cashfree = new Cashfree(Cashfree.SANDBOX, "<app_id>", "<secret_key>", null, null, null);
var created = cashfree.PGCreateLink(req, null, null, null);
var fetched = cashfree.PGFetchLink(linkId, null, null, null);
cashfree.PGCancelLink(linkId, null, null, null);
```

### Go (v6+)

```go
phone := customer.Phone
req := cashfreepg.CreateLinkRequest{
    LinkId:        stringPtr("invoice_" + invoiceId + "_v1"),
    LinkAmount:    5000.0,
    LinkCurrency:  "INR",
    LinkPurpose:   stringPtr("Invoice " + invoiceId),
    CustomerDetails: cashfreepg.LinkCustomerDetailsEntity{CustomerPhone: phone},
}
created, _, err := cashfree.PGCreateLink(&req, nil, nil, nil)
fetched, _, err := cashfree.PGFetchLink(linkId, nil, nil, nil)
_, _, err = cashfree.PGCancelLink(linkId, nil, nil, nil)
```

### Raw REST

```bash
# Create
curl -X POST "https://api.cashfree.com/pg/links" \
    -H "x-client-id: $CASHFREE_APP_ID" \
    -H "x-client-secret: $CASHFREE_SECRET_KEY" \
    -H "x-api-version: 2026-01-01" \
    -H "Content-Type: application/json" \
    -H "x-idempotency-key: link:invoice_4402:v1" \
    -d '{
        "link_id": "invoice_4402_v1",
        "link_amount": 5000.00,
        "link_currency": "INR",
        "link_purpose": "Invoice 4402",
        "customer_details": { "customer_phone": "9999999999" }
    }'

# Fetch
curl "https://api.cashfree.com/pg/links/invoice_4402_v1" \
    -H "x-client-id: $CASHFREE_APP_ID" \
    -H "x-client-secret: $CASHFREE_SECRET_KEY" \
    -H "x-api-version: 2026-01-01"

# Cancel
curl -X POST "https://api.cashfree.com/pg/links/invoice_4402_v1/cancel" \
    -H "x-client-id: $CASHFREE_APP_ID" \
    -H "x-client-secret: $CASHFREE_SECRET_KEY" \
    -H "x-api-version: 2026-01-01"

# List underlying orders — default status=PAID; pass ?status=ALL for reconciliation.
# Returns order HEADERS (no cf_payment_id); re-fetch /pg/orders/{order_id}/payments for payment details.
curl "https://api.cashfree.com/pg/links/invoice_4402_v1/orders?status=ALL" \
    -H "x-client-id: $CASHFREE_APP_ID" \
    -H "x-client-secret: $CASHFREE_SECRET_KEY" \
    -H "x-api-version: 2026-01-01"
```

## Error codes

| HTTP | `code` | Meaning | Fix |
|---|---|---|---|
| 400 | `link_amount_invalid` | ≤ 0 or > 1,000,000 | Clamp to (0, 1_000_000]; contact Cashfree for higher limits |
| 400 | `link_currency_invalid` | Unsupported currency | Use `INR` unless cross-border is enabled |
| 400 | `link_purpose_missing` | Required field omitted | Provide a short merchant-visible purpose |
| 400 | `customer_phone_missing` | `customer_details.customer_phone` omitted | Always provide |
| 400 | `link_minimum_partial_amount_invalid` | ≥ `link_amount` or < ₹1 | Set 10% of link_amount as a safe default |
| 409 | `link_already_exists` | `link_id` re-used | Fresh unique id (append `_v2`) or fetch the existing link |
| 422 | `idempotency_error` | `x-idempotency-key` mismatch with existing | Use a fresh key or send original body |
| 404 | `link_not_found` | Wrong `link_id` | Check path; sandbox/prod are separate namespaces |
| 409 | `link_cannot_be_cancelled` | Already PAID/EXPIRED/CANCELLED | Cancellation only works in ACTIVE/PARTIALLY_PAID |
| 429 | none | Rate limit | Respect `x-ratelimit-retry` |

## Sandbox testing

- Create a sandbox link with a small amount (`link_amount: 2.00`) to avoid fee noise.
- Open `link_url` in a browser and pay with sandbox UPI VPA `testsuccess@gocash` or test card `4111 1111 1111 1111`.
- Watch Dashboard → Payment Links → your link go `ACTIVE → PAID`.
- Batch-resend `PAYMENT_LINK_EVENT` from Dashboard → Webhooks → Logs to verify idempotency.
- SMS is disabled in sandbox. Test notifications only in production with tiny amounts.

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| `400 link_amount_invalid` | Amount ≤ 0 or > 1,000,000 | Clamp to (0, 1_000_000]; for larger, contact Cashfree |
| Customer paid but webhook shows `PARTIALLY_PAID` | Partial payment enabled and only part of the amount was sent | Re-fetch `GET /pg/links/{link_id}`; close only on `PAID` |
| Customer paid but `link_status` still `ACTIVE` | Payment still processing (UPI collect in flight) | Poll `GET /pg/links/{link_id}` every 5s up to 2 min; fall back to webhook |
| Link expired before payment | `link_expiry_time` defaulted to 30 days or set too short | Create a fresh link with a longer expiry; an old link cannot be revived |
| Link expired before customer opened the SMS | Short expiry + SMS delay | Use at least a 3-day expiry for SMS flows |
| `link_url` returns "link invalid" | Typo in URL, or link cancelled | Copy from the response, never construct manually |
| SMS or SMS reminder not arriving in sandbox | SMS disabled in sandbox | Test in production with a tiny amount and a throwaway `customer_phone` |
| Refund needed on a link payment | Refund the underlying PG order, not the link | Use the `order_id` from `GET /pg/links/{link_id}/orders` (`refunds.md`) |
| Link `PAID` but invoice not closed | Handler not running or returning non-200 | Check Dashboard → Webhooks → Logs; Batch Resend when fixed |
| `x-idempotency-key` on create returned a stale link | Old idempotency replay | Key the idempotency by a versioned `link_id`, not a random UUID |
| QR scans but browser shows 404 | Old QR cached, link cancelled | Regenerate; do not persist QR images long-term in your UI |
| `link_amount_paid` mismatches your DB after replay | Webhook deduped on `link_status` alone | Dedupe on `(cf_link_id, link_status, link_amount_paid)` |
| `PAYMENT_LINK_EVENT` fires but not `PAYMENT_SUCCESS_WEBHOOK` | Subscribed to the link event only | Subscribe to both |

## Links

- [Create Payment Link API](https://www.cashfree.com/docs/api-reference/payments/latest/payment-links/create)
- [Payment Links product](https://www.cashfree.com/payment-links/)
- [Payment Links in Merchant Dashboard](https://merchant.cashfree.com/merchants/pg/payment-links)
- General webhook and signature gotchas: `troubleshooting.md`
