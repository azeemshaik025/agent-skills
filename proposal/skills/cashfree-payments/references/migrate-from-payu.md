# Migrating from PayU to Cashfree Payments

Maps an existing PayU (PayUBiz / PayUMoney) integration to Cashfree: concepts, workflow, code rewrites, hash vs header auth, endpoints, fields, Bolt checkout, command API, webhooks, SI to Subscriptions, mobile and status/error codes.

Scope: the codebase already uses PayU (posts a form to `secure.payu.in/_payment` / `test.payu.in/_payment`, computes a `SHA-512` request hash from `key|txnid|amount|productinfo|firstname|email|...|SALT`, verifies a reverse hash on `surl`/`furl`, calls the `merchant/postservice` command API with `verify_payment` / `cancel_refund_transaction`, loads PayU Bolt `bolt.min.js`, or uses the PayU CheckoutPro mobile SDK) and the goal is to swap the provider while keeping the user-facing flow. With no existing PayU code, start from `references/getting-started.md`. For PayU Payments / Payouts disbursals only, go to `../cashfree-payouts/references/payouts.md`.

- PayU IDs do not carry over. `mihpayid` and PayU's internal references have no Cashfree equivalent. New orders get fresh `order_id` / `cf_payment_id` values. Your merchant `txnid` can be reused as Cashfree's `order_id` (both are merchant-generated). Historical transactions stay in PayU; only new traffic moves.
- No data migration (payments, refunds, settlement reports, saved cards / tokens). Saved instruments held by PayU are not portable; rebuild saved-card flows with Token Vault (`references/token-vault.md`). Run a parallel-reporting period and pull both PayU and Cashfree reports during cutover.

## Five gotchas

PayU's hash-based security model is fundamentally different from Cashfree's.

| # | Gotcha | PayU | Cashfree |
|---|---|---|---|
| 1 | API auth | No headers. Every request carries a `SHA-512` hash built from `key` + secret `salt`. The salt never leaves your server | Three headers: `x-client-id`, `x-client-secret`, `x-api-version: 2026-01-01`. No request hash: the secret is sent (server-to-server only) in a header |
| 2 | Amount unit | Rupees (decimal/string). `₹500` = `"500.00"` | Rupees (decimal). `₹500` = `order_amount: 500.00`. No unit change, just drop the string-quoting and send a number |
| 3 | Checkout handoff | Server computes the `hash` and posts a form (`key`, `txnid`, `amount`, `hash`, `surl`, `furl`, ...) to `_payment`, or hands the same fields + hash to Bolt | Server gets a short-lived `payment_session_id`. No key/salt/hash on the client. The client passes only the session id to Cashfree.js / Drop-in |
| 4 | Success verification | Verify the reverse hash PayU posts to `surl`, then optionally call `verify_payment`. Trust is anchored on the hash | Verified by the backend via `GET /pg/orders/{order_id}` (`PGFetchOrder`). There is no client-side success hash: re-fetch and check `order_status === "PAID"` |
| 5 | Refund target | `cancel_refund_transaction` command, keyed by PayU's `mihpayid`, with a merchant `token` (≤23 chars) and amount | `POST /pg/orders/{order_id}/refunds`, keyed by your `order_id`, amount in rupees, needs a merchant-generated `refund_id` |

### Object and identifier map

| Concept | PayU | Cashfree |
|---|---|---|
| Merchant transaction id | `txnid` (you generate it) | `order_id` (you generate it, reuse the same value) |
| Gateway payment id | `mihpayid` (PayU's id) | `cf_payment_id` (Cashfree's id) |
| Bank reference | `bank_ref_num` | `bank_reference` |
| Refund id | merchant `token` (var2, ≤23 chars) + PayU `request_id` | your merchant-provided `refund_id` |
| Short-lived checkout token | *(none, server posts `key`+`hash`+fields)* | `payment_session_id` |
| Public-safe key | `key` (sent to client, but useless without the server-side hash) | None. Only `payment_session_id` goes to the client |
| Server secret | `salt` (used only to build/verify hashes; never sent) | `x-client-secret` (sent in a header on server-to-server calls) |
| Webhook secret | the same `salt` (webhook hash uses it) | same as `x-client-secret` |

### Credential and URL map

| | PayU | Cashfree |
|---|---|---|
| Sandbox/Test base URL | `https://test.payu.in` (`/_payment`, `/merchant/postservice`) | `https://sandbox.cashfree.com/pg` |
| Production base URL | `https://secure.payu.in` (`/_payment`); `https://info.payu.in/merchant/postservice.php` (commands) | `https://api.cashfree.com/pg` |
| Dashboard | `onboarding.payu.in` | `merchant.cashfree.com` |
| Get credentials | Dashboard → Test Mode → Developer → API Keys (`key` + `Salt`) | Developers → API Keys (`App ID` + `Secret Key`) |
| Environment switch | Change base URL + `key`/`salt` | Change both keys and base URL |

All Cashfree calls need the headers `x-client-id`, `x-client-secret`, `x-api-version: 2026-01-01` and `Content-Type: application/json`. PayU calls carry a `hash` field instead of auth headers.

### Status value map

| Concept | PayU values | Cashfree equivalent |
|---|---|---|
| Payment outcome (callback `status`) | `success` / `failure` / `pending` | `PAID` (order) + `SUCCESS` (payment) / `FAILED` or `USER_DROPPED` / `PENDING` |
| Granular state (`unmappedstatus`) | `captured`, `auth`, `failed`, `userCancelled`, ... | `SUCCESS`, pre-auth state, `FAILED`, `USER_DROPPED` |
| Refund status | `success` (PayU `error_code` 102 = success), `pending`, `failure` | `SUCCESS`, `PENDING`, `FAILED` |

PayU tells merchants to treat `pending` as a non-success (failed) transaction at callback time, and to trust `status` only after verifying the hash. Cashfree splits this: `order_status` (`ACTIVE` / `PAID` / `EXPIRED` / `TERMINATED`) plus a separate `payment_status` (`SUCCESS` / `FAILED` / `PENDING` / `USER_DROPPED`). **Do not string-replace `success` with `PAID`.** Re-model the state machine: fulfil only on `order_status === "PAID"`, and treat Cashfree `PENDING` as "keep waiting / poll", not as a hard failure.

Cashfree auto-captures by default, matching PayU's default `captured` behaviour. PayU pre-authorization (auth-then-capture) maps to Cashfree Pre-Authorization (`order_meta` config + `/authorization` endpoint); see the pre-authorization section.

## Security rules

