# Subscriptions

Recurring payments and mandates: plans, subscriptions, authorization, charges, lifecycle states, cut-off timelines, webhooks, web and mobile checkout SDKs, refunds.

Subscriptions use the PG base URLs and keys; see `getting-started.md`. Generate API keys in Merchant Dashboard → Payment Gateway → Developers → API Keys. Sandbox base URL is `https://sandbox.cashfree.com/pg`, production is `https://api.cashfree.com/pg`.

```
x-client-id: <YOUR_CLIENT_ID>
x-client-secret: <YOUR_CLIENT_SECRET>
x-api-version: 2026-01-01
Content-Type: application/json
```

## Concepts and flow

| Term | Meaning |
|---|---|
| Mandate | Contract between merchant and customer authorizing recurring debits up to a maximum amount |
| Plan | Template defining billing terms (frequency, amount, currency) |
| Subscription | Relationship between a customer and a plan |
| Authorization | Customer's initial approval of the mandate |
| Charge | One recurring payment debit |

Flow: create plan (optional) → create subscription → customer authorization → raise charges → handle webhooks → manage lifecycle. All of it is RBI-compliant.

- Periodic subscriptions debit a fixed amount at fixed intervals (daily, weekly, monthly, yearly): memberships, regular service charges, recurring deliveries.
- On-demand subscriptions debit variable amounts at any time up to the mandate maximum: utility bills, usage-based billing.

## Payment methods

| Payment method | Max mandate amount | Frequencies | Authorization |
|---|---|---|---|
| eNACH (Net Banking/Debit Card/Aadhaar) | ₹1,00,00,000 | Daily, Weekly, Monthly, Yearly, Ad-hoc | Net banking, debit card, or Aadhaar |
| UPI Autopay | ₹15,000 (no AFA) / ₹1,00,000 (with AFA) | Daily, Weekly, Monthly, Ad-hoc | UPI PIN |
| Card — Indian (Visa, Mastercard, RuPay) | ₹15,000 (no AFA) / ₹1,00,00,000 (with AFA) | Weekly, Monthly, Yearly, Ad-hoc | OTP or 2FA |
| Card — International (Visa, Mastercard) | ₹1,00,00,000 | Weekly, Monthly, Yearly, Ad-hoc | OTP or 2FA |
| Physical NACH | ₹1,00,00,000 | Daily, Weekly, Monthly, Yearly, Ad-hoc | Physical signature |

NPCI guidelines (effective Aug 1, 2025): UPI Autopay runs only in non-peak hours: before 10:00 AM, 1:00–5:00 PM, or after 9:30 PM.

eNACH account eligibility:

- Only individual accounts (savings and current with a single signatory) are supported.
- Corporate current accounts with multiple signatories must use Physical NACH.
- The eNACH authorization amount is zero (0): no charge during authorization.

UPI Autopay intent apps:

| App | Android | iOS |
|---|---|---|
| Paytm | Yes | Yes |
| GPay | Yes | Yes |
| PhonePe | Yes | Yes |
| AmazonPay | Yes | Yes |

## Create a plan

Plans are optional; you can create a subscription directly with inline plan details.

```bash
curl --request POST \
  --url https://sandbox.cashfree.com/pg/plans \
  --header 'x-api-version: 2026-01-01' \
  --header 'x-client-id: YOUR_CLIENT_ID' \
  --header 'x-client-secret: YOUR_CLIENT_SECRET' \
  --header 'content-type: application/json' \
  --data '{
    "plan_id": "plan_premium",
    "plan_name": "Premium Plan",
    "plan_type": "PERIODIC",
    "plan_currency": "INR",
    "plan_max_amount": 1000,
    "plan_recurring_amount": 100,
    "plan_intervals": 1,
    "plan_interval_type": "MONTH"
  }'
```

Node.js:

```javascript
const options = {
  method: 'POST',
  headers: {
    'accept': 'application/json',
    'content-type': 'application/json',
    'x-api-version': '2026-01-01',
    'x-client-id': 'YOUR_CLIENT_ID',
    'x-client-secret': 'YOUR_CLIENT_SECRET'
  },
  body: JSON.stringify({
    plan_id: 'plan_premium',
    plan_name: 'Premium Plan',
    plan_type: 'PERIODIC',
    plan_currency: 'INR',
    plan_max_amount: 1000,
    plan_recurring_amount: 100,
    plan_intervals: 1,
    plan_interval_type: 'MONTH'
  })
};
const response = await fetch('https://sandbox.cashfree.com/pg/plans', options);
```

