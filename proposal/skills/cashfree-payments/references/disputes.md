# Disputes and chargebacks

Handle disputes on Cashfree payments: lifecycle and status enums, dispute webhooks, fetching, accepting, contesting with evidence, fees, recon impact and troubleshooting.

Scope notes:

- Before a dispute exists, a refund (`refunds.md`) usually prevents one. Prevention is webhook signature checks and correct fulfilment (`webhooks.md`, `troubleshooting.md`, `go-live.md`).
- Card-network rulebooks (Visa VCR, Mastercard MCOP, RuPay) are the source of truth for fees and deadlines. This file covers the API mechanics.
- Payouts reversals (recalling a disbursement) are a Payouts topic: `../cashfree-payouts/references/payouts.md`.
- Every merchant with more than 1000 orders/month will see disputes. Read this once live traffic exists.

## Endpoints

| Method | Path | Purpose | SDK method |
|---|---|---|---|
| GET | `/pg/disputes/{dispute_id}` | Fetch one dispute with full evidence context | `PGFetchDisputeByID` |
| GET | `/pg/orders/{order_id}/disputes` | List disputes on an order | `PGFetchOrderDisputes` |
| GET | `/pg/payments/{cf_payment_id}/disputes` | List disputes on a specific payment attempt | `PGFetchPaymentDisputes` |
| PUT | `/pg/disputes/{dispute_id}/accept` | Accept liability (terminal) | `PGAcceptDisputeByID` |
| POST | `/pg/disputes/{dispute_id}/documents` | Contest = upload evidence (`multipart/form-data`) | `PGUploadDisputesDocuments` |

The methods `PGFetchDispute` / `PGContestDispute` do **not** exist. Use the names above.

All endpoints need `x-client-id`, `x-client-secret`, `x-api-version: 2026-01-01`, `Content-Type: application/json`. Partner / signature auth variants (`x-partner-apikey`, `x-client-signature`) are in `rest-api.md`. Rate limit (production): about 30/min per endpoint, per account; sandbox is lower. Back off on `429` per `x-ratelimit-retry`.

## Lifecycle

The state name is `{TYPE}_{SUB_STATUS}` (for example `CHARGEBACK_CREATED`, `RETRIEVAL_DOCS_RECEIVED`, `PRE_ARBITRATION_MERCHANT_WON`). There are **five** types and **seven** sub-statuses, so **35** `dispute_status` values (5 × 7). Every pair is valid.

### dispute_type, ordered by escalation

| Stage | `dispute_type` | Meaning | Typical network | Typical SLA |
|---|---|---|---|---|
| 1 | `RETRIEVAL` | Issuer asks for info about a transaction. No debit yet | Visa / MC | 7 days |
| 2 | `DISPUTE` | Customer formally disputes. Pre-chargeback "soft" state for UPI/NPCI in-app disputes | UPI | 7–15 days |
| 3 | `CHARGEBACK` | Bank has debited the amount. Burden of proof is on the merchant | All | **30 days** (card) / 7 days (UPI) |
| 4 | `PRE_ARBITRATION` | Issuer disagrees with the merchant's chargeback win. Second evidence round | Visa / MC | 30 days |
| 5 | `ARBITRATION` | Network adjudicates. Loser pays the arbitration fee | Visa / MC | 30–45 days |

### Sub-statuses

| Sub-status | Meaning | Terminal? |
|---|---|---|
| `CREATED` | New; merchant action needed | No |
| `DOCS_RECEIVED` | Cashfree/bank received contest evidence | No |
| `UNDER_REVIEW` | Bank/network evaluating | No |
| `MERCHANT_WON` | Evidence accepted; funds return | **Yes** |
| `MERCHANT_LOST` | Evidence rejected; funds stay debited | **Yes** |
| `MERCHANT_ACCEPTED` | Merchant chose to accept | **Yes** |
| `INSUFFICIENT_EVIDENCE` | Merchant did not respond in time, or evidence rejected outright | **Yes** (auto-loss) |

Examples: `dispute_status: "CHARGEBACK_MERCHANT_WON"` (won after contesting), `"CHARGEBACK_MERCHANT_ACCEPTED"` (accepted), `"CHARGEBACK_INSUFFICIENT_EVIDENCE"` (no response in time, auto-lost).

All 35 values:

