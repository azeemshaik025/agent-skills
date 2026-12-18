# Backend SDKs

Official server-side Cashfree PG SDKs (Node.js, Python, Java, Go, PHP, .NET): install, initialise, create orders, verify payments, the SDK method map, refunds, pre-auth, payment links, settlements, Token Vault, idempotency, errors and .NET TLS. Raw HTTP without an SDK (cURL, `fetch`, `axios`): `references/rest-api.md`. Mobile: `references/mobile.md`. Checkout JS / Drop-in: `references/web-checkout.md`. Webhook handling: `references/webhooks.md`.

## Supported SDKs

| Language | Package | Install command |
|---|---|---|
| Node.js | `cashfree-pg` (npm) | `npm install cashfree-pg` |
| Python | `cashfree-pg` (PyPI) | `pip install cashfree-pg` |
| Java | `com.cashfree.pg.java:cashfree_pg` (Maven Central) | Maven/Gradle (see Initialization) |
| Go | `github.com/cashfree/cashfree-pg/v6` | `go get github.com/cashfree/cashfree-pg/v6` |
| PHP | `cashfree/cashfree-pg` (Packagist) | `composer require cashfree/cashfree-pg` |
| .NET | `cashfree-dotnet-pg` (NuGet) | `dotnet add package cashfree-dotnet-pg` |

| Environment | SDK constant |
|---|---|
| Sandbox | `CFEnvironment.SANDBOX` (Node.js) / `Cashfree.SANDBOX` (Python/Java) |
| Production | `CFEnvironment.PRODUCTION` (Node.js) / `Cashfree.PRODUCTION` (Python/Java) |

## API version

The current SDK majors (Node, Python v5+, Java v5+/6.x, Go v6, PHP v6, .NET v6) share one call style: build a client instance with credentials, then call methods WITHOUT a version argument. The instance carries the version. Do not pass `x-api-version` per call.

- Node: `new Cashfree(CFEnvironment.SANDBOX, id, secret)` → `cashfree.PGCreateOrder(request)`
- Python: `Cashfree(XEnvironment=Cashfree.SANDBOX, XClientId=id, XClientSecret=secret)` → `cashfree.PGCreateOrder(request, None, None)`
- Java: `new Cashfree(Cashfree.SANDBOX, id, secret, null, null, null)` → `cashfree.PGCreateOrder(request, null, null, null)`
- PHP: `new \Cashfree\Cashfree(\Cashfree\Cashfree::$SANDBOX, id, secret, "", "", "", true)` → `$cashfree->PGCreateOrder($request)`
- .NET: `new Cashfree(Cashfree.SANDBOX, id, secret, null, null, null, null)` → `cashfree.PGCreateOrder(request, null, null, null)`

Legacy (pre-v5) style, do not use on current SDKs: older majors set credentials statically (`Cashfree.XClientId = …`) and passed the API version as the first positional argument of every method (`cashfree.PGCreateOrder("2023-08-01", request, …)` / `$cashfree->PGCreateOrder($x_api_version, $request)`). Current-major signatures do not accept that leading version argument and will not compile. Version-first examples target an SDK below v5.

The v6 SDK defaults `x-api-version` to `2026-01-01`, which is the current published REST API version (`2025-01-01` is the previous one). On a current SDK you send nothing extra. `2026-01-01` has breaking response-schema changes vs `2025-01-01`: settlement responses restructured, `offer` becomes an `offers` array on Get Order Extended, `bbps` removed from Create Order, Create Subscription body restructured. To keep the previous v5 contract, set the client's `XApiVersion` before making calls until you migrate:

```javascript
// Node
const cashfree = new Cashfree(CFEnvironment.SANDBOX, id, secret);
cashfree.XApiVersion = "2025-01-01";   // pin the previous v5 contract (opt out of 2026-01-01 changes)
```

```java
// Java
Cashfree cashfree = new Cashfree(Cashfree.SANDBOX, id, secret, null, null, null);
cashfree.XApiVersion = "2025-01-01";   // public field, default "2026-01-01" (current published)
```

Some Cashfree doc pages still show `2025-01-01` defaults in their examples. Send `x-api-version` explicitly if you need to be certain which contract you are on. Full reconciliation: `references/versions.md`.

## Initialization

Configure once at application startup. Store credentials in environment variables. **NEVER** hardcode them.