Python:

```python
import requests

url = "https://sandbox.cashfree.com/pg/plans"
payload = {
    "plan_id": "plan_premium",
    "plan_name": "Premium Plan",
    "plan_type": "PERIODIC",
    "plan_currency": "INR",
    "plan_max_amount": 1000,
    "plan_recurring_amount": 100,
    "plan_intervals": 1,
    "plan_interval_type": "MONTH"
}
headers = {
    "accept": "application/json",
    "content-type": "application/json",
    "x-api-version": "2026-01-01",
    "x-client-id": "YOUR_CLIENT_ID",
    "x-client-secret": "YOUR_CLIENT_SECRET"
}
response = requests.post(url, json=payload, headers=headers)
```

On-demand plan:

```bash
curl --request POST \
  --url https://sandbox.cashfree.com/pg/plans \
  --header 'x-api-version: 2026-01-01' \
  --header 'x-client-id: YOUR_CLIENT_ID' \
  --header 'x-client-secret: YOUR_CLIENT_SECRET' \
  --header 'content-type: application/json' \
  --data '{
    "plan_id": "plan_ondemand",
    "plan_name": "On-Demand Plan",
    "plan_type": "ON_DEMAND",
    "plan_currency": "INR",
    "plan_max_amount": 5000
  }'
```

Fetch a plan with `GET /pg/plans/{plan_id}`.

## Create a subscription

`POST /pg/subscriptions`

| Field | Required | Description |
|---|---|---|
| `subscription_id` | Yes | Unique subscription identifier |
| `customer_details.customer_email` | Yes | Customer email (for notifications) |
| `customer_details.customer_phone` | Yes | Customer phone (for notifications) |
| `plan_details.plan_id` | Conditional | Existing plan ID (or provide inline plan) |
| `authorization_details.authorization_amount` | No | Initial authorization charge |
| `authorization_details.authorization_amount_refund` | No | Refund auth amount after success |
| `subscription_meta.return_url` | No | Redirect URL after authorization |
| `subscription_expiry_time` | No | ISO 8601 expiry timestamp |
| `subscription_first_charge_time` | No | ISO 8601 first charge date (periodic only) |

```bash
curl --request POST \
  --url https://sandbox.cashfree.com/pg/subscriptions \
  --header 'x-api-version: 2026-01-01' \
  --header 'x-client-id: YOUR_CLIENT_ID' \
  --header 'x-client-secret: YOUR_CLIENT_SECRET' \
  --header 'content-type: application/json' \
  --data '{
    "subscription_id": "sub_unique_id",
    "customer_details": {
      "customer_name": "John Doe",
      "customer_email": "john@example.com",
      "customer_phone": "9999999999"
    },
    "plan_details": { "plan_id": "plan_premium" },
    "authorization_details": {
      "authorization_amount": 1,
      "authorization_amount_refund": true
    },
    "subscription_meta": {
      "return_url": "https://yoursite.com/return",
      "notification_channel": ["EMAIL", "SMS"]
    },
    "subscription_expiry_time": "2028-12-24T14:15:22Z"
  }'
```

The response includes `subscription_session_id` for the frontend checkout SDK.

## Other subscription and payment endpoints

- Fetch subscription: `GET /pg/subscriptions/{subscription_id}`
- Upload physical NACH form: `POST /pg/subscriptions/{subscription_id}/upload` (signature-based NACH registration forms)
- Get payment methods: `GET /pg/subscriptions/{subscription_id}/payment-methods` (available methods for subscription creation)
- Transaction summary: `GET /pg/subscriptions/{subscription_id}/transaction-summary` (downloadable report)
- Fetch payment: `GET /pg/subscriptions/{subscription_id}/payments/{payment_id}`
- Fetch payments for a mandate: `GET /pg/subscriptions/{subscription_id}/payments`
- Manage payment: `POST /pg/subscriptions/{subscription_id}/payments/{payment_id}/manage` (retry failed payments or cancel pending charges)
- Create refund: `POST /pg/subscriptions/{subscription_id}/refunds`
- Fetch refund: `GET /pg/subscriptions/{subscription_id}/refunds/{refund_id}`

## Manage a subscription

`POST /pg/subscriptions/{subscription_id}/manage`

