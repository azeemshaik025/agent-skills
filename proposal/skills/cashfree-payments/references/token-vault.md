# Token vault

Save and reuse cards with RBI-compliant network tokenization (Visa/Mastercard/RuPay): consent, saved-card list/fetch/delete, paying with `instrument_id`, cryptogram CoF charging, `INSTRUMENT_ACTIVE_WEBHOOK` / `INSTRUMENT_FAILED_WEBHOOK`, errors and troubleshooting.

Use it for saved-card / OneClick / express checkout, listing or deleting a customer's saved instruments (including deletion requests), and card-on-file (CoF) charges with a saved `instrument_id` + cryptogram.

Not token vault:

- Raw PAN storage: **stop immediately**. It has been illegal for Indian merchants since the RBI mandate (effective 2022). Use token vault, never your own DB.
- UPI AutoPay or eMandate: mandate flows, see `subscriptions.md`.
- One-off guest checkout with no save: regular PG flows (`rest-api.md`).
- Non-Indian entity with international cards: RBI tokenization applies to Indian-issued cards. Use other frameworks (PCI token vault, Visa VTS, Mastercard MDES directly).

Legal backdrop: since October 2022 the Reserve Bank of India prohibits merchants and payment aggregators from storing raw card data (PAN, CVV, expiry), except card networks and issuers. Merchants use **network tokens** issued by Visa / Mastercard / RuPay: PAN-less references usable for repeat transactions. You ask Cashfree to tokenize at payment time, Cashfree obtains the network token, and you later reference it by `instrument_id`.

Environments and headers: `refunds.md`. Headers: `x-client-id`, `x-client-secret`, `x-api-version: 2026-01-01`, `Content-Type: application/json`.

## Objects

| Object | Description |
|---|---|
| Instrument | A saved payment method (mainly cards; wallets may appear). Identified by `instrument_id`, owned by a `customer_id`. `instrument_status` is `ACTIVE` / `INACTIVE` on the API (a deleted instrument becomes `INACTIVE`); the webhook reports `ACTIVE` / `FAILED`. |
| Cryptogram | One-time dynamic code tied to a network token. Required for each CoF transaction; the card network generates it when Cashfree asks. Expires in seconds to minutes. |
| Token Requestor ID (TRID) | The network's identifier for Cashfree as tokenizer. Appears in the cryptogram response; rarely needed at the merchant layer. |
| `card_token_details` | Object on `instrument_meta` in API fetch responses: `{ par, expiry_month, expiry_year }` (the PAR and token expiry). In the INSTRUMENT webhooks it is `null`; the PAR arrives as `card_par`. |
| Consent | Customer opt-in to save the instrument, captured at payment time through the `save_instrument` flag. Required by RBI. |

## Endpoints

| Method | Path | Purpose | SDK method |
|---|---|---|---|
| GET | `/pg/customers/{customer_id}/instruments?instrument_type=card` | List saved instruments | `PGCustomerFetchInstruments` |
| GET | `/pg/customers/{customer_id}/instruments/{instrument_id}` | Fetch one | `PGCustomerFetchInstrument` |
| DELETE | `/pg/customers/{customer_id}/instruments/{instrument_id}` | Delete | `PGCustomerDeleteInstrument` |
| GET | `/pg/customers/{customer_id}/instruments/{instrument_id}/cryptogram` | Get one-time cryptogram for a CoF charge | `PGCustomerInstrumentsFetchCryptogram` |
| POST | `/pg/orders/sessions` | Pay with saved instrument: `payment_method.card.instrument_id` (or save: `payment_method.card.save_instrument: true`) | `PGPayOrder` |

Rate limits share the general Get/Pay buckets (about 30–100/min).

Payment-time integration is `POST /pg/orders/sessions` with `payment_method.card.save_instrument: true` (save) or `payment_method.card.instrument_id: "..."` (charge with the saved token).

| Webhook `type` | Meaning |
|---|---|
| `INSTRUMENT_ACTIVE_WEBHOOK` | Network tokenization completed; instrument is usable for CoF |
| `INSTRUMENT_FAILED_WEBHOOK` | Tokenization failed (issuer rejected, network unavailable) |

## Core flow