Node.js (v6+):
```javascript
import { Cashfree, CFEnvironment } from "cashfree-pg";

const cashfree = new Cashfree(
  CFEnvironment.SANDBOX, // or CFEnvironment.PRODUCTION
  process.env.CASHFREE_APP_ID,
  process.env.CASHFREE_SECRET_KEY
);
// XApiVersion defaults to "2026-01-01" (current published version) — set to "2025-01-01" for the previous contract.
```

Python (v6+):
```python
from cashfree_pg.api_client import Cashfree
from cashfree_pg.models import *

cashfree = Cashfree(
    XEnvironment=Cashfree.SANDBOX,  # or Cashfree.PRODUCTION
    XClientId="<app_id>",
    XClientSecret="<secret_key>",
)
```

Java (Maven):
```xml
<dependency>
  <groupId>com.cashfree.pg.java</groupId>
  <artifactId>cashfree_pg</artifactId>
  <version>6.0.2</version>
</dependency>
```
```java
import com.cashfree.pg.*;

Cashfree cashfree = new Cashfree(
    Cashfree.SANDBOX,            // or Cashfree.PRODUCTION
    "<app_id>",
    "<secret_key>",
    null, null, null             // partner api key, partner merchant id, client signature
);
// cashfree.XApiVersion defaults to "2026-01-01" (current published) — set to "2025-01-01" to pin the previous v5 contract.
```

Go (v6+):
```go
import cashfreepg "github.com/cashfree/cashfree-pg/v6"

xClientId := "<app_id>"
xClientSecret := "<secret_key>"
env := cashfreepg.SANDBOX // or cashfreepg.PRODUCTION

cashfree := cashfreepg.Cashfree{
    XEnvironment:  &env,
    XClientId:     &xClientId,
    XClientSecret: &xClientSecret,
}
```

PHP:
```php
$cashfree = new \Cashfree\Cashfree(
    \Cashfree\Cashfree::$SANDBOX,   // or \Cashfree\Cashfree::$PRODUCTION
    "<app_id>",
    "<secret_key>",
    "", "", "",                     // partner api key, partner merchant id, client signature
    true                            // enable error analytics
);
```

.NET (v6 ships on NuGet as `cashfree-dotnet-pg`; the old `cashfree_pg` package tops out at 5.0.6):
```csharp
using cashfree_pg.Client;
using cashfree_pg.Model;

var cashfree = new Cashfree(
    Cashfree.SANDBOX,               // or Cashfree.PRODUCTION
    "<app_id>",
    "<secret_key>",
    null, null, null, null          // partner api key, partner merchant id, client signature, OAuth token
);
```

## Core flow: create order, checkout, verify

### Step 1: create order

Call `PGCreateOrder`. It returns `payment_session_id`, which your frontend/mobile app uses for checkout.

Required fields: `order_amount`, `order_currency`, `customer_details.customer_id`, `customer_details.customer_phone`.

`return_url`: Cashfree automatically appends `?order_id=ORDER_ID` (and `&order_token=…`) to the URL you pass. Use a static path and read the order id from the query string:

```python
# Flask
@app.route('/return')
def handle_return():
    order_id = request.args.get('order_id')
    # ... call PGFetchOrder(order_id) and render based on order_status
```

Cashfree also substitutes a server-side `{order_id}` token inside the URL. Two gotchas:
- Python f-strings: `f"…/return/{order_id}"` interpolates a local Python variable named `order_id`. For the literal Cashfree token, escape it: `f"…/return/{{order_id}}"`, or use a non-f-string.
- Flask path params: with a route like `/return/<order_id>`, the literal `{order_id}` does not match the path converter, so the redirect lands on a 404 or your fallback route. Prefer the static `/return` + query-param pattern.

Node.js:
```javascript
async function createOrder() {
  const request = {
    order_amount: 100.00,
    order_currency: "INR",
    order_id: "order_" + Date.now(),
    customer_details: {
      customer_id: "customer_123",
      customer_phone: "9999999999",
      customer_email: "customer@example.com",
      customer_name: "John Doe"
    },
    order_meta: {
      return_url: "https://yoursite.com/return",   // Cashfree appends ?order_id=ORDER_ID automatically
      notify_url: "https://yoursite.com/webhook"
    }
  };
  try {
    const response = await cashfree.PGCreateOrder(request);
    return response.data; // response.data.payment_session_id → send to frontend
  } catch (error) {
    console.error("Error:", error.response?.data);
  }
}
```

