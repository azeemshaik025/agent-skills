# Cross-border

Collect from India for foreign merchants: PA-CB compliant import payments, verification uploads, `/import` APIs, ICA settlement to overseas banks, webhooks, sandbox testing.

Use this for foreign merchants (based outside India) collecting payments from Indian customers with Indian methods (UPI, cards, net banking, virtual accounts). Indian merchants accepting Indian payments use the standard PG references. Accepting international card payments (Pay in Native Currency / IPG) is a different product, as are Payouts, Subscriptions (except charges in Workflow D), Token Vault and Secure ID. Cashfree's Collect from India is a PA-CB (Payment Aggregator - Cross Border) compliant imports solution.

## Flow

```
1. Create Order (standard PG API)
       ↓
2. Collect Payment (Checkout JS / SDK / S2S)
       ↓
3. Upload Verification Details (cross-border-specific — regulatory compliance)
       ↓
4. Verification Review (Cashfree reviews documents)
       ↓
5. Settlement to Overseas Bank Account (in foreign currency)
```

Steps 1–2 are identical to standard PG. Steps 3–5 are cross-border-specific.

| Object | Description |
|---|---|
| Order | Standard PG order. Created via `POST /pg/orders`. Returns `payment_session_id`. |
| Payment | A payment attempt against an order. Identified by `cf_payment_id`. |
| Verification details | Regulatory compliance documents uploaded via `POST /import/transactions/{cf_payment_id}/details`. |
| Verification status | Review status of uploaded documents. Statuses: `ACTION_REQUIRED`, `IN_REVIEW`, `VERIFIED`, `REJECTED`. |
| ICA settlement | Cross-border settlement to the merchant's overseas bank account in foreign currency. |

## Environments and auth

| Environment | Base URL |
|---|---|
| Sandbox | `https://sandbox.cashfree.com/` |
| Production | `https://api.cashfree.com/` |

Standard PG endpoints use the `/pg` prefix. Cross-border endpoints use the `/import` prefix. Keys and general auth are in `getting-started.md`; this product sends its own API version:

```
x-client-id: <Your App ID>
x-client-secret: <Your Secret Key>
x-api-version: 2025-01-01
Content-Type: application/json
```

## Endpoints

| API | Endpoint | Purpose |
|---|---|---|
| Create Order | `POST /pg/orders` | Create payment order (standard) |
| Get Payment | `GET /pg/orders/{order_id}/payments/{cf_payment_id}` | Verify payment status (standard) |
| Upload Verification Details | `POST /import/transactions/{cf_payment_id}/details` | Upload compliance documents |
| Get Verification Details | `GET /import/transactions/{cf_payment_id}` | Check verification status |
| Get Import Settlement | `GET /import/settlements` | Get ICA settlement details |
| Get Settlement Recon | `GET /import/settlements/recon` | Settlement reconciliation events |
| Trigger Sandbox Settlement | `POST /import/settlements/simulate` | Trigger settlement in sandbox |
| Mark Sandbox Settlement Processed | `POST /import/settlements/simulate/processed` | Mark settlement processed in sandbox |

## Workflow A: complete payment flow

### 1. Create the order

```json
POST /pg/orders
Headers: x-client-id, x-client-secret, x-api-version: 2025-01-01

{
  "order_id": "order_crossborder_001",
  "order_amount": 1000.00,
  "order_currency": "INR",
  "customer_details": {
    "customer_id": "customer_india_123",
    "customer_email": "customer@example.com",
    "customer_phone": "9999999999"
  },
  "order_meta": {
    "return_url": "https://yoursite.com/return?order_id={order_id}",
    "notify_url": "https://yoursite.com/webhook"
  }
}
```

Take `payment_session_id` and `order_id` from the response and send them to your frontend. If you already have the verification details, submit them at creation through `order_tags` (Workflow C).

### 2. Collect the payment

Use Checkout JS, a mobile SDK, or the S2S API, as in standard PG: web frontend uses Checkout JS, mobile uses the mobile SDK, backend-only uses S2S.

```html
<script src="https://sdk.cashfree.com/js/v3/cashfree.js"></script>
<script>
  const cashfree = Cashfree({ mode: "sandbox" }); // or "production"
  cashfree.checkout({
    paymentSessionId: paymentSessionId,
    redirectTarget: "_modal"
  });
</script>
```

### 3. Verify the payment status