```bash
# Cancel
curl --request POST --url https://sandbox.cashfree.com/pg/subscriptions/sub_unique_id/manage \
  --header 'content-type: application/json' --data '{ "action": "CANCEL" }'

# Pause (periodic only)
curl --request POST --url https://sandbox.cashfree.com/pg/subscriptions/sub_unique_id/manage \
  --header 'content-type: application/json' --data '{ "action": "PAUSE" }'

# Reactivate
curl --request POST --url https://sandbox.cashfree.com/pg/subscriptions/sub_unique_id/manage \
  --header 'content-type: application/json' --data '{ "action": "ACTIVATE" }'

# Change plan (periodic only — amount can't exceed original plan max)
curl --request POST --url https://sandbox.cashfree.com/pg/subscriptions/sub_unique_id/manage \
  --header 'content-type: application/json' --data '{ "action": "CHANGE_PLAN", "plan_id": "new_plan_id" }'
```

`CHANGE_PLAN` and `PAUSE` are not supported for on-demand subscriptions.

## Raise a charge

`POST /pg/subscriptions/pay`

| Field | Required | Description |
|---|---|---|
| `subscription_id` | Yes | Subscription to charge |
| `payment_id` | Yes | Unique payment identifier |
| `payment_type` | Yes | `"CHARGE"` for recurring, `"AUTH"` for authorization |
| `payment_amount` | Yes | Amount to charge |
| `payment_schedule_date` | No | ISO 8601 scheduled charge date |

```bash
curl --request POST \
  --url https://sandbox.cashfree.com/pg/subscriptions/pay \
  --header 'x-api-version: 2026-01-01' \
  --header 'x-client-id: YOUR_CLIENT_ID' \
  --header 'x-client-secret: YOUR_CLIENT_SECRET' \
  --header 'content-type: application/json' \
  --data '{
    "subscription_id": "sub_unique_id",
    "payment_id": "payment_001",
    "payment_type": "CHARGE",
    "payment_amount": 100,
    "payment_schedule_date": "2025-11-30T14:15:22Z"
  }'
```

### Cut-off timelines for raising a charge

| Charge raised | Scheduled for | NACH | UPI Autopay | SI on Indian Cards | SI on Intl Cards |
|---|---|---|---|---|---|
| T: 00:00–06:59 | null | Raised on T | Not Allowed | Not Allowed | Raised on T |
| T: 07:00–11:59 | null | Raised on T+1 | Not Allowed | Not Allowed | Raised on T+1 |
| T: 00:00–06:59 | T | Raised on T | Not Allowed | Not Allowed | Raised on T |
| T: 07:00–11:59 | T | Not Allowed | Not Allowed | Not Allowed | Not Allowed |
| T: 00:00–20:59 | T+1 | Raised on T+1 | Raised on T+1 | Raised on T+1 | Raised on T+1 |
| T: 21:00–23:59 | T+1 | Raised on T+1 | Not Allowed | Not Allowed | Raised on T+1 |
| T: 00:00–23:59 | T+n (2–14) | Raised on T+n | Raised on T+n | Raised on T+n | Raised on T+n |
| T: 00:00–23:59 | T+15 | Not Allowed | Not Allowed | Not Allowed | Not Allowed |

### Charge transaction states

| State | Description |
|---|---|
| `INITIALIZED` | Transaction initialized |
| `PENDING` | Being processed, sent to bank |
| `SUCCESS` | Completed successfully |
| `FAILED` | Failed |
| `CANCELLED` | On-demand transaction cancelled |

Retry policy: UPI Autopay has a 1+3 retry mechanism (up to 3 retries at hourly intervals). eNACH and Card do not retry automatically.

## Lifecycle

Authorization states:

| State | Description |
|---|---|
| `INITIALIZED` | Authorization request created |
| `PENDING` | Customer needs to act; bank must confirm |
| `SUCCESS` | Customer completed and approved |
| `FAILED` | Failed (decline, timeout, errors) |

Subscription states:

| State | Description | Terminal? |
|---|---|---|
| `INITIALIZED` | Created, awaiting customer authorization | No |
| `BANK_APPROVAL_PENDING` | Customer authorized, bank confirmation pending (24–48 hrs for NACH) | No |
| `ACTIVE` | Bank fully authorized, ready for payment collection | No |
| `ON_HOLD` | Failed recurring payment (NACH/Cards only) | No |
| `PAUSED` | Merchant paused (periodic only) | No |
| `CUSTOMER_PAUSED` | Customer paused from UPI app | No |
| `COMPLETED` | Subscription cycle completed | Yes |
| `CUSTOMER_CANCELLED` | Customer cancelled at bank | Yes |
| `EXPIRED` | Reached expiry date | Yes |
| `LINK_EXPIRED` | Authorization link expired | Yes |
| `CARD_EXPIRED` | Authorized card expired | Yes |
| `CANCELLED` | Merchant cancelled | Yes |

