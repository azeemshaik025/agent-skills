# Offers

Instant discounts, cashback, bank/BIN offers and no-cost EMI: create offers by API, attach them at payment, verify redemption in the webhook, payment-method filters, errors.

Base URLs and auth are in `getting-started.md`; offers use the same PG headers (`x-client-id`, `x-client-secret`, `x-api-version: 2026-01-01`).

Offers are for discounts Cashfree applies at the payment step, so bank/card validation happens on Cashfree's side. A merchant-side cart discount or coupon code is just a smaller `order_amount`: validate it in your own cart logic and create the order for the lower amount. Price-level promotions (flash sale, SKU discount) belong in your catalogue; Offers only condition on payment-method attributes. EMI plans in general (not no-cost) are in `rest-api.md` (Card EMI / Cardless EMI); EMI availability is independent of offers.

## Objects

| Object | Description |
|---|---|
| Offer | Campaign with title, validity window, discount/cashback rules and eligibility filters. Identified by `offer_id` (Cashfree) and `offer_code` (merchant-provided, customer-visible). |
| Offer type | `DISCOUNT`, `CASHBACK`, `DISCOUNT_AND_CASHBACK`, or `NO_COST_EMI`. |
| Validation | Conditions for the offer to apply: minimum order amount, cap, and a payment-method filter (bank, network, EMI tenure, etc.). |
| Applied offer | The offer that ran on a payment. Appears in `PAYMENT_SUCCESS_WEBHOOK` under `data.payment.payment_offers`. |

## Endpoints

| Method | Path | Purpose |
|---|---|---|
| POST | `/pg/offers` | Create a new offer (`PGCreateOffer`) |
| GET | `/pg/offers/{offer_id}` | Fetch one (`PGFetchOffer`); source of truth for offer state |
| POST | `/pg/eligibility/offers` | Offers eligible for a given order/amount (order amount + payment context in the body) |
| POST | `/pg/orders/sessions` | Pay with offer: include `offer_id` (Order Pay) |
| Webhook | `PAYMENT_SUCCESS_WEBHOOK` | Applied offer in `data.payment.payment_offers[]` |

There is no "list all offers" endpoint and no `PGFetchOffers()` SDK method (`PGFetchOffers`). Track the `offer_id`s you create, fetch by id, or use the eligibility endpoint. Offer statuses (`offer_status`): `active`, `expired`, `inactive`. Default on creation: `active`.

## Create an offer

```
POST /pg/offers
```

```json
{
    "offer_meta": {
        "offer_title": "Flat 10% off on HDFC Credit Cards",
        "offer_description": "10% instant discount up to ₹500 on HDFC credit cards. Min order ₹1500.",
        "offer_code": "HDFC10APR",
        "offer_start_time": "2026-04-20T00:00:00+05:30",
        "offer_end_time":   "2026-04-30T23:59:59+05:30"
    },
    "offer_tnc": {
        "offer_tnc_type": "text",
        "offer_tnc_value": "Offer valid only on HDFC credit cards. Max discount ₹500 per transaction."
    },
    "offer_details": {
        "offer_type": "DISCOUNT",
        "discount_details": {
            "discount_type": "percentage",
            "discount_value": 10,
            "max_discount_amount": 500
        }
    },
    "offer_validations": {
        "min_amount": 1500,
        "max_allowed": 1000,
        "payment_method": {
            "card": {
                "type": ["cc"],
                "bank_name": "hdfc bank",
                "scheme_name": ["visa"]
            }
        }
    }
}
```

Schema with constraints:

```jsonc
{
    "offer_meta": {
        "offer_title":        "...",           // 3–50 chars
        "offer_description":  "...",           // 3–100 chars
        "offer_code":         "...",           // 1–45 chars, unique per merchant
        "offer_start_time":   "ISO-8601",      // must be future
        "offer_end_time":     "ISO-8601"
    },
    "offer_tnc": {
        "offer_tnc_type":  "text" | "link",
        "offer_tnc_value": "..."               // 3–100 chars
    },
    "offer_details": {
        "offer_type": "DISCOUNT" | "CASHBACK" | "DISCOUNT_AND_CASHBACK" | "NO_COST_EMI",
        "discount_details": {                  // required for DISCOUNT + DISCOUNT_AND_CASHBACK
            "discount_type": "flat" | "percentage",
            "discount_value": 10,
            "max_discount_amount": 500
        },
        "cashback_details": {                  // required for CASHBACK + DISCOUNT_AND_CASHBACK
            "cashback_type": "flat" | "percentage",
            "cashback_value": 5,
            "max_cashback_amount": 250
        }
    },
    "offer_validations": {
        "min_amount":  1500,                   // order_amount threshold
        "max_allowed": 1000,                   // lifetime redemptions cap (some tiers)
        "payment_method": { /* see §3 */ }
    }
}
```

