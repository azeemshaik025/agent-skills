# Webhooks

Receive, verify and process Cashfree PG webhooks: events, headers, dashboard setup, signature verification, event handling, payload shapes, idempotency, retry policy, IP whitelisting and troubleshooting. Assumes the payment integration (REST or SDK) is done.

## Concepts

Webhooks are HTTP POST callbacks from Cashfree to your server with a JSON payload. Your server must verify the signature, return HTTP 200 and process the event.

```
Customer pays → Cashfree processes → Cashfree sends webhook to your server
                                   → Customer redirected to return_url
                                   → Your backend verifies via GET /orders/{order_id}
```

Webhooks are real-time. Also verify via `GET /orders/{order_id}` for authoritative confirmation.

| Version | Notes |
|---|---|
| `2025-01-01` | Recommended. Includes `x-idempotency-key` for deduplication. |
| `2023-08-01` | No `x-idempotency-key`. |

| Event | Description |
|---|---|
| `PAYMENT_SUCCESS_WEBHOOK` | Payment completed successfully |
| `PAYMENT_FAILED_WEBHOOK` | Payment failed |
| `PAYMENT_USER_DROPPED_WEBHOOK` | User dropped off during payment |
| `REFUND_STATUS_WEBHOOK` | Refund status update |
| `SETTLEMENT_INITIATED` | Settlement initiated |
| `SETTLEMENT_SUCCESS` | Settlement processed |
| `SETTLEMENT_FAILED` | Settlement failed |
| `SETTLEMENT_REVERSED` | Settlement reversed |
| `INSTRUMENT_ACTIVE_WEBHOOK` | Card tokenisation successful (Token Vault) |
| `INSTRUMENT_FAILED_WEBHOOK` | Card tokenisation failed (Token Vault) |
| `DISPUTE_CREATED` | Dispute created |
| `DISPUTE_UPDATED` | Dispute updated |
| `DISPUTE_CLOSED` | Dispute closed |

Headers (v2025-01-01):

| Header | Description |
|---|---|
| `x-webhook-signature` | HMAC-SHA256 signature for verification |
| `x-webhook-timestamp` | Timestamp when the webhook was generated |
| `x-webhook-version` | API version of the payload |
| `x-webhook-attempt` | Delivery attempt number |
| `x-idempotency-key` | Unique hash per payload (for deduplication) |
| `content-type` | `application/json` |

## IP whitelisting

Restrict your endpoint to Cashfree IPs. Port 443, HTTPS only. Monitor Cashfree docs for IP range updates.

| Environment | IPs |
|---|---|
| Sandbox | `52.66.25.127`, `15.206.45.168` |
| Production | `52.66.101.190`, `3.109.102.144`, `18.60.134.245`, `18.60.183.142` |

## Setup

### Step 1: create the endpoint

Build an HTTP POST endpoint that:
1. Reads the raw request body (do NOT parse to JSON first).
2. Extracts `x-webhook-signature` and `x-webhook-timestamp` from headers.
3. Verifies the signature.
4. Returns HTTP 200 immediately.
5. Processes the event asynchronously.

```javascript
// Node.js (Express) — skeleton
app.post('/webhook', express.raw({ type: "application/json" }), (req, res) => {
    // 1. Verify signature
    // 2. Acknowledge immediately
    res.status(200).send("OK");
    // 3. Process async
    processWebhookAsync(JSON.parse(req.body));
});
```

### Step 2: configure in the dashboard

1. Log in to the Merchant Dashboard.
2. Go to Payment Gateway > Developers > Webhooks > Configuration.
3. Click Add Webhook Endpoint.
4. Enter your URL and select version `2025-01-01`.
5. Click Test (your endpoint must respond within 50ms), then Next.
6. Select events to subscribe to, click Add Webhook.

Alternative, per order via `notify_url`:

```json
{ "order_meta": { "notify_url": "https://yoursite.com/webhook" } }
```

### Step 3: verify the signature (MANDATORY)

CRITICAL: **NEVER** trust or process an unverified webhook. IMPORTANT: use the raw body, NOT parsed JSON. Parsing can change `170.00` → `170` and break the signature.