First charge date (FCD) rules. T = the date the customer completes authorization.

| Payment mode | Authorization time | Nearest possible debit date |
|---|---|---|
| UPI Autopay | Before 9:00 PM | T + 1 |
| UPI Autopay | After 9:00 PM | T + 2 |
| Cards | Before 9:00 PM | T + 1 |
| Cards | After 9:00 PM | T + 2 |
| eNACH | Anytime | T + 4 |

## Web checkout

```html
<script src="https://sdk.cashfree.com/js/v3/cashfree.js"></script>
```

```javascript
const cashfree = Cashfree({ mode: "sandbox" }); // or "production"

document.getElementById("payButton").addEventListener("click", function() {
  cashfree.subscriptionsCheckout({
    subsSessionId: "subscription_session_id_from_backend",
    redirectTarget: "_blank" // or "_self"
  }).then(function(result) {
    if (result.error) console.error(result.error.message);
  });
});
```

## Mobile SDKs

All mobile subscription flows need the manifest flag `cashfree_subscription_flow_enable` on Android.

### Android

Gradle:

```groovy
implementation 'com.cashfree.pg:api:2.4.0'
```

Android Manifest (required):

```xml
<application>
  <meta-data
    android:name="cashfree_subscription_flow_enable"
    android:value="true"
    tools:replace="android:value"/>
</application>
```

Kotlin:

```kotlin
val cfSubsSession = CFSubscriptionSessionBuilder()
    .setEnvironment(CFSubscriptionSession.Environment.SANDBOX)
    .setSubscriptionSessionID(subscription_session_id)
    .setSubscriptionId(subscription_id)
    .build()

val cfTheme = CFWebCheckoutThemeBuilder()
    .setNavigationBarBackgroundColor("#6A3FD3")
    .build()

val cfSubscriptionPayment = CFSubscriptionCheckoutBuilder()
    .setSubscriptionSession(cfSubsSession)
    .setSubscriptionUITheme(cfTheme)
    .build()

CFPaymentGatewayService.getInstance().setSubscriptionCheckoutCallback(this)
CFPaymentGatewayService.getInstance().doPayment(this, cfSubscriptionPayment)

override fun onSubscriptionVerify(cfSubscriptionResponse: CFSubscriptionResponse) {
    Log.d("onSubscriptionVerify", "verifyPayment triggered")
}
override fun onSubscriptionFailure(cfErrorResponse: CFErrorResponse) {
    Log.e("onSubscriptionFailure", cfErrorResponse.message)
}
```

Java:

```java
CFSubscriptionSession cfSubsSession = new CFSubscriptionSession.CFSubscriptionSessionBuilder()
    .setEnvironment(CFSubscriptionSession.Environment.SANDBOX)
    .setSubscriptionSessionID(subscription_session_id)
    .setSubscriptionId(subscription_id)
    .build();

CFSubscriptionPayment cfSubscriptionPayment = new CFSubscriptionPayment.CFSubscriptionCheckoutBuilder()
    .setSubscriptionSession(cfSubsSession)
    .build();

CFPaymentGatewayService.getInstance().setSubscriptionCheckoutCallback(this);
CFPaymentGatewayService.getInstance().doPayment(this, cfSubscriptionPayment);
```

### iOS

CocoaPods:

```ruby
pod 'CashfreePG', '2.4.0'
```

`Info.plist` (for UPI intent):

```xml
<key>LSApplicationQueriesSchemes</key>
<array>
  <string>phonepe</string><string>tez</string><string>paytmmp</string>
  <string>bhim</string><string>amazonpay</string><string>credpay</string>
</array>
```

Swift:

```swift
do {
    let session = try CFSubscriptionSession.CFSubscriptionSessionBuilder()
        .setEnvironment(CFENVIRONMENT.SANDBOX)
        .setSubscriptionId(subscription_id)
        .setSubscriptionSessionId(subscription_session_id)
        .build()
    let payment = try CFSubscriptionPayment.CFSubscriptionPaymentBuilder()
        .setSession(session).build()
    let pgService = CFPaymentGatewayService.getInstance()
    pgService.setCallback(self)
    try pgService.startSubscription(payment)
} catch let e { print("Error: \(e.localizedDescription)") }

extension ViewController: CFResponseDelegate {
    func onError(_ error: CFErrorResponse, order_id: String) { print("Error", order_id) }
    func verifyPayment(order_id: String) { print("Subscription verifyPayment", order_id) }
}
```