```
RETRIEVAL_CREATED, RETRIEVAL_DOCS_RECEIVED, RETRIEVAL_UNDER_REVIEW,
RETRIEVAL_MERCHANT_WON, RETRIEVAL_MERCHANT_LOST, RETRIEVAL_MERCHANT_ACCEPTED,
RETRIEVAL_INSUFFICIENT_EVIDENCE,

DISPUTE_CREATED, DISPUTE_DOCS_RECEIVED, DISPUTE_UNDER_REVIEW,
DISPUTE_MERCHANT_WON, DISPUTE_MERCHANT_LOST, DISPUTE_MERCHANT_ACCEPTED,
DISPUTE_INSUFFICIENT_EVIDENCE,

CHARGEBACK_CREATED, CHARGEBACK_DOCS_RECEIVED, CHARGEBACK_UNDER_REVIEW,
CHARGEBACK_MERCHANT_WON, CHARGEBACK_MERCHANT_LOST, CHARGEBACK_MERCHANT_ACCEPTED,
CHARGEBACK_INSUFFICIENT_EVIDENCE,

PRE_ARBITRATION_CREATED, PRE_ARBITRATION_DOCS_RECEIVED, PRE_ARBITRATION_UNDER_REVIEW,
PRE_ARBITRATION_MERCHANT_WON, PRE_ARBITRATION_MERCHANT_LOST,
PRE_ARBITRATION_MERCHANT_ACCEPTED, PRE_ARBITRATION_INSUFFICIENT_EVIDENCE,

ARBITRATION_CREATED, ARBITRATION_DOCS_RECEIVED, ARBITRATION_UNDER_REVIEW,
ARBITRATION_MERCHANT_WON, ARBITRATION_MERCHANT_LOST,
ARBITRATION_MERCHANT_ACCEPTED, ARBITRATION_INSUFFICIENT_EVIDENCE
```

Transitions:

```
DISPUTE_CREATED (webhook)
   │
   ├── accept  → {TYPE}_MERCHANT_ACCEPTED  (terminal)
   ├── contest → {TYPE}_DOCS_RECEIVED → {TYPE}_UNDER_REVIEW → {TYPE}_MERCHANT_WON / MERCHANT_LOST (terminal)
   └── no-op  → {TYPE}_INSUFFICIENT_EVIDENCE (terminal — auto-lost)
```

A dispute that escalates to `PRE_ARBITRATION` starts again at `PRE_ARBITRATION_CREATED`.

## Core flow

### 1. Subscribe to dispute webhooks

Dashboard → Payment Gateway → Developers → Webhooks. Subscribe to all three:

- `DISPUTE_CREATED`: a new dispute landed (any type). Fires for each initial dispute, and for each re-escalation (pre-arb, arb) as its own `DISPUTE_CREATED`.
- `DISPUTE_UPDATED`: status transition, new bank comments (`cf_dispute_remarks`), `respond_by` extension (rare; occasionally one business day), or an additional evidence request.
- `DISPUTE_CLOSED`: terminal (`MERCHANT_WON`, `MERCHANT_LOST`, `MERCHANT_ACCEPTED`, `INSUFFICIENT_EVIDENCE`). `resolved_at` is populated.

Signature: `HMAC-SHA256(x-webhook-timestamp + rawBody, CASHFREE_SECRET_KEY)` → base64, compared to `x-webhook-signature` (`Base64(HMAC-SHA256(x-webhook-timestamp + rawBody, CASHFREE_SECRET_KEY))` = `x-webhook-signature`). The `x-idempotency-key` header is present on v2025-01-01+. Details: `webhooks.md`.

`DISPUTE_CREATED` payload. `data.dispute.respond_by` is the SLA and `data.dispute.dispute_action_on: "MERCHANT"` means the action is yours:

```json
{
    "data": {
        "dispute": {
            "dispute_id": "1234567",
            "dispute_type": "CHARGEBACK",
            "dispute_status": "CHARGEBACK_CREATED",
            "dispute_amount": 500.00,
            "dispute_amount_currency": "INR",
            "reason_code": "1401",
            "reason_description": "Fraud Transaction",
            "respond_by": "2026-05-18T23:59:59+05:30",
            "created_at": "2026-04-18T10:00:00+05:30",
            "updated_at": "2026-04-18T10:00:00+05:30",
            "cf_dispute_remarks": null,
            "dispute_action_on": "MERCHANT"
        },
        "order_details": {
            "order_id": "order_42",
            "order_amount": 500.00,
            "order_currency": "INR",
            "cf_payment_id": 789727431,
            "payment_amount": 500.00,
            "payment_currency": "INR"
        },
        "customer_details": {
            "customer_name": "Jane Doe",
            "customer_phone": "9999999999",
            "customer_email": "jane@example.com"
        }
    },
    "event_time": "2026-04-18T10:00:00+05:30",
    "type": "DISPUTE_CREATED"
}
```

