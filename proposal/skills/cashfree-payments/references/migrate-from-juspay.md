# Migrating from Juspay to Cashfree Payments

Maps an existing Juspay (Hypercheckout / Express Checkout) PG integration to Cashfree: concepts, workflow, code rewrites, endpoints, fields, webhooks, statuses, refunds, mandates, mobile and an orchestrator exit checklist.

Scope: the codebase calls `https://api.juspay.in` or `https://sandbox.juspay.in`, sends `x-merchantid` / `x-routing-id`, uses Basic Auth with an API key, handles `sdk_payload`, `client_auth_token`, `payment_links`, `ORDER_SUCCEEDED`, `ORDER_FAILED` or `ORDER_REFUNDED`, or the frontend uses Hyper SDK `process(...)` callbacks. With no Juspay code, start from `references/getting-started.md`. Juspay Payouts is out of scope (PG only).

- Cashfree is a direct PG integration, not an orchestrator. It does not keep Juspay's multi-gateway routing, health-based failover, unified payment method discovery, analytics dashboards or processor-specific metadata. Redesign or drop those.
- No data migration (orders, refunds, mandates, analytics). Run both systems in parallel during cutover and keep Juspay for historical lookups until it is safe to retire it.
- Saved cards and Juspay-managed payment method state do not migrate. Rebuild saved-card flows with `references/token-vault.md`. Do NOT promise card migration without an explicit processor-approved path.

## Five gotchas

| # | Gotcha | Juspay | Cashfree |
|---|---|---|---|
| 1 | Product shape | Payment **orchestrator**. Can sit above multiple gateways and route dynamically | Direct payment gateway integration. No Juspay-style multi-PG routing layer |
| 2 | API auth | Basic Auth (`base64(api_key:)`) + `x-merchantid` + `x-routing-id` | `x-client-id`, `x-client-secret`, `x-api-version: 2026-01-01` |
| 3 | Checkout handoff | Backend returns `sdk_payload` or `client_auth_token`; frontend calls Hyper SDK `process(...)` or opens `payment_links` | Backend returns **`payment_session_id`**; frontend calls Cashfree.js or mobile SDK with that session id |
| 4 | Webhook trust model | Dashboard-configured Basic Auth username/password and optional custom headers on incoming webhooks | Verify `x-webhook-signature` using HMAC-SHA256 over `x-webhook-timestamp + rawBody`, then base64-compare |
| 5 | Status model | One order status field: `NEW`, `PENDING_VBV`, `CHARGED`, `AUTHORIZED`, etc. | Separate **order status** (`ACTIVE`, `PAID`, `EXPIRED`, `TERMINATED`) and **payment status** (`SUCCESS`, `FAILED`, `PENDING`, `USER_DROPPED`, etc.) |

### Identifiers

| Concept | Juspay | Cashfree |
|---|---|---|
| Merchant order id | `order_id` | `order_id` |
| Juspay internal order id | `id` | `cf_order_id` |
| Payment attempt id | `txn_id` / `txn_uuid` | `cf_payment_id` |
| Frontend auth / handoff token | `client_auth_token` or `sdk_payload` | `payment_session_id` |
| Refund identifier | `unique_request_id` | `refund_id` |
| Saved cards / instruments | Juspay-managed via customer + tokenization flows | Cashfree Token Vault (`instrument_id`) |

### Credentials and URLs

| | Juspay | Cashfree |
|---|---|---|
| Sandbox/Test base URL | `https://sandbox.juspay.in` | `https://sandbox.cashfree.com/pg` |
| Production base URL | `https://api.juspay.in` | `https://api.cashfree.com/pg` |
| Dashboard | `portal.juspay.in` | `merchant.cashfree.com` |
| Server auth | Basic Auth with API key as username, blank password | `x-client-id` + `x-client-secret` headers |
| Required extra headers | `x-merchantid`, `x-routing-id` | `x-api-version: 2026-01-01` |
| Request correlation header | `x-routing-id` | No equivalent required by Cashfree. Keep it in your app logs if useful; it is not a Cashfree API header |
| Browser-callable payment submission endpoint | Client SDK uses `client_auth_token` / `sdk_payload` | `POST /orders/sessions` can be called from the browser; most merchants use Cashfree.js / mobile SDK instead |

## Workflow

Follow these seven steps in order. Skipping the parallel run misses state-machine and webhook regressions.

### Step 1: inventory the Juspay surface

Grep the codebase and list every use of:

1. Juspay backend APIs: `/session`, `/orders`, `/orders/{order_id}`, `/orders/{order_id}/refunds`, mandate / subscription APIs.
2. Headers / auth: `Authorization: Basic`, `x-merchantid`, `x-routing-id`.
3. Frontend handoff values: `sdk_payload`, `client_auth_token`, `payment_links`, Hyper SDK `process(...)`, HyperService callbacks.
4. Webhooks and event names: `ORDER_SUCCEEDED`, `ORDER_FAILED`, `ORDER_REFUNDED`, `REFUND_MANUAL_REVIEW_NEEDED`, `MANDATE_*`.
5. Status constants: `NEW`, `PENDING_VBV`, `CHARGED`, `AUTHORIZED`, `AUTO_REFUNDED`.
6. Processor-specific Juspay metadata such as `metadata.CASHFREE:*`, `metadata.PAYU:*`, `metadata.PAYTM:*`, or custom routing logic.

This list is the cutover checklist.

### Step 2: decide what leaves with Juspay

Check whether the merchant depends on multi-gateway routing / failover, dashboard-managed payment method ordering, Juspay analytics or funnel events, saved cards managed through Juspay, or mandate / subscription flows. If yes, do not treat Cashfree as a drop-in replacement. Migrate the direct payment flow first, then rebuild with adjacent Cashfree products:

- Saved cards: `references/token-vault.md`
- Subscriptions / mandates: `references/subscriptions.md`
- Hosted URLs: `references/payment-links.md`
- Mobile checkout: `references/mobile.md`

### Step 3: replace server auth and rewrite order creation, verification and refunds

Node.js example.

**Before (Juspay Session API / Hypercheckout):**
```javascript
const juspayBaseUrl =
    process.env.JUSPAY_ENV === "PRODUCTION"
        ? "https://api.juspay.in"
        : "https://sandbox.juspay.in";

function getJuspayAuthHeader() {
    return "Basic " + Buffer.from(`${process.env.JUSPAY_API_KEY}:`).toString("base64");
}

app.post("/create-order", async (req, res) => {
    const orderId = req.body.orderId;
    const response = await fetch(`${juspayBaseUrl}/session`, {
        method: "POST",
        headers: {
            Authorization: getJuspayAuthHeader(),
            "Content-Type": "application/json",
            "x-merchantid": process.env.JUSPAY_MERCHANT_ID,
            "x-routing-id": req.body.customerId || orderId,
        },
        body: JSON.stringify({
            order_id: orderId,
            amount: req.body.amountRupees.toFixed(2),
            customer_id: req.body.customerId || "",
            customer_email: req.body.customerEmail,
            customer_phone: req.body.customerPhone,
            return_url: `${process.env.APP_URL}/return/${orderId}`,
        }),
    });

    const data = await response.json();
    res.json({
        orderId,
        sdkPayload: data.sdk_payload,
        paymentLinks: data.payment_links,
    });
});

app.get("/verify/:orderId", async (req, res) => {
    const response = await fetch(`${juspayBaseUrl}/orders/${req.params.orderId}`, {
        headers: {
            Authorization: getJuspayAuthHeader(),
            "x-merchantid": process.env.JUSPAY_MERCHANT_ID,
            "x-routing-id": req.query.customerId || req.params.orderId,
        },
    });
    const order = await response.json();
    if (order.status === "CHARGED") {
        fulfillOrder(req.params.orderId);
        return res.json({ status: "CHARGED" });
    }
    res.json({ status: order.status });
});

await fetch(`${juspayBaseUrl}/orders/${orderId}/refunds`, {
    method: "POST",
    headers: {
        Authorization: getJuspayAuthHeader(),
        "Content-Type": "application/json",
        "x-merchantid": process.env.JUSPAY_MERCHANT_ID,
        "x-routing-id": customerId || orderId,
    },
    body: JSON.stringify({
        unique_request_id: `refund_${Date.now()}`,
        amount: refundAmountRupees,
        metaData: { description: "Customer request" },
    }),
});
```

**After (Cashfree):**
```javascript
import { Cashfree, CFEnvironment } from "cashfree-pg";

const cashfree = new Cashfree(
    process.env.CASHFREE_ENV === "PRODUCTION"
        ? CFEnvironment.PRODUCTION
        : CFEnvironment.SANDBOX,
    process.env.CASHFREE_APP_ID,
    process.env.CASHFREE_SECRET_KEY,
);

app.post("/create-order", async (req, res) => {
    const orderId = req.body.orderId;
    const response = await cashfree.PGCreateOrder({
        order_id: orderId,
        order_amount: req.body.amountRupees,
        order_currency: "INR",
        customer_details: {
            customer_id: req.body.customerId || `guest_${orderId}`,
            customer_phone: req.body.customerPhone || "9999999999",
            customer_email: req.body.customerEmail,
            customer_name: req.body.customerName,
        },
        order_meta: {
            return_url: `${process.env.APP_URL}/return/${orderId}`,
            notify_url: `${process.env.APP_URL}/webhook`,
        },
        order_note: req.body.note,
    });

    res.json({
        orderId,
        paymentSessionId: response.data.payment_session_id,
    });
});

app.get("/verify/:orderId", async (req, res) => {
    const order = await cashfree.PGFetchOrder(req.params.orderId);
    if (order.data.order_status === "PAID") {
        fulfillOrder(req.params.orderId);
        return res.json({ status: "PAID" });
    }
    res.json({ status: order.data.order_status });
});

await cashfree.PGOrderCreateRefund(orderId, {
    refund_id: `refund_${Date.now()}`,
    refund_amount: refundAmountRupees,
    refund_note: "Customer request",
});
```

