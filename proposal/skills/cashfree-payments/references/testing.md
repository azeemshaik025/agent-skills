# Testing and validation

Readiness checklist, sandbox test data for PG and Payouts, go-live checklists for PG, Payouts and Secure ID, webhook signature verification and error types to test.

## Before you say "production-ready"

**NEVER** say "production-ready", "ready to go live", "complete" or "done" before you go through this list and report the status of each item to the user. If any item is unmet, the verdict is "looks correct, but X is still required".

- [ ] **Domain / app whitelisted** on the production dashboard (HTTPS only). Without it, checkout silently fails in prod.
- [ ] **SDK initialised ONCE** at module / page load, never inside a click handler.
- [ ] **3-state Promise handling** for `cashfree.checkout` / `cashfree.pay`: `result.error` (including user dismissed modal), `result.redirect`, `result.paymentDetails`. A user-closed modal is not "payment failed".
- [ ] **Backend is the source of truth.** Fulfil only after `GET /pg/orders/{order_id}` returns `order_status === "PAID"`. No frontend-only fulfilment paths.
- [ ] **Webhook signature verified server-side** with the secret and the raw request body (`x-webhook-signature` + `x-webhook-timestamp`). No "trust the headers" shortcuts.
- [ ] **Webhook idempotency**: duplicate deliveries do not double-fulfil.
- [ ] **Dead code removed**, for example a `DOMContentLoaded` `?order_id` redirect handler is unreachable in a `_modal`-only app; delete it.
- [ ] **Env vars used; no hardcoded keys.** `CASHFREE_APP_ID` / `CASHFREE_SECRET_KEY` come from env, not source.
- [ ] **Sandbox → Production swap** is end to end: keys, mode flag (`Cashfree({ mode: "production" })`), base URL (`https://api.cashfree.com`), webhook URLs registered in the prod dashboard.
- [ ] **`return_url` is realistic.** No `localhost`, no literal `{order_id}` placeholder unless intended as a Cashfree template token (`{order_id}` rules: `references/web-checkout.md`).
- [ ] **Webhook IPs whitelisted on your firewall** if you have one. Sandbox and production IPs differ (`references/go-live.md`).
- [ ] **API version pinned consistently.** In the static/legacy call style, mixing `2026-01-01` on some calls and omitting it on others breaks signatures and response parsing. Pick one call style per client (`references/backend-sdks.md`).
- [ ] **Control flow branches on codes/enums, never on message text.** Decide from `order_status` / `payment_status` / `error_details.error_code` / `refund_status` etc. No `if (error_description === "...")` or `.includes("declined")`. Message strings are for display and logs only; they get reworded across API and SDK versions and silently break string matches (`references/troubleshooting.md`, C4).

If only one or two items are done, the integration is not ready. Say so. Agents have confidently called work production-ready while missing domain whitelisting or signature verification.

## Environments

Base URLs and auth headers: `references/getting-started.md`. PG endpoints are in `references/go-live.md`.

| Feature | Sandbox (Test) | Production |
|---|---|---|
| Payouts endpoint | `https://sandbox.cashfree.com/payout` | `https://api.cashfree.com/payout` (v2) or `https://payout-api.cashfree.com` (v1) |
| Secure ID endpoint | `https://sandbox.cashfree.com/verification` | `https://api.cashfree.com/verification` |
| API credentials | Sandbox App ID + Secret (prefix `TEST_`) | Production App ID + Secret (prefix `PROD_`) |
| KYC required | No | Yes, mandatory for live processing |
| Transactions | Simulated, no financial impact | Real-time payments and settlements |

Switch environments in the Merchant Dashboard with "Switch to Test" / "Switch to Prod" in the top-right corner.

## Sandbox test data: Payment Gateway

### Test cards (INR)

OTP for all test cards: `111000`. Expiry `03/2028`, CVV `123`, name `Test`.