`DISPUTE_UPDATED` payload (same envelope):

```json
{
    "data": {
        "dispute": {
            "dispute_id": "1234567",
            "dispute_type": "CHARGEBACK",
            "dispute_status": "CHARGEBACK_UNDER_REVIEW",
            "dispute_update": "Evidence received; under bank review.",
            "updated_at": "2026-04-19T14:00:00+05:30",
            "respond_by": "2026-05-18T23:59:59+05:30",
            ...
        },
        "order_details":     { ... },
        "customer_details":  { ... }
    },
    "event_time": "2026-04-19T14:00:00+05:30",
    "type": "DISPUTE_UPDATED"
}
```

`DISPUTE_CLOSED` payload:

```json
{
    "data": {
        "dispute": {
            "dispute_id": "1234567",
            "dispute_type": "CHARGEBACK",
            "dispute_status": "CHARGEBACK_MERCHANT_WON",
            "resolved_at": "2026-05-10T12:00:00+05:30",
            ...
        },
        "order_details":    { ... },
        "customer_details": { ... }
    },
    "event_time": "2026-05-10T12:00:00+05:30",
    "type": "DISPUTE_CLOSED"
}
```

A `MERCHANT_WON` at `CHARGEBACK` can be followed days later by a fresh `DISPUTE_CREATED` at `PRE_ARBITRATION`. Treat every `*_CREATED` webhook as a fresh case with a new `respond_by`.

### 2. Persist and start the SLA clock

On `DISPUTE_CREATED`, upsert the dispute into your ops console and **schedule a reminder at `respond_by − 24h`**. Missing `respond_by` is an auto-loss.

```javascript
// Node.js
if (event.type === "DISPUTE_CREATED") {
    const d = event.data.dispute;
    await db.disputes.upsert({
        dispute_id: d.dispute_id,
        order_id: event.data.order_details.order_id,
        cf_payment_id: event.data.order_details.cf_payment_id,
        dispute_type: d.dispute_type,
        dispute_status: d.dispute_status,
        dispute_amount: d.dispute_amount,
        reason_code: d.reason_code,
        reason_description: d.reason_description,
        respond_by: d.respond_by,
        created_at: d.created_at,
    });
    await scheduleReminder(d.dispute_id, d.respond_by);
    await paging.notify("ops", `New ${d.dispute_type} for order ${event.data.order_details.order_id}: ${d.reason_description}`);
}
```

### 3. Fetch detail and decide

```
GET /pg/disputes/{dispute_id}
```

The response includes `preferred_evidence`: the document types the bank wants for this `reason_code`. Use it to drive your evidence UI.

Decision rubric (each merchant writes their own):

| Scenario | Action |
|---|---|
| Obvious fraud admitted by merchant | Accept |
| Dispute amount < cost of contesting (evidence gathering + chargeback fee if lost) | Accept |
| Genuine transaction with clear delivery / fulfilment proof | Contest |
| Customer claims non-receipt but tracking shows delivered + signed | Contest with delivery proof |
| Customer claims duplicate but payments show different `cf_payment_id` and timestamps | Contest with proof of distinct transactions |

### 4a. Accept

```
PUT /pg/disputes/{dispute_id}/accept
```

No body beyond auth (SDK: `PGAcceptDisputeByID`). The response is the current dispute object with `dispute_status: "{TYPE}_MERCHANT_ACCEPTED"`. The amount is already debited; there is no further accounting movement beyond settlement recon.

### 4b. Contest by uploading evidence

There is **no JSON "contest" call**. Upload evidence documents, one per request, as `multipart/form-data`:

```
POST /pg/disputes/{dispute_id}/documents
Content-Type: multipart/form-data
```

| Form field | Required | Notes |
|---|---|---|
| `file` | Yes | The evidence document (PDF/JPG/PNG). **Max 20 MB.** |
| `doc_type` | Yes | Evidence category. Match a `document_type` from the dispute's `preferred_evidence` |
| `note` | No | Free-text note for the bank |

```bash
# Contest = upload each required document (SDK: PGUploadDisputesDocuments)
curl -X POST "https://api.cashfree.com/pg/disputes/{dispute_id}/documents" \
  -H "x-client-id: $APP_ID" -H "x-client-secret: $SECRET_KEY" -H "x-api-version: 2026-01-01" \
  -F "file=@order_42_delivery_proof.pdf" \
  -F "doc_type=DeliveryProof" \
  -F "note=Delivered to billing address on 2026-04-01, AWB123456, signed."
```

