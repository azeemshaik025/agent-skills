# Refunds

Create, track and reconcile refunds on captured payments: endpoints, request and response schema, INSTANT vs STANDARD speed, `REFUND_STATUS_WEBHOOK`, void vs refund for pre-auth, per-language SDK code, errors and troubleshooting.


## Objects

| Object | Description |
|---|---|
| Refund | Reversal of part or all of a captured payment. Identified by your `refund_id` (unique per order) and Cashfree's `cf_refund_id`. |
| ARN | Acquirer Reference Number. The bank-side reference a customer quotes to their card issuer or UPI app. Populated at `refund_status: "SUCCESS"`. |
| Refund speed | `STANDARD` (default, 5-7 working days) or `INSTANT` (minutes, where eligible). |
| Refund split | Per-vendor allocation for Easy Split merchants. Mirrors the order's split unless overridden. |

| Environment | Base URL |
|---|---|
| Sandbox | `https://sandbox.cashfree.com/pg` |
| Production | `https://api.cashfree.com/pg` |

Headers on every call: `x-client-id`, `x-client-secret`, `x-api-version: 2026-01-01`, `Content-Type: application/json`. `2026-01-01` is current; pin `2025-01-01` for the previous contract.

## Endpoints

| Method | Path | SDK method | Rate limit (prod) |
|---|---|---|---|
| POST | `/pg/orders/{order_id}/refunds` | `PGOrderCreateRefund` | 100 / min (account) |
| GET | `/pg/orders/{order_id}/refunds/{refund_id}` | `PGOrderFetchRefund` | 30 / min (account) |
| GET | `/pg/orders/{order_id}/refunds` | `PGOrderFetchRefunds` | 30 / min (account) |

Sandbox limits: 30 / min create, 60 / min fetch. Webhook event: `REFUND_STATUS_WEBHOOK`.

Prerequisites:

- The order's `order_status` is `PAID`, or the payment's `payment_status` is `SUCCESS`.
- The original transaction is within the last **6 months**. Older refunds go out-of-band (Cashfree support) or as a new payout.
- The sum of all `refund_amount` on an order is at most `order_amount` (`≤ order_amount`). Multiple partial refunds are allowed until the order is fully refunded.

Not a refund case:

- No payment captured yet: void the authorization (see Refund vs void below). `PGAuthorizeOrder` VOID is in `backend-sdks.md`.
- Order still `ACTIVE` and unpaid: let it expire, or `PATCH /pg/orders/{order_id}` with `order_status: "TERMINATED"`.
- Target is a Payouts disbursement: a Payouts problem, not a PG refund.
- Settled marketplace vendor share needs `Easy Split vendor adjustment`. This file covers only the case where Cashfree handles the split.

## Create a refund

```
POST /pg/orders/{order_id}/refunds
Headers: x-client-id, x-client-secret, x-api-version: 2026-01-01, Content-Type: application/json
```

```json
{
    "refund_id": "refund_order42_001",
    "refund_amount": 50.00,
    "refund_note": "Customer requested partial refund",
    "refund_speed": "STANDARD"
}
```

Required: `refund_id`, `refund_amount`. Optional: `refund_speed`, `refund_note` (shown to the finance team), `refund_splits` (Easy Split only).

Full request with splits:

```
POST /pg/orders/{order_id}/refunds
```

```json
{
    "refund_id": "refund_order42_001",
    "refund_amount": 50.00,
    "refund_note": "Customer requested partial refund",
    "refund_speed": "STANDARD",
    "refund_splits": [
        { "vendor_id": "vendor_01", "amount": 40.00 },
        { "vendor_id": "vendor_02", "amount": 10.00 }
    ]
}
```

| Field | Type | Required | Notes |
|---|---|---|---|
| `refund_id` | string (min 3, max 40) | Yes | Unique per order. Cashfree's idempotency key: reusing it returns the existing refund |
| `refund_amount` | number | Yes | Rupees, decimal, max 2 dp. Must be at most (paid minus sum of prior refunds) |
| `refund_note` | string (min 3, max 100) | No | Shown in Dashboard and recon |
| `refund_speed` | enum | No | `STANDARD` (default) or `INSTANT`. A **plain string** on the request (the response returns a `refund_speed` object) |
| `refund_splits` | array | No | Easy Split only. Items are `{ vendor_id, amount, tags? }`; `vendor_id` is required. The request has no `percentage` field (only the response split object has it). Omit to inherit the order's split |

