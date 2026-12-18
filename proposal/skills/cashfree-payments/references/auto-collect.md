# Auto Collect

Virtual bank accounts (VBA) for inbound IMPS / NEFT / RTGS transfers: create, lock, notify, attribute credits, deactivate, errors and troubleshooting.

Use it when the customer initiates a bank transfer to a merchant-owned virtual account number: B2B invoices, rent, dealer/franchisee inflows, insurance premiums, FASTag top-ups, loan EMI collection, branch-wise or customer-wise reconciliation. Each customer, branch or invoice gets its own account number, so inflows are attributed automatically.

A VBA accepts bank transfers only (IMPS, NEFT, RTGS). It has no UPI VPA and no QR rail, and NPCI does not permit UPI payments to a virtual bank account. For UPI use standard PG UPI (`rest-api.md`, `web-checkout.md`), a UPI QR via `payment-links.md`, or static UPI VPAs if enabled on the account. Merchant-hosted checkout is regular PG. Paying customers or vendors (outbound) uses `../cashfree-payouts/references/payouts.md`; Auto Collect is inbound only. A one-off collection URL to share by SMS or email is a payment link (`payment-links.md`).

Mental model: VBAs hang off your master Cashfree account, each tagged with your own `virtual_account_id`. When money arrives by bank transfer, Cashfree credits your PG settlement account and fires a credit-notification webhook (a `PAYMENT_SUCCESS_WEBHOOK` with `payment_group: "vba_transfer"`) so your backend can attribute it.

## Environments and auth

Base URLs and keys are in `getting-started.md`: sandbox `https://sandbox.cashfree.com/pg`, production `https://api.cashfree.com/pg`.

Headers: `x-client-id`, `x-client-secret`, `x-api-version: 2024-07-10`, `Content-Type: application/json`.

**VBA APIs use their own `x-api-version: 2024-07-10`, not the PG `2026-01-01`.**

Prerequisites:

- Auto Collect must be enabled on the merchant account. Contact Cashfree support if the Dashboard doesn't show the product.
- Merchant KYC on the master account must cover inbound collections (most Cashfree PG KYC does).

## Endpoints

| Endpoint | Purpose |
|---|---|
| `POST /pg/vba` | Create VBA |
| `GET /pg/vba/{virtual_account_id}` | Get VBA details |
| `PUT /pg/vba/{virtual_account_id}` | Edit / deactivate VBA (set `INACTIVE`) |
| `POST /pg/vba/payments` | List payments credited to VBAs (filters in the body) |
| `GET /pg/vba/payments/{utr}` | Get a specific credit by UTR |
| `POST /pg/vba/notificationgroup` | Create notification group |
| `PUT /pg/vba/notificationgroup/{notification_group_name}` | Edit notification group |
| Webhook `PAYMENT_SUCCESS_WEBHOOK` | Credit notification with `payment_group: "vba_transfer"`. A VBA credit is a normal payment webhook, not a dedicated VBA event |

There is no "list all VBAs" endpoint and no `/close` endpoint. To stop collecting on a VBA, edit it to `INACTIVE` via `PUT /pg/vba/{virtual_account_id}`.

## Create a VBA

```
POST /pg/vba
Headers: x-client-id, x-client-secret, x-api-version: 2024-07-10
```

The request body is nested, not flat:

```json
{
    "virtual_account_details": {
        "virtual_account_id": "vba_customer_42",
        "virtual_account_name": "Acme Logistics Pvt Ltd",
        "virtual_account_email": "accounts@acme.com",
        "virtual_account_phone": "9999999999"
    },
    "kyc_details": {
        "gst": "07AAACR1234K1Z5",
        "pan": "AAACR1234K"
    },
    "remitter_lock_details": {
        "allowed_remitters": [
            { "account_number": "123456789012", "ifsc": "HDFC0001234" }
        ]
    },
    "amount_lock_details": { "min_amount": 100, "max_amount": 1000000 },
    "bank_codes": ["UTIB", "ICIC", "YESB"],
    "notification_group": "finance_team"
}
```

Full schema with constraints:

```jsonc
{
    "virtual_account_details": {                          // required
        "virtual_account_id":    "vba_customer_42",       // alphanumeric only, ≤ 20 chars
        "virtual_account_name":  "Acme Logistics Pvt Ltd",// alphanumeric + whitespace
        "virtual_account_email": "accounts@acme.com",     // optional
        "virtual_account_phone": "9999999999"             // optional
    },
    "kyc_details": {                                      // optional
        "gst":     "07AAACR1234K1Z5",
        "pan":     "AAACR1234K",
        "aadhaar": "655675523712"                         // full 12-digit
    },
    "remitter_lock_details": {                            // optional — accept only from these payers
        "allowed_remitters": [
            { "account_number": "50100123456789", "ifsc": "HDFC0001234" }
        ]
    },
    "amount_lock_details": {                              // optional — reject outside range
        "min_amount": 100,                                // integer rupees
        "max_amount": 1000000
    },
    "bank_codes": ["UTIB", "ICIC", "YESB"],               // optional. Axis, ICICI, Yes. Omit = Cashfree picks
    "notification_group": "finance_team"                  // optional; group name, not per-VBA
}
```

| Field | Required | Notes |
|---|---|---|
| `virtual_account_details.virtual_account_id` | Yes | Your stable customer/invoice/branch id. `[a-zA-Z0-9]+`, unique per merchant, **≤ 20 chars** |
| `virtual_account_details.virtual_account_name` | Yes | Shown on the customer's bank statement as the beneficiary name. Alphanumeric + space |
| `virtual_account_details.virtual_account_email` / `virtual_account_phone` | No | Customer contact (for your notifications) |
| `kyc_details.gst` / `pan` / `aadhaar` | No | KYC to associate with the VBA |
| `remitter_lock_details.allowed_remitters[]` | No | Remitter lock: accept payments only from these `{account_number, ifsc}` (prevents mis-credit). Supports multiple |
| `amount_lock_details.min_amount` / `max_amount` | No | Integer rupees. Reject inbound transfers outside the range. Missing = no limits |
| `bank_codes` | No | Array subset of `["UTIB", "ICIC", "YESB"]` (Axis, ICICI, Yes). If omitted, Cashfree picks. Not all banks are enabled on every merchant; check the Dashboard |
| `notification_group` | No | Free-form group name for webhook routing; multiple VBAs can share a group |

CONFLICT: `virtual_account_id` is documented as alphanumeric only, but the examples use underscores (`vba_customer_42`, `dealer_17_invoice_may`) and the error `virtual_account_id_invalid` says "Bad chars". Use alphanumeric-only ids until a human confirms underscores are allowed.

The response has no `vba_vpa` and no `vba_qr` (bank transfer only):

```json
{
    "vba_account_number": "2323232323232323",
    "vba_ifsc": "YESB0CMSNOC",
    "vba_bank_code": "YESB",
    "vba_status": "ACTIVE",
    "vba_created_on": "2026-04-19T10:00:00+05:30",
    "vba_last_updated_on": "2026-04-19T10:00:00+05:30",
    "virtual_account_details": {
        "virtual_account_id": "vba_customer_42",
        "virtual_account_name": "Acme Logistics Pvt Ltd"
    },
    "remitter_lock_details": { "allowed_remitters": [ ... ] },
    "amount_lock_details": { "min_amount": 100, "max_amount": 1000000 },
    "notification_group": "finance_team"
}
```

```jsonc
{
    "vba_account_number":  "2323232323232323",        // VBA account on the allocated bank
    "vba_ifsc":            "YESB0CMSNOC",              // allocated bank's IFSC
    "vba_bank_code":       "YESB",                     // which bank was picked
    "vba_status":          "ACTIVE",                   // ACTIVE | INACTIVE
    "vba_created_on":      "2026-04-19T10:00:00+05:30",
    "vba_last_updated_on": "2026-04-19T10:00:00+05:30",
    "virtual_account_details": {
        "virtual_account_id":   "vba_customer_42",
        "virtual_account_name": "Acme Logistics Pvt Ltd"
    },
    "remitter_lock_details": { "allowed_remitters": [ ... ] },
    "amount_lock_details":   { "min_amount": 100, "max_amount": 1000000 },
    "notification_group":    "finance_team"
}
```

Share `vba_account_number` + `vba_ifsc` + `virtual_account_name` with the customer so they can send an IMPS/NEFT/RTGS transfer from their bank.

| VBA status | Meaning |
|---|---|
| `ACTIVE` | Live; can receive inbound bank transfers |
| `INACTIVE` | Deactivated (edited via `PUT`). Inbound transfers bounce |

## Rails by bank

| `bank_code` | Bank | IMPS | NEFT | RTGS |
|---|---|---|---|---|
| `UTIB` | Axis Bank | Yes | Yes | Yes |
| `ICIC` | ICICI Bank | Yes | Yes | Yes |
| `YESB` | Yes Bank | Yes | Yes | Yes |

RTGS has a hard minimum of ₹2,00,001 regardless of the VBA's `max_amount`; transfers below it won't use RTGS. IMPS and NEFT have no minimum.

## Receive the credit