### 1. Capture consent at the first payment

On the first payment, where the customer enters card details normally, set `save_instrument: true` in the Order Pay call. Drop-in / Checkout UIs expose a "Save this card for future payments" checkbox that drives this flag.

```javascript
// Node.js — S2S, or equivalent via web SDK
const result = await cashfree.PGPayOrder({
    payment_session_id: paymentSessionId,
    payment_method: {
        card: {
            channel: "link",
            card_number: "4111111111111111",
            card_expiry_mm: "12",
            card_expiry_yy: "29",
            card_cvv: "123",
            card_holder_name: "Jane Doe",
            save_instrument: true              // ← consent flag
        }
    }
});
```

Request body:

```json
{
    "payment_session_id": "session_xxx",
    "payment_method": {
        "card": {
            "channel": "link",
            "card_number": "4111111111111111",
            "card_expiry_mm": "12",
            "card_expiry_yy": "29",
            "card_cvv": "123",
            "card_holder_name": "Jane Doe",
            "save_instrument": true
        }
    }
}
```

After the payment succeeds, Cashfree starts **asynchronous** network tokenization. The instrument is **not immediately usable**. Wait for `INSTRUMENT_ACTIVE_WEBHOOK`.

### 2. Handle the INSTRUMENT webhooks

```javascript
if (event.type === "INSTRUMENT_ACTIVE_WEBHOOK") {
    const i = event.data.instrument;
    await db.savedCards.upsert({
        customer_id: i.customer_id,
        instrument_id: i.instrument_id,
        instrument_uid: i.instrument_uid,          // 64-char hash, e.g. "680cd71715...ec42660" — NOT a PAN
        instrument_display: i.instrument_display,   // masked last 4: "XXXXXXXXXXXX6854"
        instrument_type: i.instrument_type,         // "card"
        instrument_status: i.instrument_status,     // webhook: "ACTIVE" | "FAILED"
        card_network: i.instrument_meta?.card_network,  // lowercase: visa | mastercard | rupay | amex | diners
        card_bank_name: i.instrument_meta?.card_bank_name,
        card_type: i.instrument_meta?.card_type,         // webhook short form: credit | debit | prepaid
    });
} else if (event.type === "INSTRUMENT_FAILED_WEBHOOK") {
    const i = event.data.instrument;
    await db.savedCards.markFailed(i.instrument_id);
    // Tell the customer their card couldn't be saved; ask them to re-enter next time.
}
```

Signature: raw body + `x-webhook-timestamp`, HMAC-SHA256, base64, i.e. `Base64(HMAC-SHA256(x-webhook-timestamp + rawBody, CASHFREE_SECRET_KEY))` (`webhooks.md`). Dedupe on `instrument_id + instrument_status`.

`INSTRUMENT_ACTIVE_WEBHOOK` payload:

```json
{
    "data": {
        "instrument": {
            "customer_id": "customer_123",
            "afa_reference": "887316963",
            "instrument_id": "af250dc5-e5e5-4e7d-a7cf-3f446741fa54",
            "instrument_type": "card",
            "instrument_uid": "680cd7171583f9f64b426983d4501d6941b462932ce5f626be78392d5ec42660",
            "instrument_display": "XXXXXXXXXXXX6854",
            "instrument_status": "ACTIVE",
            "added_at": "2022-04-14T10:42:59+05:30",
            "instrument_meta": {
                "card_network": "visa",
                "card_bank_name": "HDFC BANK",
                "card_country": "IN",
                "card_type": "credit",
                "sub_type": "R",
                "card_par": "50012ADWQZJKHCLXLT61QTYD5QNX1",
                "card_token_details": null
            }
        }
    },
    "event_time": "2022-04-14T10:44:14+05:30",
    "type": "INSTRUMENT_ACTIVE_WEBHOOK"
}
```

Webhook vs API object:

- Webhook uses `added_at`; API uses `created_at`.
- `instrument_meta` carries `sub_type` (API: `card_sub_type`) and a top-level `card_par` (the PAR); `card_token_details` is always `null`.
- `card_type` is the **short** form `credit`/`debit`/`prepaid` (API: `credit_card`/`debit_card`/`prepaid_card`).
- `instrument_status` is `ACTIVE`/`FAILED` (API: `ACTIVE`/`INACTIVE`).