### Idempotency

`refund_id` is the idempotency key. Re-POSTing the same body returns **200** with the existing refund. Re-POSTing the same `refund_id` with a different body returns **400** `refund_id_already_exists`. Reuse is safe for retries and wrong if you meant a second partial refund.

Safe retry after a network timeout:

```javascript
const refundId = `refund_${orderId}_${attempt}`;  // deterministic per attempt
try {
    return await cashfree.PGOrderCreateRefund(orderId, { refund_id: refundId, refund_amount: amount });
} catch (e) {
    if (e?.response?.status === 400 && e.response.data?.code === "refund_id_already_exists") {
        // Existing refund — fetch current state
        return await cashfree.PGOrderFetchRefund(orderId, refundId);
    }
    throw e;
}
```

You can also send an `x-idempotency-key` header (opaque UUID); see `rest-api.md`.

### Response

Sample refund object (REST `RefundEntity`):

```json
{
    "cf_refund_id": "11325632",
    "cf_payment_id": "789727431",
    "refund_id": "refund_order42_001",
    "order_id": "order42",
    "entity": "refund",
    "refund_amount": 50.00,
    "refund_currency": "INR",
    "refund_status": "PENDING",
    "refund_type": "MERCHANT_INITIATED",
    "refund_note": "Customer requested partial refund",
    "refund_arn": null,
    "refund_charge": 0,
    "refund_mode": "STANDARD",
    "refund_speed": {
        "requested": "STANDARD",
        "accepted": "STANDARD",
        "processed": null,
        "message": null
    },
    "created_at": "2026-04-18T12:20:29+05:30",
    "processed_at": null
}
```

`refund_arn` is always `null` on creation. On the REST response `cf_refund_id` and `cf_payment_id` are strings and `refund_speed` is an object. The webhook differs (see below).

| Field | Type | Notes |
|---|---|---|
| `cf_refund_id` | **string** | Cashfree's internal id. Stable forever; use as primary key alongside your `refund_id`. (The webhook emits a number.) |
| `refund_id` | string | What you sent |
| `order_id` | string | |
| `cf_payment_id` | **string** | The payment being refunded. (The webhook emits a number.) |
| `entity` | string | `"refund"` |
| `refund_amount` | number | |
| `refund_currency` | string | `INR` |
| `refund_status` | enum | `SUCCESS` \| `PENDING` \| `CANCELLED` \| `ONHOLD` \| `FAILED` |
| `status_description` | string | Populated on non-`SUCCESS`; explains why |
| `refund_note` | string | |
| `refund_arn` | string \| null | Acquirer's reference; populated at `SUCCESS` |
| `refund_type` | enum | `PAYMENT_AUTO_REFUND` \| `MERCHANT_INITIATED` \| `UNRECONCILED_AUTO_REFUND` |
| `refund_charge` | number | Refund processing charge in INR (INSTANT, else 0). REST only; the webhook uses `service_charge`/`service_tax` |
| `refund_mode` | string | Method/speed of processing, e.g. `STANDARD` |
| `refund_speed` | **object** | `{ requested, accepted, processed, message }`. The webhook uses flat `requested_speed`/`processed_speed` |
| `created_at` | ISO-8601 | |
| `processed_at` | ISO-8601 \| null | Set when a terminal status is reached |
| `refund_splits` | array | `[{ vendor_id, amount, percentage, tags }]`. REST uses `vendor_id`; the webhook uses `merchantVendorId` |
| `metadata` | object | Up to 5 key-value pairs you set on the request |
| `forex_conversion_handling_charge` / `forex_conversion_handling_tax` / `forex_conversion_rate` / `charges_currency` | number / string | Present for cross-currency refunds |

## Check status

```
GET /pg/orders/{order_id}/refunds/{refund_id}
```

Gate side effects on `refund_status: SUCCESS`. Use the merchant `refund_id`, not `cf_refund_id`. Prefer the webhook to polling.

