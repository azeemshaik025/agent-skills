# Go-live

Sandbox-to-production steps, whitelisting rules, mobile production testing, the go-live checklist and common mistakes. Use after a working sandbox integration exists. Payouts, Subscriptions and other non-PG products have their own go-live steps.

Run `references/security-review.md` before going live. Treat an unresolved Critical/High finding as a go-live blocker.

## What changes

Base URLs and auth headers: `references/getting-started.md`. Sandbox `https://sandbox.cashfree.com/pg`, production `https://api.cashfree.com/pg`.

| Aspect | Sandbox | Production |
|---|---|---|
| API endpoint | `https://sandbox.cashfree.com/pg` | `https://api.cashfree.com/pg` |
| API credentials | `TEST_` prefix | `PROD_` prefix |
| KYC | Not required | Mandatory |
| Transactions | Simulated | Real payments |
| Domain/app whitelisting | Not required | Mandatory |
| Webhook IPs | `52.66.25.127`, `15.206.45.168` | `52.66.101.190`, `3.109.102.144`, `18.60.134.245`, `18.60.183.142` |
| Rate limits | Lower | Higher |
| Cashfree Integrity (mobile) | Always passes | Blocks sideloaded apps |

Five code/config changes:

1. API base URL: sandbox to production endpoint.
2. API credentials: `TEST_` to `PROD_` keys.
3. SDK environment constant: `SANDBOX` to `PRODUCTION`.
4. Webhook IP whitelist: sandbox IPs to production IPs.
5. Test data: remove hardcoded test cards, UPI VPAs and bank codes.

Four dashboard actions:

1. Complete KYC (business verification and documents).
2. Generate production API keys (dashboard, 2FA).
3. Whitelist the production domain or app package.
4. Enable payment methods.

## Steps

Follow in order. Do not skip any.

### 1. Complete KYC and activate the account