When the customer pays, Cashfree matches the credit to the VBA and fires `PAYMENT_SUCCESS_WEBHOOK`. There is no `VBA_CREDIT` event. Branch on `data.payment.payment_group === "vba_transfer"` (or the presence of `data.payment.payment_method.vba_transfer`). The UTR, remitter account/name/IFSC and `vaccount_id` / `vaccount_number` all sit inside `data.payment.payment_method.vba_transfer`; there is no top-level `vba` or `remitter` object.

```javascript
// A VBA credit arrives as a standard PAYMENT_SUCCESS_WEBHOOK — there is NO
// dedicated VBA event. Route it by payment_group (or the vba_transfer block).
if (event.type === "PAYMENT_SUCCESS_WEBHOOK"
    && event.data.payment.payment_group === "vba_transfer") {
    const p = event.data.payment;
    const t = p.payment_method.vba_transfer;   // utr, remitter_*, vaccount_id/number
    await db.payments.insert({
        virtual_account_id: t.vaccount_id,
        vaccount_number:    t.vaccount_number,
        cf_payment_id: p.cf_payment_id,
        amount: p.payment_amount,
        utr: t.utr,
        remitter_account_number: t.remitter_account,
        remitter_ifsc:           t.remitter_ifsc,
        remitter_name:           t.remitter_name,
        credited_at: p.payment_time,
    });
    await closeInvoiceIfMatches(t.vaccount_id, p.payment_amount);
}
```

Payload:

```json
{
    "data": {
        "order": {
            "order_id": "n585ctivoh6g",
            "order_amount": 1500,
            "order_currency": "INR"
        },
        "payment": {
            "cf_payment_id": "5114925103565",
            "payment_status": "SUCCESS",
            "payment_amount": 1500,
            "payment_currency": "INR",
            "payment_time": "2026-02-05T15:19:36+05:30",
            "bank_reference": "MerchantID_TESTUTR12362",
            "payment_group": "vba_transfer",
            "payment_method": {
                "vba_transfer": {
                    "utr": "MerchantID_TESTUTR12362",
                    "credit_ref_no": "NA",
                    "remitter_account": "123456789012",
                    "remitter_name": "John Doe",
                    "remitter_ifsc": "NOOB0CMSNOC",
                    "email": "user@cashfree.com",
                    "phone": "9999999999",
                    "vaccount_id": "USER09",
                    "vaccount_number": "98912574JSER10"
                }
            }
        },
        "customer_details": {
            "customer_name": "John Doe",
            "customer_id": null,
            "customer_email": "user@cashfree.com",
            "customer_phone": "9999999999"
        },
        "payment_gateway_details": { "gateway_name": "CASHFREE" }
    },
    "event_time": "2026-02-05T15:19:35+05:30",
    "type": "PAYMENT_SUCCESS_WEBHOOK"
}
```

Deprecated legacy event: the old Auto Collect `AMOUNT_COLLECTED` (and `VBA_TRANSFER_SUCCESS_PAYMENT`) used a different, flat shape (no `data` wrapper) with its own `signature` field: `{ "event": "AMOUNT_COLLECTED", "amount": "400", "vAccountId": "...", "utr": "...", "remitterAccount": "...", "remitterName": "...", "signature": "..." }`. Don't build new integrations on it.

- **ALWAYS** verify the signature on every inbound credit; attackers spoof credit notifications otherwise. Verification is the same as other Cashfree webhooks (`webhooks.md`): `Base64(HMAC-SHA256(x-webhook-timestamp + rawBody, CASHFREE_SECRET_KEY))` must equal `x-webhook-signature`.
- Delivery is at-least-once. Dedupe on `data.payment.cf_payment_id` + `vba_transfer.utr`.

### Notification group routing

Multiple VBAs can share a `notification_group`. Configure different webhook URLs per group in Dashboard → Auto Collect → Webhooks. If `notification_group` is omitted, the default PG webhook URL receives the credit. Most merchants use the default and route internally.

| Use case | Groups |
|---|---|
| Separate finance email vs. ops team | `finance_team`, `ops_team` |
| Per-BU routing | `bu_india`, `bu_middle_east` |
| Per-product webhook endpoint | `invoicing_service`, `wallet_service` |

## Reconcile

VBA credits roll into your standard PG settlement cycle and appear in settlement recon (`POST /pg/settlement/recon`) like any other payment. Match recon rows using `cf_payment_id` and the `vba_transfer` details (`utr` + `vaccount_id`) from the webhook. See `settlements.md`.

## Deactivate a VBA

```
PUT /pg/vba/{virtual_account_id}
```