`INSTRUMENT_FAILED_WEBHOOK`: same envelope, `instrument_status: "FAILED"`, plus an `error_details` object:

```jsonc
{
    "data": {
        "instrument": { ... "instrument_status": "FAILED" },
        "error_details": {
            "error_code": "NETWORK_ERROR",
            "error_description": "Error while processing the request",
            "error_source": "NETWORK"
        }
    },
    "event_time": "2026-04-19T11:00:00+05:30",
    "type": "INSTRUMENT_FAILED_WEBHOOK"
}
```

### 3. Show saved cards

```
GET /pg/customers/{customer_id}/instruments?instrument_type=card
```

The response is an array of instruments. Render them as selectable cards. NEVER store or display raw PAN; show `instrument_display` (masked) only.

```javascript
const cards = await cashfree.PGCustomerFetchInstruments(customerId, "card");
// cards.data → [{ instrument_id, instrument_display, instrument_meta: { card_network, card_bank_name, ... }, ... }]
```

### 4. Pay with a saved instrument

When the customer picks a saved card, create an order as usual (`POST /pg/orders`), then call Order Pay with the `instrument_id` instead of raw card details. CVV is optional; network policy may require it on first CoF reuse.

```javascript
await cashfree.PGPayOrder({
    payment_session_id: paymentSessionId,
    payment_method: {
        card: {
            channel: "link",
            instrument_id: "54deabb4-ba45-4a60-9e6a-9c016fe7ab10"
            // card_cvv: "123"  // include if your CoF policy requires
        }
    }
});
```

Request body:

```json
{
    "payment_session_id": "session_xxx",
    "payment_method": {
        "card": {
            "channel": "link",
            "instrument_id": "54deabb4-ba45-4a60-9e6a-9c016fe7ab10"
        }
    }
}
```

Optional: `card_cvv` when network policy requires CVV on reuse (common on first reuse of Indian credit cards); `channel: "post"` for Native OTP (see `rest-api.md`, Workflow B).

The rest is the standard PG flow: 3DS where applicable, webhook-driven verification, `GET /pg/orders/{order_id}` to confirm `PAID`.

### 5. Customer-initiated delete

Expose a "remove saved card" action. RBI and good hygiene both require it.

```
DELETE /pg/customers/{customer_id}/instruments/{instrument_id}
```

After deletion the `instrument_id` is unusable. Refunds on **prior** transactions that used it still work: they refund to the underlying card through the network, not the token.

## Direct CoF charge with cryptogram (advanced)

For charging without any checkout interaction (subscription renewals, pre-authorized tolls) where the underlying mandate is in place, fetch a cryptogram and send it to Order Pay.

```
GET /pg/customers/{customer_id}/instruments/{instrument_id}/cryptogram
```

Response:

```json
{
    "instrument_id": "54deabb4-ba45-4a60-9e6a-9c016fe7ab10",
    "token_requestor_id": "5004xxxxxxxx",
    "card_number": "4111XXXXXXXXXXXX",
    "card_expiry_mm": "12",
    "card_expiry_yy": "29",
    "cryptogram": "AgAAAAAAAAAAA...",
    "card_display": "1111"
}
```

Schema:

```jsonc
{
    "instrument_id": "54deabb4-ba45-4a60-9e6a-9c016fe7ab10",
    "token_requestor_id": "50040xxxxxxxxxxxxxxx",  // Cashfree's TRID at the network
    "card_number": "4111XXXXXXXXXXXX",             // the NETWORK TOKEN, not the PAN
    "card_expiry_mm": "12",
    "card_expiry_yy": "29",
    "cryptogram": "AgAAAAAAAAAAA...",              // one-time code; short-lived
    "card_display": "1111"
}
```

Cryptogram rules:

- One-time use. A second charge with the same cryptogram fails with `cryptogram_expired` or `cryptogram_already_used`.
- Short TTL (seconds to minutes). Fetch and pay atomically, and use it immediately.
- NEVER log, cache or persist the `cryptogram`.
- `card_number` here is the **network token** (PAN-less). Treat it with PCI-level hygiene; it is not the raw PAN.