Python (v6+):
```python
from cashfree_pg.models.create_order_request import CreateOrderRequest
from cashfree_pg.models.customer_details import CustomerDetails
from cashfree_pg.models.order_meta import OrderMeta

def create_order():
    request = CreateOrderRequest(
        order_amount=100.00,
        order_currency="INR",
        order_id="order_" + str(int(time.time())),
        customer_details=CustomerDetails(
            customer_id="customer_123",
            customer_phone="9999999999",
            customer_email="customer@example.com",
        ),
        order_meta=OrderMeta(
            return_url="https://yoursite.com/return",  # Cashfree appends ?order_id=ORDER_ID automatically
            notify_url="https://yoursite.com/webhook",
        ),
    )
    response = cashfree.PGCreateOrder(request, None, None)
    return response.data
```

Java:
```java
import com.cashfree.*;
import com.cashfree.model.*;

public OrderEntity createOrder() throws Exception {
    CustomerDetails customerDetails = new CustomerDetails();
    customerDetails.setCustomerId("customer_123");
    customerDetails.setCustomerPhone("9999999999");

    OrderMeta orderMeta = new OrderMeta();
    orderMeta.setReturnUrl("https://yoursite.com/return");  // Cashfree appends ?order_id=ORDER_ID automatically
    orderMeta.setNotifyUrl("https://yoursite.com/webhook");

    CreateOrderRequest request = new CreateOrderRequest();
    request.setOrderAmount(100.00);
    request.setOrderCurrency("INR");
    request.setCustomerDetails(customerDetails);
    request.setOrderMeta(orderMeta);

    Cashfree cashfree = new Cashfree(Cashfree.SANDBOX, "<app_id>", "<secret_key>", null, null, null);
    ApiResponse<OrderEntity> response = cashfree.PGCreateOrder(request, null, null, null);
    return response.getData();
}
```

Go (v6+):
```go
func createOrder() (*cashfreepg.OrderEntity, error) {
    returnUrl := "https://yoursite.com/return"   // Cashfree appends ?order_id=ORDER_ID automatically
    notifyUrl := "https://yoursite.com/webhook"

    request := cashfreepg.CreateOrderRequest{
        OrderAmount:   100.00,
        OrderCurrency: "INR",
        CustomerDetails: &cashfreepg.CustomerDetails{
            CustomerId:    "customer_123",
            CustomerPhone: "9999999999",
        },
        OrderMeta: &cashfreepg.OrderMeta{
            ReturnUrl: &returnUrl,
            NotifyUrl: &notifyUrl,
        },
    }
    response, _, err := cashfree.PGCreateOrder(&request, nil, nil, nil)
    return response, err
}
```

PHP:
```php
function createOrder() {
    $customerDetails = new CustomerDetails();
    $customerDetails->setCustomerId("customer_123");
    $customerDetails->setCustomerPhone("9999999999");

    $request = new CreateOrderRequest();
    $request->setOrderAmount(100.00);
    $request->setOrderCurrency("INR");
    $request->setCustomerDetails($customerDetails);

    $cashfree = new \Cashfree\Cashfree(\Cashfree\Cashfree::$SANDBOX, "<app_id>", "<secret_key>", "", "", "", true);
    return $cashfree->PGCreateOrder($request);
}
```

.NET:
```csharp
public OrderEntity CreateOrder() {
    var customerDetails = new CustomerDetails(
        customerId: "customer_123",
        customerPhone: "9999999999"
    );
    var request = new CreateOrderRequest(
        orderAmount: 100.00,
        orderCurrency: "INR",
        customerDetails: customerDetails
    );
    var cashfree = new Cashfree(Cashfree.SANDBOX, "<app_id>", "<secret_key>", null, null, null, null);
    var response = cashfree.PGCreateOrder(request, null, null, null);
    return response.Data;
}
```

### Step 2: frontend/mobile checkout

Your frontend or mobile app uses `payment_session_id` to open Cashfree Checkout (`references/web-checkout.md`, `references/mobile.md`).

### Step 3: verify payment (MANDATORY)

After checkout, verify from your backend before fulfilling. Call `PGFetchOrder`:

| Status | Meaning |
|---|---|
| `PAID` | Payment completed, safe to fulfill |
| `ACTIVE` | Still awaiting payment |
| `EXPIRED` | Expired with no successful payment |

```javascript
// Node.js
const response = await cashfree.PGFetchOrder(orderId);
console.log(response.data.order_status); // "PAID"
```