Required:

- `offer_meta.offer_title` (3–50 chars), `offer_description` (3–100), `offer_code` (1–45, unique), `offer_start_time`, `offer_end_time` (ISO-8601).
- `offer_tnc.offer_tnc_type` (`text` or `link`) + `offer_tnc_value` (≤ 100 chars; a link to the full T&Cs if `link`).
- `offer_details.offer_type` and the matching `discount_details` / `cashback_details`.
- `offer_validations.max_allowed` and `payment_method` (exactly one filter; `{"all":{}}` matches everything). `min_amount` is optional.

CONFLICT: `max_allowed` is described as a per-transaction cap in one place and as a lifetime redemptions cap (some tiers) in another. The error `offer_usage_cap_reached` says "Lifetime `max_allowed` hit". Confirm with Cashfree before relying on either meaning.

The response returns the `offer_id` (UUID). Store it; you reference it at checkout.

```json
{
    "offer_id": "b1c2d3e4-5678-90ab-cdef-1234567890ab",
    "offer_status": "active",
    "offer_meta": { ... },
    "offer_tnc": { ... },
    "offer_details": { ... },
    "offer_validations": { ... }
}
```

Offer type rules:

- `DISCOUNT`, `discount_type: "flat"` with `discount_value: 100`: flat ₹100 off. `discount_type: "percentage"` with `discount_value: 10`, `max_discount_amount: 500`: 10% off, capped at ₹500.
- `CASHBACK`: same shape as discount, but shows as a bank-issued cashback on the customer's statement, not a discount on the transaction. Settlement is unaffected; the merchant pays the cashback as an offer fee to Cashfree, who pays the issuer.
- `DISCOUNT_AND_CASHBACK`: include both `discount_details` and `cashback_details`. Both apply at payment.
- `NO_COST_EMI`: skip `discount_details` / `cashback_details`. Only `offer_validations.payment_method.emi` + `tenures` matters. Cashfree covers the interest differential.

## `offer_validations.payment_method` variants

Use exactly one. Only one `payment_method` object per offer; to cover two distinct methods, create two offers.

Card:

```json
"card": {
    "type": ["cc", "dc"],                       // ARRAY — values: cc | dc | prepaid
    "bank_name": "hdfc bank",                   // bank display name, e.g. "hdfc bank", "icici bank", "axis bank"
    "scheme_name": ["visa", "mastercard"]       // ARRAY — values: visa | mastercard | rupay | amex | diners
}
```

`type`, `bank_name` and `scheme_name` are all required for a `card` filter. `card.type` and `card.scheme_name` are arrays.

Netbanking:

```json
"netbanking": { "bank_name": "hdfc" }
```

UPI (applies to any UPI payment):

```json
"upi": {}        // applies to any UPI payment
```

Wallet (the filter key is `app`, not `wallet`):

```json
"app": { "provider": "paytm" | "phonepe" | "amazon" | "freecharge" | "mobikwik" | "airtel" | "ola" | "jio" }
```

Paylater:

```json
"paylater": { "provider": "lazypay" | "simpl" | "flexipay" | "zestmoney" | "olapostpaid" | "freechargepaylater" | "kotak" }
```

EMI (the `NO_COST_EMI` anchor; `type`, `issuer` and `tenures` are all required):

```json
"emi": {
    "type": "credit_card_emi" | "debit_card_emi" | "cardless_emi",
    "issuer": "hdfc bank" | "icici bank" | "axis bank" | ...,
    "tenures": [3, 6, 9, 12, 18, 24]
}
```

Universal:

```json
"all": {}       // matches every payment method
```

## Find offers for the customer

Show each offer's `offer_title` / `offer_description` and let the customer apply one, or auto-pick the best.

1. Read the offers you created with `GET /pg/offers/{offer_id}` (the source of truth).
2. For offers eligible for one order, call `POST /pg/eligibility/offers`; it returns the offers that apply, ready to render.

## Attach the offer at payment

Pass `offer_id` in the Order Pay call (S2S) or to the web/mobile SDK when invoking checkout. Attach it at the EMI checkout step, not only at offer selection.