| `refund_status` | Meaning | What to do |
|---|---|---|
| `PENDING` | Accepted, processing with the acquiring bank | Wait for webhook; don't retry create |
| `SUCCESS` | Credited to the customer's original instrument | Inform the customer; `refund_arn` is now populated |
| `ONHOLD` | Held for review (fraud signal, split ambiguity, insufficient Cashfree balance) | Check Dashboard → Refunds → status detail |
| `CANCELLED` | Cancelled before processing | Create a new refund if still needed |
| `FAILED` | Bank rejected (account closed, card cancelled) | Fall back to a payout or manual reversal |

Terminal states: `SUCCESS`, `CANCELLED`, `FAILED`.

## REFUND_STATUS_WEBHOOK

Subscribe in Dashboard → Payment Gateway → Developers → Webhooks. The envelope matches all Cashfree webhooks; `type` is `REFUND_STATUS_WEBHOOK` and `data.refund` carries the refund. Verification and IP whitelisting: `webhooks.md`.

The shape differs from the REST response:

- Flat `requested_speed` / `processed_speed`, not a `refund_speed` object.
- `service_charge` / `service_tax`, not `refund_charge` / `refund_mode`.
- `refund_splits` items keyed by `merchantVendorId` (REST uses `vendor_id`).
- `cf_refund_id` / `cf_payment_id` are **numbers** (REST returns strings).

Full sample (canonical version in `webhooks.md`):

```json
{
    "data": {
        "refund": {
            "cf_refund_id": 11325632,
            "cf_payment_id": 789727431,
            "refund_id": "refund_sampleorder0413",
            "order_id": "sampleorder0413",
            "refund_amount": 2.00,
            "refund_currency": "INR",
            "entity": "Refund",
            "refund_type": "MERCHANT_INITIATED",
            "refund_arn": "205907014017",
            "refund_status": "SUCCESS",
            "status_description": "Refund processed successfully",
            "created_at": "2026-04-18T12:54:25+05:30",
            "processed_at": "2026-04-18T13:04:27+05:30",
            "refund_note": "Test",
            "refund_splits": [
                { "merchantVendorId": "vendor_01", "amount": 1, "percentage": null }
            ],
            "requested_speed": "STANDARD",
            "processed_speed": "STANDARD",
            "service_charge": 0.00,
            "service_tax": 0.00
        }
    },
    "event_time": "2026-04-18T13:04:28+05:30",
    "type": "REFUND_STATUS_WEBHOOK"
}
```

Handler:

```javascript
// Node.js handler (raw body + timestamp + HMAC-base64 verification — see references/webhooks.md)
if (event.type === "REFUND_STATUS_WEBHOOK") {
    const r = event.data.refund;
    await db.refunds.upsert({
        cf_refund_id: r.cf_refund_id,
        refund_id: r.refund_id,
        order_id: r.order_id,
        refund_status: r.refund_status,
        refund_arn: r.refund_arn,
        processed_speed: r.processed_speed,
        processed_at: r.processed_at,
    });
    if (r.refund_status === "SUCCESS") {
        await emailCustomer(r.order_id, r.refund_amount, r.refund_arn);
    }
}
```

Signature: `HMAC-SHA256(x-webhook-timestamp + rawBody, CASHFREE_SECRET_KEY)` → base64, compared to `x-webhook-signature`.

Dedupe on `(refund_id, refund_status)`: delivery is at-least-once. If your API version is `2025-01-01` or later, use the webhook's `x-idempotency-key` as the primary dedupe key. When the same status repeats, dedupe on `(refund_id, refund_status, processed_at)`.

Expected sequences:

| Flow | Webhook sequence |
|---|---|
| Happy path STANDARD | `PENDING` → `SUCCESS` |
| Happy path INSTANT | May skip `PENDING`; `SUCCESS` arrives within minutes |
| Ineligible instrument | `PENDING` with `processed_speed: "STANDARD"` → `SUCCESS` |
| Risk hold | `PENDING` → `ONHOLD` → `SUCCESS` (after review) \| `CANCELLED` |
| Bank rejection | `PENDING` → `FAILED` with `status_description` |
| Dual-webhook retry | `SUCCESS` (ingested) → `SUCCESS` (re-delivery; must dedupe) |

## INSTANT vs STANDARD