```python
# Python (v6+)
response = cashfree.PGFetchOrder(order_id, None, None)
print(response.data.order_status)
```

```java
// Java
Cashfree cashfree = new Cashfree(Cashfree.SANDBOX, "<app_id>", "<secret_key>", null, null, null);
ApiResponse<OrderEntity> response = cashfree.PGFetchOrder(orderId, null, null, null);
System.out.println(response.getData().getOrderStatus());
```

```go
// Go (v6+)
response, _, err := cashfree.PGFetchOrder(orderId, nil, nil, nil)
if err != nil {
    return err
}
if response.OrderStatus != nil {
    fmt.Println(*response.OrderStatus)
}
```

### Step 4: process webhooks

Always verify webhook signatures. Use the raw request body, NOT parsed JSON. SDK verification (recommended). Full handling: `references/webhooks.md`.

```javascript
// Node.js (Express)
app.post('/webhook', express.raw({ type: "application/json" }), (req, res) => {
  try {
    cashfree.PGVerifyWebhookSignature(
      req.headers["x-webhook-signature"],
      req.body.toString(),
      req.headers["x-webhook-timestamp"]
    );
    const payload = JSON.parse(req.body);
    // Process payload.type: PAYMENT_SUCCESS_WEBHOOK, etc.
    res.status(200).send("OK");
  } catch (err) {
    res.status(400).send("Invalid signature");
  }
});
```

```python
# Python (Flask) — v6+
@app.route('/webhook', methods=['POST'])
def webhook():
    cashfree = Cashfree(
        XEnvironment=Cashfree.SANDBOX,
        XClientId="<app_id>",
        XClientSecret="<secret_key>",
    )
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

Return HTTP 200. Use `x-idempotency-key` for deduplication. Process long-running work async.

## Security rules

- **NEVER** expose `x-client-secret` in frontend/client-side code.
- **NEVER** fulfill an order based only on frontend callbacks. Call `PGFetchOrder` from your backend.
- **NEVER** process a webhook without verifying its signature.
- Always use the raw request body for webhook verification. Parsing JSON can change `170.00` → `170` and break the signature.
- Store credentials in environment variables, never hardcoded.

## Testing

- Use the sandbox environment for all development.
- Test credentials are in Dashboard > Developers > API Keys (Sandbox).
- Test cards and UPI IDs: `references/testing.md`.

## SDK method map

| SDK method | HTTP endpoint | Description |
|---|---|---|
| `PGCreateOrder` | `POST /orders` | Create a new order |
| `PGFetchOrder` | `GET /orders/{order_id}` | Get order details/status |
| `PGTerminateOrder` | `PATCH /orders/{order_id}` | Terminate an active order |
| `PGPayOrder` | `POST /orders/sessions` | S2S payment (no frontend) |
| `PGAuthorizeOrder` | `POST /orders/{order_id}/authorization` | Capture/void preauth |
| `PGOrderFetchPayments` | `GET /orders/{order_id}/payments` | Get all payments for order |
| `PGOrderFetchPayment` | `GET /orders/{order_id}/payments/{id}` | Get specific payment |
| `PGOrderCreateRefund` | `POST /orders/{order_id}/refunds` | Create refund |
| `PGOrderFetchRefund` | `GET /orders/{order_id}/refunds/{id}` | Get specific refund |
| `PGOrderFetchRefunds` | `GET /orders/{order_id}/refunds` | Get all refunds for order |
| `PGOrderFetchSettlement` | `GET /orders/{order_id}/settlements` | Get settlements for order |
| `PGFetchSettlements` | `GET /settlements` | Get all settlements |
| `PGCreateLink` | `POST /links` | Create payment link |
| `PGFetchLink` | `GET /links/{link_id}` | Fetch payment link |
| `PGCancelLink` | `POST /links/{link_id}/cancel` | Cancel payment link |
| `PGCustomerFetchInstruments` | `GET /customers/{id}/instruments` | Get saved instruments |
| `PGVerifyWebhookSignature` | — | Verify webhook signature |

## Refunds

Prerequisites: the order must have `order_status: "PAID"`. Refunds must be initiated within 6 months of the original transaction.

| Field | Required | Description |
|---|---|---|
| `refund_amount` | Yes | Amount to refund |
| `refund_id` | Yes | Unique refund identifier |
| `refund_note` | No | Reason for refund |
| `refund_speed` | No | `"STANDARD"` or `"INSTANT"` |

Node.js:
```javascript
async function createRefund(orderId, refundAmount, refundId) {
  const request = {
    refund_amount: refundAmount,
    refund_id: refundId,
    refund_note: "Customer requested refund",
    refund_speed: "STANDARD"
  };
  const response = await cashfree.PGOrderCreateRefund(orderId, request);
  return response.data;
}
```

Python (v6+):
```python
from cashfree_pg.models.order_create_refund_request import OrderCreateRefundRequest