Some flows (for example external subscription engines) pass the cryptogram explicitly in Order Pay:

```json
{
    "payment_session_id": "session_xxx",
    "payment_method": {
        "card": {
            "channel": "link",
            "instrument_id": "...",
            "cryptogram": "AgAAAAAAAAAAA...",
            "token_requestor_id": "50040xxxxxxxxxxxxxxx"
        }
    }
}
```

Most merchants do not need this. Prefer the `instrument_id`-only flow (step 4), which lets Cashfree manage the cryptogram lifecycle, unless you are building a true headless recurring charge outside the subscriptions product.

## Rules

- **NEVER store raw PAN anywhere**: not in your DB, logs, analytics or error reports. Token vault is the only lawful option for Indian merchants.
- NEVER send a card number to the client after the first payment. Use `instrument_id` to reuse a saved card and `instrument_display` for the masked string.
- ALWAYS capture explicit consent. `save_instrument` must reflect a customer action (checkbox tick, explicit "save" button). Pre-ticking the box violates RBI consent rules.
- ALWAYS expose a delete flow and fulfil deletions promptly (RBI and GDPR / DPDP policy). For a deletion request, call DELETE on every instrument for that `customer_id`.
- NEVER cache a cryptogram.
- Tokenization is async. Do not list a card as saved until `INSTRUMENT_ACTIVE_WEBHOOK` arrives.
- Always scope listings by the logged-in customer's id, not a shared id.

## Instrument object

```jsonc
{
    "customer_id": "customer_123",
    "afa_reference": "3128531647",             // cf_payment_id of the save-time transaction
    "instrument_id": "54de41ad34ee-36a0-409e-aec9-bdc9d232add0",
    "instrument_type": "card",
    "instrument_uid": "78c2a3b90265436eceb4c09d8b09c85432ee1bb57512cc24ba998a12cd0180c2",  // 64-char hash — NOT a PAN
    "instrument_display": "XXXXXXXXXXXX1001",  // last 4 digits of the card number
    "instrument_status": "ACTIVE",             // API: ACTIVE | INACTIVE  (a deleted instrument becomes INACTIVE)
    "created_at": "2024-10-10T10:16:18.000+00:00",
    "instrument_meta": {
        "card_network":  "mastercard",         // visa | mastercard | rupay | amex | diners  (lowercase)
        "card_bank_name": "ICICI BANK",
        "card_country":  "IN",
        "card_type":     "credit_card",        // credit_card | debit_card | prepaid_card
        "card_sub_type": "P",                  // R (retail) | P (premium) | C (corporate)
        "card_token_details": {                // object — null in the webhook (PAR arrives as card_par there)
            "par": "5001AJE6CSF757UMKRTKK61PRVYGC",
            "expiry_month": "11",
            "expiry_year": "2027"
        }
    }
}
```

| Surface | Statuses | Notes |
|---|---|---|
| API (`GET .../instruments`, fetch one) | `ACTIVE`, `INACTIVE` | A deleted instrument returns `INACTIVE`. There is no `CREATED`/`DELETED` value. |
| Webhook (`INSTRUMENT_ACTIVE_WEBHOOK` / `INSTRUMENT_FAILED_WEBHOOK`) | `ACTIVE`, `FAILED` | `ACTIVE` = tokenized (usable for CoF); `FAILED` = issuer/network rejected the save |

## SDK code

### Node.js

```javascript
// List saved cards
const { data: cards } = await cashfree.PGCustomerFetchInstruments(customerId, "card");

// Fetch one
const { data: card } = await cashfree.PGCustomerFetchInstrument(customerId, instrumentId);

// Delete
await cashfree.PGCustomerDeleteInstrument(customerId, instrumentId);

// Cryptogram (advanced)
const { data: cryp } = await cashfree.PGCustomerInstrumentsFetchCryptogram(customerId, instrumentId);

// Pay with saved card
await cashfree.PGPayOrder({
    payment_session_id: paymentSessionId,
    payment_method: { card: { channel: "link", instrument_id: instrumentId } },
});
```

### Python (v6+)