| Factor | STANDARD | INSTANT |
|---|---|---|
| Default | Yes | No |
| Speed | 5-7 working days (bank-driven) | Minutes (NPCI, NEFT/IMPS rails) |
| Fee | None beyond the PG fee already charged | Small per-refund fee (merchant account pricing) |
| Eligibility | All payment modes | UPI, most Visa/Mastercard/RuPay debit; **not** bank transfers, EMI, paylater, many credit cards |
| When used | Default, or when INSTANT falls back | Merchant sets `refund_speed: "INSTANT"` |

`requested_speed` is what you asked for; `processed_speed` is what Cashfree used. If ineligible, Cashfree falls back to STANDARD automatically. NEVER promise "instant" in your UI without checking `processed_speed` in the webhook. There is no eligibility-check API: request INSTANT and read `processed_speed`.

| Payment mode | INSTANT eligible? |
|---|---|
| UPI (all channels) | Yes (most VPAs) |
| Visa / Mastercard / RuPay debit | Usually |
| Visa / Mastercard credit | Issuer-dependent; many do not support |
| Amex | Standard only |
| Netbanking | Standard only |
| Wallet | Wallet-dependent |
| EMI (card) | Standard only |
| Cardless EMI / Paylater | Not eligible; typically refunded as loan cancellation by the lender |
| Bank Transfer | Not eligible |
| International card | Not eligible |

INSTANT fees are in the merchant rate card under "Instant Refund Fee" and are deducted at settlement time (visible in settlement recon as `service_charge` on the `REFUND` event row).

## Refund vs void (pre-auth)

| Payment state | Use |
|---|---|
| Authorized, **not** captured | `POST /pg/orders/{order_id}/authorization` with `action: "VOID"`. No fee; releases the customer's hold instantly |
| Captured (`payment_status: "SUCCESS"`) | `POST /pg/orders/{order_id}/refunds`. Fees may apply per rate card |

NEVER refund a pre-auth you could have voided.

## Rules

- `refund_id` MUST be unique per order. Reuse returns the existing refund, not a new one.
- NEVER treat a `PENDING` refund as done. Send no confirmation email and reverse no local inventory or credits until `refund_status: "SUCCESS"` arrives by webhook or `GET`.
- Create refunds only from your backend, never from a client.
- Cap `refund_amount` server-side against the order's paid amount.
- Verify the refund webhook with raw body + timestamp, like every Cashfree webhook (`webhooks.md`).

## Settlement recon

Refunds are a **DEBIT** from your settlement. They appear in `POST /pg/settlement/recon` as events with:

- `event_details.event_type: "REFUND"`
- `event_details.sale_type: "DEBIT"`
- `event_details.event_amount` = the refund amount
- `event_details.event_service_charge` / `event_service_tax` = instant-refund fees where applicable
- `refund_details.refund_id`, `refund_details.refund_arn`, `refund_details.refund_processed_at` populated

A refund hits the settlement cycle in which it was **processed**, not the cycle of the original payment. Cross-cycle refunds typically appear as a negative `adjustment` on the current cycle. If the original payment had not settled, Cashfree nets the refund against it, so it reduces that cycle's gross instead of showing as a DEBIT.

`REFUND_REVERSAL` events cover rare cases where a refund was reversed (for example, bank returned it). They appear as a CREDIT in the next cycle. Event types: `settlements.md`.

## SDK code

All examples assume the SDK is initialized per `backend-sdks.md`.

### Node.js

```javascript
import { Cashfree, CFEnvironment } from "cashfree-pg";
const cashfree = new Cashfree(CFEnvironment.SANDBOX, process.env.CASHFREE_APP_ID, process.env.CASHFREE_SECRET_KEY);

// Create
const created = await cashfree.PGOrderCreateRefund(orderId, {
    refund_id: `refund_${orderId}_${Date.now()}`,
    refund_amount: 50.0,
    refund_note: "Customer requested",
    refund_speed: "STANDARD",
});

// Fetch one
const current = await cashfree.PGOrderFetchRefund(orderId, refundId);

// List all on an order
const all = await cashfree.PGOrderFetchRefunds(orderId);
```

### Python (v6+)