1. Log in to the [Merchant Dashboard](https://merchant.cashfree.com).
2. Switch to **Production** (top-right corner).
3. Submit the required business documents.
4. Wait for approval.

You cannot generate production keys or process live payments until KYC is approved.

### 2. Generate production API keys

1. Production dashboard → Payment Gateway > Developers > API Keys.
2. Click Generate API Keys.
3. Complete 2FA.
4. Download and store the keys. They start with `PROD_`.

Store keys in environment variables or a secrets manager, never in source code.

### 3. Whitelist your domain or app

1. Production dashboard → Payment Gateway > Developers > Whitelisting.
2. Click Add New.
3. Select Domain name (websites) or App package (mobile apps).
4. Enter the value and confirm.

Processing is typically within 24 hours. Use the support form for urgent requests.

Website domain rules:

| Example | Status | Notes |
|---|---|---|
| `https://www.yoursite.com` | Allowed | HTTPS required |
| `https://www.yoursite.com/` | Allowed | Trailing slash permitted |
| `https://www.yoursite.com/checkout` | Allowed | HTTPS with path allowed |
| `www.yoursite.com` | **Not allowed** | Missing HTTPS protocol |
| `http://www.yoursite.com` | **Not allowed** | HTTP not secure enough |
| `https://www.yoursite.com:8000/` | **Not allowed** | Custom ports not supported |
| `https://sandbox.cashfree.com` | **Not allowed** | Sandbox/test environments not allowed |

Website requirements for approval:

- A Contact Us page.
- A Terms and Conditions page.
- A Refunds and Cancellations page.
- Products or services listed.
- Product or service pricing in Indian Rupees (INR).

Mobile app rules:

| Example | Status | Notes |
|---|---|---|
| `https://play.google.com/store/apps/details?id=com.yourapp` | Allowed | Google Play Store link |
| `https://apps.apple.com/in/app/your-app/id123456` | Allowed | Apple App Store link |
| `com.yourapp.package` | **Not allowed** | Package name alone not accepted |
| Third-party APK/IPA links | **Not allowed** | Must be official stores |
| Shortened/redirected URLs | **Not allowed** | Destination cannot be verified |

### 4. Update code: credentials and environment

Backend SDK. With an SDK, change the environment constant and credential values; the SDK handles the base URL.

Node.js:

```javascript
import { Cashfree, CFEnvironment } from "cashfree-pg";

// BEFORE (Sandbox)
const cashfree = new Cashfree(
  CFEnvironment.SANDBOX,
  "TEST_xxxxxxxxxxxxx",
  "TEST_xxxxxxxxxxxxx"
);

// AFTER (Production)
const cashfree = new Cashfree(
  CFEnvironment.PRODUCTION,
  process.env.CASHFREE_APP_ID,       // "PROD_xxxxxxxxxxxxx"
  process.env.CASHFREE_SECRET_KEY    // "PROD_xxxxxxxxxxxxx"
);
```

Python (v6+):

```python
# BEFORE (Sandbox)
cashfree = Cashfree(
    XEnvironment=Cashfree.SANDBOX,
    XClientId="TEST_xxxxxxxxxxxxx",
    XClientSecret="TEST_xxxxxxxxxxxxx",
)

# AFTER (Production)
import os
cashfree = Cashfree(
    XEnvironment=Cashfree.PRODUCTION,
    XClientId=os.environ["CASHFREE_APP_ID"],         # "PROD_xxxxxxxxxxxxx"
    XClientSecret=os.environ["CASHFREE_SECRET_KEY"], # "PROD_xxxxxxxxxxxxx"
)
```

Java:

```java
// BEFORE (Sandbox)
Cashfree cashfree = new Cashfree(Cashfree.SANDBOX,
    "TEST_xxxxxxxxxxxxx", "TEST_xxxxxxxxxxxxx", null, null, null);

// AFTER (Production)
Cashfree cashfree = new Cashfree(Cashfree.PRODUCTION,
    System.getenv("CASHFREE_APP_ID"), System.getenv("CASHFREE_SECRET_KEY"), null, null, null);
```

Go (v6+):

```go
import cashfreepg "github.com/cashfree/cashfree-pg/v6"

// BEFORE (Sandbox)
clientId := "TEST_xxxxxxxxxxxxx"
clientSecret := "TEST_xxxxxxxxxxxxx"
env := cashfreepg.SANDBOX
cashfree := cashfreepg.Cashfree{
    XEnvironment:  &env,
    XClientId:     &clientId,
    XClientSecret: &clientSecret,
}

// AFTER (Production)
clientId = os.Getenv("CASHFREE_APP_ID")       // "PROD_xxxxxxxxxxxxx"
clientSecret = os.Getenv("CASHFREE_SECRET_KEY") // "PROD_xxxxxxxxxxxxx"
env = cashfreepg.PRODUCTION
cashfree = cashfreepg.Cashfree{
    XEnvironment:  &env,
    XClientId:     &clientId,
    XClientSecret: &clientSecret,
}
```

PHP:

```php
// BEFORE (Sandbox)
$cashfree = new \Cashfree\Cashfree(\Cashfree\Cashfree::$SANDBOX,
    "TEST_xxxxxxxxxxxxx", "TEST_xxxxxxxxxxxxx", "", "", "", true);

// AFTER (Production)
$cashfree = new \Cashfree\Cashfree(\Cashfree\Cashfree::$PRODUCTION,
    $_ENV["CASHFREE_APP_ID"], $_ENV["CASHFREE_SECRET_KEY"], "", "", "", true);
```

.NET:

```csharp
// BEFORE (Sandbox)
var cashfree = new Cashfree(Cashfree.SANDBOX,
    "TEST_xxxxxxxxxxxxx", "TEST_xxxxxxxxxxxxx", null, null, null, null);

// AFTER (Production)
var cashfree = new Cashfree(Cashfree.PRODUCTION,
    Environment.GetEnvironmentVariable("CASHFREE_APP_ID"), Environment.GetEnvironmentVariable("CASHFREE_SECRET_KEY"), null, null, null, null);
```

Raw REST (cURL). Change the base URL and the credentials. With raw HTTP, change both `sandbox.cashfree.com` to `api.cashfree.com` and the credentials.

```bash
# Sandbox → Production
# URL: sandbox.cashfree.com/pg → api.cashfree.com/pg
# Headers: TEST_xxx → PROD_xxx
```

Mobile SDK. Change only the environment constant in `CFSession`; the mobile SDK does not use API credentials.

```java
// Android: CFSession.Environment.SANDBOX → CFSession.Environment.PRODUCTION
// iOS:     .SANDBOX → .PRODUCTION
// Flutter: CFEnvironment.SANDBOX → CFEnvironment.PRODUCTION
// RN:      CFEnvironment.SANDBOX → CFEnvironment.PRODUCTION
// Cordova: "SANDBOX" → "PRODUCTION"
```

### 5. Update webhook configuration

1. Update the webhook IP whitelist on your firewall: remove sandbox IPs, add production IPs (`52.66.101.190`, `3.109.102.144`, `18.60.134.245`, `18.60.183.142`). Port 443, HTTPS only.
2. Configure webhook endpoints in the Production dashboard. They do NOT carry over from sandbox, even for a publicly accessible endpoint.
3. The endpoint must use HTTPS.
4. Signature verification uses the right key automatically if you read it from env vars. If verification fails, check that you use the production `x-client-secret` and the raw request body.

### 6. Remove test data

| Test data | Values to remove |
|---|---|
| Test cards | `4706131211212123`, `4576238912771450`, `5105105105105100`, `4111111111111111` |
| Test UPI | `testsuccess@gocash`, `testfailure@gocash` |
| Test net banking | Bank code `3333`, bank name `TESTR` |
| Sandbox URLs | Any hardcoded `sandbox.cashfree.com` |

### 7. Verify payment methods, alerts and branding

1. Production dashboard → Payment Gateway > Settings > Payment Methods. Verify all desired methods are enabled. A method that works in sandbox but not production is usually disabled here. PayPal and bank transfer are not supported in sandbox but work in production if enabled. If a method is missing, use the [Support Form](https://merchant.cashfree.com/merchants/landing?env=prod&raise_issue=1).
2. Production dashboard → Payment Gateway > Developers > API Logs and Alerts. Configure API Alerts for error rates and rate limits. Recommended:
   - Create Order API error rate > 5%: High severity.
   - Pay Order API error rate > 10%: High severity.
   - Rate limit remaining < 10%: Medium severity.
3. Customize checkout branding via the Merchant Dashboard or SDK theme configuration. Clear branding improves conversion.

### 8. Final verification

Before accepting real payments:

1. Make a small real payment (for example ₹1) with a real card or UPI ID.
2. Verify it in the Production dashboard under Transactions.
3. Verify your webhook endpoint receives `PAYMENT_SUCCESS_WEBHOOK`.
4. Verify the backend reads `order_status: "PAID"`.
5. Process a test refund to verify the refund flow end to end.

## Mobile production testing (Cashfree Integrity)

In Production, apps installed from sources other than the Play Store are blocked:

```json
{
  "message": "com.google.android.packageinstaller is not a trusted source. App should be installed from play store or another whitelisted app store.",
  "code": "installer_package_not_approved",
  "type": "feature_not_enabled"
}
```

Affected platforms: Android, React Native, Flutter, Cordova, Ionic, Capacitor. In Sandbox, integrity checks always pass; the issue appears only in Production.

To test in Production:

1. Upload your app bundle/APK to the Play Store Internal Testing track.
2. Create a tester email list in Play Console > Internal Testing > Testers tab.
3. Share the invitation link with testers.
4. Testers accept the invitation and download the app from the Play Store.
5. Ensure the Android device has Developer Mode enabled.

## Go-live checklist

Surface every item to the developer before calling the integration ready.

### Dashboard
- [ ] KYC completed and approved
- [ ] Production API keys generated (2FA)
- [ ] Domain/app whitelisted
- [ ] Webhooks configured in production
- [ ] Payment methods enabled
- [ ] API alerts configured

### Code
- [ ] Base URL: `sandbox.cashfree.com/pg` → `api.cashfree.com/pg`
- [ ] Credentials: `TEST_` → `PROD_` (in env vars)
- [ ] SDK environment: `SANDBOX` → `PRODUCTION`
- [ ] All test data removed
- [ ] All sandbox URLs removed from return_url, notify_url

### Infrastructure
- [ ] Webhook IPs updated to production
- [ ] Webhook endpoint uses HTTPS
- [ ] Signature verification uses production secret

### Verification
- [ ] Security review run (`references/security-review.md`) — no unresolved Critical/High payment-flow findings
- [ ] Small real payment (₹1) processed
- [ ] Payment appears in production dashboard
- [ ] Webhook received and signature verified
- [ ] Backend reads `order_status: "PAID"` correctly
- [ ] Test refund processed
- [ ] Mobile app tested via Play Store Internal Testing (if applicable)

## Rules

Before switching to production, audit the payment flow for the common merchant mistakes: trusting client-side payment status, amount tampering, missing or weak webhook signature verification, exposed or hardcoded secrets, secrets in logs, vulnerable dependencies.

- **NEVER** hardcode production credentials in source code.
- **NEVER** commit `PROD_` credentials to version control.
- **NEVER** expose `x-client-secret` in frontend or mobile code.
- **NEVER** use `TEST_` credentials in production (payments fail).
- **NEVER** use `PROD_` credentials in sandbox (real charges).
- **NEVER** skip webhook signature verification in production.
- Environment selection: developing or testing uses `SANDBOX` with `TEST_` credentials; real payments use `PRODUCTION` with `PROD_` credentials; testing a production mobile app uses the Play Store Internal Testing track.

## Common go-live mistakes

| Mistake | Consequence | Fix |
|---|---|---|
| Changed credentials but not environment constant | SDK sends prod creds to sandbox URL (or vice versa) | Update environment constant, credentials, AND base URL together |
| `TEST_` credentials with production URL | `401 authentication_error` on every call | Use `PROD_` credentials from production dashboard |
| `PROD_` credentials with sandbox URL | Sandbox rejects production credentials | Match credentials to correct environment |
| Forgot to whitelist production domain | Checkout page blocked | Whitelist HTTPS domain in Production dashboard |
| HTTP domain instead of HTTPS | Whitelisting rejected | Only HTTPS URLs accepted |
| Forgot webhooks in production dashboard | No notifications for real payments | Configure separately in Production (sandbox doesn't carry over) |
| Webhook IP whitelist still has sandbox IPs | Production webhooks blocked by firewall | Update to: `52.66.101.190`, `3.109.102.144`, `18.60.134.245`, `18.60.183.142` |
| Webhook verification uses sandbox secret | All signatures fail | Use production `x-client-secret` |
| Hardcoded test data in code | Test instruments don't exist in production | Remove all test cards, UPI VPAs, bank codes |
| Sideloading APK for production testing | `installer_package_not_approved` | Use Play Store Internal Testing track |
| KYC not completed | Cannot generate prod keys or process payments | Complete KYC first |
| Payment methods not enabled | Methods fail despite working in sandbox | Enable in Production dashboard > Settings |
| Not verifying payment from backend | Fulfilling failed/pending payments, real financial loss | Always call `GET /orders/{order_id}` before fulfilling |
| Hardcoded `sandbox.cashfree.com` in URLs | Webhooks and redirects go to sandbox | Update all URLs to production domain |
| No API alerts configured | Issues go unnoticed until customers complain | Set up in Dashboard > Developers > API Logs and Alerts |

## Production rate limits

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

Increase via Merchant Dashboard > Payment Gateway > Developers > Rate Limits.

## API best practices for production

- Use `Connection: keep-alive` to reuse HTTP connections.
- Use webhooks instead of polling to stay within rate limits.
- Include `x-request-id` in every request for debugging and support.
- Use `x-idempotency-key` for safe retries on Create Order and Pay Order.
- Avoid concurrent requests from the same account; use a queue if needed.
- Use the latest API version (`x-api-version: 2026-01-01`; pin `2025-01-01` only for the previous contract).

## Links

- [Go-Live Checklist](https://www.cashfree.com/docs/payments/online/go-live/checklist)
- [Domain/App Whitelisting](https://www.cashfree.com/docs/payments/online/go-live/whitelist)
- [API Logs and Alerts](https://www.cashfree.com/docs/payments/online/go-live/api-logs)
- [Sandbox Environment & Test Data](https://www.cashfree.com/docs/payments/online/resources/sandbox-environment)
- [Authentication & API Keys](https://www.cashfree.com/docs/api-reference/authentication)
- [API Best Practices](https://www.cashfree.com/docs/api-reference/payments/api-best-practices)
- [Cashfree Integrity (Mobile Testing)](https://www.cashfree.com/docs/payments/online/mobile/misc/cashfree_integrity_prod_testing)
- [Merchant Dashboard](https://merchant.cashfree.com)