| Limit | Value |
|---|---|
| Max file size per document | **20 MB** |
| Supported formats | PDF, JPG, JPEG, PNG |
| Submission | Direct file upload (`multipart/form-data`). Cashfree does **not** fetch from a URL |

Upload one document per `preferred_evidence` item. You can contest only while `dispute_status` ends in `CREATED` or `DOCS_RECEIVED`. Once `UNDER_REVIEW` or terminal, evidence is locked and an upload returns `409`. If the bank reopens (rare), a `DISPUTE_UPDATED` reverts status to `DOCS_RECEIVED` and you may re-submit.

```javascript
const dispute = await cashfree.PGFetchDisputeByID(disputeId);
// preferred_evidence items carry { document_type, document_description }
for (const ev of dispute.data.preferred_evidence) {
    const filePath = await gatherDocumentFor(ev.document_type);   // your code
    await cashfree.PGUploadDisputesDocuments(
        disputeId,
        fs.createReadStream(filePath),       // file
        ev.document_type,                    // doc_type
        `Evidence for ${ev.document_type}`,  // note
    );
}
```

### 5. Track to terminal status

Listen for `DISPUTE_UPDATED` and `DISPUTE_CLOSED`. On `DISPUTE_CLOSED`, finalize records:

| Terminal status | Accounting impact |
|---|---|
| `{TYPE}_MERCHANT_WON` | Debited amount returns as a `CHARGEBACK_REVERSAL` event in settlement recon |
| `{TYPE}_MERCHANT_LOST` / `MERCHANT_ACCEPTED` / `INSUFFICIENT_EVIDENCE` | Amount stays debited; shown in recon as a `CHARGEBACK` or `DISPUTE` event |

## Rules

- **NEVER miss `respond_by`.** It is a hard clock and Cashfree cannot extend it. Schedule a reminder 24h before and a final-hour escalation.
- Contest by uploading the document directly (`multipart/form-data` to `/documents`). Cashfree does **not** fetch evidence from a URL. Upload over HTTPS; keep each file at or under 20 MB.
- **NEVER put customer PAN, full card numbers or CVV in evidence text or documents.** Redact. The bank needs only the last 4 digits and the transaction reference.
- Dedupe dispute webhooks: delivery is at-least-once, so `DISPUTE_CREATED` may fire twice. Upsert keyed by `dispute_id` is mandatory.
- **NEVER auto-accept above your threshold without operator review.** A low-value threshold can still be exploited by fraudsters.
- Let `preferred_evidence` drive your evidence UI. Networks change reason-code semantics, so do not keep a static table.

## Dispute object

```jsonc
{
    "dispute_id": "1234567",                  // string — the id used in API paths (quoted on the wire; don't parse as int)
    "cf_dispute_id": 422427,                  // Cashfree's numeric id for the dispute
    "dispute_type": "CHARGEBACK",             // enum — see §3
    "dispute_status": "CHARGEBACK_CREATED",   // enum — 35 values, see §4
    "dispute_amount": 500.00,                 // number — may be less than payment_amount for partials
    "dispute_amount_currency": "INR",         // v2025-01-01+; v2023-08-01 omits

    "reason_code": "1401",                    // string — network reason code (Visa/MC/RuPay/UPI)
    "reason_description": "Fraud Transaction",

    "respond_by": "2026-05-18T23:59:59+05:30",// ISO-8601 — SLA hard deadline
    "created_at": "2026-04-18T10:00:00+05:30",
    "updated_at": "2026-04-18T10:00:00+05:30",
    "resolved_at": null,                      // ISO-8601 on terminal status

    "cf_dispute_remarks": null,               // Cashfree/bank-side notes, often populated at UPDATE
    "dispute_action_on": "MERCHANT",          // MERCHANT | CASHFREE — who is expected to act next

    "preferred_evidence": [                   // what the bank wants — each item is a document you upload
        { "document_type": "Delivery/Service Proof", "document_description": "Proof the customer received the goods/services." },
        { "document_type": "Statement of Service",   "document_description": "Account statement / order context." }
    ],

    "dispute_evidence": [                     // what you've already uploaded
        {
            "document_id": 18150,
            "document_name": "disputeSampleFile.pdf",
            "document_type": "DeliveryProof"
        }
    ],

    "order_details": {
        "order_id": "order_42",
        "order_amount": 500.00,
        "order_currency": "INR",
        "cf_payment_id": 789727431,
        "payment_amount": 500.00,
        "payment_currency": "INR"
    },

    "customer_details": {
        "customer_name":  "Jane Doe",
        "customer_phone": "9999999999",
        "customer_email": "jane@example.com"
    }
}
```

