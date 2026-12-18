# Easy Split

Marketplace split payments: vendor onboarding and KYC, static and dynamic order splits, vendor settlement schedules, on-demand vendor transfers, vendor reconciliation, refunds on split orders, error codes.

Base URLs and auth are in `getting-started.md`. Headers on every call: `x-client-id`, `x-client-secret`, `x-api-version: 2026-01-01`, `Content-Type: application/json`. Base URLs: `https://sandbox.cashfree.com/pg` (sandbox), `https://api.cashfree.com/pg` (production).

Use Easy Split when one customer payment must be split across vendors (sellers, partners, drivers, freelancers) and Cashfree handles vendor KYC, settlements and statements. Plain payments with no split use `rest-api.md`. Outbound disbursements outside a PG order use `../cashfree-payouts/references/payouts.md`. Payouts starts from merchant balance; Easy Split splits at capture. Easy Split settles INR to Indian vendor bank accounts only. Cross-border vendor settlement and partner-platform sub-merchant onboarding are separate products.

Prerequisites:

- Easy Split must be enabled on the merchant account. Contact Cashfree support if Dashboard → Settings doesn't show it (error `easy_split_not_enabled`).
- The merchant supplies vendor KYC documents. Cashfree verifies them at `POST /pg/easy-split/vendors` and marks the vendor `ACTIVE` only after successful verification.

## Objects

| Object | Description |
|---|---|
| Vendor | A beneficiary with a merchant-provided unique `vendor_id`, KYC details, a bank account (or UPI VPA) and a settlement `schedule_option`. Once `ACTIVE`, it can receive its share of order payments. |
| Split | Allocation of an order's amount across vendors. Set at order creation (static) or after payment success (dynamic). |
| Commission | What stays in the merchant balance after vendor shares: `order_amount − Σ vendor_share − fees`. |
| Vendor settlement | Payout from the vendor's Easy Split balance to the vendor's bank account on the vendor's schedule (T+1 default; instant available). |
| Vendor recon | Per-vendor transaction ledger (payments in, refunds out, adjustments) for vendor invoices and reconciliation. |

## Endpoints

| Method | Path | Purpose |
|---|---|---|
| POST | `/pg/easy-split/vendors` | Create vendor |
| PATCH | `/pg/easy-split/vendors/{vendor_id}` | Update vendor (`PATCH /pg/easy-split/vendors/{vendor_id}`) |
| GET | `/pg/easy-split/vendors` | List vendors |
| GET | `/pg/easy-split/vendors/{vendor_id}` | Fetch one vendor |
| GET | `/pg/easy-split/vendors/{vendor_id}/balances` | Current balance (on-demand vendor balance) |
| POST | `/pg/easy-split/vendors/{vendor_id}/transfer` | Trigger instant vendor payout (on-demand transfer) |
| POST | `/pg/orders` (with `order_splits`) | Static split at order creation: `order_splits: [{vendor_id, amount|percentage}]` |
| POST | `/pg/easy-split/orders/{order_id}/split` | Dynamic split after payment (also written `POST /pg/easy-split/orders/{id}/split`) |
| GET | `/pg/easy-split/orders/{order_id}` | Order split and settlement details |
| POST | `/pg/recon/vendor` | Per-vendor transaction-level recon (filters in the body) |

## Create the vendor

```
POST /pg/easy-split/vendors
```

```json
{
    "vendor_id": "vendor_acme_01",
    "status": "ACTIVE",
    "name": "Acme Sellers Pvt Ltd",
    "email": "acme-finance@example.com",
    "phone": "9999999999",
    "verify_account": true,
    "dashboard_access": false,
    "schedule_option": 1,
    "kyc_details": {
        "account_type": "BUSINESS",
        "business_type": "Private Limited",
        "pan": "AAACR1234K",
        "gst": "07AAACR1234K1Z5",
        "cin": "U74110DL2020PTC123456"
    },
    "bank": {
        "account_number": "50100123456789",
        "account_holder": "Acme Sellers Pvt Ltd",
        "ifsc": "HDFC0001234"
    }
}
```

Full request with every optional object:

```json
{
    "vendor_id": "vendor_acme_01",
    "status": "ACTIVE",
    "name": "Acme Sellers Pvt Ltd",
    "email": "ops@acme.com",
    "phone": "9999999999",
    "verify_account": true,
    "dashboard_access": false,
    "schedule_option": 1,
    "kyc_details": {
        "account_type": "BUSINESS",
        "business_type": "Private Limited",
        "pan": "AAACR1234K",
        "gst": "07AAACR1234K1Z5",
        "cin": "U74110DL2020PTC123456",
        "uidai": 123456789012
    },
    "bank": {
        "account_number": "50100123456789",
        "account_holder": "Acme Sellers Pvt Ltd",
        "ifsc": "HDFC0001234"
    },
    "upi": {
        "vpa": "acme@hdfcbank"
    }
}
```

| Field | Type | Required | Notes |
|---|---|---|---|
| `vendor_id` | string | Yes | Alphanumeric + `_`; unique per merchant account |
| `status` | enum | Yes | `ACTIVE` on create; later values `PENDING`, `BLOCKED`, `DELETED` |
| `name` | string | Yes | Special chars allowed: `. / - &` |
| `email` | string | Yes | Valid email |
| `phone` | string | Yes | 10-digit Indian phone |
| `verify_account` | boolean | No | Bank penny-test verification; vendor stays `PENDING` until the ₹1 test succeeds. Recommended `true` |
| `dashboard_access` | boolean | No | `true` creates a vendor login on the Merchant Dashboard (vendor sees own payments) |
| `schedule_option` | integer | No | See schedule options below |
| `kyc_details` | object | Yes | Matched to `account_type` |
| `bank` | object | Conditional | Required if UPI not provided |
| `upi` | object | Conditional | Required if bank not provided |

`kyc_details` by `account_type`:

| `account_type` | Required KYC fields |
|---|---|
| `BUSINESS` | `pan`, `gst` (if registered), `cin` (if Private/Public Ltd), `business_type` |
| `INDIVIDUAL` | `pan`; one of `uidai` / `passport_number` / `driving_license` / `voter_id` |

`business_type` values: `Private Limited`, `Public Limited`, `Proprietorship`, `Partnership`, `LLP`, `Trust`, `Society`.

The response echoes the request plus:

| Field | Type | Notes |
|---|---|---|
| `status` | enum | Current vendor status (may be `PENDING` initially pending KYC + penny-test) |
| `added_on` / `updated_on` | ISO-8601 | — |
| `schedule_option` | array | Full schedule metadata: `settlement_schedule_message`, `schedule_id`, `merchant_default` |

Store `vendor_id` on your side as the stable key for all splits.

| Vendor status | Meaning |
|---|---|
| `PENDING` | KYC/penny-test in progress; can receive splits but will hold settlement until verified |
| `ACTIVE` | Fully operational: can receive splits and settle on schedule |
| `BLOCKED` | Flagged by Cashfree risk; splits rejected |
| `DELETED` | Merchant-removed; no longer usable |

CONFLICT: the `PENDING` row says a `PENDING` vendor can receive splits, but `POST /pg/orders` with `order_splits` returns `400 vendor_not_active` for a `PENDING` or `BLOCKED` vendor. Treat `PENDING` vendors as not assignable until a human resolves this.

## Schedule options

| `schedule_option` | Cycle | Use case |
|---|---|---|
| `1` | T+1, 11:00 AM | Default; general marketplace |
| `2` | T+2 | Longer hold (e.g. return windows) |
| `3` | Weekly | Low-volume vendors, weekly recon cadence |
| `8` | Instant (every event), within minutes | Platform-paid drivers, gig workers |
| `9` | Instant on request | Vendor-triggered via on-demand transfer |

Instant options (`8`/`9`) carry a per-transfer fee. Confirm the merchant's rate card before enabling.

## Pick a split mode

### Static split (fixed at order creation)

Use when the split is known upfront (sellers on a checkout, fixed-commission partners). Include `order_splits` on `POST /pg/orders`:

```json
{
    "order_id": "order_42",
    "order_amount": 1000.00,
    "order_currency": "INR",
    "customer_details": { "customer_id": "cust_1", "customer_phone": "9988776655" },
    "order_meta": { "return_url": "...", "notify_url": "..." },
    "order_splits": [
        { "vendor_id": "vendor_acme_01", "amount": 850.00 },
        { "vendor_id": "vendor_logistics_02", "amount": 100.00 }
    ]
}
```

```json
{
    "order_id": "order_42",
    "order_amount": 1000.00,
    "order_currency": "INR",
    "customer_details": { ... },
    "order_meta": { ... },
    "order_splits": [
        { "vendor_id": "vendor_acme_01",      "amount": 850.00 },
        { "vendor_id": "vendor_logistics_02", "amount": 100.00 }
    ]
}
```