```python
from cashfree_pg.api_client import Cashfree
from cashfree_pg.models.order_create_refund_request import OrderCreateRefundRequest

cashfree = Cashfree(
    XEnvironment=Cashfree.SANDBOX,
    XClientId=os.environ["CASHFREE_APP_ID"],
    XClientSecret=os.environ["CASHFREE_SECRET_KEY"],
)

req = OrderCreateRefundRequest(
    refund_id=f"refund_{order_id}_{int(time.time())}",
    refund_amount=50.0,
    refund_note="Customer requested",
    refund_speed="STANDARD",
)
created = cashfree.PGOrderCreateRefund(order_id, req, None, None)
current = cashfree.PGOrderFetchRefund(order_id, refund_id, None, None)
all_refunds = cashfree.PGOrderFetchRefunds(order_id, None, None)
```

### Java

```java
OrderCreateRefundRequest req = new OrderCreateRefundRequest()
    .refundId("refund_" + orderId + "_" + System.currentTimeMillis())
    .refundAmount(50.0)
    .refundNote("Customer requested")
    .refundSpeed("STANDARD");

Cashfree cashfree = new Cashfree(Cashfree.SANDBOX, "<app_id>", "<secret_key>", null, null, null);
var created = cashfree.PGOrderCreateRefund(orderId, req, null, null, null);
var current = cashfree.PGOrderFetchRefund(orderId, refundId, null, null, null);
var all     = cashfree.PGOrderFetchRefunds(orderId, null, null, null);
```

### Go (v6+)

```go
note := "Customer requested"
speed := "STANDARD"
refundId := fmt.Sprintf("refund_%s_%d", orderId, time.Now().Unix())
req := cashfreepg.OrderCreateRefundRequest{
    RefundId:     &refundId,
    RefundAmount: 50.0,
    RefundNote:   &note,
    RefundSpeed:  &speed,
}
created, _, err := cashfree.PGOrderCreateRefund(orderId, &req, nil, nil, nil)
```

### PHP

```php
$cashfree = new \Cashfree\Cashfree(
    \Cashfree\Cashfree::$SANDBOX,
    $_ENV["CASHFREE_APP_ID"],
    $_ENV["CASHFREE_SECRET_KEY"],
    "", "", "", true
);

$req = new \Cashfree\Model\OrderCreateRefundRequest();
$req->setRefundId("refund_{$orderId}_" . time());
$req->setRefundAmount(50.0);
$req->setRefundNote("Customer requested");
$req->setRefundSpeed("STANDARD");

$created = $cashfree->PGOrderCreateRefund($orderId, $req);
```

### .NET

```csharp
// TLS 1.2 at startup — see references/backend-sdks.md
ServicePointManager.SecurityProtocol |= SecurityProtocolType.Tls12;

var cashfree = new Cashfree(
    Cashfree.SANDBOX,
    Environment.GetEnvironmentVariable("CASHFREE_APP_ID"),
    Environment.GetEnvironmentVariable("CASHFREE_SECRET_KEY"),
    null, null, null, null);

var req = new OrderCreateRefundRequest(
    refundId:     $"refund_{orderId}_{DateTimeOffset.UtcNow.ToUnixTimeSeconds()}",
    refundAmount: 50.0,
    refundNote:   "Customer requested",
    refundSpeed:  "STANDARD");
var created = cashfree.PGOrderCreateRefund(orderId, req, null, null, null);
```

### Raw REST

```bash
curl -X POST "https://api.cashfree.com/pg/orders/$ORDER_ID/refunds" \
    -H "x-client-id: $CASHFREE_APP_ID" \
    -H "x-client-secret: $CASHFREE_SECRET_KEY" \
    -H "x-api-version: 2026-01-01" \
    -H "Content-Type: application/json" \
    -d '{
        "refund_id": "refund_001",
        "refund_amount": 50.00,
        "refund_note": "Customer requested",
        "refund_speed": "STANDARD"
    }'
```

## Error codes

