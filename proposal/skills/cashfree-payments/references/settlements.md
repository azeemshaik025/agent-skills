# Settlements and reconciliation

Settlement lifecycle, the four settlement and recon endpoints, the webhook ingestion flow, UTR matching, schemas and troubleshooting. Read after `references/go-live.md`.

Scope: inbound PG settlements only. For payouts use `../cashfree-payouts/references/payouts.md`. For dispute response flow use `references/disputes.md` (disputes appear here as deductions). Easy Split vendor settlement has its own file, `references/easy-split.md`.

## Objects

| Object | Description |
|---|---|
| **Settlement** | One payout from Cashfree's nodal account to your bank account. Identified by `cf_settlement_id` (Cashfree's id) and `utr` (the bank reference on your statement). |
| **Settlement Event** | One row in a settlement's recon breakdown: payment credit, refund debit, dispute debit, chargeback reversal or ad-hoc adjustment. The settled amount is the sum of its events. |
| **UTR (Unique Transaction Reference)** | Bank-side identifier for a payout. Match it against the bank statement line. |
| **Adjustment** | Net correction in a settlement: prior-cycle refund reversal, dispute deduction, incorrect fee reversal, fund-sweep reversal. |

## Endpoints

Base URLs and auth headers: `references/getting-started.md`. Sandbox `https://sandbox.cashfree.com/pg`, production `https://api.cashfree.com/pg`. Headers are `x-client-id`, `x-client-secret`, `x-api-version: 2026-01-01`, `Content-Type: application/json`. `2026-01-01` is current; pin `2025-01-01` for the previous contract.

| Method | Path | Purpose | SDK method |
|---|---|---|---|
| POST | `/pg/settlements` | List settlements with filters. Body is `FetchSettlementsRequest`: `{ pagination, filters }`. It is a POST, not a GET with query params. | `PGFetchSettlements` |
| GET | `/pg/orders/{order_id}/settlements` | Settlements for one order | `PGOrderFetchSettlement` |
| POST | `/pg/settlement/recon` | **Settlement Reconciliation**: event-level breakdown of settled and to-be-settled transactions | `PGSettlementFetchRecon` |
| POST | `/pg/recon` | **PG Reconciliation**: transaction-level, by date range | `PGFetchRecon` |

v6 breaking change: both **Get All Settlements** (`POST /pg/settlements`, see "List settlements response") and **Get Settlements by Order ID** (`GET /pg/orders/{order_id}/settlements`) return a nested recon-style object instead of a flat settlement array. Verify your parsing against the v6 docs.

Rate limits are per account. Full table: `references/rest-api.md`. Production:

| Endpoint | Limit / min |
|---|---|
| `POST /pg/settlements` | 30 |
| `GET /pg/orders/{id}/settlements` | 30 |
| `POST /pg/settlement/recon` | 30 |
| `POST /pg/recon` | 30 |

Sandbox limits are about 20/min. On a 429, respect `x-ratelimit-retry` and back off exponentially.

## Webhook events

| Event `type` | Meaning |
|---|---|
| `SETTLEMENT_INITIATED` | Cashfree has initiated the bank transfer; UTR may be assigned |
| `SETTLEMENT_SUCCESS` | The payout is credited (success end-state) |
| `SETTLEMENT_FAILED` | Bank rejected the transfer (bad account, NEFT window, etc.) |
| `SETTLEMENT_REVERSED` | A successful settlement was reversed (rare, bank recall) |

All four share one envelope. Payload schema is in `references/webhooks.md`. The settlement object has `settlement_id`, `utr`, `amount_settled`, `payment_amount`, `service_charge`, `service_tax`, `adjustment`, `settlement_type`, `status`, `settled_on`, `settlement_initiated_on`.

## Settlement cycles

The cycle is set per account in Dashboard → Payment Gateway → Settlement Cycle.

| Cycle | Timing | Fee |
|---|---|---|
| **T+1** (default) | Captured today, settled next working day | Standard PG fee only |
| **T+2** | Two working days | Standard PG fee only |
| **Weekly** | Fixed day of the week | Standard PG fee only |
| **Instant** | About 15 min, 24×7 including holidays | Standard PG fee + instant-settlement fee |
| **On-Demand** | Merchant triggers via Dashboard / API | Same as instant |