Percentages work too (`[{ vendor_id, percentage: 85 }, { vendor_id, percentage: 10 }]`):

```json
"order_splits": [
    { "vendor_id": "vendor_acme_01",      "percentage": 85 },
    { "vendor_id": "vendor_logistics_02", "percentage": 10 }
]
```

- Vendors get the sum of `order_splits` amounts (₹950 above). The merchant keeps `order_amount − Σ vendor_shares = ₹50` as platform commission (pre-fee; actual commission is after PG fees).
- Each split object uses either `amount` or `percentage`, not both.
- `Σ amounts ≤ order_amount`; `Σ percentages ≤ 100`. The remainder is merchant commission. Validate this server-side.
- Maximum vendors per order depends on the merchant tier (typically 10–20; ask Cashfree for higher).
- `GET /pg/orders/{order_id}` echoes `order_splits` back.

### Dynamic split (after payment success)

Use when the allocation depends on what happens after capture (which driver picked up the order, which partner fulfilled the booking, customer loyalty status). Create the order without `order_splits`, wait for `PAYMENT_SUCCESS_WEBHOOK`, then:

```
POST /pg/easy-split/orders/{order_id}/split
```

```json
{
    "split": [
        { "vendor_id": "vendor_acme_01", "amount": 850.00 },
        { "vendor_id": "vendor_logistics_02", "amount": 100.00 }
    ]
}
```

```json
{
    "split": [
        { "vendor_id": "vendor_acme_01",      "amount": 850.00 },
        { "vendor_id": "vendor_logistics_02", "amount": 100.00 }
    ],
    "disable_split": false
}
```

| Field | Notes |
|---|---|
| `split[]` | Same shape as `order_splits` on create |
| `disable_split` | `true` = no split at all (funds stay with merchant). Opt-out for dynamic-split orders where the condition never materialized |

The response is the order with `split` details attached. Fetch current state with `GET /pg/easy-split/orders/{order_id}`.

**MUST** post the dynamic split after `PAYMENT_SUCCESS_WEBHOOK` and before the order settles (rule of thumb: within 24 hours). After settlement the split is immutable.

## Vendor settlement

Each vendor's share lands in their Easy Split balance when the order settles. Cashfree then pays the vendor's bank account per `schedule_option` (`1` = T+1 at 11:00 AM; `8` / `9` = instant, fees apply).

Vendor settlement webhooks use the same PG webhook envelope with a vendor-scoped payload and fire on `SETTLEMENT_SUCCESS` events tied to vendor UTRs. Settlement webhooks also fire per vendor for instant schedules. See `webhooks.md`.

## On-demand vendor transfer (instant payout)

Moves funds from the vendor balance to the vendor bank account immediately, outside the normal schedule.

```
GET /pg/easy-split/vendors/{vendor_id}/balances
```

Returns `merchant_unsettled` + `vendor_unsettled` (rupees), plus `service_charges` / `service_tax`. Use the vendor's unsettled amount as the upper bound for the transfer.

```
POST /pg/easy-split/vendors/{vendor_id}/transfer
```

```json
{
    "transfer_from": "VENDOR",
    "transfer_type": "ON_DEMAND",
    "transfer_amount": 5000.00,
    "remark": "advance_payout_april",
    "tags": { "cycle": "april" }
}
```

| Field | Notes |
|---|---|
| `transfer_from` | `MERCHANT` or `VENDOR`: whose balance the amount moves from |
| `transfer_type` | `ON_DEMAND` |
| `transfer_amount` | Rupees; ≤ the unsettled balance |
| `remark` | Free-form note |
| `tags` | Optional key/value tags |

A fee applies per the Cashfree rate card. The response returns a `transfer_id` + `status`.

## Refunds on split orders

- Before split settlement: the refund debits each vendor's outstanding balance in proportion to the original split, unless you pass `refund_splits: [{vendor_id, amount}]`.
- After split settlement: Cashfree recovers from the merchant balance and books a debit against the affected vendors in the next cycle. If the vendor balance is insufficient, Cashfree holds it and shows a negative adjustment in vendor recon.

**ALWAYS** pass `refund_splits` explicitly on split-order refunds so you control which vendor is debited. The proportional default is rarely what a marketplace wants.