def create_refund(order_id, refund_amount, refund_id):
    request = OrderCreateRefundRequest(
        refund_amount=refund_amount,
        refund_id=refund_id,
        refund_note="Customer requested refund",
        refund_speed="STANDARD",
    )
    response = cashfree.PGOrderCreateRefund(order_id, request, None, None)
    return response.data
```

Java:
```java
public RefundEntity createRefund(String orderId, double amount, String refundId) throws Exception {
    OrderCreateRefundRequest request = new OrderCreateRefundRequest();
    request.setRefundAmount(amount);
    request.setRefundId(refundId);
    request.setRefundNote("Customer requested refund");
    request.setRefundSpeed("STANDARD");

    Cashfree cashfree = new Cashfree(Cashfree.SANDBOX, "<app_id>", "<secret_key>", null, null, null);
    var response = cashfree.PGOrderCreateRefund(orderId, request, null, null, null);
    return response.getData();
}
```

Go (v6+):
```go
func createRefund(orderId string, amount float64, refundId string) (*cashfreepg.RefundEntity, error) {
    note := "Customer requested refund"
    speed := "STANDARD"
    request := cashfreepg.OrderCreateRefundRequest{
        RefundAmount: amount,
        RefundId:     &refundId,
        RefundNote:   &note,
        RefundSpeed:  &speed,
    }
    response, _, err := cashfree.PGOrderCreateRefund(orderId, &request, nil, nil, nil)
    return response, err
}
```

Check refund status with `PGOrderFetchRefund`:

| Status | Description |
|---|---|
| `SUCCESS` | Processed successfully |
| `PENDING` | Being processed |
| `CANCELLED` | Cancelled |
| `ONHOLD` | On hold |

Listen for `REFUND_STATUS_WEBHOOK` for async updates.

## Fetch payment details

All payments for an order (`PGOrderFetchPayments`):

```javascript
// Node.js
const response = await cashfree.PGOrderFetchPayments(orderId);
// response.data → array of payment objects
```

```python
# Python (v6+)
response = cashfree.PGOrderFetchPayments(order_id, None, None)
```

A specific payment (`PGOrderFetchPayment`):

```javascript
const response = await cashfree.PGOrderFetchPayment(orderId, cfPaymentId);
```

| Status | Description |
|---|---|
| `SUCCESS` | Payment completed |
| `FAILED` | Payment failed |
| `PENDING` | Awaiting confirmation |
| `NOT_ATTEMPTED` | No attempt made |
| `USER_DROPPED` | User abandoned payment |

## Terminate an order

Cancels an active order so no further payments can be made.

```javascript
// Node.js
const response = await cashfree.PGTerminateOrder(orderId, { order_status: "TERMINATED" });
```

## Pre-authorization (hold and capture)

Prerequisite: pre-auth enabled for your account.

Capture:

```javascript
// Node.js
const response = await cashfree.PGAuthorizeOrder(orderId, { action: "CAPTURE", amount: 100.00 });
```

Void:

```javascript
const response = await cashfree.PGAuthorizeOrder(orderId, { action: "VOID" });
```

## S2S payment (`PGPayOrder`)

Use when your backend collects payment details directly, with no frontend checkout UI. Prerequisites: S2S flag enabled. For plain card: PCI DSS compliance flag. `PGPayOrder` does NOT use `x-client-id`/`x-client-secret`: it authenticates via `payment_session_id`.

```javascript
// Node.js — example with UPI collect
async function orderPay(paymentSessionId) {
  const request = {
    payment_session_id: paymentSessionId,
    payment_method: {
      upi: { channel: "collect", upi_id: "user@upi" }
      // Card: { card: { channel: "link", card_number: "4111...", card_expiry_mm: "12", card_expiry_yy: "25", card_cvv: "123" } }
    }
  };
  const response = await cashfree.PGPayOrder(request);
  return response.data;
}
```

Payment method details (Card, UPI, Netbanking, Wallet, EMI, Paylater): `references/rest-api.md`.

## Payment links

Shareable payment URLs without a full checkout. Create:

```javascript
// Node.js
async function createPaymentLink() {
  const request = {
    link_id: "link_" + Date.now(),
    link_amount: 100.00,
    link_currency: "INR",
    link_purpose: "Payment for order",
    customer_details: { customer_phone: "9999999999" }
  };
  const response = await cashfree.PGCreateLink(request);
  // response.data.link_url → share this URL
  return response.data;
}
```

Fetch: `PGFetchLink(link_id)`. Cancel: `PGCancelLink(link_id)`.

## Settlements

For a specific order:

```javascript
const response = await cashfree.PGOrderFetchSettlement(orderId);
```

All settlements (by ID, UTR, or date range):

```javascript
const response = await cashfree.PGFetchSettlements(params);
```

## Token Vault (saved instruments)

Fetch all saved cards for a customer:

```javascript
const response = await cashfree.PGCustomerFetchInstruments(customerId, "card");
// response.data → array of instrument objects with instrument_id
```

- Fetch one instrument: `PGCustomerFetchInstrument(customerId, instrumentId)`
- Delete an instrument: `PGCustomerDeleteInstrument(customerId, instrumentId)`
- Fetch cryptogram (external token transactions): `PGCustomerInstrumentsFetchCryptogram(customerId, instrumentId)`

To pay with a saved card, use `instrument_id` in `PGPayOrder` instead of card details (CVV optional).

## Idempotency via SDK

Cashfree SDKs expose a per-call parameter (usually the last optional arg) that sends the `x-idempotency-key` header. Use it on every write call you want retry-safe: Create Order, Create Refund, Authorization, Terminate Order. A network timeout is indistinguishable from a failure. Without a key, a retry creates a duplicate resource. With one, Cashfree replays the original response and sets `x-idempotency-replayed: true`.

Node.js:

```javascript
// cashfree-pg v6+ — instance method, no API version arg
const idempotencyKey = `order:${orderId}:v1`;