## Reason codes

Reason codes come from the card network or UPI ruleset; `reason_description` is the label.

| `reason_code` | `reason_description` | What the bank wants |
|---|---|---|
| `1401` | Fraud Transaction — Card Not Present | KYC of cardholder, 3DS logs, IP/device info, AVS match |
| `4855` | Goods or Services Not Received | Tracking, proof of delivery, signature |
| `4853` | Cardholder Disputes — Quality | Product description vs. delivered, customer communication |
| `4834` | Duplicate Processing | Evidence that each charge was for distinct goods/services |
| `4863` | Cardholder Does Not Recognize | Invoice, customer communication, AVS/3DS trace |
| `RR-001` (UPI) | Customer Claim – Unauthorized Debit | KYC, device logs, order context |
| `RR-005` (UPI) | Credit Not Processed | Refund ARN + bank proof |

## Settlement recon

Dispute movements are DEBIT or CREDIT events in settlement recon:

| Scenario | `event_type` | `sale_type` |
|---|---|---|
| Chargeback debited | `CHARGEBACK` | `DEBIT` |
| Chargeback won (funds returned) | `CHARGEBACK_REVERSAL` | `CREDIT` |
| UPI / in-app dispute debit | `DISPUTE` | `DEBIT` |
| UPI dispute resolved in merchant's favor | `DISPUTE_REVERSAL` | `CREDIT` |

`event_id` in recon carries the same origin ID. The dispute's `order_id` + `cf_payment_id` let you reconcile by the pair. Event types: `settlements.md`.

## Fees

Cashfree typically passes network chargeback / retrieval fees to the merchant:

| Event | Fee appearance | Reversible on win? |
|---|---|---|
| Retrieval request | Usually zero or small | N/A |
| Chargeback raised | Per-incident fee (merchant-specific; ₹250–₹500 typical) | Sometimes; network-dependent |
| Arbitration initiated | ₹2000–₹5000 + network fees | Loser pays |

All fees, including arbitration fees you lose, appear in recon as `OTHER_ADJUSTMENT` DEBIT events tied to the `dispute_id`.

## Disputes and refunds

- Refund during an open `RETRIEVAL` or `DISPUTE`: the dispute usually auto-closes as resolved. Include the `refund_arn` in any follow-up evidence.
- Refund during an open `CHARGEBACK`: the amount is **still debited** by the bank, giving a double-debit that reverses when you accept the chargeback. Avoid refunding once `CHARGEBACK_CREATED` has fired unless you have already accepted.
- Won chargeback: `CHARGEBACK_REVERSAL` credits your next settlement. Do not also refund.
- Customer opens a chargeback after you already refunded (common; the bank does not know the refund is in flight): accept it. The amount is already returned and recon shows a net zero.

## SDK and REST code

Use the SDK methods (`PGFetchDisputeByID`, `PGAcceptDisputeByID`, `PGUploadDisputesDocuments`) or raw REST. Accept is a **PUT**. Other languages follow the same pattern.

### Node.js (raw REST)

```javascript
const H = {
    "x-client-id": process.env.CASHFREE_APP_ID,
    "x-client-secret": process.env.CASHFREE_SECRET_KEY,
    "x-api-version": "2026-01-01",
};

// Fetch
const dispute = await fetch(`https://api.cashfree.com/pg/disputes/${disputeId}`, { headers: H }).then(r => r.json());

// Accept (PUT)
await fetch(`https://api.cashfree.com/pg/disputes/${disputeId}/accept`, { method: "PUT", headers: H });

// Contest = upload a document (multipart/form-data)
const form = new FormData();
form.append("file", fs.createReadStream("delivery_proof.pdf"));
form.append("doc_type", "DeliveryProof");
form.append("note", "Delivered 2026-04-01, AWB123456");
await fetch(`https://api.cashfree.com/pg/disputes/${disputeId}/documents`, { method: "POST", headers: H, body: form });
```

### Python (raw REST)

```python
import os, requests
H = {
    "x-client-id": os.environ["CASHFREE_APP_ID"],
    "x-client-secret": os.environ["CASHFREE_SECRET_KEY"],
    "x-api-version": "2026-01-01",
}
BASE = "https://api.cashfree.com/pg"