Working day means NEFT working day. Saturdays (except the 2nd and 4th), Sundays and bank holidays push the cycle.

### Why `amount_settled` is less than `payment_amount`

Every settlement is net of:

1. `service_charge`: PG fee (per your pricing, about 1.95% UPI, about 2% cards, flat for netbanking).
2. `service_tax`: 18% GST on the service charge.
3. `settlement_charge` / `settlement_tax`: Instant and On-demand cycles only.
4. `adjustment`: prior-cycle corrections. Negative for refunds, disputes and chargebacks; positive for reversals of prior deductions.
5. TDS (1% for e-commerce operators under Section 194-O, where applicable): applied at source, shown in the MIS report.

Formula: `amount_settled = payment_amount − service_charge − service_tax − settlement_charge − settlement_tax + adjustment`

The GST invoice for service charge + service tax downloads monthly from Dashboard → Account → Invoices. A GST-registered business can take input credit on it.

## Ingest settlements into your ledger

### Step 1: subscribe to the settlement webhook

Dashboard → Payment Gateway → Developers → Webhooks. Add your endpoint and subscribe to all four `SETTLEMENT_*` events.

### Step 2: persist the settlement on `SETTLEMENT_SUCCESS`

Verify the signature as for payment webhooks: HMAC-SHA256 of `x-webhook-timestamp + rawBody`, base64-encoded, compared with `x-webhook-signature`.

```javascript
// Node.js
app.post("/webhook/cashfree",
    express.raw({ type: "application/json" }),
    async (req, res) => {
        // ... signature verification (see references/webhooks.md)

        const event = JSON.parse(req.body.toString());
        if (event.type === "SETTLEMENT_SUCCESS") {
            const s = event.data.settlement;
            await db.settlements.upsert({
                cf_settlement_id: s.settlement_id,
                utr: s.utr,
                amount_settled: s.amount_settled,      // what actually hits the bank
                payment_amount: s.payment_amount,      // gross before fees
                service_charge: s.service_charge,
                service_tax: s.service_tax,
                adjustment: s.adjustment,
                settlement_type: s.settlement_type,    // STANDARD | INSTANT | ON_DEMAND
                settled_on: s.settled_on,
                status: s.status,
            });
        }
        res.sendStatus(200);
    });
```

### Step 3: pull the recon breakdown nightly

A settlement row has totals only. To attribute each rupee to an order, refund or dispute, call the Settlement Reconciliation API. Paginate with `cursor`; max `limit` is 1000.

```javascript
// Node.js — walk all events in a settlement
async function pullReconFor(cfSettlementId) {
    let cursor = null;
    do {
        const response = await cashfree.PGSettlementFetchRecon({
            pagination: { limit: 1000, cursor },
            filters: { cf_settlement_ids: [cfSettlementId] },
        });
        for (const row of response.data.data) {
            await db.settlement_events.upsert({
                cf_settlement_id: row.settlement_details.cf_settlement_id,
                utr: row.settlement_details.utr,
                event_id: row.event_details.event_id,
                event_type: row.event_details.event_type,        // PAYMENT | REFUND | CHARGEBACK | ...
                sale_type: row.event_details.sale_type,          // CREDIT | DEBIT
                event_amount: row.event_details.event_amount,
                event_status: row.event_details.event_status,
                order_id: row.order_details?.order_id,
                cf_payment_id: row.payment_details?.cf_payment_id,
                refund_id: row.refund_details?.refund_id,
            });
        }
        cursor = response.data.cursor;
    } while (cursor);
}
```

`event_type` values: `PAYMENT`, `REFUND`, `REFUND_REVERSAL`, `DISPUTE`, `DISPUTE_REVERSAL`, `CHARGEBACK`, `CHARGEBACK_REVERSAL`, `OTHER_ADJUSTMENT`, `FUND_SWEEP_REVERSAL`.

`sale_type`: `CREDIT` (money into your settlement) or `DEBIT` (money out; refunds and chargebacks are debits).

### Step 4: match against the bank statement