const response = await cashfree.PGCreateOrder(
    orderPayload,
    null,                         // x-request-id (optional)
    idempotencyKey,               // x-idempotency-key
);
```

Python (v6+):

```python
response = cashfree.PGCreateOrder(
    request,
    None,                                         # x_request_id
    f"order:{order_id}:v1",                       # x_idempotency_key
)
```

Java:

```java
var response = cashfree.PGCreateOrder(
    "2026-01-01",
    request,
    null,                                  // x-request-id
    "order:" + orderId + ":v1",            // x-idempotency-key
    null                                   // x-signature
);
```

CONFLICT: this Java call passes `"2026-01-01"` as the first argument and a trailing `x-signature`, while "API version" and the Java examples above call `PGCreateOrder(request, null, null, null)` with no version.

Go (v6+):

```go
idem := fmt.Sprintf("order:%s:v1", orderId)
response, _, err := cashfree.PGCreateOrder(&req, nil, &idem, nil)
```

Retry pattern:

1. Derive the key deterministically from the business operation (`order:<order_id>`, `refund:<refund_id>`, `capture:<order_id>:<nth>`).
2. Persist the key to your DB before the first call, so a crash and retry use the same key.
3. Cap retries at 3 attempts with exponential backoff, on `5xx` and network errors only. NEVER retry on `4xx` other than `429`.
4. On `x-idempotency-replayed: true`, treat the response as authoritative. No further action.

Full header semantics: `references/rest-api.md`, "Idempotency".

| Mistake | Consequence | Fix |
|---|---|---|
| Random UUID per attempt | Each retry creates a new resource | Derive the key from the business operation; persist before the first call |
| Reusing a key with a different body | `422 idempotency_error` | Lock the body together with the key in durable storage |
| Retrying on `4xx` (other than `429`) | Burns requests; no replay benefit | Retry only on `5xx` and network errors |
| Not scoping keys per environment | Sandbox/prod collisions in your own store | Namespace by `${env}:${operation}:${id}` |

## Common mistakes

| Mistake | Consequence | Fix |
|---|---|---|
| Hardcoding `x-client-secret` | Secret in version control | Use environment variables |
| Parsed JSON for webhook verification | Signature mismatch (`170.00` → `170`) | Use the raw request body |
| SDK calls not wrapped in try-catch | Unhandled exceptions crash the server | Wrap every call in try-catch |
| Fulfilling on a frontend callback alone | May fulfill failed/pending payments | Call `PGFetchOrder` to confirm `PAID` |
| Wrong API version string | Unexpected response formats | Use `"2026-01-01"` consistently (pin `"2025-01-01"` only for the previous contract) |
| No webhook idempotency | Duplicate processing | Use `x-idempotency-key` to deduplicate |
| `PGPayOrder` without the S2S flag | API rejects the request | Request S2S enablement from Cashfree |
| Refund on an unpaid order | API error | Refund only when `order_status: "PAID"` |
| Refund after 6 months | API rejects | Refund within 6 months only |
| .NET Framework using TLS 1.0 (default) | SSL handshake fails: `Could not create SSL/TLS secure channel` | Force TLS 1.2+ at app startup (below) |

### .NET TLS

Cashfree requires TLS 1.2 or higher. Older .NET Framework versions default to TLS 1.0/1.1 and fail with:

```
System.Net.WebException: The request was aborted: Could not create SSL/TLS secure channel.
```

| .NET version | Default TLS | Action needed |
|---|---|---|
| .NET Framework 4.0 and below | SSL 3.0 / TLS 1.0 | Add fix + may need OS patch |
| .NET Framework 4.5 – 4.5.2 | TLS 1.0 | Add fix |
| .NET Framework 4.6 – 4.6.1 | TLS 1.0 / 1.1 | Add fix |
| .NET Framework 4.6.2+ | TLS 1.2 (default) | Usually fine |
| .NET Core / .NET 5+ | TLS 1.2+ (default) | No action needed |

Fix: add at application startup, before any HTTP calls:

```csharp
// Program.cs / Global.asax / Startup.cs
using System.Net;