```
GET /pg/orders/{order_id}/payments/{cf_payment_id}
Headers: x-client-id, x-client-secret, x-api-version: 2025-01-01
```

### 4. Upload verification details

After a successful payment, upload compliance documents for PA-CB compliance.

```
POST /import/transactions/{cf_payment_id}/details
Headers: x-client-id, x-client-secret, x-api-version: 2025-01-01
```

```json
{
  "goods_description": "Premium chocolate assortment",
  "invoice_number": "INV-2025-001",
  "importer_name": "John Doe",
  "importer_address": "123 Main Street, Mumbai",
  "importer_address_postal_code": "400001",
  "country_of_origin": "USA",
  "hs_code": "1806",
  "ecommerce_order_serial_number": "ECO-12345",
  "shipment_date": "01/07/2025",
  "port_of_loading": "Los Angeles",
  "awb_number": "AWB123456789"
}
```

```javascript
// Node.js
const uploadVerificationDetails = async (cfPaymentId, details) => {
  const response = await fetch(
    `https://api.cashfree.com/import/transactions/${cfPaymentId}/details`,
    {
      method: 'POST',
      headers: {
        'x-client-id': process.env.CASHFREE_CLIENT_ID,
        'x-client-secret': process.env.CASHFREE_CLIENT_SECRET,
        'x-api-version': '2025-01-01',
        'Content-Type': 'application/json'
      },
      body: JSON.stringify(details)
    }
  );
  return response.json();
};
```

CONFLICT: this upload example uses `invoice_number` and `importer_address`, but the verification parameters table below uses the field keys `imports_invoice_number` and `importer_address_line`, and the sandbox test values use `invoice_number` and `importer_address`. Confirm the accepted keys with Cashfree before relying on either.

### 5. Monitor verification status

```
GET /import/transactions/{cf_payment_id}
Headers: x-client-id, x-client-secret, x-api-version: 2025-01-01
```

| Status | Meaning |
|---|---|
| `ACTION_REQUIRED` | Documents missing or need resubmission |
| `IN_REVIEW` | Documents submitted and under Cashfree review |
| `VERIFIED` | All documents verified; settlement proceeds |
| `REJECTED` | Documents rejected; check `remarks` for the reason and resubmit |

### 6. Receive settlement

After verification, Cashfree settles funds to the overseas bank account in foreign currency, as fast as T+2 days.

```
GET /import/settlements
Headers: x-client-id, x-client-secret, x-api-version: 2025-01-01
```

## Verification parameters

Fields for PA-CB compliance on `POST /import/transactions/{cf_payment_id}/details`:

| Parameter | Field key | Required for | Description |
|---|---|---|---|
| Buyer name | `importer_name` | All | Name of the customer availing the service |
| Goods description | `goods_description` | All | Description of the product or service sold |
| Invoice number | `imports_invoice_number` | All | Unique invoice number for the customer invoice |
| Address | `importer_address_line` | All | Complete address of the customer |
| Postal code | `importer_address_postal_code` | All | Postal code of the customer |
| Country of origin | `country_of_origin` | All | Country where goods/services originate |
| Invoice file | `invoice_file` | All | Invoice document (file upload) |
| HSN code | `hs_code` | Physical Goods, Digital Goods | Harmonized System of Nomenclature code as per DGFT |
| E-commerce order serial | `ecommerce_order_serial_number` | Physical Goods, Digital Goods | E-commerce order serial number |
| Shipment date | `shipment_date` | Physical Goods | Date of shipment (DD/MM/YYYY) |
| Port of loading | `port_of_loading` | Physical Goods | Port from which goods are shipped |
| AWB number | `awb_number` | Physical Goods | Air Waybill number for shipment tracking |
| Payer PAN | `importer_pan` | Conditional | Permanent Account Number of the payer; when requested by Cashfree |
| Payer date of birth | `importer_dob` | Conditional | Date of birth (DD-MM-YYYY format); when requested by Cashfree |
| LRS TCS limit | `lrs_tcs_limit` | Conditional | Whether the transaction breaches the ₹10 lakh LRS limit. Values: `YES` or `NO` |
| LRS TCS declaration | `lrs_tcs_declaration` | Conditional | Whether the LRS/TCS declaration was shown to the customer. Values: `YES` or `NO` |

What to send by business type; each type includes the one before it:

- Digital services (SaaS, streaming, consulting): `importer_name`, `goods_description`, `imports_invoice_number`, `importer_address_line`, `importer_address_postal_code`, `country_of_origin`, `invoice_file`.
- Digital goods (software licenses, e-books, digital media): all digital services fields, plus `hs_code` and `ecommerce_order_serial_number`.
- Physical goods (merchandise, electronics, food): all digital goods fields, plus `shipment_date`, `port_of_loading` and `awb_number`.
- Conditional fields for every type: `importer_pan`, `importer_dob`, `lrs_tcs_limit` (when the transaction may breach the ₹10 lakh LRS limit), `lrs_tcs_declaration` (when the declaration is required).

CONFLICT: the source decision rule for digital services lists the invoice field as `invoice_number` (with `importer_address_line`), while the table above names it `imports_invoice_number`.

## Workflow B: webhooks

Subscribe to `PAYMENT_VERIFICATION_UPDATE` and `ICA_SETTLEMENT_UPDATE` in Dashboard > Developers > Webhooks. They come in addition to the standard PG webhooks.

| Event | Description |
|---|---|
| `PAYMENT_VERIFICATION_UPDATE` | Verification status changed (documents reviewed, action required, verified, or rejected) |
| `ICA_SETTLEMENT_UPDATE` | ICA settlement status updated |
| `PAYMENT_SUCCESS_WEBHOOK` | Standard PG: payment completed successfully |
| `PAYMENT_FAILED_WEBHOOK` | Standard PG: payment failed |

On `ACTION_REQUIRED`, read the `required_details` array and upload the missing documents. On `REJECTED`, read `remarks`, fix the issues and resubmit.

```javascript
// Node.js — verify signature + route by event type
const crypto = require('crypto');