```python
cards = cashfree.PGCustomerFetchInstruments(customer_id, "card", None, None)
card  = cashfree.PGCustomerFetchInstrument(customer_id, instrument_id, None, None)
cashfree.PGCustomerDeleteInstrument(customer_id, instrument_id, None, None)
cryp  = cashfree.PGCustomerInstrumentsFetchCryptogram(customer_id, instrument_id, None, None)
```

### Java

```java
Cashfree cashfree = new Cashfree(Cashfree.SANDBOX, "<app_id>", "<secret_key>", null, null, null);
var cards = cashfree.PGCustomerFetchInstruments(customerId, "card", null, null, null);
var card  = cashfree.PGCustomerFetchInstrument(customerId, instrumentId, null, null, null);
cashfree.PGCustomerDeleteInstrument(customerId, instrumentId, null, null, null);
var cryp  = cashfree.PGCustomerInstrumentsFetchCryptogram(customerId, instrumentId, null, null, null);
```

### Go (v6+)

```go
instrumentType := "card"
cards, _, _ := cashfree.PGCustomerFetchInstruments(customerId, &instrumentType, nil, nil, nil)
card,  _, _ := cashfree.PGCustomerFetchInstrument(customerId, instrumentId, nil, nil, nil)
_,     _, _  = cashfree.PGCustomerDeleteInstrument(customerId, instrumentId, nil, nil, nil)
cryp,  _, _ := cashfree.PGCustomerInstrumentsFetchCryptogram(customerId, instrumentId, nil, nil, nil)
```

### Raw REST

```bash
# List
curl "https://api.cashfree.com/pg/customers/customer_123/instruments?instrument_type=card" \
    -H "x-client-id: $APP_ID" -H "x-client-secret: $SECRET_KEY" -H "x-api-version: 2026-01-01"

# Delete
curl -X DELETE "https://api.cashfree.com/pg/customers/customer_123/instruments/54deabb4..." \
    -H "x-client-id: $APP_ID" -H "x-client-secret: $SECRET_KEY" -H "x-api-version: 2026-01-01"

# Cryptogram
curl "https://api.cashfree.com/pg/customers/customer_123/instruments/54deabb4.../cryptogram" \
    -H "x-client-id: $APP_ID" -H "x-client-secret: $SECRET_KEY" -H "x-api-version: 2026-01-01"
```

## Network behaviour

| Network | Tokenization supported | CVV on reuse | Notes |
|---|---|---|---|
| Visa (VTS) | Full | Often required on first reuse | Widest issuer coverage; Visa provides TRID via VTS |
| Mastercard (MDES) | Full | Often required on first reuse | Similar to Visa |
| RuPay (NTS) | Yes, via NPCI | Often required | Tokenization via NPCI; newer than Visa/MC |
| Amex | Limited | Required | Narrower Amex-India support; fall back to the non-saved flow on `INSTRUMENT_FAILED_WEBHOOK` |
| Diners | Limited | Required | Similar to Amex |
| International (foreign-issued) | Not via RBI token vault | N/A | Use vendor-specific tokenization (Stripe, Adyen) for non-Indian cards |

Issuer quirks surface as `INSTRUMENT_FAILED_WEBHOOK`. Listen and fall back.

## Error codes

| HTTP | `code` | Meaning | Fix |
|---|---|---|---|
| 400 | `instrument_id_invalid` | Bad format, wrong `instrument_id`/`customer_id`, or instrument deleted | Use UUIDs returned by Cashfree verbatim; re-fetch list; verify ownership |
| 400 | `instrument_id_expired` | Card expired or token rotated | Re-save (prompt customer to enter card again) |
| 400 | `cvv_required` | Network requires CVV on this charge | Collect CVV via a CVV-only UI (no full card re-entry); include `card_cvv` in Pay |
| 400 | `cryptogram_expired` / `cryptogram_already_used` | TTL exceeded or double-spent | Fetch + pay atomically, no caching |
| 404 | `instrument_not_found` | Wrong id, wrong customer, or deleted | Re-fetch list; verify ownership |
| 409 | `instrument_already_deleted` | Second delete on same id | Idempotent; treat 409 as success |
| 403 | `save_instrument_not_enabled` | Feature disabled on merchant account | Contact Cashfree to enable Token Vault (account-level gate; see `go-live.md`) |
| 502 | `tokenization_service_unavailable` | Network / issuer outage | Retry later; fall back to non-saved flow |