1. **NEVER send `x-client-secret` to the client.** With PayU the browser saw `key` + a precomputed `hash`; with Cashfree the client gets only the `payment_session_id`. The secret stays on the server, in headers, on server-to-server calls.
2. **NEVER trust a client-side success signal.** PayU anchored trust on the reverse hash; Cashfree's equivalent is the backend re-fetch (`PGFetchOrder` / `GET /pg/orders/{order_id}`). Fulfil only when `order_status === "PAID"`, not on `BOLT.response.txnStatus`, not on `result` from `.checkout()`.
3. Webhook = HMAC-SHA256, base64, over `timestamp + rawBody`. Not plain `SHA-512`, not hex, not over the field list. Use the raw request body and prepend `x-webhook-timestamp`. Forgetting the timestamp is the most common signature bug for PayU migrants.
4. Re-model `pending`. PayU said to treat `pending` as failed at callback time. Cashfree `PENDING` means "not terminal yet, keep polling / wait for the webhook". Do not auto-fail Cashfree `PENDING` payments.
5. Handlers must be idempotent: replayed webhooks must not fulfil an order twice.

## Migration workflow

Follow the seven steps in order. Do not skip the parallel run: it catches hash, webhook and state-machine bugs before production traffic.

### Step 1: inventory the PayU surface

Grep the codebase and list:

1. Every place the request hash is built: `sha512(...)` / `hash_hmac` / `crypto.createHash("sha512")` over `key|txnid|amount|productinfo|firstname|email|udf1|...|SALT`. Each is a future bug surface.
2. Every form post / redirect to `secure.payu.in/_payment` or `test.payu.in/_payment`, and every `bolt.launch(...)` / Bolt `bolt.min.js` load.
3. Every `surl` / `furl` handler that reads PayU's POST-back (`status`, `mihpayid`, `txnid`, `hash`) and verifies the reverse hash.
4. Every call to the command API `merchant/postservice`: `verify_payment`, `get_Transaction_Details`, `cancel_refund_transaction`, `check_action_status`, SI commands (`si_transaction`, `pre_debit_SI`, `mandate_revoke`, `upi_mandate_*`).
5. Every webhook / S2S handler that verifies a PayU hash.
6. All env vars: `PAYU_MERCHANT_KEY`, `PAYU_MERCHANT_SALT` (and any `PAYU_*` URL/config).
7. Any SI / recurring request (`si=1`, `si_details` JSON, `api_version=7`) and any saved-card / token logic.

This list is the migration checklist.

### Step 2: get Cashfree credentials and configure env

