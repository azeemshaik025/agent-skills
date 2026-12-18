# Payment modes

Check which payment modes are enabled on a merchant account, the method categories, and restricting methods per order.

## Fetch eligible payment methods

This API is the only source of truth for which methods are activated on a merchant account. Do NOT guess from the dashboard or list features.

Run it when:
- The user asks "what payment modes are enabled?"
- You have `CASHFREE_APP_ID` / `CASHFREE_SECRET_KEY` at hand (codebase, `.env`, or the user's message) and are designing an integration that depends on what is enabled.
- An App ID shared during the integration-start step (`references/getting-started.md`, "Before you start") counts as at hand, but you still need the Secret Key. **NEVER** call this API with a guessed, invented, or placeholder secret (no `<secret>`, no `test`, no reusing the App ID as the secret). If the Secret Key is not available, skip the API and use the dashboard path below.

Do NOT block the conversation to ask for credentials just for this check. If keys are not available, assume the standard methods (cards / UPI / netbanking) and verify once keys exist.

```bash
curl --request POST \
  --url https://sandbox.cashfree.com/pg/eligibility/payment_methods \
  --header 'Content-Type: application/json' \
  --header 'x-api-version: 2026-01-01' \
  --header 'x-client-id: <api-key>' \
  --header 'x-client-secret: <api-key>' \
  --data '
{
  "queries": {
    "amount": 100
  }
}
'
```

For production, replace the host with `https://api.cashfree.com`. Path, headers and body are identical.

### Response

The response is a top-level JSON array (no `{ "entity": ..., "data": [...] }` wrapper):

```json
[
  {
    "eligibility": true,
    "entity_type": "payment_methods",
    "entity_value": "upi"
  },
  {
    "eligibility": true,
    "entity_type": "payment_methods",
    "entity_value": "netbanking",
    "entity_details": {
      "payment_method_details": [
        { "nick": "hdfc_bank", "display": "HDFC Bank", "eligibility": true, "code": 3021 },
        { "nick": "sbi", "display": "State Bank of India", "eligibility": true, "code": 3044 }
      ]
    }
  },
  {
    "eligibility": false,
    "entity_type": "payment_methods",
    "entity_value": "paylater"
  }
]
```

`eligibility: true|false` says whether the method is enabled for the supplied `amount`. Iterate the response array and keep elements where `eligibility === true`. Where present, `entity_details.payment_method_details[]` lists sub-options (e.g. banks for `netbanking`), each with `nick`, `display`, `eligibility`, and `code`. There is no `entity_details.display_name` field.

### Variants

- Per-order eligibility (after creating an order): pass an `order_id` in the body's `filters` to scope the result to that order's amount/currency/customer.
- Card BIN eligibility: use `queries.payment_methods = "card"` with `filters.card_bin` to check whether a BIN is supported and which schemes/networks apply.
- PayLater / Cardless EMI offers: need `customer_details.customer_phone` in the order/filters payload, since eligibility is phone-number-driven.

Endpoint reference: https://www.cashfree.com/docs/api-reference/payments/latest/eligibility/get-eligible-payment-methods

## Payment method categories

Six groups. These are the `entity_value` strings the API returns.

1. Cards (`card`): Indian and international credit/debit cards plus Apple Pay. Visa, Mastercard, Rupay, American Express, Diners.
2. UPI (`upi`): Intent, QR, and Collect flows. Flash UPI SDK for in-app payments. Recurring mandates supported. UPI Collect for P2M is being deprecated per NPCI guidelines.
3. Netbanking (`netbanking`): available by default. 70+ banks. Each bank has a bank code (e.g. HDFC = `3021`/`HDFCR`, SBI = `3044`/`SBINR`).
4. Bank transfers / challans (`banktransfer`): IMPS, NEFT, RTGS via Virtual Bank Accounts. Default TTL is 5 days. Customer-specific fixed VBAs available.
5. Wallets (`app`): FreeCharge, PayPal, MobiKwik, Ola Money, Airtel Money, Amazon Pay, PhonePe. Most activate automatically. PayPal needs self-activation.
6. Paylaters and cardless EMIs (`paylater`, `cardlessemi`, `emi`): credit card EMI (HDFC, Axis, ICICI, Kotak, BOB, Standard Chartered, RBL, AU, Yes Bank, HSBC, Amex), debit card EMI (HDFC only).

## Dashboard alternative

Without API keys, point the user to Merchant Dashboard → Settings > Payment Gateway > Payment Methods to view enabled modes and request activation. Prefer the API when credentials are available.

## Restrict payment methods per order

Pass `payment_methods_filters` in the Create Order API:

```json
{
  "payment_methods_filters": {
    "methods": {
      "action": "ALLOW",
      "values": ["credit_card", "debit_card", "prepaid_card", "credit_card_emi", "debit_card_emi"]
    },
    "filters": {
      "card_schemes": { "action": "ALLOW", "values": ["VISA"] },
      "card_issuing_bank": { "action": "ALLOW", "values": ["AXIS"] },
      "card_bins": { "action": "ALLOW", "values": ["451457"] },
      "card_suffix": { "action": "ALLOW", "values": ["1936"] },
      "card_emi_tenure": { "action": "ALLOW", "values": [3] }
    }
  }
}
```

Rules:
- `action` must always be `ALLOW`.
- Card schemes must be uppercase (`VISA`, `RUPAY`, `MASTERCARD`, `DINERS`, `AMEX`).
- EMI filters apply only when `credit_card_emi` or `debit_card_emi` is in `methods`.
- `card_emi_tenure` range: 3 to 36 months.
- If `payment_methods_filters` is omitted, all enabled methods are shown.

## Troubleshooting

- "Payment mode not enabled for merchant": the method is not activated. Re-run the eligibility curl. The entry's `eligibility` will be `false`. Activate via Settings > Payment Gateway > Payment Methods in the Merchant Dashboard.
- Netbanking in sandbox: use bank code `3333`.
- 401 / "authentication failed" on the eligibility call: `x-client-id` / `x-client-secret` do not match the host. Sandbox keys work only against `sandbox.cashfree.com`. Production keys work only against `api.cashfree.com`.

## Documentation

- Get Eligible Payment Methods API: https://www.cashfree.com/docs/api-reference/payments/latest/eligibility/get-eligible-payment-methods
- Payment Methods Overview: https://www.cashfree.com/docs/payments/manage/payment-methods/overview
- Payment Method Eligibility: https://www.cashfree.com/docs/payments/manage/payment-method-eligibility
- Cards: https://www.cashfree.com/docs/payments/manage/payment-methods/credit-and-debit-cards/overview
- UPI: https://www.cashfree.com/docs/payments/manage/payment-methods/upi
- Netbanking: https://www.cashfree.com/docs/payments/manage/payment-methods/netbanking
- Wallets: https://www.cashfree.com/docs/payments/manage/payment-methods/wallets
- Bank Transfers: https://www.cashfree.com/docs/payments/manage/payment-methods/bank-transfers
- Paylaters & Cardless EMIs: https://www.cashfree.com/docs/payments/manage/payment-methods/paylaters-and-cardless-emis