### Flutter

`pubspec.yaml`:

```yaml
dependencies:
  flutter_cashfree_pg_sdk: 2.4.0+52
```

Android Manifest (required for Flutter and React Native):

```xml
<meta-data android:name="cashfree_subscription_flow_enable" android:value="true" tools:replace="android:value"/>
```

Dart:

```dart
try {
    var subscriptionSession = CFSubscriptionSessionBuilder()
        .setEnvironment(CFEnvironment.SANDBOX)
        .setSubscriptionId(subscriptionId)
        .setSubscriptionSessionId(subscriptionSessionId)
        .build();

    var cfSubscriptionCheckout = CFSubscriptionPaymentBuilder()
        .setSession(subscriptionSession!)
        .build();

    cfPaymentGatewayService.doPayment(cfSubscriptionCheckout);
} on CFException catch (e) { print(e.message); }

void onSubscriptionVerify(String subscriptionId) {
    print("Verify Subscription ===> $subscriptionId");
}
void onSubscriptionFailure(CFErrorResponse errorResponse, String data) {
    print("Failure in subscription flow");
}
```

### React Native

```bash
npm install react-native-cashfree-pg-sdk
```

TypeScript:

```javascript
import { CFEnvironment, CFSubscriptionSession } from 'cashfree-pg-api-contract';
import { CFErrorResponse, CFPaymentGatewayService } from 'react-native-cashfree-pg-sdk';

const session = new CFSubscriptionSession(
    'subscription_session_id',
    'subscription_id',
    CFEnvironment.SANDBOX
);

CFPaymentGatewayService.setCallback({
    onVerify(orderID: string): void { console.log('Verified:', orderID); },
    onError(error: CFErrorResponse, orderID: string): void { console.error('Error:', JSON.stringify(error)); },
});

CFPaymentGatewayService.doSubscriptionPayment(session);
```

## Webhooks

Configure in Merchant Dashboard → Payment Gateway → Developers → Webhooks: click Add Webhook URL, enter an HTTPS endpoint, select webhook version `2025-01-01`, click Test & Add Webhook.

| Event | Description |
|---|---|
| `SUBSCRIPTION_STATUS_CHANGED` | Subscription status updates |
| `SUBSCRIPTION_AUTH_STATUS` | Authorization completion (success/failed) |
| `SUBSCRIPTION_PAYMENT_NOTIFICATION_INITIATED` | Pre-debit notification sent to customer |
| `SUBSCRIPTION_PAYMENT_SUCCESS` | Successful recurring payment |
| `SUBSCRIPTION_PAYMENT_FAILED` | Failed payment |
| `SUBSCRIPTION_PAYMENT_CANCELLED` | Cancelled payment |
| `SUBSCRIPTION_REFUND_STATUS` | Refund status updates |
| `SUBSCRIPTION_CARD_EXPIRY_REMINDER` | Card expiry reminder (6 days before expiry) |

`SUBSCRIPTION_STATUS_CHANGED` payload:

```json
{
  "data": {
    "subscription_details": {
      "cf_subscription_id": "23639356",
      "subscription_id": "sub_unique_id",
      "subscription_status": "ACTIVE",
      "subscription_expiry_time": "2055-08-07T10:30:46",
      "next_schedule_date": null
    },
    "customer_details": {
      "customer_name": null,
      "customer_email": "john@dummy.com",
      "customer_phone": "9900000000"
    },
    "plan_details": {
      "plan_id": "plan_premium",
      "plan_name": "Premium Plan",
      "plan_type": "ON_DEMAND",
      "plan_max_amount": 399.00,
      "plan_currency": "INR"
    },
    "authorization_details": {
      "authorization_amount": 2.00,
      "authorization_amount_refund": false,
      "authorization_status": "PENDING",
      "payment_method": { "upi": { "channel": "link", "upi_id": "9910000000@ybl" } },
      "payment_group": "upi"
    },
    "payment_gateway_details": {
      "gateway_name": "CASHFREE",
      "gateway_subscription_id": "23639356",
      "gateway_plan_id": "plan_premium"
    }
  },
  "event_time": "...",
  "type": "SUBSCRIPTION_STATUS_CHANGED"
}
```

Signature verification and delivery rules are in `webhooks.md`.

## Rules

- **NEVER** expose `x-client-secret` in frontend code.
- Verify webhook signatures before processing.
- Store credentials in environment variables, never hardcoded.