```json
// POST /pg/orders/sessions (S2S)
{
    "payment_session_id": "session_xxx",
    "payment_method": { "card": { "channel": "link", "card_number": "...", ... } },
    "offer_id": "b1c2d3e4-5678-90ab-cdef-1234567890ab"
}
```

```json
{
    "payment_session_id": "session_xxx",
    "payment_method": { "card": { "channel": "link", "card_number": "...", ... } },
    "offer_id": "b1c2d3e4-5678-90ab-cdef-1234567890ab"
}
```

Web SDK (cashfree.js v3):

```javascript
await cashfree.pay({
    paymentSessionId: paymentSessionId,
    paymentMethod: cardComponent,
    offerID: "b1c2d3e4-5678-90ab-cdef-1234567890ab",   // note the capital "ID"
});
```

Mobile SDKs: pass `offerId` on the payment payload. The field name varies by SDK; see `mobile.md`.

If the offer's `payment_method` filter doesn't match the card the customer used (an Axis card with an HDFC offer), Cashfree rejects the transaction with an offer-ineligibility error at the payment step. It does not fall back to a non-discount payment.

## Verify the offer applied

`data.payment.payment_offers[]` on `PAYMENT_SUCCESS_WEBHOOK` lists the offers that ran:

```json
"payment_offers": [
    {
        "offer_id": "b1c2d3e4-5678-90ab-cdef-1234567890ab",
        "offer_type": "DISCOUNT",
        "offer_meta": { "offer_title": "Flat 10% off on HDFC Credit Cards", "offer_code": "HDFC10APR" },
        "offer_redemption": {
            "redemption_status": "SUCCESS",
            "discount_amount": 150.00
        }
    }
]
```

Full array schema:

```jsonc
[
    {
        "offer_id": "b1c2d3e4-5678-90ab-cdef-1234567890ab",
        "offer_type": "DISCOUNT",                      // DISCOUNT | CASHBACK | DISCOUNT_AND_CASHBACK | NO_COST_EMI
        "offer_meta": {
            "offer_title": "Flat 10% off on HDFC CC",
            "offer_code":  "HDFC10APR"
        },
        "offer_redemption": {
            "redemption_status": "SUCCESS",            // SUCCESS | FAILED | PENDING
            "discount_amount":   50.00,                // present for DISCOUNT / DISCOUNT_AND_CASHBACK
            "cashback_amount":   10.00,                // present for CASHBACK / DISCOUNT_AND_CASHBACK
            "offer_ineligibility_reason": null         // populated on FAILED
        }
    }
]
```

- **`redemption_status: "SUCCESS"`**: the offer applied; settlement nets `order_amount − discount_amount`.
- `FAILED`: the offer did not apply despite being attached. The customer paid the full amount. Show the reason from `offer_ineligibility_reason` in your UI. (The quick-diagnostic text calls this `offer_applied: FAILED` in the webhook.)
- `PENDING`: not yet resolved.
- Missing entirely: no offer was attached to this payment.

**NEVER** fulfill as if an offer applied, or credit cashback, until the webhook shows `redemption_status: "SUCCESS"`.

Common `offer_ineligibility_reason` values on `FAILED`:

| Reason | Meaning |
|---|---|
| `bank_mismatch` | Card not from the required bank |
| `scheme_mismatch` | Network differs (Visa offer, RuPay card) |
| `amount_below_minimum` | `order_amount < offer_validations.min_amount` |
| `tenure_not_supported` | EMI tenure picked is not in the offer's `tenures` |
| `offer_expired` | Campaign expired between create and payment |
| `offer_usage_cap_reached` | Account-level or per-customer cap hit |

## No-cost EMI

No-cost EMI is not a separate payment method. It combines:

1. A card-EMI or cardless-EMI payment method chosen by the customer (see `rest-api.md`, Card EMI / Cardless EMI).
2. A Cashfree offer with `offer_type: "NO_COST_EMI"` that covers the interest.

Create the offer:

```json
{
    "offer_meta": {
        "offer_title": "No-Cost EMI on 3/6-month tenures",
        "offer_description": "No-Cost EMI available on HDFC, ICICI, Axis cards for 3 & 6 month tenures.",
        "offer_code": "NOCOSTAPR",
        "offer_start_time": "2026-04-20T00:00:00+05:30",
        "offer_end_time":   "2026-04-30T23:59:59+05:30"
    },
    "offer_tnc": { "offer_tnc_type": "text", "offer_tnc_value": "Applicable on orders ≥ ₹3000." },
    "offer_details": { "offer_type": "NO_COST_EMI" },
    "offer_validations": {
        "min_amount": 3000,
        "max_allowed": 5000,
        "payment_method": {
            "emi": {
                "type": "credit_card_emi",
                "issuer": "hdfc bank",
                "tenures": [3, 6]
            }
        }
    }
}
```

At the EMI step of checkout, attach the `offer_id`. The customer pays `order_amount / tenure` per month, Cashfree retains the full `order_amount` from settlement, and the interest subsidy is deducted from the merchant. The merchant's cost (typically 13-16% p.a. for card EMI) appears as an adjustment in settlement recon with a descriptive reason.

On the EMI options screen, show no-cost tenures prominently and tenures with interest separately, or customers blame you later for being charged interest:

- "3 months: ₹3333/month (No-cost EMI — no interest)"
- "9 months: ₹1200/month (Interest 13% p.a. — total ₹10,800)"

Typical no-cost tenures by issuer. Availability varies by merchant category; confirm with Cashfree support before advertising.

| Issuer | Typical no-cost tenures supported | Notes |
|---|---|---|
| HDFC | 3, 6 months | 9/12/18/24 also available with interest |
| ICICI | 3, 6 months | — |
| Axis | 3, 6 months | — |
| Kotak | 3, 6 months | — |
| SBI | 3, 6 months | — |
| RBL | 3, 6 months | — |
| HSBC | 3, 6 months | Limited merchants |
| StanChart | 3, 6 months | Limited merchants |
| Amex | Rare | Often not offered |
| Bajaj Finserv (cardless) | 3, 6, 9 | Separate cardless EMI offer type |
| ZestMoney / Flexmoney (cardless) | 3, 6, 9, 12 | Cardless-EMI offer type |

## Stacking

- One offer per payment. Passing multiple `offer_id`s fails with `multiple_offers_not_allowed` unless the account has stacking enabled (ask Cashfree).
- A merchant offer and a bank-native offer (e.g. HDFC SmartBuy) may both show. They stack at the bank's discretion; Cashfree tracks only the merchant offer.
- With Easy Split: the discount applies to `order_amount` before splits compute. Use percentage vendor splits where offers are in play, or specify `refund_splits` on a later refund. See `easy-split.md`.
- With subscriptions: first-charge offers work; later recurring charges don't inherit the offer by default. Create per-cycle offers or use campaign automation. See `subscriptions.md`.

## SDK usage

The SDKs expose `PGCreateOffer` / `PGFetchOffer` (no `PGFetchOffers` list method); otherwise use raw REST.

Node.js:

```javascript
import { Cashfree, CFEnvironment } from "cashfree-pg";
const cashfree = new Cashfree(CFEnvironment.SANDBOX, process.env.CASHFREE_APP_ID, process.env.CASHFREE_SECRET_KEY);

const res = await cashfree.PGCreateOffer({
    offer_meta: { ... },
    offer_tnc:  { ... },
    offer_details: { offer_type: "DISCOUNT", discount_details: { discount_type: "percentage", discount_value: 10, max_discount_amount: 500 } },
    offer_validations: { max_allowed: 1000, payment_method: { card: { type: ["cc"], bank_name: "hdfc bank", scheme_name: ["visa"] } } },
});

const offer = await cashfree.PGFetchOffer(offerId);
```

Python (v6+):

```python
from cashfree_pg.api_client import Cashfree
from cashfree_pg.models.create_offer_request import CreateOfferRequest

cashfree = Cashfree(
    XEnvironment=Cashfree.SANDBOX,
    XClientId=os.environ["CASHFREE_APP_ID"],
    XClientSecret=os.environ["CASHFREE_SECRET_KEY"],
)

res = cashfree.PGCreateOffer(CreateOfferRequest(...), None, None)
offer = cashfree.PGFetchOffer(offer_id, None, None)
```

Raw REST (any language):

```bash
curl -X POST "https://api.cashfree.com/pg/offers" \
    -H "x-client-id: $APP_ID" -H "x-client-secret: $SECRET_KEY" \
    -H "x-api-version: 2026-01-01" -H "Content-Type: application/json" \
    -d @offer.json
```

## Rules