CONFLICT: a repeat or stale DELETE is documented as `404` ("Delete API returns 404: wrong `customer_id`/`instrument_id` or already deleted") in one source and as `409` `instrument_already_deleted` (idempotent, treat as success) in the other. Verify against the live API.

## Other products

- Subscriptions: a mandate (`subscriptions.md`) references a customer's token implicitly through the mandate id, not `instrument_id`. Token vault is the card-only, one-shot-charge flow; subscriptions is the ongoing-mandate flow. Complement, not alternative.
- Refunds: a CoF payment refunds like any other, by `order_id` (`refunds.md`), and returns to the underlying card even if the instrument is later deleted.
- Disputes: a chargeback on a CoF payment looks like any other dispute (`disputes.md`). Keep the `instrument_id` and the `save_instrument` consent log as evidence.
- Settlements: no direct impact; token-vault payments settle like any card payment.

## Sandbox testing

- Pay with test card `4111 1111 1111 1111` and `save_instrument: true`.
- Within seconds, expect an `INSTRUMENT_ACTIVE_WEBHOOK` for the `customer_id`.
- `GET /pg/customers/{customer_id}/instruments?instrument_type=card` should return the instrument.
- Create a fresh order and pay with `instrument_id` to validate the full CoF loop.
- Delete via `DELETE`, then re-list to confirm it is gone.
- For `INSTRUMENT_FAILED_WEBHOOK`, use the card number Cashfree's test data designates for failed tokenization (`testing.md`).
- Sandbox and production instruments do not cross over. Re-save in production.

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| `instrument_status: "FAILED"` on webhook | Issuer declined tokenization (new card, BIN issue, network outage) | Tell the customer to re-enter next time; log the reason |
| Saved-card list empty right after payment, or customer cannot see a card paid for yesterday | Tokenization async, still in flight or failed | Wait for `INSTRUMENT_ACTIVE_WEBHOOK` before exposing; if FAILED, prompt re-save |
| Repeated FAILED for the same customer | Issuer/BIN does not support tokenization | This card cannot be saved; collect it fresh on each transaction |
| CoF payment returns 400 `instrument_id_invalid` | Wrong instrument_id, wrong customer_id, or instrument deleted | Re-fetch list; verify ownership |
| CoF payment returns 400 `cvv_required` | Network requires CVV on this reuse | Collect CVV via a CVV-only UI |
| 3DS triggers on a saved-card charge | Network challenge; normal, especially on first reuse | Handle like a first-time card: same `action: "link"` / `action: "post"` logic |
| Customer claims they never consented | `save_instrument` set implicitly by your UI | Audit consent capture; show an explicit checkbox |
| Delete API returns 404 | Wrong `customer_id`/`instrument_id` or already deleted | Re-fetch list to confirm state (see CONFLICT above) |
| Cryptogram fetched but payment fails `cryptogram_expired` | Cryptogram unused too long | Fetch + pay atomically; do not cache |
| Instrument still shows ACTIVE after delete | Stale cache | Always `GET` the list fresh after a mutation |
| `instrument_display` mask does not match the customer's card | Different card stored under a matching `customer_id` | Scope listings by the logged-in customer's id |
| Card deleted on merchant side but still charged | Stale `instrument_id` | Re-fetch the saved list on every checkout render |
| "We saved PAN anyway, migration path?" | Legal violation | Purge PAN immediately; re-save via token vault on the next customer interaction; disclose per DPDP |

## Links

- [Fetch Cryptogram API](https://www.cashfree.com/docs/api-reference/payments/latest/token-vault/fetch-cryptogram)
- [Token Vault (Card Tokenization) product](https://www.cashfree.com/card-tokenization/)
- [Save Instrument at Payment Time — Order Pay API](https://www.cashfree.com/docs/api-reference/payments/latest/payments/pay)
- [RBI Tokenization Guidelines](https://www.rbi.org.in/Scripts/NotificationUser.aspx?Id=12211)
- Webhook gotchas: `troubleshooting.md`