```
signedPayload = x-webhook-timestamp + rawBody
expectedSignature = Base64Encode(HMACSHA256(signedPayload, x-client-secret))
Compare with x-webhook-signature header
```

SDK verification (recommended).

Node.js (Express):

```javascript
const { Cashfree, CFEnvironment } = require("cashfree-pg");

const cashfree = new Cashfree(CFEnvironment.SANDBOX, "{Client ID}", "{Client Secret Key}");

app.post('/webhook', express.raw({ type: "application/json" }), function (req, res) {
  try {
    cashfree.PGVerifyWebhookSignature(
      req.headers["x-webhook-signature"],
      req.body.toString(),
      req.headers["x-webhook-timestamp"]
    );
    res.status(200).send("OK");
  } catch (err) {
    res.status(400).send("Invalid signature");
  }
});
```

Python (Flask), v6+:

```python
from cashfree_pg.api_client import Cashfree

cashfree = Cashfree(
    XEnvironment=Cashfree.SANDBOX,  # or Cashfree.PRODUCTION
    XClientId="<app_id>",
    XClientSecret="<secret_key>",
)

@app.route('/webhook', methods=['POST'])
def webhook():
    try:
        cashfree.PGVerifyWebhookSignature(
            request.headers['x-webhook-signature'],
            request.data.decode('utf-8'),
            request.headers['x-webhook-timestamp'],
        )
        return "OK", 200
    except Exception:
        return "Invalid signature", 400
```

Java (Spring Boot):

```java
@PostMapping("/webhook")
public String handlePost(HttpServletRequest request) throws IOException {
    Cashfree cashfree = new Cashfree(Cashfree.SANDBOX,
        "<x-client-id>", "<x-client-secret>", null, null, null);

    StringBuilder sb = new StringBuilder();
    BufferedReader reader = request.getReader();
    String line;
    while ((line = reader.readLine()) != null) { sb.append(line).append('\n'); }

    try {
        cashfree.PGVerifyWebhookSignature(
            request.getHeader("x-webhook-signature"),
            sb.toString(),
            request.getHeader("x-webhook-timestamp")
        );
        return "OK";
    } catch (Exception e) {
        return "Invalid signature";
    }
}
```

Go (Echo), v6+:

```go
import cashfreepg "github.com/cashfree/cashfree-pg/v6"

var (
    clientId     = "<x-client-id>"
    clientSecret = "<x-client-secret>"
    env          = cashfreepg.SANDBOX
    cashfree     = cashfreepg.Cashfree{
        XEnvironment:  &env,
        XClientId:     &clientId,
        XClientSecret: &clientSecret,
    }
)

func Webhook(c echo.Context) error {
    body, _ := io.ReadAll(c.Request().Body)
    _, err := cashfree.PGVerifyWebhookSignature(
        c.Request().Header.Get("x-webhook-signature"),
        string(body),
        c.Request().Header.Get("x-webhook-timestamp"),
    )
    if err != nil {
        return c.String(400, "Invalid signature")
    }
    return c.String(200, "OK")
}
```

PHP:

```php
$inputJSON = file_get_contents('php://input');
$expectedSig = getallheaders()['x-webhook-signature'];
$ts = getallheaders()['x-webhook-timestamp'];

$cashfree = new \Cashfree\Cashfree(\Cashfree\Cashfree::$SANDBOX,
    "<x-client-id>", "<x-client-secret>", "", "", "", true);

try {
    $cashfree->PGVerifyWebhookSignature($expectedSig, $inputJSON, $ts);
    http_response_code(200);
    echo "OK";
} catch (Exception $e) {
    http_response_code(400);
    echo "Invalid signature";
}
```

Manual verification (no SDK):

```javascript
// Node.js — manual
const crypto = require("crypto");
function verifyWebhookSignature(timestamp, rawBody, signature, secretKey) {
    const computed = crypto.createHmac("sha256", secretKey).update(timestamp + rawBody).digest("base64");
    return computed === signature;
}
```

```python
# Python — manual
import base64, hashlib, hmac
def verify_webhook_signature(timestamp, payload, secret_key):
    message = bytes(timestamp + payload, 'utf-8')
    return base64.b64encode(
        hmac.new(bytes(secret_key, 'utf-8'), message, digestmod=hashlib.sha256).digest()
    ).decode("utf-8")
    # Compare returned value with x-webhook-signature
```