```json
{
    "refund_id": "refund_42_v1",
    "refund_amount": 500.00,
    "refund_note": "Partial return",
    "refund_splits": [
        { "vendor_id": "vendor_acme_01", "amount": 425.00 },
        { "vendor_id": "vendor_logistics_02", "amount": 50.00 }
    ]
}
```

The remaining ₹25 comes from merchant commission. The rest of the refund contract is in `refunds.md`.

## Vendor reconciliation

`POST /pg/recon/vendor` is a POST with a JSON body (vendor id, date-range filters, pagination), not a GET with query params. Rows are a per-transaction ledger scoped to the vendor: `order_id`, `cf_payment_id`, `transaction_type` (`PAYMENT` / `REFUND` / `ADJUSTMENT`), `amount`, `settlement_id`, `settlement_utr`, `settlement_time`.

Use it for per-vendor monthly statements or a vendor-facing dashboard.

In the merchant's own settlement recon the same events appear with `event_details.event_type: "PAYMENT"` and `sale_type: "DEBIT"` rows tagged by `vendor_id`, and as `vendor_commission`, `split_service_charge`, `split_service_tax`. See `settlements.md`.

## SDK usage

Easy Split endpoints may not be named SDK methods in every language. Raw REST is the most reliable path.

Node.js:

```javascript
// Create vendor
const res = await fetch("https://api.cashfree.com/pg/easy-split/vendors", {
    method: "POST",
    headers: {
        "x-client-id": process.env.CASHFREE_APP_ID,
        "x-client-secret": process.env.CASHFREE_SECRET_KEY,
        "x-api-version": "2026-01-01",
        "Content-Type": "application/json",
    },
    body: JSON.stringify({
        vendor_id: "vendor_acme_01",
        status: "ACTIVE",
        name: "Acme Sellers",
        email: "ops@acme.com",
        phone: "9999999999",
        verify_account: true,
        schedule_option: 1,
        kyc_details: { account_type: "BUSINESS", pan: "AAACR1234K", business_type: "Private Limited" },
        bank: { account_number: "50100123456789", account_holder: "Acme Sellers", ifsc: "HDFC0001234" },
    }),
});

// Create order with static split
await cashfree.PGCreateOrder({
    order_id: "order_42",
    order_amount: 1000,
    order_currency: "INR",
    customer_details: { customer_id: "c1", customer_phone: "9988776655" },
    order_splits: [
        { vendor_id: "vendor_acme_01", amount: 850 },
        { vendor_id: "vendor_logistics_02", amount: 100 },
    ],
});

// Dynamic split after payment
await fetch(`https://api.cashfree.com/pg/easy-split/orders/${orderId}/split`, {
    method: "POST",
    headers: { /* same auth headers */ },
    body: JSON.stringify({ split: [{ vendor_id: "vendor_acme_01", amount: 950 }] }),
});
```

Python:

```python
import os, requests
HDR = {
    "x-client-id": os.environ["CASHFREE_APP_ID"],
    "x-client-secret": os.environ["CASHFREE_SECRET_KEY"],
    "x-api-version": "2026-01-01",
    "Content-Type": "application/json",
}
BASE = "https://api.cashfree.com/pg"

def create_vendor(body):
    return requests.post(f"{BASE}/easy-split/vendors", headers=HDR, json=body).json()

def split_after_payment(order_id, split):
    return requests.post(f"{BASE}/easy-split/orders/{order_id}/split", headers=HDR, json={"split": split}).json()

def vendor_balance(vendor_id):
    return requests.get(f"{BASE}/easy-split/vendors/{vendor_id}/balances", headers=HDR).json()