- **NEVER** expose `offer_id` to a customer who hasn't been authenticated. Someone could enumerate offers to find better discounts meant for another segment.
- Validate on the server that the `offer_id` a client sent is in the eligible set for that customer (logged-in status, segment, past orders). Cashfree validates only payment-method eligibility; business eligibility is yours.
- **NEVER** compute the discount yourself and send a pre-discounted `order_amount`. Let Cashfree apply the offer so the discount shows in settlement recon as a tracked line item and on the customer's statement as an explicit bank offer.
- Wait for `redemption_status: "SUCCESS"` before treating the customer as having earned cashback (`CASHBACK` offers).

## Error codes

| HTTP | `code` | Meaning | Fix |
|---|---|---|---|
| 400 | `offer_meta_invalid` | Title/description too long/short | Stay within 3–50 / 3–100 chars |
| 400 | `offer_start_time_invalid` | Past time or > end | Use future ISO-8601 (`offer_start_time` in the past is rejected) |
| 400 | `offer_code_invalid` | Special chars / too long | Use `[A-Z0-9_-]`, ≤ 45 chars |
| 409 | `offer_code_already_exists` | Duplicate code | Make `offer_code` unique per campaign; version suffix (`HDFC10_V2`) |
| 400 | `discount_type_invalid` | Missing for DISCOUNT offer | Include `discount_details` |
| 400 | `payment_method_missing` | `offer_validations.payment_method` absent | Add one (use `"all": {}` for universal) |
| 400 | `multiple_offers_not_allowed` | Stacking without flag | Attach one offer; ask Cashfree to enable stacking |
| 400 | `offer_not_active` | Offer expired / inactive at payment time | Check `offer_status` before attach |
| 404 | `offer_not_found` | Wrong `offer_id` | Use id from create response |
| 400 | `offer_usage_cap_reached` | Lifetime `max_allowed` hit | Raise cap via PATCH or end campaign |

## Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| Offer created but never applies | `payment_method` filter mismatch | Verify the customer's card BIN/bank vs the filter |
| Customer picks a no-cost EMI tenure but is charged interest | Offer not attached at payment | Attach `offer_id` at the EMI checkout step, not just at offer selection |
| Discount missing from settlement | Offer attached but webhook showed `FAILED` | Refund the expected discount as goodwill; investigate eligibility; tighten the UI to show only eligible offers |
| Offer state stale vs Dashboard, or API-created offer missing in Dashboard | Merchant view cache / view permission | `GET /pg/offers/{id}` is the source of truth; refresh Dashboard |
| Multiple offers apply, or two look like they stack but only one applied | Passing multiple `offer_id`s; stacking not enabled | One offer per payment unless stackable (confirm with Cashfree); otherwise make one a merchant-only cart discount |
| No-cost EMI shows interest on customer statement | Bank charges interest upfront; Cashfree settles the reversal next cycle | Normal; disclose to the customer by email |
| Discount visible in API but not on customer receipt | Receipt rendered by merchant | Include `payment_offers` data in your own receipt email |
| Cashback not credited to customer card | Bank's own cashback cycle (T+30) | Normal; state the expected credit timeline in the T&Cs |
| Need offers eligible for an order | No list-all endpoint | `POST /pg/eligibility/offers`, or track `offer_id`s and `GET /pg/offers/{id}` |
| Customer says offer code `HDFC10APR` didn't work | Code entered at merchant checkout but `offer_id` not attached at Cashfree | Pass `offer_id` to `cashfree.pay()` / Order Pay |

## Testing in sandbox

- Create a sandbox offer with `offer_code: "TEST10"`, `offer_type: "DISCOUNT"`, percentage 10%, min_amount ₹100.
- Create a sandbox order for ₹500 and attach the `offer_id`.
- Pay with a matching sandbox card; verify `PAYMENT_SUCCESS_WEBHOOK.data.payment.payment_offers[0].offer_redemption.discount_amount = 50`.
- Attach the same offer to a non-matching payment method; confirm rejection.
- For no-cost EMI: ensure the sandbox account has EMI enabled and use a test card with EMI support.

## Links

- [Create Offer API](https://www.cashfree.com/docs/api-reference/payments/latest/offers/create)
- [EMI & Paylater methods](https://www.cashfree.com/docs/api-reference/payments/latest/payments/pay)
- [Affordability / EMI product](https://docs.cashfree.com/docs/affordability-emi)
- Related: `webhooks.md` (`payment_offers` payload), `settlements.md` (offer discounts appear as `event_details` adjustments), `troubleshooting.md`