### Step 4: route by type, then status

Top-level payload shape:

```json
{
  "type": "PAYMENT_SUCCESS_WEBHOOK",
  "event_time": "2025-01-15T11:16:10+05:30",
  "data": {
    "order":   { "order_id": "...", "order_amount": 100.00, ... },
    "payment": { "cf_payment_id": "...", "payment_status": "SUCCESS", "payment_group": "upi", ... },
    "customer_details": { ... },
    "error_details": { "error_code": "...", "error_description": "...", "error_reason": "...", "error_source": "..." }
  }
}
```

Route on `payload.type` first, then check `payment_status` (`data.payment.payment_status`) within:

```javascript
// Node.js — after signature verification
const payload = JSON.parse(req.body);
const { type, data } = payload;
const orderId = data.order.order_id;
const paymentStatus = data.payment?.payment_status;

switch (type) {
    case "PAYMENT_SUCCESS_WEBHOOK":
        // payment_status is usually "SUCCESS" here, but can be "PENDING" (late authorization)
        if (paymentStatus === "SUCCESS") {
            // Always re-verify from backend before fulfilling
            const order = await cashfree.PGFetchOrder(orderId);
            if (order.data.order_status === "PAID") {
                await fulfillOrder(orderId);           // unlock access, send confirmation
            }
        } else if (paymentStatus === "PENDING") {
            // Late authorization — bank hasn't confirmed yet
            await markOrderPending(orderId);           // hold fulfillment, wait for final webhook
        }
        break;

    case "PAYMENT_FAILED_WEBHOOK":
        // payment_status === "FAILED"
        const err = data.error_details;
        await handlePaymentFailure(orderId, {
            errorCode:   err?.error_code,
            errorReason: err?.error_reason,       // e.g. "bank_declined", "insufficient_funds"
            errorSource: err?.error_source,       // e.g. "bank", "cashfree"
        });
        break;

    case "PAYMENT_USER_DROPPED_WEBHOOK":
        // payment_status === "USER_DROPPED" — user closed checkout without completing
        await handleUserDropped(orderId);          // re-engagement, retry nudge, analytics
        break;

    case "REFUND_STATUS_WEBHOOK":
        // data.refund.refund_status: SUCCESS | PENDING | CANCELLED | ONHOLD
        await handleRefundUpdate(
            data.refund.refund_id,
            data.refund.refund_status
        );
        break;

    case "SETTLEMENT_SUCCESS":
    case "SETTLEMENT_INITIATED":
    case "SETTLEMENT_FAILED":
    case "SETTLEMENT_REVERSED":
        await handleSettlement(data.settlement);
        break;

    default:
        console.log("Unhandled event type:", type);
}
```

| `payment_status` | Arrives in event type | What to do |
|---|---|---|
| `SUCCESS` | `PAYMENT_SUCCESS_WEBHOOK` | Re-verify the order, then fulfill |
| `PENDING` | `PAYMENT_SUCCESS_WEBHOOK` | Hold fulfillment, await the final webhook |
| `FAILED` | `PAYMENT_FAILED_WEBHOOK` | Log `error_details`, notify the user |
| `USER_DROPPED` | `PAYMENT_USER_DROPPED_WEBHOOK` | Track abandonment, re-engage |

`error_details` fields (on `PAYMENT_FAILED_WEBHOOK`):

| Field | Description |
|---|---|
| `error_code` | Machine-readable error code |
| `error_description` | Human-readable description |
| `error_reason` | Reason category (e.g. `bank_declined`) |
| `error_source` | Origin: `bank`, `cashfree`, `user` |

## Payload structures

All payloads share this outer shape:

```json
{
  "data": { /* event-specific data */ },
  "event_time": "2025-01-15T11:16:10+05:30",
  "type": "EVENT_TYPE_NAME"
}
```

### PAYMENT_SUCCESS_WEBHOOK