- Sign in at [merchant.cashfree.com](https://merchant.cashfree.com).
- Developers → API Keys → copy the Test `App ID` + `Secret Key` first. Production keys come after KYC.
- Replace env vars:

    | PayU var | → | Cashfree var |
    |---|---|---|
    | `PAYU_MERCHANT_KEY` | → | `CASHFREE_APP_ID` |
    | `PAYU_MERCHANT_SALT` | → | `CASHFREE_SECRET_KEY` (used for both API auth and webhook verification) |

  Keep the PayU vars until cutover so both can run during testing.

- Set `CASHFREE_ENV=SANDBOX` (later `PRODUCTION`). Derive the base URL from it; never hardcode it.

### Step 3: swap the SDK

PayU's official backend SDKs live under the `payu-india` GitHub org and are not consistently published to language registries; many merchants hand-roll the hash + HTTP. Prefer Cashfree's SDKs.

| PayU package / approach | → | Cashfree package |
|---|---|---|
| `payu-india/payu-sdk-node` or hand-rolled hash + `_payment` post | → | `cashfree-pg` (npm) |
| `payu-india/web-sdk-python` or hand-rolled | → | `cashfree-pg` (PyPI) |
| `in.payu:payu-sdk` (Maven) or hand-rolled | → | `com.cashfree.pg.java:cashfree_pg` |
| `payu-india/web-sdk-go` or hand-rolled | → | `github.com/cashfree/cashfree-pg/v6` |
| `payu-india/payubiz_php7` sample or hand-rolled | → | `cashfree/cashfree-pg` (Composer) |
| Hand-rolled .NET (no official PayU SDK) | → | `cashfree_pg` (NuGet) |

The whole hash-generation helper goes away. Cashfree authenticates with headers (the SDK sets them); there is no per-request SHA-512 on the order-create path.

### Step 4: rewrite the backend (create order, verify, refund)

Node.js (Express) example.

**Before (PayU, hand-rolled hash + form post):**
```javascript
import crypto from "crypto";

const PAYU_BASE =
    process.env.PAYU_ENV === "PRODUCTION"
        ? "https://secure.payu.in"
        : "https://test.payu.in";

app.post("/create-order", (req, res) => {
    const txnid = req.body.receiptId;            // you generate it
    const amount = req.body.amountRupees.toFixed(2); // rupees as string
    const { productinfo, firstname, email } = req.body;

    // PayU request hash: key|txnid|amount|productinfo|firstname|email|udf1..udf5||||||SALT
    const hashString =
        `${process.env.PAYU_MERCHANT_KEY}|${txnid}|${amount}|${productinfo}|${firstname}|${email}|||||||||||${process.env.PAYU_MERCHANT_SALT}`;
    const hash = crypto.createHash("sha512").update(hashString).digest("hex");

    // Render an auto-submitting form to PayU's _payment (or hand these to Bolt)
    res.json({
        action: `${PAYU_BASE}/_payment`,
        fields: {
            key: process.env.PAYU_MERCHANT_KEY,
            txnid, amount, productinfo, firstname, email,
            phone: req.body.phone,
            surl: `${process.env.APP_URL}/payu/success`,
            furl: `${process.env.APP_URL}/payu/failure`,
            hash,
        },
    });
});

// surl handler — verify the REVERSE hash, then trust status
app.post("/payu/success", (req, res) => {
    const p = req.body; // status, mihpayid, txnid, amount, hash, ...
    const reverse =
        `${process.env.PAYU_MERCHANT_SALT}|${p.status}|||||||||||${p.email}|${p.firstname}|${p.productinfo}|${p.amount}|${p.txnid}|${process.env.PAYU_MERCHANT_KEY}`;
    const expected = crypto.createHash("sha512").update(reverse).digest("hex");
    if (expected !== p.hash) return res.status(400).send("bad hash");
    if (p.status === "success") fulfillOrder(p.txnid);
    res.redirect("/order/" + p.txnid);
});

// Refund — command API, keyed by mihpayid
const cmd = "cancel_refund_transaction";
const refundHash = crypto.createHash("sha512")
    .update(`${process.env.PAYU_MERCHANT_KEY}|${cmd}|${mihpayid}|${process.env.PAYU_MERCHANT_SALT}`)
    .digest("hex");
await postForm(`${PAYU_BASE}/merchant/postservice?form=2`, {
    key: process.env.PAYU_MERCHANT_KEY, command: cmd, hash: refundHash,
    var1: mihpayid, var2: `rfnd_${Date.now()}`.slice(0, 23), var3: refundAmount,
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
    const orderId = req.body.receiptId; // reuse your PayU txnid scheme — Cashfree echoes it back
    const response = await cashfree.PGCreateOrder({
        order_id: orderId,
        order_amount: req.body.amountRupees,   // RUPEES, decimal number — no .toFixed string, no hash
        order_currency: "INR",
        customer_details: {
            customer_id: req.body.customerId,           // required
            customer_phone: req.body.phone,             // required, 10-digit
            customer_email: req.body.email,
            customer_name: req.body.firstname,
        },
        order_meta: {
            return_url: `${process.env.APP_URL}/return/${orderId}`, // replaces surl/furl (one URL)
            notify_url: `${process.env.APP_URL}/webhook`,
        },
        order_note: req.body.productinfo,
    });
    // Ship the SHORT-LIVED session token to the client — NOT key/salt/hash.
    res.json({
        orderId,
        paymentSessionId: response.data.payment_session_id,
    });
});

// Verify — do NOT verify a client-side hash. Re-fetch order status from the backend.
app.get("/verify/:orderId", async (req, res) => {
    const order = await cashfree.PGFetchOrder(req.params.orderId);
    if (order.data.order_status === "PAID") {
        fulfillOrder(req.params.orderId);
        return res.json({ status: "PAID" });
    }
    res.json({ status: order.data.order_status }); // ACTIVE / EXPIRED / TERMINATED
});

// Refund — keyed by order_id, not mihpayid; no command/hash
await cashfree.PGOrderCreateRefund(orderId, {
    refund_id: `refund_${Date.now()}`, // you generate it
    refund_amount: refundAmountRupees, // RUPEES
    refund_note: "Customer request",
});
```

Key rewrites:
- Delete the hash helpers: request hash, reverse hash and the `key|command|var1|salt` command hash. Auth is header-based via the SDK; no SHA-512 on order create, verify or refund.
- Replace the `surl` + `furl` pair with a single `order_meta.return_url`. Cashfree returns there for both success and failure; re-fetch to learn the outcome. Set `notify_url` for the webhook.
- Replace the reverse-hash `/payu/success` check with a backend re-fetch (`PGFetchOrder` / `GET /pg/orders/{order_id}`). Fulfil only on `order_status === "PAID"`.
- Send `customer_id` and `customer_phone` on order creation. Both are required; PayU only required `firstname`/`email`/`phone` loosely.
- Reuse your `txnid` as `order_id` if its format fits (alphanumeric + `-_`, ≤50 chars). Generate your own `refund_id`; PayU's `mihpayid`/`token` model goes away.

### Step 5: replace the checkout (form post / Bolt)

PayU either auto-submits a form to `_payment` (full redirect) or opens the Bolt modal with `key`+`hash`+fields. Cashfree uses `payment_session_id` via Cashfree.js or Drop-in. No key/salt/hash goes to the browser.

**Before (PayU Bolt):**
```html
<script src="https://jssdk.payu.in/bolt/bolt.min.js"></script>
<script>
// fields + hash come from /create-order (hash computed server-side)
bolt.launch({
    key, txnid, amount, productinfo, firstname, email, phone,
    surl, furl, hash,
    udf1: "", udf2: "", udf3: "", udf4: "", udf5: "",
}, {
    responseHandler: function (BOLT) {
        // BOLT.response.txnStatus -> "SUCCESS" | "FAILED" | "CANCEL"
        fetch("/payu/verify?txnid=" + txnid);
    },
    catchException: function (BOLT) { console.error(BOLT.message); },
});
</script>
```

**After (Cashfree.js / Drop-in):**
```html
<script src="https://sdk.cashfree.com/js/v3/cashfree.js"></script>
<script>
const cashfree = Cashfree({ mode: "sandbox" }); // or "production"
cashfree
    .checkout({
        paymentSessionId: paymentSessionId,   // from /create-order — that's all the client needs
        redirectTarget: "_self",              // redirects to return_url on completion
    })
    .then(async (result) => {
        if (result.error) return console.error(result.error);
        // The backend MUST re-fetch order status — don't trust `result` (or any client signal) alone.
        const r = await fetch(`/verify/${orderId}`).then((r) => r.json());
        if (r.status === "PAID") /* show success */;
    });
</script>
```

### Step 6: rewrite webhooks

PayU's webhook/S2S callback is `application/x-www-form-urlencoded` and is authenticated by recomputing the SHA-512 reverse hash over the posted fields. Cashfree uses an HMAC signature header over `timestamp + rawBody`.

**Before (PayU S2S, hash verify):**
```javascript
app.post("/payu/webhook", express.urlencoded({ extended: true }), (req, res) => {
    const p = req.body; // status, mihpayid, txnid, amount, hash, ...
    const reverse =
        `${process.env.PAYU_MERCHANT_SALT}|${p.status}|||||||||||${p.email}|${p.firstname}|${p.productinfo}|${p.amount}|${p.txnid}|${process.env.PAYU_MERCHANT_KEY}`;
    const expected = crypto.createHash("sha512").update(reverse).digest("hex");
    if (expected !== p.hash) return res.sendStatus(400);
    if (p.status === "success") handleSuccess(p);
    else handleFailure(p); // failure OR pending -> non-success
    res.sendStatus(200);
});
```

**After (Cashfree):**
```javascript
app.post("/webhook",
    express.raw({ type: "application/json" }),   // RAW body, not urlencoded
    (req, res) => {
        const timestamp = req.headers["x-webhook-timestamp"];
        const signature = req.headers["x-webhook-signature"];
        const expected = crypto
            .createHmac("sha256", process.env.CASHFREE_SECRET_KEY) // HMAC-SHA256, not plain SHA-512
            .update(timestamp + req.body.toString())               // timestamp + raw body
            .digest("base64");                                     // BASE64, not hex
        if (expected !== signature) return res.sendStatus(400);

        const event = JSON.parse(req.body.toString());
        switch (event.type) {
            case "PAYMENT_SUCCESS_WEBHOOK":       handleSuccess(event.data);    break;
            case "PAYMENT_FAILED_WEBHOOK":        handleFailure(event.data);    break;
            case "PAYMENT_USER_DROPPED_WEBHOOK":  handleDropped(event.data);    break;
            case "REFUND_STATUS_WEBHOOK":         handleRefund(event.data);     break;
            case "SETTLEMENT_SUCCESS":            handleSettlement(event.data); break;
            // other settlement events: SETTLEMENT_INITIATED / SETTLEMENT_FAILED / SETTLEMENT_REVERSED
        }
        res.sendStatus(200); // always 200, always quickly; process async if slow
    });
```

Three things change at once, and this is the main source of post-migration webhook bugs: the algorithm (`SHA-512 hash` → `HMAC-SHA256`), the input (`fields` → `timestamp + rawBody`) and the encoding (`hex` → `base64`). A PayU verifier with the secret swapped always fails against Cashfree.

Event-name map:

| PayU signal | → | Cashfree event |
|---|---|---|
| callback `status = success` | → | `PAYMENT_SUCCESS_WEBHOOK` |
| callback `status = failure` | → | `PAYMENT_FAILED_WEBHOOK` |
| `unmappedstatus = userCancelled` / abandonment | → | `PAYMENT_USER_DROPPED_WEBHOOK` |
| refund S2S / `cancel_refund_transaction` result | → | `REFUND_STATUS_WEBHOOK` (check `data.refund.refund_status`) |
| settlement report | → | `SETTLEMENT_SUCCESS` (also `SETTLEMENT_INITIATED` / `SETTLEMENT_FAILED` / `SETTLEMENT_REVERSED`) |
| dispute / chargeback notification | → | `DISPUTE_*` events (see `references/disputes.md`) |
| SI / mandate events | → | See `references/subscriptions.md` (different event names) |

Configure webhooks in Cashfree Dashboard → Developers → Webhooks, one endpoint per environment, subscribed to the events above. Whitelist Cashfree's IPs so your firewall does not drop calls:

| Environment | IPs |
|---|---|
| Sandbox | `52.66.25.127`, `15.206.45.168` |
| Production | `52.66.101.190`, `3.109.102.144`, `18.60.134.245`, `18.60.183.142` |

### Step 7: parallel-run, then cut over

Do not move 100% of traffic on day 1.

1. Dual-deploy in sandbox. Keep both integrations wired and pick the provider with a feature flag (`PAYMENT_PROVIDER=payu|cashfree`). Run Cashfree end to end with test cards/VPAs (see `references/rest-api.md`).
2. Smoke-test webhook delivery in Cashfree Dashboard → Developers → Webhooks → Logs tab. Replay a successful order to prove the handler is idempotent.
3. Shadow in production. Move 5-10% of traffic to Cashfree via the flag. Watch both dashboards for conversion and failure parity, and re-confirm the `pending`/`PENDING` state machine, since PayU and Cashfree treat it differently.
4. Ramp to 100% once parity holds. Leave the PayU path dormant for 30 days to handle delayed webhooks (refunds, settlements, disputes) on pre-cutover transactions.
5. Decommission: remove the PayU SDK, env vars, hash helpers and endpoints. Archive PayU dashboard settlements and reconcile.

Run the go-live checklist in `references/go-live.md` (domain whitelisting, `x-api-version` pinning, TLS 1.2, production integrity checks on Android) before Step 4.

## Quick diagnostic

| Symptom | Likely cause | Fix |
|---|---|---|
| `401 authentication_error` | Still building a SHA-512 hash / posting `key`+`salt` | Use the SDK, or send `x-client-id` / `x-client-secret` / `x-api-version` headers. Delete the hash code |
| Order create rejected on amount | Passing `"500.00"` string or multiplying anything | Send `order_amount: 500.00` as a number; PayU and Cashfree are both rupees, so no `*100` |
| Webhook signature always fails | Reusing PayU's SHA-512/hex/field-list hash | Switch to `HMAC-SHA256` → `base64` over `x-webhook-timestamp + rawBody` with `CASHFREE_SECRET_KEY` |
| Client shows "successful" but backend never fulfils | Trusting `BOLT.response` / `.checkout()` result like the old reverse-hash trust | Call `PGFetchOrder` / `GET /orders/{id}` from the backend; only fulfil on `PAID` |
| `customer_id_missing` / `customer_phone_missing` | PayU treated customer fields loosely | Add both as required fields in `customer_details` |
| `400 version_missing` | No `x-api-version` | Add `x-api-version: 2026-01-01` (SDK handles this automatically) |
| Refunds fail with "not found" | Calling refund by `mihpayid` / `token` | Use your merchant `order_id`: `POST /pg/orders/{order_id}/refunds` with a fresh `refund_id` |
| Payments stuck "failed" that PayU would have shown processing | Auto-failing Cashfree `PENDING` (PayU treated pending as failed) | Treat `PENDING` as non-terminal; poll `PGFetchOrder` / wait for webhook |
| Two `return_url`s needed | Looking for the `surl`/`furl` split | Cashfree has one `return_url`; the backend re-fetch decides success vs failure |
| Webhooks never arrive | Firewall rules, or expecting urlencoded | Whitelist Cashfree IPs (Step 6); parse raw JSON, not form-urlencoded |
| Frontend can't open checkout | Code still passes `key`+`hash` | Pass `payment_session_id` instead |
| Saved cards gone | PayU-managed instruments aren't portable | Rebuild with Token Vault |

For other debugging, use `references/troubleshooting.md`. After the mapping is done, read in order: `references/backend-sdks.md` (or `references/rest-api.md` for raw HTTP), `references/webhooks.md`, `references/web-checkout.md` or `references/mobile.md` (Bolt → Cashfree.js, CheckoutPro → Cashfree mobile SDK), `references/go-live.md`, `references/testing.md`, `references/troubleshooting.md`. Product areas: SI / recurring uses `references/subscriptions.md` plus the SI section below; saved cards use `references/token-vault.md` (instruments are not portable); mobile SDKs (PayU CheckoutPro Android/iOS/RN/Flutter) use `references/mobile.md` plus the mobile section below; PayU Payment Links use `references/payment-links.md`.

## Endpoint map

PayU has two surfaces: payment/redirect (`secure.payu.in` / `test.payu.in`) and the command (postservice) surface for verification and refunds (`info.payu.in` / `test.payu.in`). Cashfree has a single REST base.

| Purpose | PayU | Cashfree |
|---|---|---|
| Start a payment | `POST https://secure.payu.in/_payment` (form) | `POST /pg/orders` then client checkout with `payment_session_id` |
| Verify / fetch a transaction | `POST .../merchant/postservice?form=2` `command=verify_payment`, `var1=txnid` | `GET /pg/orders/{order_id}` |
| Transaction details (date range) | `command=get_Transaction_Details`, `var1=from`, `var2=to` | `GET /pg/orders/{order_id}/payments` (per-order; no native date-range list) |
| Refund | `command=cancel_refund_transaction`, `var1=mihpayid` | `POST /pg/orders/{order_id}/refunds` |
| Refund status (by PayU id) | `command=check_action_status`, `var1=mihpayid` | `GET /pg/orders/{order_id}/refunds/{refund_id}` |
| Refund status (by request id) | `command=check_action_status_txnid`, `var1=request_id` | `GET /pg/orders/{order_id}/refunds/{refund_id}` |
| List refunds | *(per-txn via status commands)* | `GET /pg/orders/{order_id}/refunds` (scoped to one order) |
| Settlements | *(dashboard / settlement report API)* | `GET /pg/settlements` |
| Payment Links / hosted | `POST https://oneapi.payu.in/payment-links` (Bearer token) | `POST /pg/links` |
| Recurring debit (SI) | `command=si_transaction` (+ `pre_debit_SI`) | `POST /pg/subscriptions/{sub_id}/payments` |
| Create subscription/mandate | `_payment` with `si=1` + `si_details` | `POST /pg/subscriptions` |

Cashfree API reference: [cashfree.com/docs/api-reference/payments](https://www.cashfree.com/docs/api-reference/payments/latest).

## Hash auth (PayU) to header auth (Cashfree)

This is the biggest conceptual change.

PayU has no auth headers. Integrity and authenticity come from a `SHA-512` hash built from your `key`, the request fields and a secret `salt`. The salt never leaves your server.

Request hash (payment / Bolt):
```
sha512(key|txnid|amount|productinfo|firstname|email|udf1|udf2|udf3|udf4|udf5||||||SALT)
```
There are six empty pipes (`||||||`) between `udf5` and `SALT`. With no UDFs the udf positions are empty but every pipe stays:
```
sha512(key|txnid|amount|productinfo|firstname|email|||||||||||SALT)
```

Reverse (response) hash, verified on `surl`/`furl`/webhook: the request sequence reversed, salt first, with the six empty pipes after `status`:
```
sha512(SALT|status||||||udf5|udf4|udf3|udf2|udf1|email|firstname|productinfo|amount|txnid|key)
```
If PayU adds `additional_charges`, it is prepended: `additional_charges|SALT|status|...`. Confirm against PayU's response doc for your flow.

Command-API hash (verify / refund / status):
```
sha512(key|command|var1|salt)
```

Cashfree authenticates server-to-server calls with three headers, which the SDK sets:
```
x-client-id:      <CASHFREE_APP_ID>
x-client-secret:  <CASHFREE_SECRET_KEY>
x-api-version:    2026-01-01
```

There is no request hash to compute. HMAC appears only in inbound webhook verification: `HMAC-SHA256` over `timestamp + rawBody`, base64-encoded, a different algorithm, encoding and input from any PayU hash.

| PayU mechanism | Cashfree replacement | Action |
|---|---|---|
| Request hash builder (`sha512(key\|...\|salt)`) | SDK sets headers | **Delete it** |
| Reverse-hash verifier on `surl` | `PGFetchOrder` backend re-fetch | Replace with a status fetch |
| Command hash (`sha512(key\|command\|var1\|salt)`) | SDK sets headers on REST call | **Delete it** |
| Webhook reverse-hash verifier | `HMAC-SHA256(timestamp+rawBody)` base64 | Rewrite the algorithm |

Any SHA-512 hashing logic left after migration is dead code at best and a bug at worst.

## Payment request: field diff

**PayU `POST /_payment` (form fields):**
```
key=<merchant_key>
txnid=rcpt_0001
amount=500.00
productinfo=Pro plan
firstname=Jane
email=c@example.com
phone=9999999999
surl=https://app.example.com/payu/success
furl=https://app.example.com/payu/failure
udf1=...  udf2=...  (through udf5)
hash=<sha512 request hash>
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
    "order_note": "Pro plan",
    "order_tags": { "anything": "free-form" }
}
```

| PayU field | Cashfree field | Notes |
|---|---|---|
| `key` | *(none in body, `x-client-id` header)* | Auth moves to headers |
| `salt` | *(none, `x-client-secret` header)* | Never in the body |
| `hash` | *(none)* | No request hash. Delete it |
| `txnid` | `order_id` | Both merchant-supplied and unique. Reuse the same value. Cashfree: ≤50 chars, alphanumeric + `-_` |
| `amount` (rupees string) | `order_amount` (rupees number) | Same unit, just send a number, not `"500.00"`. Cashfree max `order_amount` is 1,000,000 |
| *(implicit INR)* | `order_currency` | Explicit 3-letter ISO code |
| `productinfo` | `order_note` (or `order_tags`) | Free-form description |
| `firstname` | `customer_details.customer_name` | |
| `email` | `customer_details.customer_email` | |
| `phone` | `customer_details.customer_phone` | Required. 10-digit Indian number (no `+91`) |
| *(none)* | `customer_details.customer_id` | Required. Use your user id |
| `surl` + `furl` (two URLs) | `order_meta.return_url` (one URL) | Cashfree returns to one URL for both outcomes; the backend re-fetch decides. Use the `{order_id}` placeholder |
| *(dashboard-configured S2S)* | `order_meta.notify_url` | Per-order webhook override |
| `udf1`–`udf5` | `order_tags` | Free-form `string→string` map; keep values short |
| *(none)* | `order_expiry_time` | ISO-8601 order-level expiry |

Response diff:

| PayU response (callback) field | Cashfree response field |
|---|---|
| `mihpayid` | `cf_payment_id` (on payment objects) + `cf_order_id` (internal order id) |
| `txnid` | `order_id` (what you sent) |
| `status` (`success`/`failure`/`pending`) | `order_status` (`ACTIVE`/`PAID`/`EXPIRED`/`TERMINATED`) + `payment_status` |
| `amount` | `order_amount` |
| `bank_ref_num` | `bank_reference` |
| `mode` / `PG_TYPE` | `payment_group` + `payment_method` |
| *(none)* | `payment_session_id`, pass it to the client |

## Bolt / form-post checkout: option by option

| | URL / mechanism |
|---|---|
| PayU redirect | Auto-submitting HTML form → `https://secure.payu.in/_payment` |
| PayU Bolt (prod) | `https://jssdk.payu.in/bolt/bolt.min.js` → `bolt.launch(data, handlers)` |
| PayU Bolt (UAT) | `https://jssdk-uat.payu.in/bolt/bolt.min.js` |
| Cashfree (v3, web) | `https://sdk.cashfree.com/js/v3/cashfree.js` → `cashfree.checkout({ paymentSessionId })` |
| Cashfree Drop-in (v3) | same bundle; `cashfree.create("paymentComponent")` |

| PayU Bolt option | Cashfree equivalent | Notes |
|---|---|---|
| `key` | *(nothing)* | No client-side key |
| `hash` | *(nothing)* | No client-side hash, the session id is the credential |
| `txnid` | *(nothing, in the session)* | Derived from `payment_session_id` |
| `amount`, `productinfo` | *(nothing, in the session)* | Cashfree derives these from the order behind the session id |
| `firstname`, `email`, `phone` | `customer_details` at order creation (backend) | Cashfree prefills from the order, not a client option |
| `surl` / `furl` | `order_meta.return_url` on the order + `redirectTarget: "_self"` | One URL; outcome learned via backend re-fetch |
| `udf1`–`udf5` (`udf*`) | `order_tags` on order creation | Backend-only |
| `responseHandler(BOLT)` | `.checkout(...).then(result => ...)` + backend re-fetch | **Do not trust `BOLT.response.txnStatus` for fulfilment.** Re-fetch `GET /pg/orders/{order_id}` |
| `catchException(BOLT)` | `result.error` branch in `.then(...)` | Errors surface in the promise |
| `BOLT.response.txnStatus` (`SUCCESS`/`FAILED`/`CANCEL`) | `order_status` after re-fetch (`PAID` / non-`PAID`) | Re-model; do not map the strings 1:1 |

PayU's Bolt is one modal mode. Cashfree v3 has more:

| Cashfree mode | When to use | PayU analog |
|---|---|---|
| `redirectTarget: "_modal"` | Modal popup over your page | Bolt modal |
| `redirectTarget: "_self"` | Redirect to a Cashfree-hosted page, return to `return_url` | Classic `_payment` form-post redirect |
| Drop-in (`cashfree.create("paymentComponent")`) | Embed payment UI in your own layout | No direct PayU analog |

Drop-in wiring: `references/web-checkout.md` and [Cashfree web docs](https://www.cashfree.com/docs/payments/online/web/checkout).

## Per-language backend rewrites

The hash helper disappears in every language, and HTTP `_payment`/`postservice` calls become Cashfree SDK methods.

### Python (Flask / Django)

**Before (PayU, hand-rolled):**
```python
import hashlib, requests

hash_str = f"{KEY}|{txnid}|{amount}|{productinfo}|{firstname}|{email}|||||||||||{SALT}"
hash_ = hashlib.sha512(hash_str.encode()).hexdigest()
# render form to https://secure.payu.in/_payment with key, txnid, amount, ..., hash

# Verify
v_hash = hashlib.sha512(f"{KEY}|verify_payment|{txnid}|{SALT}".encode()).hexdigest()
requests.post("https://info.payu.in/merchant/postservice.php?form=2", data={
    "key": KEY, "command": "verify_payment", "var1": txnid, "hash": v_hash,
})

# Refund
r_hash = hashlib.sha512(f"{KEY}|cancel_refund_transaction|{mihpayid}|{SALT}".encode()).hexdigest()
requests.post(".../postservice.php?form=2", data={
    "key": KEY, "command": "cancel_refund_transaction", "hash": r_hash,
    "var1": mihpayid, "var2": token[:23], "var3": refund_amount,
})
```

**After (Cashfree Python SDK v6+):**
```python
from cashfree_pg.api_client import Cashfree
from cashfree_pg.models.create_order_request import CreateOrderRequest
from cashfree_pg.models.customer_details import CustomerDetails
from cashfree_pg.models.order_meta import OrderMeta
from cashfree_pg.models.order_create_refund_request import OrderCreateRefundRequest

cf = Cashfree(
    XEnvironment=Cashfree.SANDBOX,   # or Cashfree.PRODUCTION
    XClientId=os.environ["CASHFREE_APP_ID"],
    XClientSecret=os.environ["CASHFREE_SECRET_KEY"],
)

order = cf.PGCreateOrder(CreateOrderRequest(
    order_id=txnid,                         # reuse your PayU txnid
    order_amount=amount_rupees,             # number, not string
    order_currency="INR",
    customer_details=CustomerDetails(customer_id=customer_id, customer_phone=phone),
    order_meta=OrderMeta(return_url=f"{APP_URL}/return/{txnid}", notify_url=f"{APP_URL}/webhook"),
), None, None)
payment_session_id = order.data.payment_session_id

# Verify — re-fetch (replaces verify_payment + reverse hash)
fetched = cf.PGFetchOrder(txnid, None, None)
if fetched.data.order_status == "PAID":
    fulfill(txnid)

# Refund — keyed by order_id (replaces cancel_refund_transaction + mihpayid)
cf.PGOrderCreateRefund(txnid, OrderCreateRefundRequest(
    refund_id=f"refund_{int(time.time())}",
    refund_amount=refund_rupees,
    refund_note="Customer request",
), None, None)
```

### Java (Spring Boot)

| PayU | Cashfree |
|---|---|
| `MessageDigest.getInstance("SHA-512")` over `key\|txnid\|...\|salt` | `Cashfree cf = new Cashfree(Cashfree.SANDBOX, appId, secret, null, null, null);` |
| Form post to `/_payment` | `cf.PGCreateOrder(createOrderRequest, null, null, null)` |
| `verify_payment` postservice call | `cf.PGFetchOrder(orderId, null, null, null)` → check `order_status == "PAID"` |
| `cancel_refund_transaction` postservice call | `cf.PGOrderCreateRefund(orderId, orderCreateRefundRequest, null, null, null)` |
| Reverse-hash verify on webhook | `cf.PGVerifyWebhookSignature(signature, rawBody, timestamp)` |

Cashfree Java takes rupees as a `Double`, as PayU amounts are also rupees.

### Go (SDK v6+)

| PayU | Cashfree |
|---|---|
| `sha512.New()` over the pipe string | `env := cashfreepg.SANDBOX`; `cashfree := cashfreepg.Cashfree{XEnvironment: &env, XClientId: &appId, XClientSecret: &secret}` |
| `http.PostForm(".../_payment", ...)` | `cashfree.PGCreateOrder(&createOrderRequest, nil, nil, nil)` |
| `verify_payment` post | `cashfree.PGFetchOrder(orderId, nil, nil, nil)` |
| `cancel_refund_transaction` post | `cashfree.PGOrderCreateRefund(orderId, &orderCreateRefundRequest, nil, nil, nil)` |
| reverse-hash verify | `cashfree.PGVerifyWebhookSignature(signature, rawBody, timestamp)` |

### PHP

| PayU | Cashfree |
|---|---|
| `hash('sha512', "$key\|$txnid\|...\|$salt")` | `$cf = new \Cashfree\Cashfree(\Cashfree\Cashfree::$SANDBOX, $appId, $secret, "", "", "", true);` |
| `curl` form post to `/_payment` | `$cf->PGCreateOrder($createOrderRequest)` |
| `verify_payment` postservice | `GET /pg/orders/{order_id}` re-fetch via `PGFetchOrder` |
| reverse-hash webhook verify | `$cf->PGVerifyWebhookSignature($signature, $rawBody, $timestamp)` |

### .NET (C#)

PayU has no official .NET SDK, so existing code is hand-rolled `SHA512Managed` + `HttpClient`.

| PayU | Cashfree |
|---|---|
| `SHA512.Create().ComputeHash(...)` | `var cf = new Cashfree(Cashfree.SANDBOX, appId, secret, null, null, null, null);` |
| `HttpClient` form post to `/_payment` | `cf.PGCreateOrder(createOrderRequest, null, null, null)` |
| `verify_payment` call | `cf.PGFetchOrder(...)` → check `order_status == "PAID"` |

Older .NET Framework clients default to TLS 1.0 and Cashfree requires TLS 1.2. Set `ServicePointManager.SecurityProtocol |= SecurityProtocolType.Tls12;` at startup.

## Auto-capture vs pre-authorization

PayU defaults to capture (the callback `unmappedstatus` is `captured`). An auth-then-capture flow on PayU maps to Cashfree Pre-Authorization, enabled through account config + `order_meta` and a dedicated capture/void endpoint. Pre-auth is account-level: enable it in Dashboard → Settings → Payment Gateway. If you never used PayU auth-only flows, ignore this section: Cashfree auto-capture matches PayU's default.

Capture or void an authorized payment:
```
POST /pg/orders/{order_id}/authorization
{
    "action": "CAPTURE",   // or "VOID"
    "amount": 500.00       // partial capture supported
}
```

More in `references/backend-sdks.md` (pre-auth section).

## verify_payment and cancel_refund_transaction

PayU verification and refunds go through the command (`postservice`) API. Cashfree replaces both with REST/SDK calls.

Verify:

| | PayU `verify_payment` | Cashfree |
|---|---|---|
| Endpoint | `POST .../merchant/postservice?form=2` | `GET /pg/orders/{order_id}` |
| Auth | `hash = sha512(key\|command\|var1\|salt)` | headers |
| Key field | `var1 = txnid` | path `order_id` |
| Success check | `transaction_details[txnid].status == "success"` | `order_status == "PAID"` |
| Attempt detail | inside `transaction_details` | `GET /pg/orders/{order_id}/payments` |

Refund:

| | PayU `cancel_refund_transaction` | Cashfree |
|---|---|---|
| Endpoint | `POST .../merchant/postservice?form=2` | `POST /pg/orders/{order_id}/refunds` |
| Auth | `hash = sha512(key\|command\|var1\|salt)` | headers |
| Original txn ref | `var1 = mihpayid` (PayU's id) | path `order_id` (yours) |
| Refund id | `var2 = token` (merchant, ≤23 chars) | `refund_id` (merchant-generated) |
| Amount | `var3` | `refund_amount` (rupees) |
| Refund callback | `var5` (optional) | `notify_url` / `REFUND_STATUS_WEBHOOK` |
| Returned id | `request_id` (PayU's refund id) | `cf_refund_id` |
| Success signal | `error_code == 102` means success | `refund_status == "SUCCESS"` |

Refund status:

| PayU | Cashfree |
|---|---|
| `check_action_status` (`var1 = mihpayid`) | `GET /pg/orders/{order_id}/refunds/{refund_id}` |
| `check_action_status_txnid` (`var1 = request_id`) | `GET /pg/orders/{order_id}/refunds/{refund_id}` |

Cashfree refund docs: [create-refund](https://www.cashfree.com/docs/api-reference/payments/latest/refunds/create-refund).

## Webhook payload shape diff

PayU's payment webhook (S2S callback) is `application/x-www-form-urlencoded` with the same field set as the `surl` POST, verified by recomputing the reverse SHA-512 hash. Cashfree's webhook is JSON with an HMAC-SHA256 signature header.

PayU S2S payload (form-urlencoded, flat):
```
mihpayid=403993715...&txnid=rcpt_0001&status=success&amount=500.00
&productinfo=Pro+plan&firstname=Jane&email=c@example.com&mode=UPI
&bank_ref_num=...&PG_TYPE=...&unmappedstatus=captured&hash=<sha512 reverse hash>
```

Cashfree envelope (JSON):
```json
{
    "type": "PAYMENT_SUCCESS_WEBHOOK",
    "event_time": "2026-04-18T10:00:00+05:30",
    "data": {
        "order": {
            "order_id": "rcpt_0001",
            "order_amount": 500.00,
            "order_currency": "INR",
            "order_tags": { }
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
        "payment_gateway_details": { "gateway_name": "...", "gateway_payment_id": "..." }
    }
}
```

| Aspect | PayU | Cashfree |
|---|---|---|
| Body format | `x-www-form-urlencoded` | raw JSON (`express.raw`) |
| Algorithm | `SHA-512` (plain hash) | `HMAC-SHA256` |
| Secret | `salt` | `CASHFREE_SECRET_KEY` |
| Hash input | reverse field sequence | `x-webhook-timestamp + rawBody` |
| Encoding | hex | base64 |
| Where | inline `hash` field in body | `x-webhook-signature` header (+ `x-webhook-timestamp`) |

| What you want | PayU path | Cashfree path |
|---|---|---|
| Event/outcome | `status` (`success`/`failure`/`pending`) | `type` + `data.payment.payment_status` |
| Timestamp | *(none; `addedon`)* | `event_time` (ISO string) |
| Order id (merchant's) | `txnid` | `data.order.order_id` |
| Payment id (gateway's) | `mihpayid` | `data.payment.cf_payment_id` |
| Amount | `amount` (rupees) | `data.payment.payment_amount` (rupees) |
| Method | `mode` / `PG_TYPE` | `data.payment.payment_group` (+ `payment_method`) |
| Customer | `email` / `phone` | `data.customer_details.customer_email` / `.customer_phone` |
| Failure reason | `error` / `error_Message` | `data.error_details.error_code` / `.error_description` / `.error_reason` |
| Bank ref | `bank_ref_num` | `data.payment.bank_reference` |
| Refund (on refund events) | refund S2S fields | `data.refund.*` |

Complete payload per Cashfree event: `references/webhooks.md`.

## SI (standing instruction / recurring) to Subscriptions

PayU recurring rides on the standard `_payment` request with `si=1` and an `si_details` JSON. Cashfree models recurring as a first-class Subscription with an explicit authorization step. This is not a string-replace migration.

Registration:

| Concept | PayU SI | Cashfree Subscriptions |
|---|---|---|
| Enable recurring | `si=1`, `api_version=7` on `_payment` | `POST /pg/subscriptions` (separate object) |
| Plan/amount | `si_details` JSON: `billingAmount`, `billingCurrency`, `billingCycle` (`ONCE`/`ADHOC`/`DAILY`/`WEEKLY`/`MONTHLY`/`YEARLY`), `billingInterval`, `paymentStartDate`, `paymentEndDate` | `Plan` (`plan_id`, `plan_recurring_amount`, `plan_interval_type`, `plan_intervals`, `plan_max_cycles`) + `subscription` |
| Hash | `sha512(key\|txnid\|amount\|...\|udf5\|\|\|\|\|\|\|si_details\|SALT)` | none, headers |
| First-charge auth | Customer completes the registration txn on the PayU page | Customer completes Authorization (₹0 / nominal) via `payment_session_id` |
| Mandate types | card eMandate (SI), eNACH (`beneficiaryDetail`), UPI AutoPay (`billingRule`, `billingLimit`) | UPI AutoPay / eMandate / PhysicalMandate / card (token vault) |

Management commands:

| PayU command | Cashfree |
|---|---|
| `pre_debit_SI` (pre-debit notice, ≥24–48h before card debit) | Cashfree manages pre-debit notification per mandate rules |
| `si_transaction` (execute recurring debit) | `POST /pg/subscriptions/{sub_id}/payments` |
| `mandate_revoke` (cancel card mandate) | `PATCH /pg/subscriptions/{sub_id}` → `status: "CANCELLED"` |
| `upi_mandate_status` | `GET /pg/subscriptions/{sub_id}` |
| `upi_mandate_modify` | `PATCH /pg/subscriptions/{sub_id}` |
| `upi_mandate_revoke` | `PATCH /pg/subscriptions/{sub_id}` → `status: "CANCELLED"` |

Status and webhooks:

| PayU recurring signal | Cashfree |
|---|---|
| registration txn `success` | `AUTHORIZATION_APPROVED` / subscription `ACTIVE` |
| recurring debit `success` | `SUBSCRIPTION_PAYMENT_SUCCESS` |
| recurring debit `failure` | `SUBSCRIPTION_PAYMENT_FAILED` |
| mandate revoked | `SUBSCRIPTION_STATUS_CHANGED` → `CANCELLED` |

Full Cashfree subscription flow: `references/subscriptions.md`.

## Mobile SDK mapping (CheckoutPro)

PayU's mobile SDK family is CheckoutPro (org `payu-intrepos`). The merchant supplies hashes via a `generateHash` callback; Cashfree mobile SDKs need only the `payment_session_id`. Details: `references/mobile.md`.

### React Native

Register `setCallback` BEFORE `doPayment` and remove it on unmount. See `references/mobile.md` and `references/troubleshooting.md`.

| PayU | Cashfree |
|---|---|
| `npm i payu-non-seam-less-react` | `npm i react-native-cashfree-pg-sdk cashfree-pg-api-contract` |
| `PayUBizSdk.openCheckoutScreen({ payUPaymentParams, payUCheckoutProConfig })` | `CFPaymentGatewayService.doPayment(dropCheckoutPayment)` + `CFPaymentGatewayService.setCallback({ onVerify, onError })` |
| `generateHash` event → return server hash | Nothing, the backend creates the order; pass `payment_session_id` in `session` |
| `onPaymentSuccess` event → verify server-side | `onVerify(orderId)` → the backend calls `PGFetchOrder` |

### Android (native Kotlin/Java)

| PayU | Cashfree |
|---|---|
| `implementation 'in.payu:payu-checkout-pro:<ver>'` | `implementation 'com.cashfree.pg:api:2.x.x'` + `implementation 'com.cashfree.pg:payment:2.x.x'` |
| `PayUCheckoutPro.open(activity, payUPaymentParams, listener)` | `CFPaymentGatewayService.getInstance().doPayment(activity, cfDropCheckoutPayment)` |
| `PayUCheckoutProListener.generateHash(...)` | Nothing, `payment_session_id` carries auth |
| `onPaymentSuccess()` | `CFCheckoutResponseCallback.onPaymentVerify(orderId)` |

### iOS (Swift/Obj-C)

| PayU | Cashfree |
|---|---|
| `pod 'PayUIndia-CheckoutPro'` | `pod 'CashfreePG'` |
| `PayUCheckoutPro` init + `PayUCheckoutProDelegate` | `CFPaymentGatewayService.getInstance()` + `CFResponseDelegate` |
| `generateHash` delegate callback | Nothing, pass `payment_session_id` in `CFDropCheckoutPayment` |

On iOS, add `LSApplicationQueriesSchemes` entries for UPI apps in `info.plist` (see `references/troubleshooting.md`).

### Flutter

| PayU | Cashfree |
|---|---|
| `payu_checkoutpro_flutter` (pub.dev) | `flutter_cashfree_pg_sdk` (pub.dev) |
| `_checkoutPro.openCheckoutScreen(payUPaymentParams, payUCheckoutProConfig)` + `generateHash` callback | `CFPaymentGatewayService().doPayment(cfDropCheckoutPayment)` + `setCallback(onVerify, onError)` |

## Status and error code translation

Payment status:

| PayU `status` / `unmappedstatus` | Cashfree |
|---|---|
| `status = success` (`unmappedstatus = captured`) | `order_status = PAID`, `payment_status = SUCCESS` |
| `status = failure` (`unmappedstatus = failed`) | `payment_status = FAILED` |
| `unmappedstatus = userCancelled` | `payment_status = USER_DROPPED` |
| `status = pending` | `payment_status = PENDING`, non-terminal on Cashfree (poll/wait), unlike PayU where you treat pending as failed at callback time |
| pre-auth `unmappedstatus = auth` | Cashfree authorization state, inspect via `GET /pg/orders/{id}/payments` |

Refund status:

| PayU | Cashfree |
|---|---|
| `error_code = 102` (refund initiated/success) | `refund_status = SUCCESS` |
| refund `pending` | `refund_status = PENDING` |
| refund `failure` | `refund_status = FAILED` |

API / integration errors:

| PayU symptom | Cashfree analog |
|---|---|
| Hash mismatch / bad `key`+`salt` | `401 authentication_error` |
| Missing mandatory field | `400 invalid_request_error` (e.g. `customer_phone_missing`, `order_amount_invalid`) |
| Gateway/bank decline reflected in `error` / `error_Message` | `502 bank_processing_failure` or `payment_status = FAILED` with `error_details` |
| Server error | `500 internal_server_error` |
| Rate limited | `429 rate_limit_error` |

Full per-product error table: `references/troubleshooting.md` and `references/rest-api.md`.

## Links

Cashfree:
- [Cashfree Dev Studio](https://www.cashfree.com/devstudio)
- [Merchant Dashboard](https://merchant.cashfree.com)
- [Create Order API](https://www.cashfree.com/docs/api-reference/payments/latest/orders/create-order)
- [Fetch Order API](https://www.cashfree.com/docs/api-reference/payments/latest/orders/fetch-order)
- [Refund API](https://www.cashfree.com/docs/api-reference/payments/latest/refunds/create-refund)
- [Pre-Authorization](https://www.cashfree.com/docs/api-reference/payments/latest/preauthorization/preauthorization)
- [Subscriptions](https://www.cashfree.com/docs/api-reference/payments/subs/latest)
- [Webhook Signature Verification](https://www.cashfree.com/docs/payments/online/webhooks/signature-verification)
- [Webhook payload schemas](https://www.cashfree.com/docs/payments/online/webhooks/payloads)
- [Cashfree JS SDK (v3)](https://www.cashfree.com/docs/payments/online/web/checkout)
- [Cashfree GitHub SDKs](https://github.com/cashfree/)

PayU:
- [PayU Authentication / Hashing](https://docs.payu.in/reference/authentication-with-payu-apis)
- [Hashing Request & Response](https://docs.payu.in/docs/hashing-request-and-response)
- [PayU Hosted Checkout](https://docs.payu.in/docs/prebuilt-checkout-page-integration)
- [PayU Response Handling](https://docs.payu.in/docs/working-with-response-after-a-customer-checkout)
- [PayU Verify Payment API](https://docs.payu.in/reference/verify_payment_api)
- [PayU Refund API](https://docs.payu.in/reference/refund_transaction_api)
- [PayU Webhooks](https://docs.payu.in/docs/webhooks)
- [Recurring Payments (SI)](https://docs.payu.in/docs/using-api-integration-recurring-payments)
- [Android CheckoutPro](https://docs.payu.in/docs/integration-steps-android-checkout-pro)