Key rewrites:

- Delete all Juspay auth helpers. Cashfree does **not** use Basic Auth, `x-merchantid` or `x-routing-id`.
- Replace `sdk_payload` / `client_auth_token` with `payment_session_id`.
- Replace `status === "CHARGED"` with `order_status === "PAID"`. Inspect payment status for attempt-level detail.
- Map `unique_request_id` to a merchant-generated Cashfree `refund_id`. Add `x-idempotency-key` on raw Cashfree REST calls.
- Remove gateway-specific `metadata.*` unless Cashfree has a native field for it.

Smaller Node.js snippets for the same calls.

Juspay create order / session:

```javascript
const auth = "Basic " + Buffer.from(`${process.env.JUSPAY_API_KEY}:`).toString("base64");

await fetch("https://sandbox.juspay.in/session", {
    method: "POST",
    headers: {
        Authorization: auth,
        "Content-Type": "application/json",
        "x-merchantid": process.env.JUSPAY_MERCHANT_ID,
        "x-routing-id": customerId || orderId,
    },
    body: JSON.stringify({
        order_id: orderId,
        amount: amountRupees.toFixed(2),
        customer_id: customerId || "",
        customer_email: email,
        customer_phone: phone,
    }),
});
```

Cashfree create order:

```javascript
import { Cashfree, CFEnvironment } from "cashfree-pg";

const cashfree = new Cashfree(
    process.env.CASHFREE_ENV === "PRODUCTION"
        ? CFEnvironment.PRODUCTION
        : CFEnvironment.SANDBOX,
    process.env.CASHFREE_APP_ID,
    process.env.CASHFREE_SECRET_KEY,
);

await cashfree.PGCreateOrder({
    order_id: orderId,
    order_amount: amountRupees,
    order_currency: "INR",
    customer_details: {
        customer_id: customerId || `guest_${orderId}`,
        customer_phone: phone || "9999999999",
        customer_email: email,
    },
});
```

Juspay verify status:

```javascript
await fetch(`https://sandbox.juspay.in/orders/${orderId}`, {
    headers: {
        Authorization: auth,
        "x-merchantid": process.env.JUSPAY_MERCHANT_ID,
        "x-routing-id": customerId || orderId,
    },
});
```

Cashfree verify status:

```javascript
const order = await cashfree.PGFetchOrder(orderId);
if (order.data.order_status === "PAID") {
    fulfill(orderId);
}
```

Other languages:

| Juspay | Cashfree |
|---|---|
| Python: `requests.post("https://sandbox.juspay.in/session", headers={"Authorization": "Basic ...", "x-merchantid": ..., "x-routing-id": ...}, json=...)` | `cf = Cashfree(XEnvironment=Cashfree.SANDBOX, XClientId=..., XClientSecret=...); cf.PGCreateOrder(CreateOrderRequest(...), None, None)` (SDK v6+) |
| Python: `requests.get(f".../orders/{order_id}")` and check `status == "CHARGED"` | `cf.PGFetchOrder(order_id, None, None)` and check `order_status == "PAID"` |
| Python: refund body uses `unique_request_id` | Refund body uses `refund_id` |
| Java: `HttpClient` / `OkHttp` with Basic Auth + `x-merchantid` + `x-routing-id` | `Cashfree cf = new Cashfree(Cashfree.SANDBOX, appId, secret, null, null, null);` |
| Java: `/session` or `/orders` | `cf.PGCreateOrder(createOrderRequest, null, null, null)` |
| Java: `GET /orders/{id}` and compare `"CHARGED"` | `cf.PGFetchOrder(orderId, null, null, null)` and compare `"PAID"` |
| Java: custom webhook Basic Auth validation | HMAC verification using raw body + timestamp |
| Go: `http.NewRequest` with Basic Auth and Juspay headers | `env := cashfreepg.SANDBOX`; `cashfree := cashfreepg.Cashfree{XEnvironment: &env, XClientId: &appId, XClientSecret: &secret}` (SDK v6+) |
| Go: `/orders/{order_id}/refunds` with `unique_request_id` | `cashfree.PGOrderCreateRefund(orderId, &orderCreateRefundRequest, nil, nil, nil)` with `refund_id` |
| Go: `status == "CHARGED"` | `order_status == "PAID"` |

### Step 4: replace the frontend checkout handoff

Juspay frontends consume a process payload (`sdk_payload`) or a `client_auth_token`. Cashfree frontends consume `payment_session_id`.

**Before (Juspay):**
```javascript
const { sdkPayload } = await fetch("/create-order", {
    method: "POST",
    body: JSON.stringify(cart),
}).then((r) => r.json());