```json
{
  "data": {
    "order": {
      "order_id": "order_OFR_2",
      "order_amount": 2,
      "order_currency": "INR",
      "order_tags": null
    },
    "payment": {
      "cf_payment_id": "1453002795",
      "payment_status": "SUCCESS",
      "payment_amount": 1,
      "payment_currency": "INR",
      "payment_message": "00::Transaction success",
      "payment_time": "2025-01-15T12:20:29+05:30",
      "bank_reference": "234928698581",
      "auth_id": null,
      "payment_method": {
        "upi": {
          "channel": "collect",
          "upi_id": "user@ybl",
          "upi_instrument": "UPI_CREDIT_CARD",
          "upi_payer_ifsc": "SBI0025434",
          "upi_payer_account_number": "XXXXX0231"
        }
      },
      "payment_group": "upi",
      "international_payment": { "international": false },
      "payment_surcharge": {
        "payment_surcharge_service_charge": 0.36,
        "payment_surcharge_service_tax": 0.06
      }
    },
    "customer_details": {
      "customer_name": null,
      "customer_id": "7112AAA812234",
      "customer_email": "test@gmail.com",
      "customer_phone": "9908734801"
    },
    "payment_gateway_details": {
      "gateway_name": "CASHFREE",
      "gateway_order_id": "1634766330",
      "gateway_payment_id": "1504280029",
      "gateway_settlement": "CASHFREE",
      "gateway_status_code": null
    },
    "payment_offers": [
      {
        "offer_id": "0f05e1d0-fbf8-4c9c-a1f0-814c7b2abdba",
        "offer_type": "DISCOUNT",
        "offer_meta": { "offer_title": "50% off on UPI", "offer_code": "UPI50" },
        "offer_redemption": { "redemption_status": "SUCCESS", "discount_amount": 1 }
      }
    ]
  },
  "event_time": "2025-01-15T11:16:10+05:30",
  "type": "PAYMENT_SUCCESS_WEBHOOK"
}
```

### PAYMENT_FAILED_WEBHOOK / PAYMENT_USER_DROPPED_WEBHOOK

Same structure as `PAYMENT_SUCCESS_WEBHOOK` with:
- `PAYMENT_FAILED_WEBHOOK`: `payment_status: "FAILED"`
- `PAYMENT_USER_DROPPED_WEBHOOK`: `payment_status: "USER_DROPPED"`