| Scheme | Card type | Sub type | Card number 1 | Card number 2 |
|---|---|---|---|---|
| Visa | Debit | Retail | 4706131211212123 | 4062288312345026 |
| Visa | Credit | Retail | 4576238912771450 | 4444333322221111 |
| Visa | Credit | Premium | 4466050254381183 | 4136880012657791 |
| Visa | Credit | Corporate | 4074970084343075 | 4770355457382883 |
| Mastercard | Debit | Retail | 5409162669381034 | 5445856839524391 |
| Mastercard | Credit | Retail | 5105105105105100 | 5176539438527826 |
| Mastercard | Credit | Premium | 5242535837492075 | 5203860658394375 |
| Mastercard | Credit | Corporate | 5552190758372734 | 5506908329471983 |
| Rupay | Debit | Retail | 6074825972083818 | 6074828163369590 |
| Rupay | Credit | Retail | 6528591234543575 | 65292523412356 |

### Test UPI VPAs

| VPA | Result |
|---|---|
| `testsuccess@gocash` | Success |
| `testfailure@gocash` | Failed |
| `testinvalid@gocash` | Invalid VPA |
| `testdeclineuser@gocash` | Issue from user side |
| `testexpired@gocash` | User did not complete in time |
| `testtimeoutbank@gocash` | Issuing bank timeout |
| `testinsufficientfunds@gocash` | Insufficient funds |
| `testbankdeclined@gocash` | Bank declined |
| `testriskflagged@gocash` | Risk check declined |
| `testnetworkerror@gocash` | Network error |
| `testinvalidpin@gocash` | Wrong PIN |
| `testuserdropped@gocash` | Cancelled/unattempted |

### Test net banking

| Bank | Payment code | API code |
|---|---|---|
| TEST Bank | 3333 | TESTR |

### Test TPV (third-party validation)

- Net Banking: accountNumber `1111222233`, IFSC `TEST0001234`
- UPI success: `testtpvsuccess@gocash` (accountNumber `1111222233`, IFSC `TEST0001234`)
- UPI fail: `testtpvfail@gocash`

### Paylater and cardless EMI

- Mobile number `8714268343` (any provider).
- If PAN digits are asked: `1234`.
- If OTP is asked: `777777`.

### Preauthorisation

Create the order with `order_note` set to `preauth_transaction`, then capture or void with the Preauthorisation API. Supported for card and UPI via the Order Pay link channel.

### Token Vault test card BINs

Append any 10 digits to the BIN. Expiry: any future date. CVV: any 3 digits.

| Scheme | Card BINs |
|---|---|
| Visa | 470613, 457623, 436534, 415527, 466535 |
| Mastercard | 559423, 544405, 533983, 555219, 524877 |

### Unsupported in sandbox

PayPal and bank transfer payment modes are **not** supported in sandbox.

## Sandbox test data: Payouts

Standard OTP for all test requests: `111000`. SMS notifications are unavailable in the TEST environment.

### Bank accounts

| Account number | IFSC | Result |
|---|---|---|
| 026291800001191 | YESB0000262 | Success |
| 00011020001772 | HDFC0000001 | Success |
| 1233943142 | ICIC0000009 | Success |
| 000890289871772 | SCBL0036078 | Success |
| 000100289877623 | SBIN0008752 | Success |
| 2640101002729 | CNRR0002640 | Failure – Invalid IFSC |
| 026291800001190 | YESB0000262 | Failure – Invalid Account |
| 007711000031 | HDFC0000077 | Pending |
| 00224412311300 | YESB0000001 | Pending → Success |
| 7766666351000 | YESB0000001 | Pending → Failure |
| 7766671735000 | SBIN0000004 | Success → Reversed |
| 02014457596969 | CITI0000001 | Success → Reversed |
| 34978321547298 | KKBK0000001 | Timeout 25s → Success |

### UPI (Payouts)

| VPA | Result |
|---|---|
| `success@upi` | Successful UPI transfer |
| `failure@upi` | Failed UPI transfer |

### Wallets (Payouts)

| Phone number | Result |
|---|---|
| 9999999999 | Paytm successful transfer |
| 8888888888 | Paytm successful transfer |
| 7777777777 | AmazonPay successful transfer |
| 6666666666 | AmazonPay successful transfer |

### Cards (Payouts, Cashgram)

| Card number | Result |
|---|---|
| 4434260000000000 | Successful card transfer |
| 4434260000000001 | Failed card transfer |