Match bank-statement lines to settlements by UTR. One UTR = one `cf_settlement_id` = one row in your `settlements` table, and its sum across `settlement_events` must equal `amount_settled`.

```sql
-- Canonical finance-team query
SELECT s.utr, s.settled_on, s.amount_settled,
       SUM(CASE WHEN e.sale_type = 'CREDIT' THEN e.event_amount ELSE -e.event_amount END) AS reconciled_total
FROM settlements s
JOIN settlement_events e USING (cf_settlement_id)
WHERE s.settled_on BETWEEN ? AND ?
GROUP BY s.utr, s.settled_on, s.amount_settled
HAVING ROUND(reconciled_total, 2) <> ROUND(s.amount_settled, 2);
```

A non-empty result is a break. Investigate before the next cycle.

### Step 5: transaction-level recon for a date range

Use `POST /pg/recon` for every transaction (including not-yet-settled ones) between two dates, for example a daily "what was captured yesterday" report independent of cycle timing.

```javascript
const response = await cashfree.PGFetchRecon({
    pagination: { limit: 1000, cursor: null },
    filters: {
        start_date: "2026-04-18T00:00:00+05:30",
        end_date: "2026-04-18T23:59:59+05:30",
    },
});
```

Which recon API to use:

| Use case | Endpoint |
|---|---|
| "Show me every payment captured yesterday, even if unsettled" | `POST /pg/recon` |
| "Show me every rupee in each settlement line-by-line" | `POST /pg/settlement/recon` |
| "What's the net payout in my bank this week?" | `POST /pg/settlements` (date filters in the body) |
| "Why was this specific order's net different from gross?" | `GET /pg/orders/{id}/settlements` + recon filtered by that `cf_settlement_id` |

## Instant and on-demand settlements

Both produce `settlement_type: "INSTANT"` in the webhook. Eligibility and per-request limits are set per account.

- **Scheduled Instant**: every captured payment settles within about 15 min. No API call once enabled.
- **On-Demand**: triggered from Dashboard → Instant Settlement, or via the on-demand settlement endpoint (ask Cashfree support to enable; the fee is a percentage of the requested amount).

Signature verification and webhook shape match standard settlements; only `settlement_type` differs. Fees appear as `settlement_charge` + `settlement_tax` deductions in the recon row.

## Rules