| HTTP | `code` | Meaning | Fix |
|---|---|---|---|
| 400 | `refund_amount_invalid` | Amount ≤ 0, > 2 dp, or > remaining refundable | Validate client-side; fetch order first; subtract prior refunds from `order_amount` |
| 400 | `refund_id_already_exists` | `refund_id` re-used with a different body | Generate a fresh unique id (`refund_{order_id}_{n}` is a safe shape), or re-GET the existing refund |
| 400 | `refund_note_invalid` | > 100 chars | Truncate / sanitize |
| 400 | `refund_speed_invalid` | Not `STANDARD` / `INSTANT` | Use one of the two |
| 404 | `order_not_found` | Wrong `order_id` | Check path |
| 404 | `refund_not_found` | Wrong `refund_id`, or refund not yet indexed (race) | Confirm merchant-provided id, not `cf_refund_id`; retry after a short backoff |
| 409 | `refund_not_allowed` | Order not `PAID`, > 6 months old, or already fully refunded | Check prerequisites above |
| 429 | none | Rate limit | Respect `x-ratelimit-retry` |
| 401 | `authentication_error` | Bad keys or wrong environment | See `getting-started.md` |

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| Refund at `PENDING` for hours | Normal for STANDARD (bank windows) | Wait; escalate via Dashboard only after 24h for STANDARD, 1h for INSTANT |
| `requested_speed: "INSTANT"` but `processed_speed: "STANDARD"` | Instrument ineligible (e.g. credit card) | Working as designed; tell the customer the longer ETA |
| `refund_status: "ONHOLD"` | Risk review or low Cashfree settlement balance | Dashboard → Refunds → the refund's `status_description` |
| `refund_status: "FAILED"` | Customer account closed, card cancelled, UPI VPA deactivated | Create a Payout to the customer instead (`../cashfree-payouts/references/payouts.md`) |
| Refund after 6 months rejected | Policy hard limit | Process out-of-band as a Payout; do not use the refunds API |
| Webhook fires twice, email sent twice | No idempotency on webhook ingestion | Dedupe by `refund_id` + `refund_status` (or `x-idempotency-key`) |
| `refund_arn: null` in webhook | Fired before acquirer assigned ARN | ARN appears in the `SUCCESS` webhook; do not parse the `PENDING` one |

Cases:

- `SUCCESS` webhook but customer has not received money: `SUCCESS` means Cashfree **processed** the refund, not that it shows on the statement. STANDARD card refunds take the issuer up to 7 working days. The customer can quote `refund_arn` to the issuer. For UPI INSTANT refunds the credit is immediate; if missing, ask the customer to check all linked bank accounts in the UPI app.
- Refunded ₹100 but settlement dropped by ₹82: INSTANT refund fees are separate recon rows. Look for an `OTHER_ADJUSTMENT` event on the same `cf_settlement_id` with negative `event_amount`. PG fees on the original payment are not refunded, so net cost per refunded payment is original PG fee plus refund fee.
- Webhook fires several times with different statuses: `PENDING` → `SUCCESS` is normal. Store the latest by `cf_refund_id` and gate side effects on the terminal status.
- `GET` refund returns a stale status: the read replica lags by seconds. Poll at 3s or longer intervals; prefer the webhook.
- Webhook arrives with no matching create response: the create call timed out on your side but succeeded on Cashfree's. The webhook is the source of truth. Fetch by `refund_id` to reconcile.
- Dashboard shows `SUCCESS` but your DB shows `PENDING`: your endpoint returned non-200, or the IP is not whitelisted for production. Check Dashboard → Developers → Webhooks → Logs, fix the handler, then use Batch Resend. IP list: `webhooks.md`.

## Sandbox testing

- Create a successful sandbox payment (UPI VPA `testsuccess@gocash`).
- Call `POST /pg/orders/{order_id}/refunds` with `refund_amount` less than the paid amount.
- Sandbox refunds typically reach `SUCCESS` within seconds. Batch-resend the webhook from Dashboard → Webhooks → Logs to test idempotency.
- To exercise `FAILED`: refund a sandbox "deliberately fails" VPA. Refunding more than the paid total is rejected with 400 and never reaches the webhook. Test data: `testing.md`.

## Links

- [Create Refund API](https://www.cashfree.com/docs/api-reference/payments/latest/refunds/create-refund)
- [Get Refund API](https://www.cashfree.com/docs/api-reference/payments/latest/refunds/get-refund)
- [Get All Refunds for Order](https://www.cashfree.com/docs/api-reference/payments/latest/refunds/get-all-refunds-for-order)
- [Instant Refunds product](https://www.cashfree.com/instant-refunds/)
- [Refunds in Merchant Dashboard](https://merchant.cashfree.com/merchants/pg/refunds)
- Settlement flow: `settlements.md`. Webhook gotchas: `troubleshooting.md`.