def fetch_dispute(did):
    return requests.get(f"{BASE}/disputes/{did}", headers=H, timeout=10).json()

def accept_dispute(did):
    return requests.put(f"{BASE}/disputes/{did}/accept", headers=H, timeout=10).json()

def upload_evidence(did, file_path, doc_type, note=""):
    with open(file_path, "rb") as f:
        return requests.post(
            f"{BASE}/disputes/{did}/documents", headers=H,
            files={"file": f}, data={"doc_type": doc_type, "note": note}, timeout=30,
        ).json()
```

### cURL

```bash
# Fetch
curl "https://api.cashfree.com/pg/disputes/1234567" \
    -H "x-client-id: $CASHFREE_APP_ID" -H "x-client-secret: $CASHFREE_SECRET_KEY" -H "x-api-version: 2026-01-01"

# Accept (PUT)
curl -X PUT "https://api.cashfree.com/pg/disputes/1234567/accept" \
    -H "x-client-id: $CASHFREE_APP_ID" -H "x-client-secret: $CASHFREE_SECRET_KEY" -H "x-api-version: 2026-01-01"

# Contest = upload each evidence document
curl -X POST "https://api.cashfree.com/pg/disputes/1234567/documents" \
    -H "x-client-id: $CASHFREE_APP_ID" -H "x-client-secret: $CASHFREE_SECRET_KEY" -H "x-api-version: 2026-01-01" \
    -F "file=@delivery_proof.pdf" -F "doc_type=DeliveryProof" -F "note=Delivered 2026-04-01"
```

## Sandbox testing

- Sandbox disputes are created **manually by Cashfree support**. There is no customer-side trigger. File a sandbox ticket asking for a simulated dispute on a test order.
- Once raised, exercise webhook → fetch → contest/accept → close end to end with synthetic evidence URLs.
- Use Dashboard → Webhooks → Logs → Batch Resend on the `DISPUTE_CREATED` payload to verify idempotency.

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| `DISPUTE_CREATED` fired but our system didn't register | Webhook not subscribed, or handler non-200 | Subscribe dispute events; webhook fixes in `troubleshooting.md` |
| Contest returned `409 dispute_already_closed` | Status moved to `UNDER_REVIEW` or terminal before your POST | Fetch first, contest only on `CREATED`/`DOCS_RECEIVED`; alert near-real-time on `DISPUTE_CREATED` |
| Evidence upload rejected (`400`) | File > 20 MB or unsupported format | Keep each file ≤ 20 MB; use PDF/JPG/PNG; one doc per `preferred_evidence` item |
| `CHARGEBACK_INSUFFICIENT_EVIDENCE` or lost though we contested | No document for a `preferred_evidence` category | `GET /pg/disputes/{id}` and cover every `preferred_evidence.document_type`, one upload per item |
| Same dispute appears twice | At-least-once delivery, no dedupe | Upsert by `dispute_id` |
| `respond_by` shorter than 30 days | Not a card chargeback; likely `RETRIEVAL` or UPI `DISPUTE` (shorter SLAs) | Handle per `dispute_type` |
| Won but bank statement not credited | `CHARGEBACK_REVERSAL` hits the **next** settlement cycle | Check next cycle's recon; do not double-book |
| Cross-dispute escalation lost by default | Treated `PRE_ARBITRATION_CREATED` as a duplicate of the won chargeback | Treat every `*_CREATED` webhook as a fresh case; new SLA applies |
| `DISPUTE_CLOSED` came without `DISPUTE_UPDATED` | Auto-accept by inaction (`INSUFFICIENT_EVIDENCE`) | You missed the SLA; wire a reminder |
| `respond_by` is in the past on `DISPUTE_CREATED` | Backdated dispute from a retry | Contest immediately. Cashfree usually accepts late submissions within hours of `respond_by` if the delay is its own |

## Links

- [Cashfree Disputes API — Get Dispute](https://www.cashfree.com/docs/api-reference/payments/latest/disputes/get-disputes-by-dispute-id)
- [Cashfree Disputes — Accept / Contest](https://www.cashfree.com/docs/api-reference/payments/latest/disputes)
- [Dispute Webhooks](https://www.cashfree.com/docs/api-reference/payments/latest/disputes/dispute-webhooks)
- [Disputes & Chargebacks help](https://www.cashfree.com/docs/help/end-customer/disputes-and-chargeback)
- Settlement recon event types (`CHARGEBACK`, `DISPUTE`, reversals): `settlements.md`