- **NEVER** rely on the settlement webhook alone for your books. Delivery is at-least-once, so `SETTLEMENT_SUCCESS` can arrive twice. Dedupe on `settlement_id` (or the webhook's `x-idempotency-key`).
- **NEVER** treat a missing UTR as "settlement failed". For `SETTLEMENT_INITIATED` the UTR may be null; it populates at `SETTLEMENT_SUCCESS`.
- **NEVER** expose raw recon rows to external systems without redacting `customer_bank_account_number`, `customer_bank_ifsc` and `customer_phone`. The recon API returns them on the payer for dispute and trace purposes; they are PII.
- Verify webhook signatures against the raw body (`references/webhooks.md`). Process no finance event unsigned.

## Settlement Reconciliation response schema

`POST /pg/settlement/recon`

Request body:

```json
{
    "pagination": {
        "limit": 1000,
        "cursor": null
    },
    "filters": {
        "cf_settlement_ids": [12345, 12346],
        "settlement_utrs": ["AXIS1234567890"],
        "start_date": "2026-04-01T00:00:00+05:30",
        "end_date":   "2026-04-30T23:59:59+05:30"
    }
}
```

- `pagination.limit`: integer, max `1000`, default `10`.
- `pagination.cursor`: string, `null` on the first call; pass the returned `cursor` until it is `null`.
- `filters`: one of `cf_settlement_ids`, `settlement_utrs`, or `start_date`+`end_date` is required. Combinations AND together.

Response shape:

```json
{
    "cursor": "eyJpZCI6MTIzNDU2fQ==",
    "data": [
        {
            "event_details":     { ... },
            "order_details":     { ... },
            "customer_details":  { ... },
            "payment_details":   { ... },
            "settlement_details":{ ... },
            "dispute_details":   { ... },
            "refund_details":    { ... }
        }
    ]
}
```

Response headers: `x-request-id`, `x-api-version`, `x-idempotency-key` (for the request, not a webhook), `x-idempotency-replayed` (`true` if you re-sent a prior idempotency key), `x-ratelimit-*`.

**`event_details`** is the row identity, one per debit or credit event:

| Field | Type | Values |
|---|---|---|
| `event_id` | string | — |
| `event_type` | enum | `PAYMENT`, `REFUND`, `REFUND_REVERSAL`, `DISPUTE`, `DISPUTE_REVERSAL`, `CHARGEBACK`, `CHARGEBACK_REVERSAL`, `OTHER_ADJUSTMENT`, `FUND_SWEEP_REVERSAL` |
| `event_amount` | number (rupees) | Event's gross amount |
| `event_currency` | string | `INR` |
| `event_settlement_amount` | number | Net after fees, contributes to `amount_settled` |
| `sale_type` | enum | `CREDIT` (adds to settlement), `DEBIT` (deducts) |
| `event_status` | enum | `SUCCESS`, `FAILED`, `PENDING`, `CANCELLED` |
| `event_time` | ISO-8601 string | — |
| `event_service_charge` | number | PG fee for this event |
| `event_service_tax` | number | GST on the event fee |
| `event_remarks` | string | Free text |
| `entity` | string | Always `"settlement_event"` |

**`order_details`**:

| Field | Type |
|---|---|
| `order_id` | string |
| `order_amount` | number |
| `order_currency` | string |
| `order_tags` | object |

**`customer_details`** (PII, redact before logging or exporting):

| Field | Type |
|---|---|
| `customer_id`, `customer_name`, `customer_email`, `customer_phone` | string |
| `customer_bank_account_number`, `customer_bank_code`, `customer_bank_ifsc` | string (bank-transfer payments only) |

**`payment_details`**:

| Field | Type |
|---|---|
| `cf_payment_id` | integer |
| `payment_amount`, `payment_currency` | — |
| `payment_mode` | string (`UPI`, `CARD`, `NET_BANKING`, `WALLET`, `EMI`, `PAY_LATER`, `BANK_TRANSFER`) |
| `payment_time` | ISO-8601 |
| `payment_service_charge`, `payment_service_tax` | number |
| `bank_reference` | string |
| `status` | `SUCCESS`, `FAILED`, `PENDING`, … |
| `forex_conversion_handling_charge`, `forex_conversion_handling_tax`, `charges_currency` | number / string, cross-border only |

**`settlement_details`**:

| Field | Type |
|---|---|
| `cf_settlement_id` | integer |
| `utr` | string |
| `settlement_date` | date |
| `settlement_initiated_on` | ISO-8601 |
| `payment_from`, `payment_till` | ISO-8601, the capture window this settlement covers |
| `service_charge`, `service_tax` | aggregate event fees |
| `settlement_charge`, `settlement_tax` | instant/on-demand fees only |
| `split_service_charge`, `split_service_tax` | Easy-Split fees |
| `vendor_commission` | Easy-Split commission on this event |
| `amount_settled` | net rupees of this event going to the merchant |
| `adjustment` | prior-cycle correction |
| `reason`, `remarks` | strings |
| `settlement_type` | `STANDARD`, `INSTANT`, `ON_DEMAND` |

**`dispute_details`** (dispute and chargeback events):

| Field | Type |
|---|---|
| `dispute_category`, `dispute_note` | string |
| `dispute_resolved_on`, `resolved_on` | ISO-8601 |
| `closed_in_favor_of` | `MERCHANT` \| `CUSTOMER` |

**`refund_details`** (refund events):

| Field | Type |
|---|---|
| `refund_id` | string |
| `refund_arn` | string (bank's acquirer reference number) |
| `refund_note` | string |
| `refund_processed_at` | ISO-8601 |

## List settlements response

v6 breaking change (`2026-01-01`): `POST /pg/settlements` returns a paginated recon object, not a plain array. Envelope: `{ "cursor": <string|null>, "limit": <int>, "data": [ ... ] }`, the same as `POST /pg/settlement/recon`. Each `data` item is a settlement-recon row with the nested `event_details` / `order_details` / `customer_details` / `payment_details` / `settlement_details` / `dispute_details` / `refund_details` structure above. Walk `cursor` until it is `null`. The flat fields below are the previous (`2025-01-01`) contract; pin `2025-01-01` to keep the plain array. Verified against https://www.cashfree.com/docs/api-reference/payments/latest/settlements/get-settlements.

Previous (`2025-01-01`) shape, a plain array of settlement objects:

| Field | Type | Notes |
|---|---|---|
| `cf_settlement_id` | integer | Primary key. Dedupe key across webhook + API |
| `entity` | string | `"settlement"` |
| `amount` | number | Same as `payment_amount` on webhook (gross) |
| `amount_settled` | number | Net; rupees hitting the bank |
| `amount_withheld` | number | Non-zero when funds are held (disputes, risk) |
| `settlement_currency` | string | `INR` |
| `status` | enum | `INITIATED`, `SUCCESS`, `FAILED`, `REVERSED` |
| `service_charge` / `service_tax` | number | PG fee breakdown |
| `adjustment` / `refund` / `chargeback` / `tax` | number | Aggregates |
| `type` | enum | `STANDARD`, `INSTANT`, `ON_DEMAND` |
| `utr` | string | Populated at `SUCCESS` |
| `payment_time` / `settlement_time` | ISO-8601 | — |
| `settlement_bank` / `settlement_bank_account_number` | string | Target bank account |
| `remarks` | string | — |
| `merchant_id` | string | Cashfree merchant id (partner accounts) |

Query params: `start_date`, `end_date`, pagination `cursor` + `limit`.

## PG reconciliation (transaction-level)

`POST /pg/recon` returns every transaction (orders, payments, refunds) in a date window, regardless of settlement state. Pagination is identical to settlement recon.

```json
{
    "pagination": { "limit": 1000, "cursor": null },
    "filters": {
        "start_date": "2026-04-18T00:00:00+05:30",
        "end_date":   "2026-04-18T23:59:59+05:30"
    }
}
```

| Response row field | Type |
|---|---|
| `order_details` | as in the schema above |
| `payment_details` | as above, plus `auth_id` and an `international_payment` flag |
| `refund_details` | if the transaction is a refund |
| `event_time` | ISO-8601 |

## SDK usage

Initialize the SDK first (`references/backend-sdks.md`).

Node.js:

```javascript
// All settlements in a window
const res = await cashfree.PGFetchSettlements({
    pagination: { limit: 100, cursor: null },
    filters: {
        start_date: "2026-04-01T00:00:00+05:30",
        end_date: "2026-04-30T23:59:59+05:30",
    },
});

// Recon events for one settlement
const recon = await cashfree.PGSettlementFetchRecon({
    pagination: { limit: 1000, cursor: null },
    filters: { cf_settlement_ids: ["12345"] },
});

// Order-scoped settlements
const orderSettles = await cashfree.PGOrderFetchSettlement(orderId);
```

Python (v6+):

```python
from cashfree_pg.api_client import Cashfree
from cashfree_pg.models.settlement_fetch_recon_request import SettlementFetchReconRequest
from cashfree_pg.models.fetch_settlements_request import FetchSettlementsRequest

cashfree = Cashfree(
    XEnvironment=Cashfree.PRODUCTION,
    XClientId=os.environ["CASHFREE_APP_ID"],
    XClientSecret=os.environ["CASHFREE_SECRET_KEY"],
)

res = cashfree.PGFetchSettlements(FetchSettlementsRequest(
    pagination={"limit": 100, "cursor": None},
    filters={"start_date": "2026-04-01T00:00:00+05:30", "end_date": "2026-04-30T23:59:59+05:30"},
), None, None)

recon = cashfree.PGSettlementFetchRecon(SettlementFetchReconRequest(
    pagination={"limit": 1000, "cursor": None},
    filters={"cf_settlement_ids": ["12345"]},
), None, None)
```

Java:

```java
Cashfree cashfree = new Cashfree(Cashfree.SANDBOX, "<app_id>", "<secret_key>", null, null, null);
FetchSettlementsRequest req = new FetchSettlementsRequest();
req.setPagination(new PaginationForSettlements().limit(100).cursor(null));
req.setFilters(new FetchSettlementsFilters()
        .startDate("2026-04-01T00:00:00+05:30")
        .endDate("2026-04-30T23:59:59+05:30"));
// signature: PGFetchSettlements(request, contentType, xRequestId, xIdempotencyKey, accept, httpClient)
var res = cashfree.PGFetchSettlements(req, null, null, null, null, null);
```

Go (v6+):

```go
req := cashfreepg.FetchSettlementsRequest{
    Pagination: cashfreepg.FetchSettlementsRequestPagination{Limit: 100},
    Filters:    cashfreepg.FetchSettlementsRequestFilters{StartDate: &start, EndDate: &end},
}
res, _, err := cashfree.PGFetchSettlements(&req, nil, nil, nil, nil, nil)
```

Direct REST (Ruby, PHP, any language):

```bash
curl -X POST "https://api.cashfree.com/pg/settlement/recon" \
  -H "x-client-id: $CASHFREE_APP_ID" \
  -H "x-client-secret: $CASHFREE_SECRET_KEY" \
  -H "x-api-version: 2026-01-01" \
  -H "Content-Type: application/json" \
  -d '{"pagination":{"limit":1000,"cursor":null},"filters":{"cf_settlement_ids":[12345]}}'
```

## Sample idempotent reconciler (Python)

A cron pattern: walk new settlements since the last run, pull recon rows, upsert.

```python
import os, time
from cashfree_pg.api_client import Cashfree

cashfree = Cashfree(
    XEnvironment=Cashfree.PRODUCTION,
    XClientId=os.environ["CASHFREE_APP_ID"],
    XClientSecret=os.environ["CASHFREE_SECRET_KEY"],
)

def pull_settlements_since(iso_from, iso_to):
    cursor = None
    while True:
        res = cashfree.PGFetchSettlements({
            "pagination": {"limit": 200, "cursor": cursor},
            "filters": {"start_date": iso_from, "end_date": iso_to},
        }, None, None)
        for s in res.data.data:
            upsert_settlement(s)                           # keyed by cf_settlement_id
            if s.status == "SUCCESS":
                pull_recon_for(s.cf_settlement_id)
        cursor = res.data.cursor
        if not cursor: break

def pull_recon_for(cf_settlement_id):
    cursor = None
    while True:
        res = cashfree.PGSettlementFetchRecon({
            "pagination": {"limit": 1000, "cursor": cursor},
            "filters": {"cf_settlement_ids": [cf_settlement_id]},
        }, None, None)
        for row in res.data.data:
            upsert_event(row)                              # keyed by event_details.event_id
        cursor = res.data.cursor
        if not cursor: break
```

v6 note: this snippet reads flat `s.status` / `s.cf_settlement_id` off each `PGFetchSettlements` row, which matches the previous (`2025-01-01`) response. Under `2026-01-01` the rows are settlement-recon objects: read `s.settlement_details.cf_settlement_id` and `s.event_details.event_status` / `s.settlement_details` instead, or pin `2025-01-01` for the flat shape.

Dedupe keys:

- Settlements: `cf_settlement_id`.
- Recon events: `event_details.event_id` (stable across retries).
- Webhooks carry `x-idempotency-key` (≥ v2025-01-01). If you ingest both webhook and nightly API, treat the API as source of truth and the webhook as a real-time trigger.

## MIS reports (Dashboard)

For scheduled CSV/XLSX email or SFTP delivery, use Dashboard → Reports → Scheduled Reports. Each report supports one-off download, daily/weekly email schedule, or SFTP drop-off. Docs: [Reports in Dashboard](https://www.cashfree.com/docs/payments/manage/reports).

| Report | Contents |
|---|---|
| Transactions | Every order + payment attempt in the period |
| Settlements | Same as `POST /pg/settlements` output |
| Settlement Recon | Same as `POST /pg/settlement/recon` output |
| Ledger | Running balance view (partner/platform accounts) |
| Refunds | Every refund with processed speed + status |
| Vendor Recon | Per-vendor breakdown for Easy-Split accounts |
| Disputes | All disputes with current status |

## Testing in sandbox

- Sandbox settles on an accelerated, simulated cycle. Expect `SETTLEMENT_INITIATED` within minutes of a successful test payment, then `SETTLEMENT_SUCCESS`. Sandbox UTRs are synthetic and match no real bank statement.
- To force failed or reversed scenarios, use Dashboard → PG → Developers → Webhooks → "Batch Resend" on a sample payload. Use it to prove your handler is idempotent.
- To exercise recon without live traffic: run a few sandbox payments and a refund, wait for settlement, then call `POST /pg/settlement/recon` with `filters.start_date/end_date` covering that window.

## Quick diagnostic

| Symptom | Likely cause | Fix |
|---|---|---|
| Money hasn't hit the bank but webhook says `SETTLEMENT_SUCCESS` | NEFT settlement window (pre-8am/after-7pm, weekend); bank credits in the next window | Wait for the next banking window; confirm `utr` matches on the bank statement |
| `amount_settled` is 100× what we expected | Reading the webhook's `amount_settled` as paise | Cashfree sends rupees (decimal). Stop multiplying/dividing by 100 |
| Sum of `settlement_events` ≠ `amount_settled` | Missing events because pagination wasn't followed | Re-paginate with `cursor` until it's `null` |
| Prior cycle's refund shows up as a deduction today | As designed: refunds hit the settlement of the cycle the refund processed in, not the cycle of the original payment | Track via `REFUND_REVERSAL` / `REFUND` events in recon; reconcile at event level, not order level |
| `SETTLEMENT_FAILED` repeating | Wrong settlement bank account or KYC issue | Dashboard → Account → Settlement Account; fix and ask Cashfree to retry the failed batch |
| Tally/accounting tool shows duplicate ledger lines | No idempotency on webhook ingestion | Dedupe by `cf_settlement_id` + `event.type`, or by the webhook's `x-idempotency-key` header |
| Our invoice says ₹100 but settled ₹97.94 | PG fee + GST; this is correct | Compute expected fee from the merchant's rate card; `service_charge + service_tax = expected deduction` |

### Bank credit with no matching `SETTLEMENT_SUCCESS` webhook

- Check Dashboard → PG → Developers → Webhooks → Logs. The delivery may have failed (non-200 or timeout) and be in retry.
- Use **Batch Resend** to replay from the Dashboard. The handler must be idempotent.
- Fall back to `POST /pg/settlements` with `filters.settlement_utrs: ["<UTR_FROM_BANK>"]` in the body to fetch by UTR.

### Payment captured last week is in no settlement

- Inspect `GET /pg/orders/{order_id}/settlements`. If empty, the payment is in the upcoming cycle's window or on hold (new-merchant holds, dispute under review, risk).
- For a risk hold, check Dashboard → Payment Gateway → Settlement Hold.

### Computed net does not match `amount_settled`

- Most common: pages missed (cursor not followed to `null`).
- Next: ignoring `adjustment` and prior-cycle `REFUND_REVERSAL` / `CHARGEBACK_REVERSAL` events, which can be positive.
- TDS (1% under §194-O) is applied off the settlement amount for e-commerce operator merchants. Download the MIS TDS report monthly and reconcile it separately against Form 26AS.

### `SETTLEMENT_REVERSED`

Rare. The bank recalled the transfer (usually account closure or stop-payment). Cashfree re-initiates once the account is fixed. Mark the original row reversed; do not double-book income when the retry succeeds.

### `refund_arn` and `refund_processed_at` in recon but not in the original webhook

The acquiring bank assigns `refund_arn` at processing time, later than the refund API call. The settlement recon row is authoritative. The webhook's `refund_arn` is populated at `REFUND_STATUS_WEBHOOK` with `refund_status: "SUCCESS"`.

## Links

- [Settlement Reconciliation API](https://www.cashfree.com/docs/api-reference/payments/latest/settlements/settlement-reconciliation)
- [Get All Settlements](https://www.cashfree.com/docs/api-reference/payments/latest/settlements/get-all-settlements)
- [Settlements help](https://www.cashfree.com/docs/help/payments/settlements/settlements)
- [Instant Settlements product](https://www.cashfree.com/instant-settlements/)
- Related: `references/refunds.md` (when refunds hit the settlement cycle), `references/disputes.md` (chargebacks as recon debits), `references/troubleshooting.md` (webhook and signature gotchas).
