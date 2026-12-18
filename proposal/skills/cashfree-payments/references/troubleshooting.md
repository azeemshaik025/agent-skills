# Troubleshooting

Common Cashfree PG integration mistakes by category, each as symptom, cause and fix, plus a diagnostic tree and a pre-production checklist.

| Category | Covers |
|---|---|
| A. Security and credentials | Secret key exposure, environment mismatches, cross-product key reuse |
| B. Order creation | Required fields, amounts, API version |
| C. Payment verification | Frontend callbacks, order status, races, error-code branching |
| D. Webhooks | Signature mismatch, missed or duplicate webhooks, IP whitelisting |
| E. Mobile SDK, Web SDK, backend SDK | Callback timing, iOS config, Expo/Capacitor, Integrity, init and version traps |
| F. Rate limits and production readiness | Throttling, polling, timeouts |
| G. Payouts | IP whitelisting, signature expiry |

## A. Security and credentials

### A1. `x-client-secret` exposed in frontend or mobile code

Symptom: the secret sits in JS bundles or app binaries. Attackers extract it and create fake orders, initiate refunds and read payment data. Cause: `POST /orders` is called from the browser or app instead of your backend.

- **NEVER** put `x-client-secret` in client-side code: browser JS, React/Vue/Angular bundles, Android/iOS apps, React Native, Flutter, Cordova.
- Create orders only from your backend.
- The mobile/web SDK authenticates with `payment_session_id` (a short-lived token), not API keys.
- Keep credentials in environment variables or a secrets manager, never in source or version control.

### A2. Sandbox credentials in production (or the reverse)

Symptom: `authentication_error` (401), or orders land in the wrong environment. Cause: credentials and base URLs not switched on deploy. Sandbox and production use different `x-client-id` / `x-client-secret` pairs and different base URLs. Base URLs: `references/getting-started.md`.

| Environment | Base URL | SDK constant |
|---|---|---|
| Sandbox | `https://sandbox.cashfree.com/pg` | `Cashfree.Environment.SANDBOX` |
| Production | `https://api.cashfree.com/pg` | `Cashfree.Environment.PRODUCTION` |

Never hardcode the environment. Derive it from a config variable (`NODE_ENV`, `DJANGO_SETTINGS_MODULE`, etc.).

### A2.1. One product's keys reused for another

Symptom: an app using several Cashfree products (PG + Payouts + Secure ID) gets 401s from one product while the others work, and the request code looks correct. Cause: PG, Payouts and Secure ID each have their own client ID / secret, generated in their own dashboard section, and their own `x-api-version`. Reusing one product's env vars for another (for example `CASHFREE_PAYOUT_CLIENT_ID` / `SECRET` for Secure ID), or dropping or copying `x-api-version`, fails authentication.

- Generate keys in each product's own dashboard (PG / Payouts / Secure ID → Developers → API Keys). Keep one env-var pair per product.
- Send each product's own `x-api-version`: PG `2026-01-01`, Payouts `2024-01-01`, Secure ID `2024-12-01`.
- See the Credentials per Product table in `references/getting-started.md`.

### A3. Hardcoded credentials

Symptom: credentials end up in Git, CI/CD logs or Docker images. Fix:

- Use environment variables: `process.env.CASHFREE_APP_ID` (Node.js), `os.environ["CASHFREE_APP_ID"]` (Python), etc.
- Use a secrets manager (AWS Secrets Manager, HashiCorp Vault, GCP Secret Manager) in production.
- Add `.env` files to `.gitignore`.
- Rotate credentials immediately if they were committed.

### A4. Domain not whitelisted

Symptom: checkout pages fail to load or return CORS/domain errors in production. Fix:

- Log in to the [Merchant Dashboard](https://merchant.cashfree.com), go to Payment Gateway > Settings, and add your production domain(s).
- Websites need policy pages (Contact Us, Terms and Conditions, Refunds and Cancellations) to qualify.
- Review takes up to 24 hours. Rules: `references/go-live.md`.

## B. Order creation

### B1. Missing required fields in `POST /orders`

Symptom: `400 Bad Request` with codes like `customer_id_missing`, `customer_phone_missing`, `order_amount_invalid`. These four fields are always required:

| Field | Type | Rules |
|---|---|---|
| `order_amount` | float | Must be > 0, max 1,000,000 |
| `order_currency` | string | e.g., `"INR"` |
| `customer_details.customer_id` | string | Unique customer identifier |
| `customer_details.customer_phone` | string | Valid 10-digit Indian phone number |

### B2. Invalid or missing `x-api-version`

Symptom: `version_missing` (400) or responses in an unexpected format. Cause: header omitted, misspelled or outdated.

- Send `x-api-version: 2026-01-01` (latest) on every direct REST call. Pin `2025-01-01` only for the previous contract.
- On current SDK majors (v5+/v6) the version is not a method argument. The client carries it; set the client's `XApiVersion` field to override the default. Passing the version as the first parameter is the pre-v5 legacy style.
- Use the same version across all API calls and webhook configurations.

### B3. `payment_session_id` not stored

Symptom: the order exists but checkout cannot proceed. Fix:

- After `POST /orders` (or `PGCreateOrder`), store both `payment_session_id` and `order_id`.
- Send both to your frontend/mobile app through your own API response.
- `payment_session_id` is required for the Order Pay API (S2S) and every mobile/web SDK checkout flow.

### B4. Order amount over the maximum

Symptom: `order_amount_invalid` (400). Keep `order_amount` at or below 1,000,000. For larger amounts contact Cashfree support.

## C. Payment verification

### C1. Fulfilling on frontend callbacks alone

The single most dangerous mistake. Orders get fulfilled for payments that failed, are pending or were spoofed. Cause: treating the `return_url` redirect, the `onVerify` mobile SDK callback or the Checkout JS `onSuccess` callback as proof of payment.

- **ALWAYS** verify from your backend with `GET /orders/{order_id}` (or `PGFetchOrder`). Fulfil only when `order_status` is `"PAID"`.
- Frontend callbacks and return URLs are hints. They can be spoofed, arrive out of order or not fire.
- Check both the backend API response and the webhook notification.

| Status | Meaning | Action |
|---|---|---|
| `PAID` | Payment succeeded | Safe to fulfill |
| `ACTIVE` | Awaiting payment | Do NOT fulfill |
| `EXPIRED` | Order expired | Do NOT fulfill |

### C2. Not handling all payment statuses

Symptom: only `SUCCESS` is checked, leaving stuck orders or wrong user messaging.

| Status | What to do |
|---|---|
| `SUCCESS` | Fulfill the order |
| `FAILED` | Show failure message, allow retry |
| `PENDING` | Show "processing" message, poll or wait for webhook |
| `NOT_ATTEMPTED` | User hasn't tried paying yet |
| `USER_DROPPED` | User abandoned checkout; send a reminder or allow retry |
| `CANCELLED` | Amount reversed; do not fulfill |
| `VOID` | Pre-auth not captured; do not fulfill |

The full `payment_status` enum is `SUCCESS`, `NOT_ATTEMPTED`, `FAILED`, `USER_DROPPED`, `VOID`, `CANCELLED`, `PENDING`. There is no `FLAGGED` status.

### C3. Race between return URL and webhook

Symptom: the user lands on the return URL before the webhook arrives, or the reverse, and the app shows inconsistent status. They are asynchronous and independent.

- Let either the return URL handler or the webhook trigger fulfilment, whichever arrives first.
- Use your database as source of truth. Both handlers call `GET /orders/{order_id}` and update the same order record.
- Make processing the same order twice safe (idempotency).

### C4. Branching on error message strings instead of error codes

Symptom: code compares the human-readable text, e.g. `if (error_description === "Your card was declined by the bank")` or `if (msg.includes("insufficient funds"))`. The wording changes in a later API/SDK version (or differs by issuer/locale), the comparison silently stops matching, and the failure branch (retry, fallback, messaging) breaks with no error thrown.

Branch only on the stable machine-readable fields. Treat description text as display-only: log it, show it, never decide on it. A payment failure carries four `error_details` fields; three are contract, one is free text:

| Field | Use for control flow? | Example values |
|---|---|---|
| `error_code` | ✅ yes, precise code | `issuer_declined`, `instrument_id_expired`, `cryptogram_expired` |
| `error_reason` | ✅ yes, category | `bank_declined`, `insufficient_funds` |
| `error_source` | ✅ yes, origin | `bank`, `cashfree`, `user` |
| `error_description` | ❌ **no**, display/log only | "Card issuer did not support tokenization" |

```js
// ❌ Fragile — breaks the moment Cashfree rewords the message
if (err?.error_description?.includes("declined")) { ... }

// ✅ Stable — error_code / error_reason / error_source are part of the API contract
const err = payment.error_details;
if (err?.error_reason === "insufficient_funds") { suggestLowerAmount(); }
else if (err?.error_code === "issuer_declined")  { promptRetryDifferentCard(); }
else if (err?.error_source === "user")           { allowRetry(); }      // user-side, retryable
// error_description is for the UI / logs only:
log.info(err?.error_description);
```

Full decline-code catalog: `references/rest-api.md`, and the official list at https://www.cashfree.com/docs/api-reference/payments/errors.

The same rule applies to every status-like field:

| Branch on (stable, contracted) | Never branch on (display-only, mutable) |
|---|---|
| `order_status`, `payment_status`, `transaction_status` | any "*_message" / "*_description" / "*_note" |
| `error_details.error_code`, `error_reason`, `error_source` | `error_details.error_description` |
| refund `refund_status`, dispute `dispute_status` | reason / remarks free-text |
| webhook `type` + the typed `error_code` | webhook human-readable summary text |

Codes and enums are the contract; descriptions are documentation. If you are string-matching a description, a code field almost always carries the same signal.

## D. Webhooks

### D1. Signature verification fails

Symptom: verification always returns false, even for real Cashfree webhooks. Causes, most common first:

1. Parsed JSON used instead of the raw body. This is the #1 cause. Re-serializing changes decimals (`170.00` → `170`), field order or whitespace, which breaks the signature.
2. Wrong secret key. Sandbox and production differ.
3. Middleware parses the body before your handler: Express `body-parser`, Django middleware, Spring Boot auto-deserialization.

Fix:

- **ALWAYS** verify against the raw request body (the exact bytes received).
- Express.js: `express.raw({ type: "application/json" })` on the webhook route, NOT `express.json()`.
- Flask: `request.data.decode('utf-8')`, not `request.json`.
- Java/Spring Boot: read from `HttpServletRequest.getReader()`, not a `@RequestBody` parameter.
- PHP: `file_get_contents('php://input')`.
- Use the SDK's `PGVerifyWebhookSignature` when available. It handles this correctly.

Process:

1. Extract `x-webhook-timestamp` from headers.
2. Concatenate `timestamp + rawBody`.
3. Generate HMAC-SHA256 with your `x-client-secret`.
4. Base64-encode the hash.
5. Compare with the `x-webhook-signature` header.

Per-language SDK examples: `references/testing.md`.

### D2. Webhooks not received

Causes:

1. Endpoint not configured in Dashboard > Developers > Webhooks.
2. Event not subscribed (e.g. `PAYMENT_SUCCESS_WEBHOOK`).
3. Endpoint returns 500 or does not respond, so Cashfree's test POST during setup fails.
4. Firewall blocks Cashfree's IPs.
5. Endpoint not publicly accessible (localhost, private network, VPN-only).

Fix:

- Configure in Dashboard > Developers > Webhooks > Add Webhook Endpoint and subscribe to the events you need.
- Serve the endpoint publicly over HTTPS on port 443 (HTTPS only).
- Whitelist Cashfree's IPs:

| Environment | IPs |
|---|---|
| Sandbox | `52.66.25.127`, `15.206.45.168` |
| Production | `52.66.101.190`, `3.109.102.144`, `18.60.134.245`, `18.60.183.142` |

- Check Dashboard > Developers > Webhooks > Logs tab.
- Use "Batch Resend" in the dashboard to resend missed events.

### D3. Duplicate webhook events

Symptom: the same payment fulfilled twice, doubled refunds, inventory decremented repeatedly. Causes: Cashfree retries on a non-200 response or timeout; server downtime; the same event subscribed on several URLs or versions.

- Implement idempotency. Use the `x-idempotency-key` header (webhook versions from 2025-01-01). Store processed webhook IDs and skip duplicates.
- **ALWAYS** return HTTP 200 immediately, even if you process asynchronously.
- Remove redundant subscriptions in Dashboard > Developers > Webhooks.
- Make fulfilment idempotent: the same event twice has no additional effect.

### D4. Not returning HTTP 200

Symptom: Cashfree keeps retrying, causing duplicates and possible rate limiting. Cause: unhandled exception, 500, or slow response.

- Return HTTP 200 immediately after receiving and validating.
- Queue slow business logic for background processing.
- Wrap the handler in try-catch so exceptions do not return 500.

### D5. Webhook endpoint not on HTTPS

Cashfree rejects the endpoint, or data travels insecurely.

- All webhook endpoints **must** use HTTPS in production, with a valid SSL certificate (Let's Encrypt is free).
- For local development use a tunneling tool (ngrok, localtunnel) that provides HTTPS.

## E. Mobile SDK

### E1. Callback set AFTER `doPayment()`

Symptom: the callback never fires; the user sees a blank screen or gets stuck. **ALWAYS** register the callback BEFORE calling `doPayment()`, in the right lifecycle method:

| Platform | Where to register |
|---|---|
| Android | `onCreate()` |
| iOS | `viewDidLoad()` |
| Flutter | `initState()` |
| React Native | `componentDidMount()` |
| Cordova | `onDeviceReady()` |

### E2. Callback lost on activity/view restart (Android)

Symptom: after rotation or the OS killing the activity, the payment completes but the app does not know. Cause: the callback is set in a method that does not re-run on recreation.

- Set the callback in `onCreate()`, which runs on every activity creation.
- Implement `CFCheckoutResponseCallback` on the Activity class itself.

### E3. Missing `LSApplicationQueriesSchemes` in iOS `info.plist`

Symptom: UPI apps are not detected on iOS, UPI Intent checkout shows no apps, UPI payments fail silently. iOS requires explicit declaration of queried URL schemes. Add to `info.plist`:

```xml
<key>LSApplicationQueriesSchemes</key>
<array>
    <string>amazonpay</string>
    <string>upi</string>
    <string>credpay</string>
    <string>bhim</string>
    <string>paytmmp</string>
    <string>phonepe</string>
    <string>tez</string>
    <string>navipay</string>
    <string>mobikwik</string>
    <string>myairtel</string>
    <string>popclubapp</string>
    <string>super</string>
    <string>kiwi</string>
    <string>simplypayupi</string>
    <string>whatsapp</string>
</array>
```

This applies to all iOS-targeting SDKs: native iOS, Flutter, React Native, Cordova.

### E4. Expo Go instead of a dev client build

Symptom: the SDK crashes or does not load. The React Native SDK uses native modules Expo Go does not support. Use `expo-dev-client` for development builds, not Expo Go.

```bash
npx expo prebuild  # mandatory
npx expo run:android
npx expo run:ios
```

### E5. Cashfree Integrity blocks production payments (sideloaded APK)

Production payments fail with the `installer_package_not_approved` error shown in `references/go-live.md`. In production Cashfree checks that the app was installed from a trusted store (Google Play, App Store, Samsung Galaxy Store, etc.); sideloaded APKs fail. In Sandbox integrity checks always pass.

Affected SDKs: Android, React Native, Flutter, Cordova, Ionic, Capacitor.

Fix:

1. Upload the app to the Play Store Internal Testing track.
2. Create a tester email list in Play Console > Internal Testing > Testers.
3. Share the invitation link.
4. Testers install from the Play Store.

### E6. `pod install --repo-update` not run

Symptom: iOS build fails with "module not found" or "no such module". Cause: stale CocoaPods cache or an unresolved dependency. Run after every dependency change for Flutter, React Native and Cordova iOS builds:

```bash
cd ios
pod install --repo-update
```

### E7. Cordova plugin used under Capacitor

`cordova-plugin-cashfree-pg` is built for Cordova. Capacitor (7+) has its own plugin.

```bash
# For Capacitor 7+ — use the dedicated Capacitor plugin
npm install capacitor-plugin-cashfree-pg cashfree-pg-api-contract
npx cap sync

# NOT this (this is for Cordova only):
npm install cordova-plugin-cashfree-pg
```

### E8. Callback not removed in React Native `componentWillUnmount`

Symptom: memory leak; stale callbacks fire on unmounted components, causing warnings or crashes.

```typescript
componentWillUnmount() {
  CFPaymentGatewayService.removeCallback();
}
```

## E.5. Web SDK checkout and init

### E.5.1. `result.error` from `cashfree.checkout({ redirectTarget: "_modal" })` treated as "payment failed"

Symptom: the app toasts "Payment failed. Please try again." whenever the user closes the modal. `result.error` fires for three things: SDK errors, network errors and the user dismissing the modal. Handle all three resolution states: `result.error` → "Payment was not completed" (neutral), `result.redirect` → the page is navigating (stop), `result.paymentDetails` → an attempt was made (backend-verify before fulfilling). Full pattern: `references/web-checkout.md`.

### E.5.2. Elements mounted, then `cashfree.checkout()` called to submit

The app mounts `cardNumber` / `cardCvv` / `cardExpiry` / `cardHolder`, then calls `cashfree.checkout({ redirectTarget: "_modal" })`. A Drop-in modal opens that ignores the card form the user filled in. Drop-in and Elements are mutually exclusive. Elements forms **must** submit via `cashfree.pay({ paymentMethod: cardNumber, paymentSessionId })`; `cashfree.checkout()` is for Drop-in only. Decision matrix: `references/web-checkout.md`.

### E.5.3. `Cashfree({ mode })` initialised in a click handler

A new SDK instance per click grows memory, loses instance state, and makes event listeners and the saved-card cache behave inconsistently. Call `Cashfree({ mode })` **once** at module / page load; reuse the instance across `.checkout()` / `.pay()` calls.

### E.5.4. Dead `?order_id` redirect handler in a `_modal`-only app

A `DOMContentLoaded` listener reads `?order_id` and calls `verifyOrder`, but with `redirectTarget: "_modal"` everywhere Cashfree never navigates the browser, so the block is unreachable. Delete it. It is needed only for `_self` / `_top` redirect modes, and leaving it in suggests two flows are supported when only one is.

## E.6. Backend SDK: legacy version arg and `return_url`

### E.6.1. Inconsistent `x_api_version` in the legacy version-first style

```python
cashfree_client.PGCreateOrder('2026-01-01', payload)   # ok
cashfree_client.PGFetchOrder(order_id)                  # ❌ missing version
```

In the static/legacy call style the SDK needs the version as the first positional arg on every method, and agents often add it to `PGCreateOrder` only. Pick one style per client: either pass `'2026-01-01'` first on every method (static/legacy), or use the instance style (`new Cashfree(env, id, secret)`) and omit the version everywhere. Mixing them is the most common migration bug. See `references/backend-sdks.md`.

### E.6.2. `return_url` with literal `{order_id}` in a Python f-string

```python
return_url = f"http://localhost:{PORT}/return/{{order_id}}"
# Sent to Cashfree: http://localhost:5000/return/{order_id}  (literal braces)
# Flask route /return/<order_id> tries to match the string "{order_id}" as the path param → 404 / wrong handler
```

`{order_id}` is a Cashfree server-side substitution token, and `{...}` is also f-string syntax. Escaping as `{{order_id}}` yields a literal `{order_id}` in the URL, which Flask's route converter cannot match. Use a static `return_url` (`https://yoursite.com/return`); Cashfree appends `?order_id=ORDER_ID`. Read it with `request.args.get('order_id')`. Avoid the `{order_id}` token unless you want server-side substitution, and never wrap it in an f-string. See `references/backend-sdks.md`.

## F. Rate limits and production readiness

### F1. 429 Too Many Requests

Symptom: payments fail at peak traffic because per-minute limits are exceeded. Production limits (same table as `references/go-live.md`):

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

Sandbox limits are lower (e.g., Create Order: 30/min).

- Retry with exponential backoff.
- Monitor `X-RateLimit-Limit`, `X-RateLimit-Remaining`, `X-RateLimit-Reset`.
- Cache responses where possible. Do not poll `GET /orders` every second.
- For UPI collect/bank transfer polling, use 3–5 second intervals, not faster.
- Request increases via Merchant Dashboard > Payment Gateway > Developers > Rate Limits, or your account manager.

### F2. Polling too often for async payment status

Symptom: throttling, from polling `GET /orders/{order_id}/payments` every 500ms for UPI collect or bank transfer.

- Poll every 3–5 seconds, not faster.
- Stop on a terminal status: `SUCCESS`, `FAILED` or `USER_DROPPED`.
- Use webhooks as the primary mechanism and polling only as a fallback.

### F3. No timeouts on HTTP calls

Symptom: your server hangs waiting on Cashfree, blocking threads.

- 10-second timeout for the Order Pay API (especially Native OTP, which depends on bank ACS load time).
- 5–10 second timeout for all other calls.
- Retry transient failures with exponential backoff.

## G. Payouts: IP whitelisting and signature auth

### G1. Signature mismatch despite a whitelisted IP (multiple Payout accounts)

Symptom: `signature mismatch` or auth errors although your server IP is whitelisted. Merchants can have multiple Payout accounts, and whitelisting is per account. Whitelisting on Account A while calling with Account B's `client_id` / `client_secret` fails.

- Log in to the Merchant Dashboard for each Payout account separately.
- Go to Payouts > Settings > IP Whitelisting and whitelist your server IP in every account your API keys belong to.
- Check that the `client_id` in the request matches the account where the IP is whitelisted.
- Whitelist IPs in both staging and production Payout accounts.

### G2. Dynamic IP whitelisted

Symptom: auth works, then fails days or weeks later with IP-related errors and no code change. Static IPs never change and are required. Dynamic IPs are assigned by the ISP or cloud provider and can change at any time (home internet, shared hosting, auto-scaled cloud instances without Elastic IP). A whitelisted dynamic IP stops matching when it rotates.

- Use a static IP for any server making Payout API calls.
- AWS: assign an Elastic IP to the EC2 instance or NAT Gateway.
- GCP: reserve a static external IP.
- Azure: use a static public IP address.
- Office networks: ask your ISP for a fixed IP.
- After getting a static IP, update the whitelist in the Cashfree Payout Dashboard and remove the old dynamic IP.

### G3. Payout signature expired (10-minute window)

Symptom: Payout calls start failing with invalid or expired token/signature errors after the app has run a while. In the Payouts V1 flow the signature is generated with an RSA public key and is valid for only 10 minutes. Generating it once at startup, or caching it indefinitely, breaks every later call.

- Regenerate the signature before every API call, or cache it for fewer than 10 minutes.
- V1 auth: call `POST /payout/v1/authorize` regularly for a new token.
- On a `401` or `token_expired` error, re-authenticate immediately before retrying.
- Prefer the V2 Payout API (direct `client_id` + `client_secret` headers), which has no time-limited RSA-signed token.

## Pre-production checklist

Run through it before switching from sandbox to production. The step-by-step flow is in `references/go-live.md`.

### Credentials and environment
- [ ] Production `x-client-id` and `x-client-secret` are configured (not sandbox credentials).
- [ ] SDK environment is set to `PRODUCTION` (not `SANDBOX`).
- [ ] Base URL is `https://api.cashfree.com/pg` (not `https://sandbox.cashfree.com/pg`).
- [ ] Credentials are stored in environment variables or a secrets manager, not hardcoded.
- [ ] `x-client-secret` is NOT present in any frontend or mobile app code.

### Domain and dashboard
- [ ] Your production domain is whitelisted in Merchant Dashboard.
- [ ] Website includes required policy pages (Contact Us, Terms & Conditions, Refunds & Cancellations).

### Order creation
- [ ] `x-api-version: 2026-01-01` is set on all API calls.
- [ ] All required fields are provided: `order_amount`, `order_currency`, `customer_details.customer_id`, `customer_details.customer_phone`.
- [ ] `payment_session_id` is stored and passed to frontend/mobile SDK.

### Payment verification
- [ ] Backend calls `GET /orders/{order_id}` to verify `order_status: "PAID"` before fulfilling.
- [ ] Frontend callbacks (`onVerify`, `onSuccess`, `return_url`) are NOT used as sole proof of payment.
- [ ] All payment statuses are handled (`SUCCESS`, `FAILED`, `PENDING`, `NOT_ATTEMPTED`, `USER_DROPPED`, `CANCELLED`, `VOID`).

### Webhooks
- [ ] Webhook endpoint is configured in Dashboard > Developers > Webhooks.
- [ ] Required events are subscribed (`PAYMENT_SUCCESS_WEBHOOK`, `PAYMENT_FAILED_WEBHOOK`, etc.).
- [ ] Webhook endpoint uses HTTPS.
- [ ] Webhook signature verification is implemented using raw body (not parsed JSON).
- [ ] Cashfree IPs are whitelisted: `52.66.101.190`, `3.109.102.144`, `18.60.134.245`, `18.60.183.142`.
- [ ] Endpoint returns HTTP 200 immediately.
- [ ] Idempotency is implemented to handle duplicate webhook deliveries.

### Mobile SDK (if applicable)
- [ ] iOS `info.plist` includes `LSApplicationQueriesSchemes` for UPI apps.
- [ ] Callbacks are registered in the correct lifecycle method (`onCreate`, `viewDidLoad`, `initState`, `componentDidMount`, `onDeviceReady`).
- [ ] Callbacks are registered BEFORE `doPayment()` is called.
- [ ] For React Native: callback is removed in `componentWillUnmount`.
- [ ] For Expo: `npx expo prebuild` has been run.
- [ ] For production Android testing: app is distributed via Play Store Internal Testing track (not sideloaded).

### Error handling and resilience
- [ ] All SDK/API calls are wrapped in try-catch blocks.
- [ ] HTTP timeouts are configured (10s for Order Pay, 5–10s for others).
- [ ] Rate limit headers are monitored; exponential backoff is implemented for retries.
- [ ] Async payment methods (UPI collect, bank transfer) are polled at 3–5 second intervals.
- [ ] All API error responses are logged for debugging and audit trails.

### Security
- [ ] Webhook signature verification is mandatory and implemented.
- [ ] SSL certificate is valid on webhook endpoint.
- [ ] Cashfree Integrity is accounted for (Android production apps installed from trusted stores).
- [ ] 2FA is enabled on Merchant Dashboard account.

## Quick diagnostic: "my payment isn't working"

1. Is the API returning an error?
   - `401 authentication_error`: check credentials and that the keys match the environment (A2).
   - `400 version_missing`: add the `x-api-version: 2026-01-01` header (B2).
   - `400` with a field-specific error: check required fields (B1).
   - `429 Too Many Requests`: rate limited; implement backoff (F1).
   - `502 bank_processing_failure`: bank-side issue. Retry or try a different payment method.
2. Order created but checkout does not open?
   - Did you pass `payment_session_id` to the frontend/mobile SDK (B3)?
   - Is the domain whitelisted (A4)?
   - Is the SDK environment set correctly (A2)?
3. Checkout opens but payment fails?
   - Check the specific error code in the response.
   - Cards: is PCI DSS enabled (S2S only)? Are the card details valid?
   - UPI: is the VPA valid? Is the expiry within 5–15 minutes?
   - Mobile: is `LSApplicationQueriesSchemes` configured on iOS (E3)?
4. Payment seems to succeed but the order is not fulfilled?
   - Are you verifying from the backend (C1)?
   - Is `order_status` actually `"PAID"`? Check `GET /orders/{order_id}`.
   - Is there a race between return URL and webhook (C3)?
5. Webhooks not arriving?
   - Is the endpoint configured in the dashboard (D2)? Are the right events subscribed?
   - Is it publicly accessible over HTTPS? Are Cashfree IPs whitelisted (D2)?
   - Check Dashboard > Developers > Webhooks > Logs.
6. Webhook signature verification fails?
   - Raw body or parsed JSON? This is the #1 cause (D1).
   - Correct secret key for the environment?
   - Is middleware parsing the body before your handler?
7. Mobile SDK callback not firing?
   - Registered BEFORE `doPayment()`, in the correct lifecycle method (E1)?
   - React Native: removed in `componentWillUnmount` (E8)?
8. Production payments blocked on Android? Is the app sideloaded? Use Play Store Internal Testing (E5).
9. Payout API signature mismatch or auth error?
   - Is the server on a static IP? Dynamic IPs change and break the whitelist (G2).
   - Multiple Payout accounts? Whitelist the IP in the account whose API keys you use (G1).
   - RSA-signed token older than 10 minutes? Regenerate it (G3).

## Links

- [Troubleshooting Overview](https://www.cashfree.com/docs/api-reference/integration-troubleshooting/overview-ts)
- [Webhook Troubleshooting](https://www.cashfree.com/docs/payments/online/webhooks/troubleshooting)
- [Webhook Security Checklist](https://www.cashfree.com/docs/payments/online/webhooks/security-checklist)
- [Webhook Signature Verification](https://www.cashfree.com/docs/payments/online/webhooks/signature-verification)
- [Rate Limits](https://www.cashfree.com/docs/api-reference/rate-limits)
- [Security Features](https://www.cashfree.com/docs/security)
- [Payment Monitoring & Troubleshooting](https://www.cashfree.com/docs/payments/quick-guide/payment)
- [Cashfree Integrity (Production Testing)](https://www.cashfree.com/docs/payments/online/mobile/misc/cashfree_integrity_prod_testing)
- [Integration FAQs](https://www.cashfree.com/docs/payments/online/mobile/integration-faqs)