// Force TLS 1.2 and 1.3
ServicePointManager.SecurityProtocol = SecurityProtocolType.Tls12 | SecurityProtocolType.Tls13;
```

For ASP.NET Core / .NET 5+, set it in `Program.cs`:

```csharp
// .NET 5+ — usually not needed, but explicit if required
AppContext.SetSwitch("System.Net.Http.SocketsHttpHandler.Http2UnencryptedSupport", false);
ServicePointManager.SecurityProtocol = SecurityProtocolType.Tls12 | SecurityProtocolType.Tls13;
```

For `HttpClient` with `HttpClientHandler`:

```csharp
var handler = new HttpClientHandler
{
    SslProtocols = System.Security.Authentication.SslProtocols.Tls12 | System.Security.Authentication.SslProtocols.Tls13
};
var client = new HttpClient(handler);
```

On .NET Framework 4.0, also make sure the server OS has the TLS 1.2 patch (Windows Server 2008 R2 SP1 or later). Check via `regedit` → `HKLM\SYSTEM\CurrentControlSet\Control\SecurityProviders\SCHANNEL\Protocols`.

### Error format and codes

```json
{
  "message": "Error description",
  "code": "error_code",
  "type": "invalid_request_error | authentication_error | api_error",
  "status": 400
}
```

| Code | HTTP | Meaning |
|---|---|---|
| `order_id_invalid` | 400 | Invalid order ID format |
| `order_not_found` | 404 | Order does not exist |
| `payment_not_found` | 404 | Payment does not exist |
| `version_missing` | 400 | API version header missing |
| `order_amount_invalid` | 400 | Amount below minimum (`1.00`) or above your MID's configured per-transaction limit (no fixed `1,000,000` cap) |
| `authentication_error` | 401 | Invalid credentials |
| `bank_processing_failure` | 502 | Bank-side failure |

More codes: `references/rest-api.md`.

### Error handling pattern

```javascript
// Node.js
try {
  const response = await cashfree.PGCreateOrder(request);
  return response.data;
} catch (error) {
  if (error.response) {
    console.error("Status:", error.response.status);
    console.error("Error:", error.response.data);
  } else {
    console.error("Network error:", error.message);
  }
}
```

```python
# Python (v6+)
try:
    response = cashfree.PGCreateOrder(request, None, None)
    return response.data
except Exception as e:
    print(f"Error: {e}")
```

```java
// Java
try {
    var response = cashfree.PGCreateOrder(request, null, null, null);
    return response.getData();
} catch (ApiException e) {
    System.err.println("Status: " + e.getCode());
    System.err.println("Body: " + e.getResponseBody());
}
```