```

## Rules

- **NEVER** expose the `vendor_id` to customer mapping to end users. Internal platform use only.
- **NEVER** skip `verify_account` when onboarding vendors with merchant-supplied bank details. An unverified vendor can block settlements for weeks if the IFSC / account mix is wrong.
- Generate a new `vendor_id` if the vendor materially changes their bank account, rather than updating the existing one mid-cycle. Mid-cycle updates can delay in-flight settlements.
- **NEVER** retry the split endpoint after settlement closes. If you miss the 24h window, record the correction as a manual adjustment.
- Validate `Σ splits ≤ order_amount` server-side.

CONFLICT: the rule above says to create a new `vendor_id` instead of updating bank details, but the troubleshooting table says a stuck penny-test is fixed by a PATCH with correct details. Use PATCH only to fix a failed verification, new `vendor_id` for a real bank change, until a human confirms.

## Error codes

| HTTP | `code` | Meaning | Fix |
|---|---|---|---|
| 400 | `vendor_id_invalid` | Bad chars in `vendor_id` | Use `[a-zA-Z0-9_]+` only |
| 400 | `kyc_details_missing` | Required KYC field absent | Check `kyc_details` by `account_type` |
| 400 | `bank_details_invalid` | Wrong IFSC / account format | Validate IFSC against RBI list |
| 409 | `vendor_already_exists` | Reused `vendor_id` | Use a fresh id or PATCH existing |
| 400 | `splits_exceed_order_amount` | Σ > `order_amount` | Platform validation |
| 400 | `vendor_not_active` | Vendor `PENDING`/`BLOCKED` | Wait / resolve KYC; don't assign orders to inactive vendors |
| 409 | `split_already_finalized` | Settlement already ran | Record as manual adjustment; next-cycle correction |
| 400 | `insufficient_balance` | Vendor balance < on-demand request | Wait for more payments or reduce amount |
| 403 | `easy_split_not_enabled` | Feature gate off | Contact Cashfree support |

## Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| Vendor stuck at `PENDING` | Bank penny-test failed | Check Dashboard → Vendors → status detail; re-upload correct account/IFSC |
| Penny-test stuck for days | Wrong account type (savings vs current) | Update via PATCH with correct details |
| GST verification failed | GSTIN not active on GSTN | Confirm GST status on GST portal before upload |
| Vendor didn't get paid despite `SETTLEMENT_SUCCESS` | Bank-side delay or wrong IFSC | Re-fetch vendor; check Dashboard for settlement UTR; verify IFSC |
| `refund_splits` omitted, wrong vendor debited | Cashfree defaulted to proportional | Always specify `refund_splits` on split-order refunds |
| Vendor recon shows negative balance | Refund exceeded vendor's credit | Cashfree recovers from future orders; track the vendor IOU explicitly |
| Vendor balance mismatches our books | Refund reversals from prior cycle pending | Run vendor recon for the specific date range |
| Instant vendor settlement didn't fire | `schedule_option` not set to 8/9 | Update vendor; check fee rate card before enabling |
| On-demand transfer `PENDING` | Bank processing window (NEFT/IMPS) | Check again in 30 min; webhook on completion |
| `POST /pg/easy-split/orders/{id}/split` returns `409 split_already_finalized` | Order already settled | Record as a manual adjustment; use next-cycle correction |
| Dynamic split missed, settled without split | 24h window exceeded | Manual adjustment via Cashfree support or next-cycle correction |
| Percentages rounded unexpectedly | Cashfree rounds to 2 dp | Use integer amounts where exact splits matter |
| Vendor dashboard shows no data or logins | `dashboard_access: false` at creation | PATCH `dashboard_access: true`; invitation email goes out next |

## Testing in sandbox

- Onboard a test vendor with sandbox KYC values (ask Cashfree for test PAN / GST / bank numbers that don't fail verification).
- Create a sandbox order with `order_splits`, pay with `testsuccess@gocash`, verify the split via `GET /pg/easy-split/orders/{order_id}`.
- For dynamic split: create an order without `order_splits`, pay, then call `POST /pg/easy-split/orders/{order_id}/split`.
- Use `GET /pg/easy-split/vendors/{vendor_id}/balances` to confirm the vendor balance moved.
- Batch-resend vendor settlement webhooks from Dashboard → Webhooks → Logs to verify idempotency.

## Links

- [Easy Split product](https://www.cashfree.com/easy-split/split-payment-gateway/)
- [Create Vendor](https://www.cashfree.com/docs/api-reference/payments/previous/v2023-08-01/split/vendors/create)
- [Static split on order create](https://www.cashfree.com/docs/api-reference/payments/latest/split/configuration/static-split)
- [Split after payment](https://www.cashfree.com/docs/api-reference/payments/latest/split/configuration/split-after-payment)
- [Vendor Recon](https://www.cashfree.com/docs/api-reference/payments/latest/reconciliation/vendor-recon)
- [Easy Split FAQs](https://www.cashfree.com/docs/help/easy-split/faqs/faqs)
- Related: `refunds.md`, `settlements.md`, `webhooks.md`, `troubleshooting.md`, `../cashfree-payouts/references/payouts.md`
