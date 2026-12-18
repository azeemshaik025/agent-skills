# Migrating from Razorpay to Cashfree Payments

Maps an existing Razorpay Payment Gateway integration to Cashfree: concepts, workflow, code rewrites, endpoints, fields, checkout JS, webhooks, subscriptions, mobile, RazorpayX payouts and errors.

Scope: the codebase already uses Razorpay (`razorpay` npm/pip/maven/gem/composer/nuget/go package, `api.razorpay.com`, `checkout.razorpay.com/v1/checkout.js`, `X-Razorpay-Signature`, `razorpay_payment_id` / `razorpay_order_id` / `razorpay_signature`) and the goal is to swap the provider while keeping the user-facing flow. With no existing Razorpay code, start from `references/getting-started.md`. For RazorpayX payouts only, go to `../cashfree-payouts/references/payouts.md` and use the payouts section below for the header and auth differences.

- Razorpay IDs do not carry over. `razorpay_order_id`, `razorpay_payment_id` and `razorpay_signature` have no Cashfree equivalent. New orders get fresh `order_id` / `cf_payment_id` values. Historical orders stay in Razorpay; only new traffic moves.
- No data migration (payments, refunds, settlement reports). Run a parallel-reporting period and pull both Razorpay and Cashfree reports during cutover.

## Five gotchas

| # | Gotcha | Razorpay | Cashfree |
|---|---|---|---|
| 1 | Amount unit | Paise (integer). `₹500` = `50000` | Rupees (decimal). `₹500` = `500.00`, passed as `order_amount: 500.00`, not `50000` |
| 2 | API auth | HTTP Basic (`key_id:key_secret` base64) | Three headers: `x-client-id`, `x-client-secret`, `x-api-version: 2026-01-01` |
| 3 | Checkout handoff | Client gets `key_id` + `order_id`; success handler returns `razorpay_payment_id` + `razorpay_signature` | Client gets the short-lived `payment_session_id`, no API keys. Success is verified by the backend via `GET /pg/orders/{order_id}`, never by a client callback |
| 4 | Webhook signature | `HMAC-SHA256(rawBody, webhook_secret)` as hex in `X-Razorpay-Signature`. Webhook secret differs from API secret | `HMAC-SHA256(timestamp + rawBody, client_secret)` as base64 in `x-webhook-signature`, with a separate `x-webhook-timestamp` header. Same secret as the API |
| 5 | Refund target | `POST /v1/payments/{payment_id}/refund`, keyed by payment | `POST /pg/orders/{order_id}/refunds`, keyed by order, amount in rupees, needs a merchant-generated `refund_id` |

### Object and identifier map

| Concept | Razorpay | Cashfree |
|---|---|---|
| Order | `order` entity, id `order_...` | `CFOrder`, id = your `order_id` + internal `cf_order_id` |
| Payment attempt | `payment` entity, id `pay_...` | `CFPayment`, id `cf_payment_id` |
| Refund | `refund` entity, id `rfnd_...` | `CFRefund`, id = your merchant-provided `refund_id` |
| Short-lived checkout token | `order_id` + `key_id` on client | `payment_session_id` |
| Public-safe API key | `key_id` (shippable to client) | None. Only `payment_session_id` goes to the client |
| Server secret | `key_secret` | `x-client-secret` |
| Webhook secret | Separate per-webhook secret | Same as `x-client-secret` |

### Credential and URL map

| | Razorpay | Cashfree |
|---|---|---|
| Sandbox/Test base URL | `https://api.razorpay.com/v1/` (test keys) | `https://sandbox.cashfree.com/pg` |
| Production base URL | `https://api.razorpay.com/v1/` (live keys) | `https://api.cashfree.com/pg` |
| Dashboard | `dashboard.razorpay.com` | `merchant.cashfree.com` |
| Get credentials | Account & Settings → API Keys | Developers → API Keys |
| Environment switch | Change keys (same base URL) | Change both keys and base URL |

All Cashfree calls need the headers `x-client-id`, `x-client-secret`, `x-api-version: 2026-01-01` and `Content-Type: application/json`.

### Status value map

| Concept | Razorpay values | Cashfree equivalent |
|---|---|---|
| Order status | `created`, `attempted`, `paid` | `ACTIVE`, `ACTIVE` (while retrying), `PAID` (also `EXPIRED` / `TERMINATED` on Cashfree) |
| Payment status | `created`, `authorized`, `captured`, `refunded`, `failed` | `NOT_ATTEMPTED`, `PENDING` (pre-auth), `SUCCESS`, `SUCCESS` (+ refund record), `FAILED` / `USER_DROPPED` |
| Refund status | `pending`, `processed`, `failed` | `PENDING`, `SUCCESS`, `FAILED` |

Cashfree auto-captures by default. Razorpay's `payment_capture: 0` manual capture maps to Cashfree Pre-Authorization (`order_meta.payment_methods` + `/authorization` endpoint); see the pre-authorization section.

## Security rules

1. **NEVER send `x-client-secret` to the client.** Razorpay's `key_id` is public; Cashfree has no public equivalent. Send only the `payment_session_id`.
2. **NEVER trust a client-side success signal.** The replacement for `razorpay_signature` verification is the backend re-fetch (`PGFetchOrder` / `GET /pg/orders/{order_id}`). Fulfill only when `order_status === "PAID"`.
3. Use the raw webhook body and include the timestamp in the HMAC input. Omitting `x-webhook-timestamp` is the most common signature bug for Razorpay migrants: Razorpay hashes the body alone, Cashfree does not.
4. Base64, not hex. A working Razorpay verifier with only the secret swapped always fails against Cashfree.
5. Handlers must be idempotent: replayed webhooks must not fulfill an order twice.

## Migration workflow

Follow the seven steps in order. Do not skip the parallel run: it catches webhook and signature bugs before production traffic.

### Step 1: inventory the Razorpay surface

Grep the codebase and list:

1. Every call to the Razorpay SDK or HTTP API: `razorpay.orders.create`, `razorpay.payments.fetch`, `razorpay.payments.capture`, `razorpay.payments.refund`, `razorpay.subscriptions.*`, direct `api.razorpay.com` HTTP calls.
2. Every place `checkout.razorpay.com/v1/checkout.js` is loaded and every `new Razorpay(options)`.
3. Every place `razorpay_payment_id`, `razorpay_order_id` or `razorpay_signature` is read (success handlers, `/verify` endpoints).
4. Every webhook handler that reads `X-Razorpay-Signature` or a Razorpay event name (`payment.captured`, `order.paid`, `refund.processed`, etc.).
5. Where the amount is computed. Every `* 100` conversion to paise is a future bug.
6. All env vars: `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`, `RAZORPAY_WEBHOOK_SECRET`.

This list is the migration checklist.

### Step 2: get Cashfree credentials and configure env

- Sign in at [merchant.cashfree.com](https://merchant.cashfree.com).
- Developers → API Keys → copy the Test `App ID` + `Secret Key` first. Production keys come after KYC.
- Replace env vars:

    | Razorpay var | → | Cashfree var |
    |---|---|---|
    | `RAZORPAY_KEY_ID` | → | `CASHFREE_APP_ID` |
    | `RAZORPAY_KEY_SECRET` | → | `CASHFREE_SECRET_KEY` |
    | `RAZORPAY_WEBHOOK_SECRET` | → | *(none, Cashfree uses `CASHFREE_SECRET_KEY` for webhook verification too)* |

  Keep the Razorpay vars until cutover so both can run during testing.

- Set `CASHFREE_ENV=SANDBOX` (later `PRODUCTION`). Derive the base URL from it; never hardcode it.

### Step 3: swap the SDK

| Razorpay package | → | Cashfree package |
|---|---|---|
| `razorpay` (npm) | → | `cashfree-pg` (npm) |
| `razorpay` (PyPI) | → | `cashfree-pg` (PyPI) |
| `com.razorpay:razorpay-java` | → | `com.cashfree.pg.java:cashfree_pg` |
| `razorpay/razorpay` (Composer) | → | `cashfree/cashfree-pg` |
| `Razorpay` (NuGet) | → | `cashfree_pg` (NuGet) |
| `github.com/razorpay/razorpay-go` | → | `github.com/cashfree/cashfree-pg/v6` |
| `razorpay` (Ruby gem) | → | *(no official SDK, use the S2S REST API, see `references/rest-api.md`)* |

### Step 4: rewrite the backend (create order, verify, refund)

Node.js (Express) example.

**Before (Razorpay):**
```javascript
// Create order
import Razorpay from "razorpay";
const rzp = new Razorpay({
    key_id: process.env.RAZORPAY_KEY_ID,
    key_secret: process.env.RAZORPAY_KEY_SECRET,
});

app.post("/create-order", async (req, res) => {
    const order = await rzp.orders.create({
        amount: req.body.amountRupees * 100,   // paise
        currency: "INR",
        receipt: req.body.receiptId,
        notes: { customerId: req.body.customerId },
    });
    res.json({ orderId: order.id, keyId: process.env.RAZORPAY_KEY_ID });
});

// Verify checkout callback
import crypto from "crypto";
app.post("/verify", (req, res) => {
    const { razorpay_order_id, razorpay_payment_id, razorpay_signature } = req.body;
    const expected = crypto
        .createHmac("sha256", process.env.RAZORPAY_KEY_SECRET)
        .update(`${razorpay_order_id}|${razorpay_payment_id}`)
        .digest("hex");
    if (expected !== razorpay_signature) return res.status(400).send("bad sig");
    // Trust and fulfill
    fulfillOrder(razorpay_order_id);
    res.json({ ok: true });
});

// Refund
await rzp.payments.refund(paymentId, { amount: refundAmountRupees * 100 });
```

**After (Cashfree):**
```javascript
import { Cashfree, CFEnvironment } from "cashfree-pg";
import crypto from "crypto";

const cashfree = new Cashfree(
    process.env.CASHFREE_ENV === "PRODUCTION"
        ? CFEnvironment.PRODUCTION
        : CFEnvironment.SANDBOX,
    process.env.CASHFREE_APP_ID,
    process.env.CASHFREE_SECRET_KEY,
);

app.post("/create-order", async (req, res) => {
    const orderId = req.body.receiptId; // your own unique id — Cashfree echoes it back
    const response = await cashfree.PGCreateOrder({
        order_id: orderId,
        order_amount: req.body.amountRupees,   // RUPEES, decimal — no * 100
        order_currency: "INR",
        customer_details: {
            customer_id: req.body.customerId,           // required
            customer_phone: req.body.customerPhone,     // required, 10-digit
            customer_email: req.body.customerEmail,
            customer_name: req.body.customerName,
        },
        order_meta: {
            return_url: `${process.env.APP_URL}/return/${orderId}`,
            notify_url: `${process.env.APP_URL}/webhook`,
        },
        order_note: req.body.note,
    });
    // Ship the SHORT-LIVED session token to the client — NOT any API key.
    res.json({
        orderId,
        paymentSessionId: response.data.payment_session_id,
    });
});

// Verify — do NOT trust a client-side signature. Re-fetch order status from the backend.
app.get("/verify/:orderId", async (req, res) => {
    const order = await cashfree.PGFetchOrder(req.params.orderId);
    if (order.data.order_status === "PAID") {
        fulfillOrder(req.params.orderId);
        return res.json({ status: "PAID" });
    }
    res.json({ status: order.data.order_status }); // ACTIVE / EXPIRED / TERMINATED
});

// Refund — keyed by order_id, not payment_id
await cashfree.PGOrderCreateRefund(orderId, {
    refund_id: `refund_${Date.now()}`, // you generate it
    refund_amount: refundAmountRupees, // RUPEES
    refund_note: "Customer request",
});
```

Key rewrites:
- Drop every `* 100` / `/ 100` amount conversion.
- Replace the `/verify` signature-check endpoint with a backend re-fetch (`GET /pg/orders/{order_id}` or `PGFetchOrder`). Cashfree does not send a signed success payload to the client.
- Send `customer_id` and `customer_phone` on order creation. Both are required; Razorpay treats them as optional `notes`.
- Generate your own unique `order_id` and `refund_id`. Cashfree does not auto-generate them as Razorpay does.

### Step 5: replace Checkout JS

Razorpay uses a modal JS SDK with the public `key_id`. Cashfree uses `payment_session_id` via the Cashfree JS SDK or Drop-in. No API key goes to the browser.

**Before:**
```html
<script src="https://checkout.razorpay.com/v1/checkout.js"></script>
<script>
const rzp = new Razorpay({
    key: keyId,              // from /create-order
    amount: 50000,
    currency: "INR",
    order_id: orderId,
    name: "Acme",
    prefill: { email, contact, name },
    handler: function (response) {
        fetch("/verify", {
            method: "POST",
            body: JSON.stringify(response), // razorpay_payment_id, _order_id, _signature
        });
    },
});
rzp.on("payment.failed", (r) => console.error(r.error));
rzp.open();
</script>
```

**After (Cashfree JS / Drop-in):**
```html
<script src="https://sdk.cashfree.com/js/v3/cashfree.js"></script>
<script>
const cashfree = Cashfree({ mode: "sandbox" }); // or "production"
cashfree
    .checkout({
        paymentSessionId: paymentSessionId,   // from /create-order
        redirectTarget: "_self",              // redirects to return_url on completion
    })
    .then(async (result) => {
        if (result.error) return console.error(result.error);
        // result.redirect=true means the page is navigating to return_url.
        // The backend MUST re-fetch order status — don't trust `result` alone.
        const r = await fetch(`/verify/${orderId}`).then((r) => r.json());
        if (r.status === "PAID") /* show success */;
    });
</script>
```

### Step 6: rewrite webhooks

Header name, signature algorithm and event names change. Both gateways sign the raw request body.

**Before (Razorpay):**
```javascript
app.post("/webhook",
    express.raw({ type: "application/json" }),
    (req, res) => {
        const sig = req.headers["x-razorpay-signature"];
        const expected = crypto
            .createHmac("sha256", process.env.RAZORPAY_WEBHOOK_SECRET)
            .update(req.body)                 // raw body
            .digest("hex");                   // HEX
        if (expected !== sig) return res.sendStatus(400);
        const event = JSON.parse(req.body.toString());
        switch (event.event) {
            case "payment.captured":  handleSuccess(event.payload.payment.entity); break;
            case "payment.failed":    handleFailure(event.payload.payment.entity); break;
            case "refund.processed":  handleRefund(event.payload.refund.entity);  break;
        }
        res.sendStatus(200);
    });
```

**After (Cashfree):**
```javascript
app.post("/webhook",
    express.raw({ type: "application/json" }),
    (req, res) => {
        const timestamp = req.headers["x-webhook-timestamp"];
        const signature = req.headers["x-webhook-signature"];
        const expected = crypto
            .createHmac("sha256", process.env.CASHFREE_SECRET_KEY)
            .update(timestamp + req.body.toString())  // timestamp + raw body
            .digest("base64");                        // BASE64
        if (expected !== signature) return res.sendStatus(400);

        const event = JSON.parse(req.body.toString());
        switch (event.type) {
            case "PAYMENT_SUCCESS_WEBHOOK":       handleSuccess(event.data);  break;
            case "PAYMENT_FAILED_WEBHOOK":        handleFailure(event.data);  break;
            case "PAYMENT_USER_DROPPED_WEBHOOK": handleDropped(event.data);   break;
            case "REFUND_STATUS_WEBHOOK":         handleRefund(event.data);   break;
            case "SETTLEMENT_SUCCESS":            handleSettlement(event.data); break;
            // other settlement events: SETTLEMENT_INITIATED / SETTLEMENT_FAILED / SETTLEMENT_REVERSED
        }
        res.sendStatus(200); // always 200, always quickly; process async if slow
    });
```

Event-name map:

| Razorpay event | → | Cashfree event |
|---|---|---|
| `order.paid` | → | `PAYMENT_SUCCESS_WEBHOOK` |
| `payment.authorized` | → | `PAYMENT_SUCCESS_WEBHOOK` (pre-auth variant, see the pre-authorization section) |
| `payment.captured` | → | `PAYMENT_SUCCESS_WEBHOOK` |
| `payment.failed` | → | `PAYMENT_FAILED_WEBHOOK` or `PAYMENT_USER_DROPPED_WEBHOOK` |
| `refund.created` / `refund.processed` / `refund.failed` | → | `REFUND_STATUS_WEBHOOK` (single event, check `data.refund.refund_status`) |
| `settlement.processed` | → | `SETTLEMENT_SUCCESS` (also `SETTLEMENT_INITIATED` / `SETTLEMENT_FAILED` / `SETTLEMENT_REVERSED`) |
| `subscription.*` | → | See `references/subscriptions.md` (different event names) |
| `payout.*` (RazorpayX) | → | See `../cashfree-payouts/references/payouts.md` |

Configure webhooks in Cashfree Dashboard → Developers → Webhooks, one endpoint per environment, subscribed to the events above. Full payload schemas are in `references/webhooks.md`.

Whitelist Cashfree's IPs so your firewall does not drop calls:

| Environment | IPs |
|---|---|
| Sandbox | `52.66.25.127`, `15.206.45.168` |
| Production | `52.66.101.190`, `3.109.102.144`, `18.60.134.245`, `18.60.183.142` |

### Step 7: parallel-run, then cut over

Do not move 100% of traffic on day 1.

1. Dual-deploy in sandbox. Keep both integrations wired and pick the provider with a feature flag (`PAYMENT_PROVIDER=razorpay|cashfree`). Run Cashfree end to end with test cards/VPAs (see `references/rest-api.md`).
2. Smoke-test webhook delivery in Cashfree Dashboard → Developers → Webhooks → Logs tab. Replay a successful order via "Batch Resend" to prove the handler is idempotent.
3. Shadow in production. Move 5-10% of traffic to Cashfree via the flag. Watch both dashboards for conversion and failure parity.
4. Ramp to 100% once parity holds. Leave the Razorpay path dormant for 30 days to handle delayed webhooks (disputes, settlements) on pre-cutover orders.
5. Decommission: remove the Razorpay SDK, env vars and endpoints. Archive Razorpay dashboard settlements and reconcile.

Run the go-live checklist in `references/go-live.md` (domain whitelisting, `x-api-version` pinning, TLS 1.2, production integrity checks on Android) before Step 4.

## Quick diagnostic

| Symptom | Likely cause | Fix |
|---|---|---|
| `order_amount` looks 100× wrong (`50000.00` when user paid `₹500`) | Paise → rupees conversion missed | Remove `* 100` on amount sent to `PGCreateOrder`; pass rupees |
| `401 authentication_error` | Sending `key_id`/`key_secret` as Basic Auth | Use the SDK, or send `x-client-id` / `x-client-secret` / `x-api-version` headers |
| Signature verification always fails | Using hex encoding, or hashing `rawBody` only | Switch to `base64`; include `x-webhook-timestamp` before `rawBody` in the HMAC input |
| Client shows "payment successful" but backend never fulfills | Relying on a JS-side callback like the old Razorpay `handler` | Call `PGFetchOrder` / `GET /orders/{id}` from the backend; only fulfill on `PAID` |
| `customer_id_missing` / `customer_phone_missing` | Razorpay treated these as optional `notes` | Add both as required fields in `customer_details` |
| `400 version_missing` | No `x-api-version` | Add `x-api-version: 2026-01-01` (SDK handles this automatically) |
| Refunds fail with "payment not found" | Calling refund by `payment_id` | Use the merchant's `order_id`: `POST /pg/orders/{order_id}/refunds` |
| Webhooks never arrive | Default firewall rules, or wrong events subscribed | Whitelist Cashfree IPs (see Step 6); re-check event subscriptions in Dashboard |
| UPI apps missing on iOS after mobile migration | `LSApplicationQueriesSchemes` not set | See `references/troubleshooting.md` |

For other debugging, use `references/troubleshooting.md`. After the mapping is done, read in order: `references/backend-sdks.md` (or `references/rest-api.md` for raw HTTP, e.g. a Ruby codebase), `references/webhooks.md`, `references/go-live.md`, `references/testing.md`, `references/troubleshooting.md`. Product areas: subscriptions use `references/subscriptions.md` plus the subscriptions section below; RazorpayX uses `../cashfree-payouts/references/payouts.md` plus the payouts section below; mobile SDKs (`react-native-razorpay`, Razorpay Android/iOS, Flutter) use `references/mobile.md` plus the mobile section below.

## Endpoint map

Razorpay base: `https://api.razorpay.com/v1/`. Razorpay uses HTTP Basic.

| Purpose | Razorpay | Cashfree |
|---|---|---|
| Create order | `POST /v1/orders` | `POST /pg/orders` |
| Fetch order | `GET /v1/orders/{id}` | `GET /pg/orders/{order_id}` |
| List payments on order | `GET /v1/orders/{id}/payments` | `GET /pg/orders/{order_id}/payments` |
| Fetch single payment | `GET /v1/payments/{pay_id}` | `GET /pg/orders/{order_id}/payments/{cf_payment_id}` (keyed by both order_id and cf_payment_id) |
| Capture manually | `POST /v1/payments/{pay_id}/capture` | `POST /pg/orders/{order_id}/authorization` (pre-auth flow only) |
| Refund | `POST /v1/payments/{pay_id}/refund` | `POST /pg/orders/{order_id}/refunds` |
| Fetch refund | `GET /v1/payments/{pay_id}/refunds/{rfnd_id}` or `GET /v1/refunds/{rfnd_id}` | `GET /pg/orders/{order_id}/refunds/{refund_id}` |
| List refunds | `GET /v1/refunds` | `GET /pg/orders/{order_id}/refunds` (scoped to one order) |
| Settlements | `GET /v1/settlements` | `GET /pg/settlements` |
| Payment Links / hosted | `POST /v1/payment_links` | `POST /pg/links` |
| Submit payment (S2S) | *(Razorpay S2S is restricted, most merchants use checkout only)* | `POST /pg/orders/sessions` (authenticated via `payment_session_id`) |
| Create plan (subscriptions) | `POST /v1/plans` | `POST /pg/plans` |
| Create subscription | `POST /v1/subscriptions` | `POST /pg/subscriptions` |

Cashfree API reference: [cashfree.com/docs/api-reference/payments](https://www.cashfree.com/docs/api-reference/payments/latest).

## Order creation: field diff

**Razorpay `POST /v1/orders`:**
```json
{
    "amount": 50000,
    "currency": "INR",
    "receipt": "rcpt_0001",
    "partial_payment": false,
    "notes": { "anything": "free-form" }
}
```

**Cashfree `POST /pg/orders`:**
```json
{
    "order_id": "rcpt_0001",
    "order_amount": 500.00,
    "order_currency": "INR",
    "customer_details": {
        "customer_id": "cust_42",
        "customer_phone": "9999999999",
        "customer_email": "c@example.com",
        "customer_name": "Jane Doe"
    },
    "order_meta": {
        "return_url": "https://app.example.com/return/{order_id}",
        "notify_url": "https://app.example.com/webhook",
        "payment_methods": "cc,dc,upi,nb"
    },
    "order_expiry_time": "2026-01-01T10:00:00+05:30",
    "order_note": "optional",
    "order_tags": { "anything": "free-form" }
}
```

| Razorpay field | Cashfree field | Notes |
|---|---|---|
| `amount` (int, paise) | `order_amount` (decimal, rupees) | Stop multiplying by 100. Cashfree max `order_amount` is 1,000,000 |
| `currency` | `order_currency` | Same 3-letter ISO codes |
| `receipt` | `order_id` | You must supply it; reuse the unique id used for Razorpay `receipt`. Max ~50 chars, alphanumeric + `-_` |
| `notes` | `order_tags` | Same free-form `string→string` map; Cashfree caps value size, keep them short |
| `partial_payment` | *(no direct equivalent)* | For partial payments, use Cashfree's Split/Easy-split, see `../cashfree-payouts/references/payouts.md` |
| `payment_capture` | *(auto-captures by default)* | For manual capture use the Pre-Auth flow below |
| *(none)* | `customer_details.customer_id` | Required. Use the merchant's user id |
| *(none)* | `customer_details.customer_phone` | Required. 10-digit Indian number (no `+91`) |
| *(none)* | `order_meta.return_url` | Redirect target after payment. Use the `{order_id}` placeholder for Cashfree to substitute |
| *(none)* | `order_meta.notify_url` | Per-order webhook override (optional if set in Dashboard) |
| *(none)* | `order_expiry_time` | ISO-8601. Razorpay has no order-level expiry |

Response diff:

| Razorpay response field | Cashfree response field |
|---|---|
| `id` (`order_XXX`) | `order_id` (what you sent) + `cf_order_id` (internal) |
| `status` (`created` / `attempted` / `paid`) | `order_status` (`ACTIVE` / `PAID` / `EXPIRED` / `TERMINATED`) |
| `amount` / `amount_paid` / `amount_due` | `order_amount` + polled payment records (Cashfree does not expose `amount_paid` directly, compute it from `GET /pg/orders/{id}/payments`) |
| *(none)* | `payment_session_id`, pass it to the client |
| `created_at` (Unix int) | `created_at` (ISO-8601 string) |

## Checkout JS: option by option

| | Script URL |
|---|---|
| Razorpay | `https://checkout.razorpay.com/v1/checkout.js` |
| Cashfree (v3, web) | `https://sdk.cashfree.com/js/v3/cashfree.js` |
| Cashfree Drop-in (v3) | `https://sdk.cashfree.com/js/v3/cashfree.js` (same bundle; different method call) |

| Razorpay option | Cashfree equivalent | Notes |
|---|---|---|
| `key` | *(nothing)* | No client-side API key. All auth is via `payment_session_id` |
| `amount`, `currency`, `order_id` | *(nothing, already in the session)* | Cashfree derives amount/currency/order from the `payment_session_id`. Never pass them client-side |
| `name`, `description`, `image` | Dashboard → Branding & Theme | Dashboard-driven, not per-checkout |
| `handler(response)` | `.checkout(...).then(result => ...)` + backend re-fetch | **Do not trust `result` for fulfillment.** Use `GET /pg/orders/{order_id}` |
| `prefill.name` / `.email` / `.contact` | `customer_details` at order creation (backend) | Cashfree prefills from the order's customer details |
| `notes` | `order_tags` on order creation | Backend-only |
| `theme.color` | Dashboard-configured brand color | Dashboard-driven |
| `modal.ondismiss` | `paymentCallback: { onPaymentCancel }` (Drop-in) or handle `result.error.code === "PAYMENT_CANCELLED"` | |
| `modal.escape`, `modal.backdropclose` | *(Cashfree modal fixed)* | Not configurable |
| `callback_url` + `redirect: true` | `redirectTarget: "_self"` + `return_url` on the order | `return_url` is set on the order, not the JS call |
| `rzp.on("payment.failed", fn)` | Check `result.error` in `.then(result)` | Failure surfaces in the promise resolution |
| `rzp.open()` | `cashfree.checkout({ paymentSessionId, redirectTarget })` | Single call; no separate `open()` |

Razorpay has one primary checkout mode (modal). Cashfree v3 has more:

| Cashfree mode | When to use | Razorpay analog |
|---|---|---|
| `redirectTarget: "_modal"` | Modal popup over your page | Razorpay modal (default) |
| `redirectTarget: "_self"` | Redirects to a Cashfree-hosted page, returns to `return_url` | Razorpay `redirect: true` + `callback_url` |
| Drop-in (`cashfree.create("paymentComponent")`) | Embed payment UI inside your own layout | No direct analog (closest: Razorpay custom integration) |
| Elements | Fully custom UI with Cashfree handling compliance | Razorpay S2S/custom flow |

Drop-in wiring: `references/web-checkout.md` and [Cashfree web docs](https://www.cashfree.com/docs/payments/online/web/checkout).

## Per-language backend rewrites

### Python (Flask / Django)

**Before:**
```python
import razorpay
client = razorpay.Client(auth=(os.environ["RAZORPAY_KEY_ID"], os.environ["RAZORPAY_KEY_SECRET"]))

order = client.order.create({
    "amount": amount_rupees * 100,
    "currency": "INR",
    "receipt": receipt_id,
    "notes": {"customer_id": customer_id},
})

# Verify callback
client.utility.verify_payment_signature({
    "razorpay_order_id": req.form["razorpay_order_id"],
    "razorpay_payment_id": req.form["razorpay_payment_id"],
    "razorpay_signature": req.form["razorpay_signature"],
})

# Refund
client.payment.refund(payment_id, {"amount": refund_rupees * 100})
```

**After (Python SDK v6+):**
```python
from cashfree_pg.api_client import Cashfree
from cashfree_pg.models.create_order_request import CreateOrderRequest
from cashfree_pg.models.customer_details import CustomerDetails
from cashfree_pg.models.order_meta import OrderMeta
from cashfree_pg.models.order_create_refund_request import OrderCreateRefundRequest

cf = Cashfree(
    XEnvironment=Cashfree.SANDBOX,  # or Cashfree.PRODUCTION
    XClientId=os.environ["CASHFREE_APP_ID"],
    XClientSecret=os.environ["CASHFREE_SECRET_KEY"],
)

order = cf.PGCreateOrder(CreateOrderRequest(
    order_id=receipt_id,
    order_amount=amount_rupees,              # rupees
    order_currency="INR",
    customer_details=CustomerDetails(
        customer_id=customer_id,
        customer_phone=customer_phone,        # required
    ),
    order_meta=OrderMeta(
        return_url=f"{APP_URL}/return/{receipt_id}",
        notify_url=f"{APP_URL}/webhook",
    ),
), None, None)
payment_session_id = order.data.payment_session_id

# Verify — re-fetch from backend
fetched = cf.PGFetchOrder(receipt_id, None, None)
if fetched.data.order_status == "PAID":
    fulfill(receipt_id)

# Refund
cf.PGOrderCreateRefund(receipt_id, OrderCreateRefundRequest(
    refund_id=f"refund_{int(time.time())}",
    refund_amount=refund_rupees,
    refund_note="Customer request",
), None, None)
```

### Java (Spring Boot)

| Razorpay | Cashfree |
|---|---|
| `new RazorpayClient(keyId, keySecret)` | `Cashfree cf = new Cashfree(Cashfree.SANDBOX, appId, secretKey, null, null, null);` |
| `razorpay.orders.create(new JSONObject(...))` | `cf.PGCreateOrder(createOrderRequest, null, null, null)` |
| `razorpay.payments.refund(id, json)` | `cf.PGOrderCreateRefund(orderId, orderCreateRefundRequest, null, null, null)` |
| `Utils.verifyPaymentSignature(attrs, secret)` | None. Call `cf.PGFetchOrder` and check `order_status == "PAID"` |
| `Utils.verifyWebhookSignature(body, sig, secret)` | `cf.PGVerifyWebhookSignature(signature, rawBody, timestamp)` |

Razorpay Java takes paise `int`; Cashfree Java takes rupees `Double`.

### Go (SDK v6+)

| Razorpay | Cashfree |
|---|---|
| `razorpay.NewClient(keyId, keySecret)` | `env := cashfreepg.SANDBOX`; `cashfree := cashfreepg.Cashfree{XEnvironment: &env, XClientId: &appId, XClientSecret: &secret}` |
| `client.Order.Create(data, nil)` | `cashfree.PGCreateOrder(&createOrderRequest, nil, nil, nil)` |
| `client.Payment.Refund(pid, amount, data, nil)` | `cashfree.PGOrderCreateRefund(orderId, &orderCreateRefundRequest, nil, nil, nil)` |
| hex HMAC verify | `cashfree.PGVerifyWebhookSignature(signature, rawBody, timestamp)`, returns `(*PGWebhookEvent, error)`; a non-nil error means mismatch |

### PHP

| Razorpay | Cashfree |
|---|---|
| `new Razorpay\Api\Api($keyId, $keySecret)` | `$cf = new \Cashfree\Cashfree(\Cashfree\Cashfree::$SANDBOX, $appId, $secret, "", "", "", true);` |
| `$api->order->create($data)` | `$cf->PGCreateOrder($createOrderRequest)` |
| `$api->utility->verifyPaymentSignature($attrs)` | `GET /pg/orders/{order_id}` re-fetch (no equivalent utility) |
| `$api->utility->verifyWebhookSignature($body, $sig, $secret)` | `$cf->PGVerifyWebhookSignature($signature, $rawBody, $timestamp)` |

### .NET (C#)

| Razorpay | Cashfree |
|---|---|
| `new RazorpayClient(keyId, keySecret)` | `var cf = new Cashfree(Cashfree.SANDBOX, appId, secret, null, null, null, null);` |
| `client.Order.Create(options)` | `cf.PGCreateOrder(createOrderRequest, null, null, null)` |
| `Utils.verifyPaymentSignature(attrs, secret)` | Re-fetch via `cf.PGFetchOrder` |

Older .NET Framework clients default to TLS 1.0 and Cashfree requires TLS 1.2. Set `ServicePointManager.SecurityProtocol |= SecurityProtocolType.Tls12;` at startup. See `references/backend-sdks.md`.

### Ruby

Cashfree has no official Ruby SDK (Razorpay does). Either use the S2S REST API directly with `Net::HTTP` or `Faraday` (see `references/rest-api.md`) and build HMAC-SHA256 (base64) with `OpenSSL::HMAC.digest`, or call the Node SDK from a sidecar in a polyglot stack.

Ruby webhook verification:
```ruby
require "openssl"; require "base64"
expected = Base64.strict_encode64(
  OpenSSL::HMAC.digest("sha256", ENV["CASHFREE_SECRET_KEY"], timestamp + raw_body)
)
Rack::Utils.secure_compare(expected, request.headers["x-webhook-signature"])
```

## Webhook payload shape diff

**Razorpay envelope:**
```json
{
    "entity": "event",
    "account_id": "acc_XXX",
    "event": "payment.captured",
    "contains": ["payment"],
    "payload": {
        "payment": { "entity": { "id": "pay_XXX", "amount": 50000, "status": "captured", "order_id": "order_XXX", ... } }
    },
    "created_at": 1700000000
}
```

**Cashfree envelope:**
```json
{
    "type": "PAYMENT_SUCCESS_WEBHOOK",
    "event_time": "2026-04-18T10:00:00+05:30",
    "data": {
        "order": {
            "order_id": "rcpt_0001",
            "order_amount": 500.00,
            "order_currency": "INR",
            "order_tags": { ... }
        },
        "payment": {
            "cf_payment_id": 12345,
            "payment_status": "SUCCESS",
            "payment_amount": 500.00,
            "payment_currency": "INR",
            "payment_method": { "upi": { "channel": "collect", "upi_id": "test@ybl" } },
            "payment_group": "upi",
            "bank_reference": "...",
            "payment_time": "2026-04-18T10:00:00+05:30"
        },
        "customer_details": { "customer_id": "cust_42", "customer_phone": "9999999999" },
        "payment_gateway_details": { "gateway_name": "...", "gateway_order_id": "...", "gateway_payment_id": "...", "gateway_status_code": null }
    }
}
```

| What you want | Razorpay path | Cashfree path |
|---|---|---|
| Event name | `event` | `type` |
| Top-level timestamp | `created_at` (unix int) | `event_time` (ISO string) |
| Order id (merchant's) | `payload.payment.entity.order_id` / `payload.order.entity.receipt` | `data.order.order_id` |
| Payment id (gateway's) | `payload.payment.entity.id` | `data.payment.cf_payment_id` |
| Amount (paid) | `payload.payment.entity.amount` (paise) | `data.payment.payment_amount` (rupees) |
| Payment status | `payload.payment.entity.status` | `data.payment.payment_status` |
| Method | `payload.payment.entity.method` | `data.payment.payment_group` (+ `data.payment.payment_method`) |
| Customer | `payload.payment.entity.email` / `.contact` | `data.customer_details.customer_email` / `.customer_phone` |
| Failure reason | `payload.payment.entity.error_code` / `.error_description` / `.error_source` | `data.error_details.error_code` / `.error_description` / `.error_reason` / `.error_source` |
| Refund (on refund events) | `payload.refund.entity.*` | `data.refund.*` |

Header diff:

| Purpose | Razorpay | Cashfree |
|---|---|---|
| Signature | `X-Razorpay-Signature` | `x-webhook-signature` |
| Timestamp | *(none, hash body only)* | `x-webhook-timestamp` (required in HMAC input) |
| Event dedupe id | `x-razorpay-event-id` | `x-idempotency-key` (available on versions ≥ 2025-01-01) |
| Version | *(none)* | `x-webhook-version` |

Complete payload per Cashfree event: `references/webhooks.md`.

## Auto-capture vs pre-authorization

Razorpay's legacy `payment_capture: 0` flag delayed capture so merchants could authorize, inspect, then capture. Cashfree's equivalent is Pre-Authorization, enabled through `order_meta.payment_methods` and a dedicated capture/void endpoint. Pre-auth is account-level: enable it in Dashboard → Settings → Payment Gateway.

Enabling pre-auth on order creation:
```json
{
    "order_id": "...",
    "order_amount": 500.00,
    "order_currency": "INR",
    "customer_details": { ... },
    "order_meta": {
        "payment_methods": "cc,dc"
    },
    "order_splits": [],
    "order_tags": { "preauth": "true" }
}
```

Capture or void the authorized payment:
```
POST /pg/orders/{order_id}/authorization
{
    "action": "CAPTURE",   // or "VOID"
    "amount": 500.00       // partial capture supported
}
```

| Razorpay | Cashfree |
|---|---|
| `payment.authorized` | `PAYMENT_SUCCESS_WEBHOOK` with `payment.payment_status: "SUCCESS"` and the order in pre-auth state; inspect via `GET /pg/orders/{id}/payments` |
| `POST /payments/{id}/capture` | `POST /pg/orders/{order_id}/authorization` with `action: "CAPTURE"` |
| Payment void (no explicit Razorpay API, uncaptured auths auto-void after 5 days) | `POST /pg/orders/{order_id}/authorization` with `action: "VOID"` |

More in `references/backend-sdks.md` (pre-auth section).

## Subscriptions mapping

| Concept | Razorpay | Cashfree |
|---|---|---|
| Pricing template | `Plan` (`POST /v1/plans`): `period` (`daily`/`weekly`/`monthly`/`yearly`), `interval`, `item.amount` (paise) | `Plan` (`POST /pg/plans`): `plan_id`, `plan_name`, `plan_type`, `plan_recurring_amount` (rupees), `plan_interval_type`, `plan_intervals`, `plan_max_cycles` |
| Subscription | `POST /v1/subscriptions` (`plan_id`, `total_count`, `customer_notify`) | `POST /pg/subscriptions` (`subscription_id`, `plan_id`, `customer_details`, `authorization_details`) |
| First-charge auth | Customer completes the first payment on Razorpay checkout; mandate auto-registered | Customer completes Authorization (₹0 or nominal) via `payment_session_id` on the subscription's `authorization_details` |
| Mandate types | UPI AutoPay / eMandate / card token | UPI AutoPay / eMandate / PhysicalMandate / card (token vault) |
| Status values | `created`, `authenticated`, `active`, `pending`, `halted`, `cancelled`, `completed`, `paused`, `expired` | `INITIALIZED`, `BANK_APPROVAL_PENDING`, `ACTIVE`, `ON_HOLD`, `CANCELLED`, `COMPLETED` |
| Recurring charge | Auto per plan schedule (Razorpay debits) | Auto per schedule, or merchant-initiated `POST /pg/subscriptions/{sub_id}/payments` |
| Pause / resume | `POST /v1/subscriptions/{id}/pause` / `/resume` | `PATCH /pg/subscriptions/{sub_id}` with `status: "ON_HOLD"` / `"ACTIVE"` |
| Cancel | `POST /v1/subscriptions/{id}/cancel` | `PATCH /pg/subscriptions/{sub_id}` with `status: "CANCELLED"` |
| Webhook events | `subscription.authenticated` / `.activated` / `.charged` / `.completed` / `.halted` / `.paused` / `.resumed` / `.cancelled` | `SUBSCRIPTION_PAYMENT_SUCCESS` / `SUBSCRIPTION_PAYMENT_FAILED` / `SUBSCRIPTION_STATUS_CHANGED` / `AUTHORIZATION_APPROVED` / `AUTHORIZATION_DECLINED` |

Full Cashfree subscription flow: `references/subscriptions.md`.

## Mobile SDK mapping

Register `setCallback` BEFORE `doPayment` and remove it on unmount (React Native). See `references/mobile.md` and `references/troubleshooting.md`.

### React Native

| Razorpay | Cashfree |
|---|---|
| `npm i react-native-razorpay` | `npm i react-native-cashfree-pg-sdk cashfree-pg-api-contract` |
| `RazorpayCheckout.open(options).then(data => ...)` | `CFPaymentGatewayService.doPayment(dropCheckoutPayment)` + `CFPaymentGatewayService.setCallback({ onVerify, onError })` |
| `options.key = keyId` | Nothing, pass `payment_session_id` in `session` |
| Response `{ razorpay_payment_id, razorpay_order_id, razorpay_signature }`, verify server-side | Callback gives `orderID`, then the backend calls `PGFetchOrder` |

### Android (native Kotlin/Java)

| Razorpay | Cashfree |
|---|---|
| `implementation 'com.razorpay:checkout:1.6.38'` | `implementation 'com.cashfree.pg:api:2.x.x'` + `implementation 'com.cashfree.pg:payment:2.x.x'` |
| `Checkout.preload(context)` | `CFPaymentGatewayService.getInstance()` |
| `co.open(activity, options)` | `CFPaymentGatewayService.getInstance().doPayment(activity, cfDropCheckoutPayment)` |
| `PaymentResultListener.onPaymentSuccess(paymentId)` | `CFCheckoutResponseCallback.onPaymentVerify(orderId)` |

### iOS (Swift/Obj-C)

| Razorpay | Cashfree |
|---|---|
| `pod 'razorpay-pod'` | `pod 'CashfreePG'` |
| `Razorpay.initWithKey(_:andDelegate:)` | `CFPaymentGatewayService.getInstance()` |
| Pass `order_id` + `key` in options | Pass `payment_session_id` in `CFDropCheckoutPayment` |
| `RazorpayPaymentCompletionProtocolWithData` | `CFResponseDelegate` |

On iOS, add `LSApplicationQueriesSchemes` entries for UPI apps in `info.plist` (see `references/troubleshooting.md`).

### Flutter

| Razorpay | Cashfree |
|---|---|
| `razorpay_flutter: ^x.y.z` | `flutter_cashfree_pg_sdk: ^x.y.z` |
| `Razorpay()` + `razorpay.on(Razorpay.EVENT_PAYMENT_SUCCESS, handler)` | `CFPaymentGatewayService()` + `cfPaymentGatewayService.setCallback(onVerify, onError)` |
| `razorpay.open(options)` | `cfPaymentGatewayService.doPayment(cfDropCheckoutPayment)` |

### Cordova / Capacitor / Ionic

| Razorpay | Cashfree |
|---|---|
| `cordova-plugin-razorpaycheckout` | `cordova-plugin-cashfree-pg` (Cordova) or `capacitor-plugin-cashfree-pg` (Capacitor 7+, see `references/troubleshooting.md`) |

`CFSession` vs `CFDropCheckoutPayment` vs `CFPaymentComponentBuilder`: see `references/mobile.md`.

## RazorpayX payouts to Cashfree Payouts

| Concept | RazorpayX | Cashfree Payouts |
|---|---|---|
| Recipient | `Contact` + `Fund Account` (2-object split) | `Beneficiary` (single object) |
| Create recipient | `POST /v1/contacts` then `POST /v1/fund_accounts` | `POST /payout/beneficiary` |
| Initiate transfer | `POST /v1/payouts`: `fund_account_id`, `amount` (paise), `currency`, `mode` (`IMPS`/`NEFT`/`RTGS`/`UPI`/`card`), `purpose` | `POST /payout/transfers`: `transfer_id`, `transfer_amount` (rupees), `transfer_mode`, `beneficiary_details.beneficiary_id` |
| Auth | Key_id / key_secret (same Razorpay API auth) | V2: `x-client-id` + `x-client-secret` headers (like PG). V1 legacy: RSA-signed token (`POST /payout/v1/authorize`) with 10-min expiry |
| IP whitelisting | Optional | Required per account; must be a static IP, see `references/troubleshooting.md` |
| Transfer status | `pending`, `queued`, `initiated`, `processed`, `reversed`, `rejected`, `failed` | `PENDING`, `APPROVED`, `REJECTED`, `SUCCESS`, `FAILED`, `REVERSED` |
| Webhook events | `payout.processed`, `payout.reversed`, `payout.failed`, etc. | `TRANSFER_SUCCESS`, `TRANSFER_FAILED`, `TRANSFER_REVERSED`, etc. |

Prefer Cashfree Payouts V2 (`/payout/*`) unless a legacy V1 integration exists. Full mapping and the 2FA signature flow: `../cashfree-payouts/references/payouts.md`.

## Error code translation

Razorpay errors nest `error.code` / `.description` / `.source` / `.step` / `.reason`. Cashfree errors use `message` / `code` / `type`.

| Razorpay shape | Cashfree shape |
|---|---|
| `{ "error": { "code": "BAD_REQUEST_ERROR", "description": "...", "source": "customer", "step": "payment_authentication", "reason": "payment_failed" } }` | `{ "message": "...", "code": "...", "type": "invalid_request_error" \| "authentication_error" \| "rate_limit_error" \| "api_error" }` |

| Razorpay code/reason | Cashfree analog |
|---|---|
| `BAD_REQUEST_ERROR` + field-specific reason | `invalid_request_error` (4xx with `code` like `order_amount_invalid`, `customer_id_missing`) |
| `GATEWAY_ERROR` with `source: gateway` | `502 bank_processing_failure` (retry / try another method) |
| `SERVER_ERROR` | `500 internal_server_error` |
| `authentication` failures | `401 authentication_error` |
| Rate-limit (non-standard on Razorpay) | `429 rate_limit_error` |

Payment-level failures (what to show the user):

| Razorpay payment failure reason | Cashfree `payment_status` + `error_details.error_reason` |
|---|---|
| `payment_failed` / `gateway_error` | `FAILED` + `gateway_error` |
| `authentication_failed` | `FAILED` + `authentication_failed` |
| `insufficient_funds` | `FAILED` + `insufficient_funds` |
| User abandoned | `USER_DROPPED` |

Full per-product error table: `references/troubleshooting.md` (rate limits) and `references/rest-api.md` (error codes).

## Links

Cashfree:
- [Cashfree Dev Studio](https://www.cashfree.com/devstudio)
- [Merchant Dashboard](https://merchant.cashfree.com)
- [Create Order API](https://www.cashfree.com/docs/api-reference/payments/latest/orders/create-order)
- [Fetch Order API](https://www.cashfree.com/docs/api-reference/payments/latest/orders/fetch-order)
- [Refund API](https://www.cashfree.com/docs/api-reference/payments/latest/refunds/create-refund)
- [Pre-Authorization](https://www.cashfree.com/docs/api-reference/payments/latest/preauthorization/preauthorization)
- [Subscriptions](https://www.cashfree.com/docs/api-reference/payments/subs/latest)
- [Payouts](https://www.cashfree.com/docs/api-reference/payouts/latest)
- [Webhook Signature Verification](https://www.cashfree.com/docs/payments/online/webhooks/signature-verification)
- [Webhook payload schemas](https://www.cashfree.com/docs/payments/online/webhooks/payloads)
- [Cashfree JS SDK (v3)](https://www.cashfree.com/docs/payments/online/web/checkout)
- [Cashfree GitHub SDKs](https://github.com/cashfree/)

Razorpay:
- [Orders API](https://razorpay.com/docs/api/orders/)
- [Payments API](https://razorpay.com/docs/api/payments/)
- [Refunds API](https://razorpay.com/docs/api/refunds/)
- [Checkout JS](https://razorpay.com/docs/payments/payment-gateway/web-integration/standard/)
- [Webhooks](https://razorpay.com/docs/webhooks/)
- [Subscriptions](https://razorpay.com/docs/api/payments/subscriptions/)
- [RazorpayX Payouts](https://razorpay.com/docs/x/apis/)