// Hypercheckout / Express Checkout platform SDKs all consume Juspay-generated payloads.
hyperInstance.process(sdkPayload);
```

**After (Cashfree Web Checkout):**
```html
<script src="https://sdk.cashfree.com/js/v3/cashfree.js"></script>
<script>
const cashfree = Cashfree({ mode: "sandbox" }); // or "production"

async function startPayment() {
    const { orderId, paymentSessionId } = await fetch("/create-order", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(cart),
    }).then((r) => r.json());

    cashfree
        .checkout({
            paymentSessionId,
            redirectTarget: "_self",
        })
        .then(async (result) => {
            if (result.error) return console.error(result.error);
            const verify = await fetch(`/verify/${orderId}`).then((r) => r.json());
            if (verify.status === "PAID") {
                // render success UI
            }
        });
}
</script>
```

Mental model:

| Juspay | Cashfree |
|---|---|
| Server generates a **process payload** (`sdk_payload`) or client auth token and the platform SDK runs `process(...)` calls | Server creates a Cashfree order and returns a **payment session id** |
| Hypercheckout / Express Checkout may expose payment method discovery, saved cards, app invoke, and routing behind one SDK | Cashfree splits concerns across Web SDK, Mobile SDKs, Token Vault, Payment Links, and Subscriptions |
| Some merchants directly use `payment_links.web` | Cashfree PG checkout is opened with `cashfree.checkout({ paymentSessionId })` |

Web mapping:

| Juspay | Cashfree |
|---|---|
| `sdk_payload` -> Hypercheckout `process(...)` | `payment_session_id` -> `cashfree.checkout(...)` |
| `client_auth_token` passed inside process payloads | No equivalent; session id alone is used |
| `payment_links.web` | `cashfree.checkout({ redirectTarget: "_self" })` or Payment Links product |
| Hypercheckout callback / return | Cashfree promise result / return URL |
| Mandatory backend status check after callback | Same requirement: fetch order on backend |

Cashfree web checkout docs: https://www.cashfree.com/docs/payments/online/web/redirect

For mobile, replace Juspay Hyper SDK / Express Checkout SDK with the Cashfree mobile SDK (see "Mobile SDK mapping" below and `references/mobile.md`).

### Step 5: rewrite webhooks

Juspay verifies webhooks with dashboard-configured Basic Auth / custom headers. Cashfree verifies the payload signature.

**Before (Juspay):**
```javascript
app.post("/webhook", express.json(), (req, res) => {
    const auth = req.headers.authorization || "";
    const expected =
        "Basic " +
        Buffer.from(
            `${process.env.JUSPAY_WEBHOOK_USERNAME}:${process.env.JUSPAY_WEBHOOK_PASSWORD}`,
        ).toString("base64");

    if (auth !== expected) return res.sendStatus(401);

    switch (req.body.event_name) {
        case "ORDER_SUCCEEDED":
            handleSuccess(req.body);
            break;
        case "ORDER_FAILED":
            handleFailure(req.body);
            break;
        case "ORDER_REFUNDED":
            handleRefund(req.body);
            break;
    }

    res.sendStatus(200);
});
```

**After (Cashfree):**
```javascript
import crypto from "crypto";

app.post("/webhook",
    express.raw({ type: "application/json" }),
    (req, res) => {
        const timestamp = req.headers["x-webhook-timestamp"];
        const signature = req.headers["x-webhook-signature"];
        const expected = crypto
            .createHmac("sha256", process.env.CASHFREE_SECRET_KEY)
            .update(String(timestamp) + req.body.toString())
            .digest("base64");

        if (expected !== signature) return res.sendStatus(400);

        const event = JSON.parse(req.body.toString());
        switch (event.type) {
            case "PAYMENT_SUCCESS_WEBHOOK":
                handleSuccess(event.data);
                break;
            case "PAYMENT_FAILED_WEBHOOK":
            case "PAYMENT_USER_DROPPED_WEBHOOK":
                handleFailure(event.data);
                break;
            case "REFUND_STATUS_WEBHOOK":
                handleRefund(event.data);
                break;
        }

        res.sendStatus(200);
    });