app.post('/webhook/cashfree', express.raw({ type: 'application/json' }), (req, res) => {
  const signature = req.headers['x-webhook-signature'];
  const timestamp = req.headers['x-webhook-timestamp'];
  const rawBody = req.body.toString();

  const expectedSignature = crypto
    .createHmac('sha256', process.env.CASHFREE_CLIENT_SECRET)
    .update(timestamp + rawBody)
    .digest('base64');

  if (signature !== expectedSignature) {
    return res.status(401).send('Invalid signature');
  }

  const payload = JSON.parse(rawBody);

  switch (payload.type) {
    case 'PAYMENT_VERIFICATION_UPDATE':
      if (payload.data.payment_verification_status === 'ACTION_REQUIRED') {
        const actionItems = payload.data.required_details.filter(
          d => d.doc_status === 'ACTION_REQUIRED'
        );
        // Upload missing documents for: actionItems.map(d => d.doc_name)
      }
      break;
    case 'ICA_SETTLEMENT_UPDATE':
      // payload.data.cf_ica_settlement_id, payload.data.status
      break;
    case 'PAYMENT_SUCCESS_WEBHOOK':
      // verify then fulfill
      break;
    case 'PAYMENT_FAILED_WEBHOOK':
      break;
  }

  res.status(200).send('OK');
});
```

Webhook IP whitelist, port 443 (HTTPS only):

| Environment | IPs |
|---|---|
| Sandbox | `52.66.25.127`, `15.206.45.168` |
| Production | `52.66.101.190`, `3.109.102.144`, `18.60.134.245`, `18.60.183.142` |

Return HTTP 200 to acknowledge. Handle duplicate deliveries idempotently.

`PAYMENT_VERIFICATION_UPDATE` payload:

```json
{
  "data": {
    "order_id": "e145c994-5899-4466-804d-b90c625b2c1b",
    "cf_payment_id": 5114910634577,
    "payment_status": "SUCCESS",
    "payment_verification_status": "ACTION_REQUIRED",
    "payment_verification_expiry": "2024-07-12T15:19:42+05:30",
    "remarks": null,
    "required_details": [
      { "doc_name": "goods_description", "doc_type": "VALUE", "doc_status": "ACTION_REQUIRED", "remarks": null },
      { "doc_name": "invoice_number", "doc_type": "VALUE", "doc_status": "IN_REVIEW", "remarks": null },
      { "doc_name": "invoice_file", "doc_type": "DOCUMENT", "doc_status": "IN_REVIEW", "remarks": null },
      { "doc_name": "hs_code", "doc_type": "VALUE", "doc_status": "IN_REVIEW", "remarks": null },
      { "doc_name": "shipment_date", "doc_type": "VALUE", "doc_status": "ACTION_REQUIRED", "remarks": null }
    ]
  },
  "event_time": "2024-07-12T13:39:42+05:30",
  "type": "PAYMENT_VERIFICATION_UPDATE"
}
```

`ICA_SETTLEMENT_UPDATE` payload:

```json
{
  "data": {
    "cf_ica_settlement_id": 12,
    "adjustment_amount_inr": -347641.22,
    "collection_amount_inr": 604854.0,
    "service_tax_inr": 2068.59,
    "settlement_amount_inr": 243651.95,
    "settlement_charges_inr": 0.0,
    "settlement_foreign_currency_details": {
      "settlement_amount_fcy": null,
      "settlement_currency": "USD",
      "settlement_forex_rate": null
    },
    "settlement_tax_inr": 0.0,
    "settlement_utr": null,
    "status": "NOT_INITIATED"
  },
  "event_time": "2024-10-03T13:27:36+05:30",
  "type": "ICA_SETTLEMENT_UPDATE"
}
```

## Workflow C: verification details via order tags

Use when you have all verification details at order creation. It saves a separate API call after payment. Pass them in `order_tags` on `POST /pg/orders`:

```json
{
  "order_id": "order_crossborder_003",
  "order_amount": 500.00,
  "order_currency": "INR",
  "customer_details": {
    "customer_id": "cust_456",
    "customer_phone": "9999999999"
  },
  "order_tags": {
    "imports_importer_name": "JOHN DOE INDUSTRIES",
    "imports_importer_address_postal_code": "533103",
    "imports_goods_description": "chocolates",
    "imports_invoice_number": "52300"
  }
}
```

After payment, watch `GET /import/transactions/{cf_payment_id}` or the `PAYMENT_VERIFICATION_UPDATE` webhook. If more documents are required (`ACTION_REQUIRED`), upload them via `POST /import/transactions/{cf_payment_id}/details`. If you don't have the details at creation, upload them after payment the same way.

## Workflow D: subscription charges

For recurring cross-border payments through Cashfree Subscriptions, pass the verification details in `payment_tags` (see `subscriptions.md`):

```bash
curl --location 'https://api.cashfree.com/pg/subscriptions/pay' \
--header 'Content-Type: application/json' \
--header 'x-api-version: 2025-01-01' \
--header 'x-client-id: <your_client_id>' \
--header 'x-client-secret: <your_client_secret>' \
--data '{
    "subscription_id": "substest",
    "payment_id": "paymenttest",
    "payment_type": "CHARGE",
    "payment_amount": 1,
    "payment_schedule_date": "2025-07-12T10:00:00+05:30",
    "payment_tags": {
        "imports_goods_description": "chocolates",
        "imports_importer_address_postal_code": "560075",
        "imports_importer_name": "John Doe"
    }
}'
```

## Workflow E: sandbox testing

In sandbox, these predefined verification values are approved automatically:

| Field | Test value |
|---|---|
| `importer_name` | `John` |
| `importer_address` | `321 Elm Street, Suite 3, Los Angeles, CA 90401, USA` |
| `goods_description` | `This is a test product for test purpose` |
| `country_of_origin` | `USA` |
| `ecommerce_order_serial_number` | `123123` |
| `invoice_number` | `234234` |
| `hs_code` | `3456` |
| `shipment_date` | `01/01/2027` |
| `port_of_loading` | `Houston` |
| `importer_address_postal_code` | `560034` |

For file content such as `invoice_file`, the sandbox approves PDF files and rejects other formats.

Trigger a settlement. It is asynchronous; entries are typically created within one second:

```
POST /import/settlements/simulate
Headers: x-client-id, x-client-secret, x-api-version: 2025-01-01
```

Mark it processed:

```
POST /import/settlements/simulate/processed
Headers: x-client-id, x-client-secret, x-api-version: 2025-01-01
```

The sandbox forex rate is notional and may differ from actual foreign exchange rates.

To simulate a skipped settlement:

1. Create a transaction.
2. Refund the transaction.
3. Trigger settlement using the API.
4. Settlement is skipped (total collection amount < 0).

## Rules

- **NEVER** expose `x-client-secret` in frontend or client-side code.
- Verify webhook signatures using the raw request body and HMAC-SHA256.
- Complete all verification uploads: unverified payments are not settled.
- Store credentials in environment variables, never hardcoded.