### REFUND_STATUS_WEBHOOK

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
      "created_at": "2022-02-28T12:54:25+05:30",
      "processed_at": "2022-02-28T13:04:27+05:30",
      "refund_note": "Test",
      "refund_splits": [
        { "merchantVendorId": "sampleID12345", "amount": 1, "percentage": null }
      ],
      "requested_speed": "STANDARD",
      "processed_speed": "STANDARD",
      "service_charge": 0.00,
      "service_tax": 0.00
    }
  },
  "event_time": "2022-02-28T13:04:28+05:30",
  "type": "REFUND_STATUS_WEBHOOK"
}
```

### SETTLEMENT_SUCCESS / SETTLEMENT_INITIATED / SETTLEMENT_FAILED / SETTLEMENT_REVERSED

```json
{
  "data": {
    "settlement": {
      "adjustment": 0,
      "amount_settled": 97.94,
      "payment_amount": 100,
      "payment_from": "2025-02-14 12:00:00",
      "payment_till": "2025-02-14 12:15:00",
      "reason": null,
      "service_charge": 1.75,
      "service_tax": 0.31,
      "settled_on": "2025-02-14T12:35:19+05:30",
      "settlement_type": "STANDARD",
      "settlement_amount": 97.94,
      "settlement_id": 738,
      "settlement_initiated_on": "2025-02-14T12:35:17+05:30",
      "status": "SUCCESS",
      "utr": 1644822317781212,
      "settlement_charge": 0,
      "settlement_tax": 0
    }
  },
  "event_time": "2022-02-08T13:37:34+05:30",
  "type": "SETTLEMENT_SUCCESS"
}
```

### INSTRUMENT_ACTIVE_WEBHOOK / INSTRUMENT_FAILED_WEBHOOK

Token Vault card tokenisation events.

```json
{
  "data": {
    "instrument": {
      "customer_id": "customer_123",
      "afa_reference": "xxxxx",
      "instrument_id": "54deabb4-ba45-4a60-9e6a-9c016fe7ab10",
      "instrument_type": "card",
      "instrument_uid": "4111XXXXXXXX1111",
      "instrument_display": "XXXX XXXX XXXX 1111",
      "instrument_status": "ACTIVE",
      "instrument_meta": {
        "card_network": "VISA",
        "card_bank_name": "HDFC",
        "card_country": "IN",
        "card_type": "CREDIT",
        "card_token_details": null
      }
    }
  },
  "event_time": "2025-01-15T11:16:10+05:30",
  "type": "INSTRUMENT_ACTIVE_WEBHOOK"
}
```

## Processing workflows

Payment success:
1. Receive the POST at the webhook endpoint.
2. Read the raw body. Do NOT parse to JSON.
3. Verify the signature with `PGVerifyWebhookSignature` or manual HMAC.
4. Check `x-idempotency-key` against the processed-keys store. Skip if duplicate.
5. Parse JSON. Confirm `type === "PAYMENT_SUCCESS_WEBHOOK"`.
6. Verify via `GET /orders/{order_id}` from your backend. **NEVER** rely only on the webhook.
7. If `order_status === "PAID"`, fulfill the order.
8. Return HTTP 200.

Refund: steps 1–4 as above, then:
5. Confirm `type === "REFUND_STATUS_WEBHOOK"`.
6. Extract `data.refund.refund_id` and `data.refund.refund_status`.
7. Update refund records.
8. Return HTTP 200.

Settlement: steps 1–4 as above, then:
5. Confirm type is one of `SETTLEMENT_INITIATED`, `SETTLEMENT_SUCCESS`, `SETTLEMENT_FAILED`, `SETTLEMENT_REVERSED`.
6. Extract `data.settlement.settlement_id`, `data.settlement.status`, `data.settlement.utr`, `data.settlement.amount_settled`.
7. Update settlement records.
8. Return HTTP 200.

## Idempotency

Cashfree delivers at least once, so duplicates happen. On v2025-01-01 use the `x-idempotency-key` header (unique hash per payload) and store processed keys in Redis or a DB.

```javascript
// Node.js — idempotency check (Redis example)
app.post('/webhook', (req, res) => {
    const idempotencyKey = req.headers['x-idempotency-key'];

    if (await redis.get(`webhook:${idempotencyKey}`)) {
        return res.status(200).send("Already processed");
    }

    // Verify signature first...
    // Process webhook...

    await redis.setex(`webhook:${idempotencyKey}`, 86400, "1"); // expire after 24h
    res.status(200).send("OK");
});
```

Older versions (no `x-idempotency-key`): use `cf_payment_id` + `type` as the deduplication key.

## Retry policy

If your endpoint does not return HTTP 200, Cashfree retries.

| Policy | Description |
|---|---|
| Default | 3 retries at 2, 10, 30-minute intervals |
| Fixed | Set retries (max 10) + a fixed interval |
| Exponential | Set retries, interval, multiplier. E.g. 5 retries, 15min, 2x → retries at 15, 17, 19, 23, 31 min |
| Custom | Set retries with custom intervals for each |

To configure:
1. Merchant Dashboard > Payment Gateway > Developers > Webhooks.
2. `NOTIFY_URL` (default, cannot be edited) applies to `notify_url` in Create Order.
3. For custom URLs, click Edit to set a custom retry policy.

## Troubleshooting

| Issue | Likely cause | Fix |
|---|---|---|
| Signature mismatch | Parsing the JSON body before verification | Use the raw request body (`req.rawBody`, `request.data`) |
| Signature mismatch | Decimal normalization (`170.00` → `170`) | Raw body only, no JSON round-trip |
| Webhook not received | Endpoint not publicly accessible | Check the URL is reachable from the internet; use ngrok for local dev |
| Webhook not received | Not configured in the dashboard | Check Dashboard > PG > Developers > Webhooks |
| HTTP 200 returned but retrying | Response took >50ms during the test | Respond immediately, process async |
| Duplicate webhooks | At-least-once delivery | Deduplicate on `x-idempotency-key` |
| Unknown event type | Newer event types added | Implement a default handler. Do not fail on unknown types |