```

Verification:

| Aspect | Juspay | Cashfree |
|---|---|---|
| Default webhook auth | Dashboard-configured username/password sent as Basic Auth | Signed payload |
| Extra auth | Optional custom headers | Optional IP whitelisting + required signature verification |
| Body requirement | JSON POST body | Raw request body required for signature verification |
| Verification input | Authorization header / custom headers | `x-webhook-timestamp + rawBody` |
| Digest encoding | N/A | Base64 |

Juspay webhook configuration docs: https://docs.juspay.io/express-checkout-sdk-global/react-native/base-sdk-integration/1-webhooks
Cashfree signature verification docs: https://www.cashfree.com/docs/payments/online/webhooks/signature-verification

Event map:

| Juspay event | Cashfree event | Notes |
|---|---|---|
| `ORDER_SUCCEEDED` | `PAYMENT_SUCCESS_WEBHOOK` | Success / fulfilment signal |
| `ORDER_FAILED` | `PAYMENT_FAILED_WEBHOOK` or `PAYMENT_USER_DROPPED_WEBHOOK` | Split into explicit failure vs user-abandonment in Cashfree |
| `TXN_CREATED` | No fulfilment event | Inspect payment attempt lifecycle only if you track attempts |
| `ORDER_REFUNDED` | `REFUND_STATUS_WEBHOOK` with `refund_status === "SUCCESS"` (`refund_status = SUCCESS`) | |
| `ORDER_REFUND_FAILED` | `REFUND_STATUS_WEBHOOK` with `refund_status === "FAILED"` (`refund_status = FAILED`) | |
| `REFUND_MANUAL_REVIEW_NEEDED` | No direct 1:1 event | Escalate operationally |
| `MANDATE_CREATED`, `MANDATE_ACTIVATED`, `MANDATE_FAILED` (`MANDATE_*`) | Subscription webhook family | See "Subscriptions and mandates" below and `references/subscriptions.md` |

Juspay webhooks are event-name driven with a relatively flat order / refund shape. Cashfree payment webhooks use a structured envelope:

```json
{
    "type": "PAYMENT_SUCCESS_WEBHOOK",
    "event_time": "2026-04-19T10:00:00+05:30",
    "data": {
        "order": {
            "order_id": "order_123",
            "order_amount": 100.00
        },
        "payment": {
            "cf_payment_id": "123456",
            "payment_status": "SUCCESS",
            "payment_amount": 100.00
        }
    }
}
```

| What you want | Juspay | Cashfree |
|---|---|---|
| Event name | `event_name` | `type` |
| Order id | `order_id` | `data.order.order_id` |
| Status | `status` | `data.payment.payment_status` or `data.refund.refund_status` |
| Payment id | `txn_id` / `txn_uuid` | `data.payment.cf_payment_id` |
| Refund id | `unique_request_id` / refund block `id` | `data.refund.refund_id` |
| Bank / processor ref | gateway-specific fields such as `rrn`, `epg_txn_id` | `bank_reference`, gateway details in payment object |

### Step 6: rebuild the status and fulfilment logic

A migration fails if business logic still treats `CHARGED` as the single source of truth. **NEVER string-replace `CHARGED` with `SUCCESS`.**

1. Fetch the order on the backend after return / callback.
2. Fulfil only when `order_status === "PAID"`.
3. For attempt-level behaviour, read `GET /pg/orders/{order_id}/payments` and inspect `payment_status`. Log `payment_status`, `cf_payment_id` and `bank_reference` for the terminal attempt.
4. Keep listening to webhooks: redirections and user callbacks are not reliable.

Update: payment success conditions, retry / pending screens, auto-refund / late-success handling, refund tracking, and BI / internal event names derived from Juspay statuses.

Status map (approximate operational equivalents, not literal 1:1 values):

| Juspay | Meaning | Cashfree equivalent |
|---|---|---|
| `NEW` | Order created, transaction not started | `ACTIVE` + payment `NOT_ATTEMPTED` (`order_status = ACTIVE`) |
| `STARTED` | Pending initiation / route issue | `ACTIVE` + payment `PENDING` or `NOT_ATTEMPTED` |
| `PENDING_VBV` | Authentication in progress | `ACTIVE` + payment `PENDING`. Keep polling / wait for webhook |
| `AUTHORIZING` | Waiting on bank / processor | `ACTIVE` + payment `PENDING`. Keep polling / wait for webhook |
| `CHARGED` | Success | `PAID` + payment `SUCCESS` (`order_status = PAID`). Safe to fulfil after backend verification |
| `AUTHORIZED` | Pre-auth success awaiting capture | Pre-auth flow only; inspect the authorization object / payment authorization state. For capture / void read `references/backend-sdks.md` |
| `AUTHENTICATION_FAILED` | Customer auth failed | payment `FAILED` |
| `AUTHORIZATION_FAILED` | Bank / issuer rejected | payment `FAILED` |
| `JUSPAY_DECLINED` | Juspay / processor-level decline | payment `FAILED` |
| `AUTO_REFUNDED` | Late / conflicted success got auto-refunded | payment `CANCELLED` or success + refund record, depending on flow. Re-model explicitly using refund + cancelled / reversed business outcome; do not assume the same semantics |

Refund status map:

| Juspay | Cashfree |
|---|---|
| `PENDING` | `PENDING` |
| `SUCCESS` | `SUCCESS` |
| `FAILURE` | `FAILED` |
| `MANUAL_REVIEW` | No direct enum; inspect refund status + ops workflow (merchant ops review) |

### Step 7: parallel-run, then cut over

1. Keep Juspay and Cashfree live behind a provider flag in sandbox.
2. Validate success, failure, refund and webhook flows on Cashfree end to end.
3. Shadow a small percentage of production traffic to Cashfree.
4. Compare conversion, failure mix, refund processing and webhook delivery across both systems.
5. Retire Juspay only after delayed webhooks, refunds and mandate callbacks for old orders are irrelevant.

## Endpoint map

Juspay appears in two shapes: Hypercheckout (`POST /session` returns `sdk_payload` and hosted links) and Express Checkout (`POST /orders` returns `client_auth_token` for client-side process calls). Cashfree is centered on `POST /pg/orders` and `payment_session_id`.

| Purpose | Juspay | Cashfree |
|---|---|---|
| Create order for client-side checkout | `POST /orders` | `POST /pg/orders` |
| Create order + Hypercheckout payload | `POST /session` | `POST /pg/orders` |
| Fetch order status | `GET /orders/{order_id}` | `GET /pg/orders/{order_id}` |
| Fetch payments / attempts | Order status response includes txn details; separate processor detail depends on flow | `GET /pg/orders/{order_id}/payments` |
| Fetch one payment attempt | No common direct equivalent in the orchestrator abstraction | `GET /pg/orders/{order_id}/payments/{cf_payment_id}` |
| Initiate refund | `POST /orders/{order_id}/refunds` | `POST /pg/orders/{order_id}/refunds` |
| Fetch refund state | Refund block in order status / refund webhooks | `GET /pg/orders/{order_id}/refunds` and `GET /pg/orders/{order_id}/refunds/{refund_id}` |
| Hosted shareable payment URL | `payment_links` in session response | Use Cashfree PG checkout for app/web flows, or `POST /pg/links` for Payment Links |
| Mandate / subscription registration | Juspay mandate create / order APIs | `POST /pg/subscriptions` and related subscription APIs |

Cashfree overview: https://www.cashfree.com/docs/api-reference/payments/latest/overview
Juspay Hypercheckout overview: https://docs.juspay.io/hyper-checkout/overview

## Order and session creation field diff

Common Juspay request fields (`POST /session` or `POST /orders`):

```json
{
    "order_id": "order_123",
    "amount": "100.00",
    "customer_id": "cust_42",
    "customer_email": "c@example.com",
    "customer_phone": "9999999999",
    "return_url": "https://app.example.com/return/order_123",
    "udf1": "segment_a",
    "metadata": {
        "PAYTM": {
            "PROMO_CAMP_ID": "SALE123"
        }
    },
    "options": {
        "get_client_auth_token": true
    }
}
```

Common Juspay response shape:

```json
{
    "order_id": "order_123",
    "status": "NEW",
    "client_auth_token": "...",
    "sdk_payload": { "...": "..." },
    "payment_links": {
        "web": "https://api.juspay.in/merchant/pay/..."
    }
}
```

Cashfree `POST /pg/orders` request:

```json
{
    "order_id": "order_123",
    "order_amount": 100.00,
    "order_currency": "INR",
    "customer_details": {
        "customer_id": "cust_42",
        "customer_email": "c@example.com",
        "customer_phone": "9999999999",
        "customer_name": "Jane Doe"
    },
    "order_meta": {
        "return_url": "https://app.example.com/return/order_123",
        "notify_url": "https://app.example.com/webhook"
    },
    "order_note": "optional",
    "order_tags": {
        "segment": "a"
    }
}
```

Response:

```json
{
    "cf_order_id": "2149460581",
    "order_id": "order_123",
    "order_status": "ACTIVE",
    "payment_session_id": "session_...",
    "order_amount": 100.00
}
```

| Juspay field / concept | Cashfree equivalent | Notes |
|---|---|---|
| `order_id` | `order_id` | Both are merchant-supplied ids |
| `amount` | `order_amount` | Both accept decimal-style amounts; Cashfree is numeric in docs |
| `customer_id` | `customer_details.customer_id` | Cashfree requires `customer_details`; use dummy values if necessary |
| `customer_email` | `customer_details.customer_email` | Same intent |
| `customer_phone` | `customer_details.customer_phone` | Same intent |
| `return_url` | `order_meta.return_url` | Same operational use |
| `udf1` ... `udf10` | `order_tags` / `order_note` / internal DB | No fixed UDF slots in Cashfree |
| `metadata.<gateway>` | No generic equivalent | Translate only if Cashfree has a native feature; otherwise delete |
| `options.get_client_auth_token` | None | Cashfree always returns `payment_session_id` on create order |
| `client_auth_token` | `payment_session_id` | Different client SDKs consume these |
| `sdk_payload` | `payment_session_id` | `sdk_payload` is Juspay-specific |
| `payment_links.web` | `cashfree.checkout()` or `POST /pg/links` | Use Payment Links only if you need a shareable URL |
| `x-routing-id` | Internal correlation only | Not a Cashfree API header |

Response differences:

| Juspay | Cashfree |
|---|---|
| `status: "NEW"` right after create | `order_status: "ACTIVE"` right after create |
| `client_auth_token` may be returned only when requested | `payment_session_id` is part of the create-order response |
| `payment_links` can open hosted checkout directly | Standard flow expects SDK / app integration using `payment_session_id` |

## Refund mapping

| Juspay | Cashfree |
|---|---|
| Endpoint: `POST /orders/{order_id}/refunds` | Endpoint: `POST /pg/orders/{order_id}/refunds` |
| Unique id: `unique_request_id` | Unique id: `refund_id` |
| Amount field: `amount` | Amount field: `refund_amount` |
| Note / description: `metaData.description` | `refund_note` |
| Refund speed: `refund_type` / platform support | `refund_speed` (`STANDARD`, `INSTANT`) |

Juspay requires `unique_request_id` uniqueness to avoid duplicate refunds. Cashfree requires a merchant-generated unique `refund_id`, and raw REST calls also support `x-idempotency-key`.

| Juspay | Cashfree |
|---|---|
| Refunds are queued before being sent to the processor; initial state is always `PENDING` | Refunds are async and updated via refund APIs + refund webhooks |
| Manual review has its own webhook event | No direct `MANUAL_REVIEW` event in standard PG refund webhooks |
| Auto-refund conflict features can exist in the Juspay dashboard | Late-success / cancel / refund handling follows the Cashfree payment lifecycle, not Juspay conflict toggles |

Cashfree refund docs: https://www.cashfree.com/docs/api-reference/payments/latest/refunds/create

## Subscriptions and mandates

Juspay mandate and recurring flows sit inside its checkout abstraction. Cashfree separates subscriptions. Read `references/subscriptions.md` before estimating effort; this is not a search-and-replace.

| Concept | Juspay | Cashfree |
|---|---|---|
| Recurring setup primitive | Mandate registration / mandate order | Subscription + authorization |
| Activation signal | `MANDATE_ACTIVATED` | Subscription / authorization success webhooks |
| Charge success | Order status `CHARGED` + webhook `ORDER_SUCCEEDED` | `SUBSCRIPTION_PAYMENT_SUCCESS` |
| Charge failure | `ORDER_FAILED` with mandate context | `SUBSCRIPTION_PAYMENT_FAILED` |
| Status model | `CREATED`, `ACTIVE`, `FAILURE` for mandate; order carries txn status | `INITIALIZED`, `BANK_APPROVAL_PENDING`, `ACTIVE`, `ON_HOLD`, `PAUSED`, `COMPLETED`, `CANCELLED`, etc. |

- Overview: https://www.cashfree.com/docs/payments/subscription/introduction
- Create / authorize: https://www.cashfree.com/docs/payments/subscription/create
- Webhooks: https://www.cashfree.com/docs/payments/subscription/webhooks

## Mobile SDK mapping

Juspay's unified Hyper SDK is replaced by provider-specific Cashfree SDKs. See `references/mobile.md`.

| Juspay | Cashfree |
|---|---|
| React Native: Hypercheckout / Express Checkout SDK with `process(...)` payloads | `react-native-cashfree-pg-sdk` |
| Backend returns `sdk_payload` / `client_auth_token` | Backend returns `payment_session_id` |
| Callback then backend `GET /orders/{order_id}` | Callback / return then backend `PGFetchOrder(orderId)` |
| Android / iOS / Flutter: Hyper SDK init + process payload lifecycle | Cashfree SDK session object + checkout payment object |
| Unified orchestration SDK | Provider-specific direct PG SDK |
| Saved methods / routing may be dashboard-driven in Juspay | Saved cards need Token Vault; routing is no longer abstracted |

- Android: https://www.cashfree.com/docs/payments/online/mobile/android
- React Native: https://www.cashfree.com/docs/docs/react-native-integration
- Flutter: https://www.cashfree.com/docs/payments/online/mobile/flutter

## Orchestrator exit checklist

Cashfree replaces payment processing, not Juspay's orchestration layer. Audit each item:

1. Gateway routing / failover: if the merchant relied on Juspay routing across multiple PGs, decide whether that behaviour is intentionally dropped.
2. Processor-specific metadata: remove `metadata.<gateway>` customizations unless Cashfree has a native feature.
3. Hosted links: move any workflow that sends Juspay `payment_links.web` to Cashfree Payment Links.
4. Saved cards: rebuild with Cashfree Token Vault going forward.
5. Analytics / dashboards: replace operational dashboards or alerts that read Juspay statuses directly.
6. Conflict / auto-refund automations: re-review late-success and refund handling in the new state machine.
7. Order id assumptions: keep merchant order ids stable if downstream OMS / ERP / reconciliation tooling depends on them.

## Security rules

1. **NEVER send `x-client-secret` to the client.** Juspay's client-facing handoff was `sdk_payload` / `client_auth_token`; Cashfree's is `payment_session_id`.
2. **NEVER keep Juspay webhook Basic Auth as the only protection after cutover.** Cashfree webhook authenticity depends on signature verification over the raw body.
3. **NEVER fulfil from a client callback alone.** Verify on the backend: `PGFetchOrder` / `GET /pg/orders/{order_id}`.
4. **NEVER assume Juspay status names map directly.** Rewrite the state machine explicitly.

## Diagnostics

| Symptom | Likely cause | Fix |
|---|---|---|
| Cashfree APIs return `401` (`401 authentication_error`) | Still sending Juspay Basic Auth / `x-merchantid` (missing `x-merchantid` / bad Basic Auth) | Switch to `x-client-id`, `x-client-secret`, `x-api-version` |
| `400 invalid_request_error` | Invalid input / missing mandatory params | Fix the request fields per the field diff above |
| Frontend cannot open checkout | Code still expects `sdk_payload` / `client_auth_token` | Return `payment_session_id` and wire Cashfree.js / mobile SDK |
| Payments complete but orders are never fulfilled | Code still waits for `status === "CHARGED"` | Re-fetch Cashfree order and fulfil only on `order_status === "PAID"` |
| Webhook verification fails every time | Reusing Juspay Basic Auth webhook logic | Capture raw body and verify `x-webhook-signature` using `x-webhook-timestamp + rawBody` |
| Webhooks now fail at firewall / proxy | Old Juspay webhook auth model was retained | Use signature verification on the raw body |
| Refund dedupe errors / duplicate refunds, or refunds double-trigger after retries | Reusing Juspay `unique_request_id` semantics loosely; `refund_id` / idempotency strategy not redesigned | Generate a unique Cashfree `refund_id`; add `x-idempotency-key` on raw REST calls |
| Saved cards disappeared after migration | Juspay-managed instruments are not portable | Rebuild with `references/token-vault.md` for future traffic |
| Shareable payment URL is missing | Code depended on Juspay `payment_links` from session flow | Use Cashfree PG checkout for in-app flows, or `references/payment-links.md` for hosted shareable links |
| Conversion / success rate drops after cutover | Juspay routing/fallback features were masking processor failures (orchestrator routing silently removed) | Treat as a product / routing redesign issue, not just a code bug |
| Team still looks for `sdk_payload` in API responses | Frontend handoff not rewritten | Rewrite the handoff to `payment_session_id` |

Payment failure translation:

| Juspay | Cashfree |
|---|---|
| `AUTHENTICATION_FAILED` | `FAILED` with auth-related error details |
| `AUTHORIZATION_FAILED` | `FAILED` with bank / issuer error |
| `JUSPAY_DECLINED` | `FAILED` |
| User abandons before completion | `USER_DROPPED` |
| Downstream processor ambiguity reflected in status transitions | payment `PENDING`, `FAILED`, or operational review depending on event |

For the generic integration debugging tree, read `references/troubleshooting.md`.

## Next reading

1. `references/backend-sdks.md` or `references/rest-api.md`
2. `references/webhooks.md`
3. `references/web-checkout.md` or `references/mobile.md`
4. `references/testing.md`
5. `references/troubleshooting.md`

Product follow-ups: `references/token-vault.md` (saved cards, one-click), `references/payment-links.md` (hosted URLs), `references/subscriptions.md` (recurring, mandates).

## Links

Cashfree:

- Create Order API: https://www.cashfree.com/docs/api-reference/payments/latest/orders/create
- Get Order API: https://www.cashfree.com/docs/api-reference/payments/latest/orders/get
- Get Payments for an Order: https://www.cashfree.com/docs/api-reference/payments/latest/payments/get-payments-for-order
- Payment / Order status enums: https://www.cashfree.com/docs/api-reference/payments/enums
- Refund API: https://www.cashfree.com/docs/api-reference/payments/latest/refunds/create
- Webhooks: https://www.cashfree.com/docs/payments/webhooks
- Webhook signature verification: https://www.cashfree.com/docs/payments/online/webhooks/signature-verification
- Web checkout: https://www.cashfree.com/docs/payments/online/web/redirect
- Subscriptions overview: https://www.cashfree.com/docs/payments/subscription/introduction

Juspay (reference while migrating):

- Hypercheckout overview: https://docs.juspay.io/hyper-checkout/overview
- Session API: https://docs.juspay.io/hyper-checkout/web/base-sdk-integration/session
- Create Order API: https://docs.juspay.io/api-reference/docs/express-checkout/create-order-api
- Order Status API: https://docs.juspay.io/api-reference/docs/express-checkout/order-status-api
- Refund Order API: https://docs.juspay.io/hyper-checkout/capacitor/base-sdk-integration/refund-order-api
- Webhooks: https://docs.juspay.io/express-checkout-sdk-global/react-native/base-sdk-integration/1-webhooks