Edit the VBA to `INACTIVE`. New inbound transfers are then rejected. First check for in-flight transfers with `POST /pg/vba/payments` filtered by `virtual_account_id`, and wait 48 hours after the last expected payment.

## Use-case patterns

B2B invoice collection with remitter lock. Acme Ltd has 200 dealers invoiced monthly; each dealer may pay only from its registered account:

```json
{
    "virtual_account_details": {
        "virtual_account_id": "dealer_17_invoice_may",
        "virtual_account_name": "Acme — Dealer 17 May Invoice"
    },
    "remitter_lock_details": {
        "allowed_remitters": [ { "account_number": "123456789012", "ifsc": "HDFC0001234" } ]
    },
    "amount_lock_details": { "min_amount": 50000, "max_amount": 500000 },
    "bank_codes": ["UTIB", "ICIC"]
}
```

Payments from any account other than `123456789012` are rejected by Cashfree.

Rent collection with amount lock. A landlord has 50 tenants paying ₹15,000 each on the 1st of every month. Transfers outside ₹15,000 fail, which avoids partial-rent confusion:

```json
{
    "virtual_account_details": { "virtual_account_id": "tenant_apt_301", "virtual_account_name": "Property Mgmt — Apt 301" },
    "amount_lock_details": { "min_amount": 15000, "max_amount": 15000 }
}
```

FASTag / wallet top-up with no remitter lock. Any customer can top up from any account; `min_amount` guards against ₹1 spam:

```json
{
    "virtual_account_details": { "virtual_account_id": "customer_c789_topup", "virtual_account_name": "FleetCo Wallet" },
    "amount_lock_details": { "min_amount": 100 }
}
```

Branch-wise reconciliation. A retailer with 300 branches creates 300 VBAs, one per branch, with the branch id as `virtual_account_id`, and shares each branch's `vba_account_number` for customer transfers. Credit webhooks arrive tagged per branch (via `vaccount_id`); reconcile against a daily branch sales report.

## SDK usage

VBA endpoints may not be named SDK methods in every language. Raw REST is the most reliable path.

Node.js:

```javascript
async function createVBA(body) {
    const res = await fetch("https://api.cashfree.com/pg/vba", {
        method: "POST",
        headers: {
            "x-client-id": process.env.CASHFREE_APP_ID,
            "x-client-secret": process.env.CASHFREE_SECRET_KEY,
            "x-api-version": "2024-07-10",
            "Content-Type": "application/json",
        },
        body: JSON.stringify(body),
    });
    return res.json();
}

const vba = await createVBA({
    virtual_account_details: {
        virtual_account_id: "dealer_17_may",
        virtual_account_name: "Acme - Dealer 17",
        virtual_account_email: "d17@example.com",
        virtual_account_phone: "9988776655",
    },
    amount_lock_details: { min_amount: 100, max_amount: 500000 },
    bank_codes: ["UTIB", "ICIC"],
});
```

Python:

```python
import os, requests
HDR = {
    "x-client-id": os.environ["CASHFREE_APP_ID"],
    "x-client-secret": os.environ["CASHFREE_SECRET_KEY"],
    "x-api-version": "2024-07-10",
    "Content-Type": "application/json",
}
def create_vba(body):
    return requests.post("https://api.cashfree.com/pg/vba", headers=HDR, json=body).json()

def list_payments(vid):
    # List credits — POST with filters in the body (no GET /{id}/payments endpoint)
    return requests.post("https://api.cashfree.com/pg/vba/payments", headers=HDR,
                         json={"virtual_account_id": vid}).json()

def deactivate_vba(vid, edit_body):
    # No /close endpoint — deactivate by editing the VBA to INACTIVE (PUT)
    return requests.put(f"https://api.cashfree.com/pg/vba/{vid}", headers=HDR, json=edit_body).json()
```

Java:

```java
var client = HttpClient.newHttpClient();
var req = HttpRequest.newBuilder()
    .uri(URI.create("https://api.cashfree.com/pg/vba"))
    .header("x-client-id", System.getenv("CASHFREE_APP_ID"))
    .header("x-client-secret", System.getenv("CASHFREE_SECRET_KEY"))
    .header("x-api-version", "2024-07-10")
    .header("Content-Type", "application/json")
    .POST(HttpRequest.BodyPublishers.ofString(bodyJson))
    .build();
var res = client.send(req, HttpResponse.BodyHandlers.ofString());
```

curl:

```bash
curl -X POST "https://api.cashfree.com/pg/vba" \
    -H "x-client-id: $APP_ID" -H "x-client-secret: $SECRET_KEY" \
    -H "x-api-version: 2024-07-10" -H "Content-Type: application/json" \
    -d '{
        "virtual_account_details": {
            "virtual_account_id": "vba_customer_42",
            "virtual_account_name": "Acme",
            "virtual_account_email": "a@ex.com",
            "virtual_account_phone": "9988776655"
        },
        "amount_lock_details": { "min_amount": 100, "max_amount": 500000 },
        "bank_codes": ["UTIB", "ICIC"]
    }'
```

## Rules

- **ALWAYS** verify webhook signatures on every inbound credit (`PAYMENT_SUCCESS_WEBHOOK`).
- Use remitter lock for high-value B2B flows. An unlocked VBA is a valid target for mis-sent money and fraud.
- Set `amount_lock_details` on single-purpose VBAs. It protects against typo amounts and fraud probes.
- **NEVER** deactivate a VBA without checking in-flight credits first.
- Use opaque `virtual_account_id` values. **NEVER** expose one that reveals internal attribution (e.g. `vba_high_value_customer_17`).

## Error codes

| HTTP | `code` | Meaning | Fix |
|---|---|---|---|
| 400 | `virtual_account_id_invalid` | Bad chars or already exists | Alphanumeric only; unique |
| 400 | `bank_codes_invalid` | Bank not enabled on merchant | Remove; or contact Cashfree to enable |
| 400 | `min_max_amount_invalid` | min > max | Swap |
| 400 | `remitter_lock_incomplete` | `account_number` without `ifsc` or vice versa | Provide both |
| 404 | `vba_not_found` | Wrong id | Check path |
| 409 | `virtual_account_id_already_exists` | Reused id | Generate fresh |
| 422 | `idempotency_error` | `x-idempotency-key` mismatch | Fresh key or send original body |
| 429 | — | Rate limit | Respect `x-ratelimit-retry` |
| 502 | `bank_processing_failure` | Bank-side allocation issue | Retry; contact Cashfree if persistent |

## Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| Customer paid, bank shows it, but no webhook | Remitter-lock rejection, or bank-side hold | `POST /pg/vba/payments` (filter by `virtual_account_id`); rejected transfers appear with a failure reason. Unlock or correct the remitter |
| Amount below `min_amount` failed | Config doing its job | Lower `min_amount` or ask the customer to send a larger amount |
| Wrong amount credited despite `min_amount`/`max_amount` | The amount check runs at Cashfree, not the payer bank; if the bank already debited the customer, Cashfree auto-returns | Customer sees the reversal in about 2–3 working days; log the rejected event |
| Duplicate credit webhook or duplicate credits for the same UTR | At-least-once delivery; bank retry + Cashfree re-delivery | Dedupe on `cf_payment_id` + `utr` |
| Mis-credited to wrong VBA | Customer used the wrong account number | Hard to recover: refund via Payouts and deactivate the VBA |
| Customer tried to pay the VBA over UPI and it failed | VBAs accept bank transfer only (NPCI bars UPI to VBAs) | Direct the customer to IMPS/NEFT/RTGS, or use a PG UPI flow |
| Large RTGS transfer rejected | RTGS min amount ₹2,00,001 but VBA `max_amount` lower | Raise `max_amount` or redirect the customer to NEFT |
| Inactive VBA still receiving credits in test | Sandbox may not enforce deactivation | Production-only behaviour; test by deactivating (`PUT … INACTIVE`) and re-simulating |
| Too many VBAs to manage for branch reconciliation | One per branch hits account limits | Contact Cashfree for higher limits |

## Testing in sandbox

- Create a sandbox VBA with minimal fields.
- Use Cashfree sandbox "simulate inbound bank transfer" (Dashboard → Auto Collect) to fire a credit.
- Verify the `PAYMENT_SUCCESS_WEBHOOK` arrives with `payment_group: "vba_transfer"` and the expected `vaccount_id`.
- Batch-resend from Dashboard → Webhooks → Logs to verify idempotent handling.
- Deactivate the VBA (`PUT … INACTIVE`), simulate another credit, confirm rejection.

CONFLICT: the last step expects a rejection after deactivation, but the troubleshooting table says sandbox may not enforce deactivation. Don't treat a sandbox credit after deactivation as a bug.

## Links

- [Auto Collect / VBA API reference](https://www.cashfree.com/docs/api-reference/payments/latest/pgvba)
- [Auto Collect product](https://www.cashfree.com/auto-e-collect/)
- Related: `webhooks.md` (VBA credit webhook, signature verification), `settlements.md` (VBA credits in recon), `payment-links.md`, `troubleshooting.md`, `../cashfree-payouts/references/payouts.md` (reversing a mis-credited payment)