## Go-live checklist: Payment Gateway

Complete all items before switching to production (https://www.cashfree.com/docs/payments/online/go-live/checklist). Step-by-step: `references/go-live.md`.

1. **Branding**: the checkout page reflects your brand colors and themes. Customize via Merchant Dashboard.
2. **Production API keys**: use production App ID and Secret Key (never in frontend/app code). Dashboard → Payment Gateway → Developers → API Keys.
3. **Domain/package whitelisting**: whitelist your production domain name or Android package. Non-whitelisted domains are blocked.
4. **Server-side order verification**: before confirming payment to the user, verify the final order status with Cashfree's server using the Get Order or Get Payment API.
5. **Webhook integration**: subscribe to webhooks for asynchronous payment status. After a webhook, call the Get Status API to verify.
6. **API and success-rate alerts**: subscribe on Dashboard → Payment Gateway → Developers → Rate Limits.
7. **Payment methods enabled**: confirm all desired methods. Dashboard → Payment Gateway → Settings → Payment Methods.
8. **App integrity check**: verify app integrity for production testing.

## Go-live checklist: Payouts

1. **Production credentials**: switch from TEST to PROD credentials (from the production dashboard).
2. **Production host URL**: change endpoint to `https://payout-api.cashfree.com` (v1) or `https://api.cashfree.com/payout` (v2).
3. **IP whitelisting**: whitelist your server's static IP to communicate with Cashfree.
4. **Production webhook endpoint**: configure your production webhook URL.
5. **Webhook signature verification**: **mandatory**. Do not go live without verifying webhook signatures.

## Go-live checklist: Secure ID (verification)

1. **Production credentials**: from the production Merchant Dashboard.
2. **Correct host URL**: switch from `https://sandbox.cashfree.com/verification` to `https://api.cashfree.com/verification`.
3. **IP whitelisting**: whitelist your IP address.
4. **Success-rate alerts**: set up SR alerts for API downtime notifications.

## Webhook signature verification

Mandatory for production. It prevents fraudulent notifications and payload tampering.

```
timestamp := <value from x-webhook-timestamp header>
signedPayload := timestamp + rawPayload
expectedSignature := Base64Encode(HMAC-SHA256(signedPayload, merchantSecretKey))
```

Compare `expectedSignature` with the `x-webhook-signature` header. The signature is computed over the **raw payload**, not the parsed one. Always verify against the raw body.

| Header | Description |
|---|---|
| `x-webhook-signature` | Cryptographic signature for payload verification |
| `x-webhook-timestamp` | Timestamp when the webhook was generated |
| `x-webhook-version` | API version of the webhook payload |

Node.js:

```javascript
const { Cashfree, CFEnvironment } = require("cashfree-pg");
const cashfree = new Cashfree(CFEnvironment.PRODUCTION, "{Client ID}", "{Client Secret Key}");

app.post('/webhook', function (req, res) {
  try {
    cashfree.PGVerifyWebhookSignature(
      req.headers["x-webhook-signature"],
      req.rawBody,
      req.headers["x-webhook-timestamp"]
    );
  } catch (err) {
    console.log(err.message);
  }
});
```

Go (v6+):

```go
signature := c.Request().Header.Get("x-webhook-signature")
timestamp := c.Request().Header.Get("x-webhook-timestamp")
body, _ := io.ReadAll(c.Request().Body)
rawBody := string(body)
_, err := cashfree.PGVerifyWebhookSignature(signature, rawBody, timestamp) // non-nil err on signature mismatch
```

PHP:

```php
$inputJSON = file_get_contents('php://input');
$expectedSig = getallheaders()['x-webhook-signature'];
$ts = getallheaders()['x-webhook-timestamp'];
$response = $cashfree->PGVerifyWebhookSignature($expectedSig, $inputJSON, $ts);
```

### Webhook security checklist

| Security control | Priority | Description |
|---|---|---|
| Public HTTPS endpoint | Mandatory | Endpoint must be publicly accessible over HTTPS |
| IP whitelisting | Highly recommended | Restrict traffic to Cashfree's known IP ranges |
| Signature verification | Highly recommended | Verify the HMAC signature on each request |
| SSL whitelisting (mTLS) | Optional | Configure mutual TLS |
| Authentication validation | Optional | Add Basic auth, Bearer tokens or custom headers |

## API best practices

1. Test in sandbox first. Use sandbox API keys from Dashboard → Payment Gateway → Developers → API Keys.
2. Use webhooks, not polling, to stay within rate limits.
3. Respect `x-ratelimit-retry`, `x-ratelimit-remaining` and `x-ratelimit-reset`. If rate-limited, stop requests temporarily.
4. Set `Connection: keep-alive`.
5. Use the official SDKs; they handle authentication, request/response formatting and error handling.
6. Use the latest API version via the `x-api-version` header (format `YYYY-MM-DD`).
7. Never expose keys in public repos or client-side code. Use environment variables.
8. Avoid concurrent requests from the same account; process sequentially.
9. Include a unique `x-request-id` header in each request.

## Error types to test

| Error type | Description |
|---|---|
| `authentication_error` | Invalid or missing authentication credentials |
| `invalid_request_error` | Malformed request or invalid parameters |
| `rate_limit_error` | Too many requests in a short time |
| `validation_error` | Request failed validation checks |
| `api_connection_error` | Network communication issue with the API server |
| `api_error` | General server error during request processing |
| `bad_gateway_error` | Invalid response from upstream server |

Key error codes:

- `order_id_invalid` / `order_not_found`: verify order IDs.
- `payment_session_id_invalid`: session expired or incorrect.
- `domain_name_refererString`: domain not whitelisted.
- `authentication_error`: wrong environment credentials.
- `order_already_paid`: duplicate payment attempt.

## Validation workflow

```
1. Set up sandbox environment
   └─ Get TEST_ credentials from Dashboard

2. Integrate APIs
   └─ Use sandbox base URLs
   └─ Use official SDKs where possible

3. Test all payment flows
   └─ Cards (Visa, MC, Rupay — success cases)
   └─ UPI (success, failure, timeout, insufficient funds, etc.)
   └─ Net Banking (TEST Bank)
   └─ EMI, Paylater, Cardless EMI
   └─ Preauthorisation (if applicable)
   └─ Refunds

4. Validate webhooks
   └─ Implement signature verification
   └─ Test all webhook event types
   └─ Verify using raw payload (not parsed)

5. Verify error handling
   └─ Test failure scenarios (invalid VPA, declined cards, timeouts)
   └─ Handle rate limit responses gracefully

6. Server-side order verification
   └─ Always call Get Order/Payment API before confirming to user

7. Run go-live checklist
   └─ Switch to PROD_ credentials
   └─ Update base URLs to production
   └─ Whitelist production domain/IP
   └─ Enable all required payment methods
   └─ Set up API alerts
   └─ Confirm webhook signature verification is active

8. Account activation
   └─ Complete KYC and document submission
   └─ Activation typically takes 24 working hours
```

## Documentation links

- Payment Gateway test data: https://www.cashfree.com/docs/api-reference/payments/data-to-test-integration
- Sandbox environment: https://www.cashfree.com/docs/payments/online/resources/sandbox-environment
- Go-live checklist (Payments): https://www.cashfree.com/docs/payments/online/go-live/checklist
- Go-live checklist (Payouts): https://www.cashfree.com/docs/payouts/payouts/integrations/payouts-go-live
- Go-live checklist (Secure ID): https://www.cashfree.com/docs/secure-id/get-started/integration/go-live-checklist
- Webhook signature verification: https://www.cashfree.com/docs/payments/online/webhooks/signature-verification
- Webhook security checklist: https://www.cashfree.com/docs/payments/online/webhooks/security-checklist
- API best practices: https://www.cashfree.com/docs/api-reference/payments/api-best-practices
- API errors reference: https://www.cashfree.com/docs/api-reference/payments/errors
- Quickstart guide: https://www.cashfree.com/docs/payments/quickstart-guide
- Payouts test data: https://www.cashfree.com/docs/payouts/payouts/integrations/data-to-test
- Cashgram test data: https://www.cashfree.com/docs/payouts/cashgram/integration/data-to-test-integration
- Account activation: https://www.cashfree.com/docs/help/account/account-activation
