# Cashfree BBPS COU reference

Bill fetch and bill payment through Cashfree's BBPS COU (CentralOU) service: endpoints, schemas, flows, polling, errors, tickets, wallet, biller logos and webhooks. The merchant acts as an Agent Institution and pays bills for customers across BBPS-registered billers (electricity, gas, water, broadband, insurance, DTH and so on).

For collecting money into the merchant's account use `../../cashfree-payments/references/auto-collect.md` or `../../cashfree-payments/SKILL.md`. For paying vendors or beneficiaries use `../../cashfree-payouts/SKILL.md`.

## Mental model

BBPS COU is an async two-phase protocol:

1. Initiate a bill fetch or bill payment. You get a `ref_id` / `transaction_ref_id` immediately with HTTP 202 and status `ACCEPTED`.
2. Poll the matching status endpoint with that ID until the status moves from `PROCESSING` to a terminal state (`SUCCESS`, `FAILED`, etc.).

Synchronous responses are opt-in: a merchant can ask Cashfree to enable them for bill fetch and bill payment. The initiate call then waits briefly for the final result. If it is ready in time, the call returns HTTP 200 with the result in `data.result` and no polling is needed. Otherwise it returns the usual HTTP 202 and you poll. Always handle both 200 and 202, because a slow biller still returns 202. Set the HTTP client timeout for both initiate calls to at least 30 seconds.

## Environments, auth and sandbox

| Environment | Base URL |
|---|---|
| Sandbox | `https://sandbox.cashfree.com/bbps/cou` |
| Production | `https://api.cashfree.com/bbps/cou` |

Every call needs these headers:

```http
x-client-id: <your-client-id>
x-client-secret: <your-client-secret>
x-api-version: 2025-01-01
```

Credentials are issued per Agent Institution and are in the [Merchant Dashboard](https://merchant.cashfree.com/verificationsuite/developers/api-keys) for sandbox and production.

Sandbox agent IDs and device block values (only three initiating channels are supported):

| Initiating channel | Channel code | Sandbox agent ID |
|---|---|---|
| Internet Banking (Post-login) | `INTB` | `CH01CH02INB516193127` |
| Mobile Banking (Post-login) | `MOBB` | `CH01CH02MBBPAL001085` |

CONFLICT: the sentence says three initiating channels are supported (`MOBB`, `INTB`, `AGT`, as listed under bill fetch) but only `INTB` and `MOBB` have sandbox agent IDs. No sandbox agent ID for `AGT` is given.

INTB device block (bill fetch `agent_device_info` / bill payment `agent.device.tag`):

```
init_channel / INITIATING_CHANNEL: INTB
ip / IP:  124.170.23.24
mac / MAC: 01-23-45-67-89-ab
```

MOBB device block:

```
init_channel / INITIATING_CHANNEL: MOBB
ip / IP:   124.170.23.24
imei / IMEI: 123456789012345
os / OS:   IOS
app / APP:  AGENTAPP
```

For bill fetch, pass these as named fields under `agent_device_info`. For bill payment, pass them as name-value pairs in the `agent.device.tag` array.

Sandbox auto bill simulator (Loan Repayment): use biller `SWAR00027NAT2J` and pass `CF_AUTO_GENERATE` as the value of any `input_params` entry. The system auto-generates a bill and returns a `ref_id` you can poll immediately.

## Endpoints

| Method | Path | HTTP Status | Notes |
|---|---|---|---|
| GET | `/v1/billers/categories` | 200 | No request body |
| POST | `/v1/billers/info` | 200 | Filter by biller_id, category |
| GET | `/v1/billers/{biller_id}/logo` | 200 | Returns the logo URL; 404 if the biller has no logo. 20 requests per 60 seconds |
| POST | `/v1/billers/request/bill-fetch` | **202** / 200 | Async, returns ref_id; skip for DIRECT_PAY billers. 200 only with synchronous responses enabled |
| POST | `/v1/billers/response/bill-fetch` | 200 | Poll with ref_id |
| POST | `/v1/billers/request/bill-payment` | **202** / 200 | Async, returns transaction_ref_id. 200 only with synchronous responses enabled |
| POST | `/v1/billers/response/bill-payment` | 200 | Poll with bill_fetch_ref_id + transaction_ref_id |
| POST | `/v1/billers/request/ticket` | **202** | Async, returns ref_id |
| POST | `/v1/billers/response/ticket-status` | 200 | Poll with ref_id |
| GET | `/agent/{agentId}/wallet/balance` | 200 | Returns current balance in INR |
| POST | `/agent/{agentId}/wallet/ledger` | 200 | Paginated ledger; all body fields optional |

## End-to-end flow

```
1. GET  /v1/billers/categories              → list of category labels (optional discovery)
2. POST /v1/billers/info                    → biller details, input params, payment modes, flow config
3. POST /v1/billers/request/bill-fetch      → 202 ACCEPTED, ref_id + flow returned
                                               (or 200 OK with data.result if synchronous responses are enabled)
                                               (skip for DIRECT_PAY billers — go straight to step 5a)
4. POST /v1/billers/response/bill-fetch     → poll with ref_id until terminal message (skip if step 3 returned 200)

[PG payment layer — happens before bill payment]
5a. POST /pg/orders (Cashfree PG)           → create order with bbps block (bill_fetch_ref_id, biller_id, agent_id)
5b. Customer completes payment via Cashfree PG (Checkout / SDK)

6. POST /v1/billers/request/bill-payment    → 202 ACCEPTED, transaction_ref_id returned
                                               (or 200 OK with data.result if synchronous responses are enabled)
7. POST /v1/billers/response/bill-payment   → poll with bill_fetch_ref_id + transaction_ref_id (skip if step 6 returned 200)

[Optional — for disputes]
8. POST /v1/billers/request/ticket          → 202 ACCEPTED, ref_id returned
9. POST /v1/billers/response/ticket-status  → poll with ref_id until resolved
```

Flow is set by the biller config (priority order):

| Priority | `fetch_requirement` | `support_bill_validation` | Flow |
|---|---|---|---|
| 1 | `MANDATORY` | Any | `FETCH_AND_PAY` |
| 2 | `NOT_SUPPORTED` | `MANDATORY` or `OPTIONAL` | `VALIDATE_AND_PAY` |
| 3 | `NOT_SUPPORTED` | `NOT_SUPPORTED` | `DIRECT_PAY` |
| 4 | `OPTIONAL` | `MANDATORY` | `VALIDATE_AND_PAY` |
| 5 | `OPTIONAL` | Any other | `FETCH_AND_PAY` |

For `DIRECT_PAY` billers (for example donation billers), skip bill fetch and go straight to bill payment. Calling bill fetch for them returns a validation error.

`VALIDATE_AND_PAY` billers need identity validation before payment but return no bill details. The flow still calls bill fetch and the poll endpoint:

| | `FETCH_AND_PAY` | `VALIDATE_AND_PAY` |
|---|---|---|
| Call bill fetch? | Yes | Yes |
| Poll response includes `bill_details` | Yes | No |
| Poll response includes `biller_response` | Yes | No |
| Poll response includes `additional_info` | Yes | Yes |
| What to echo in payment `bill_details`? | Echo `customer_params` from fetch response | Use the original `input_params` from your fetch request |
| What to echo in payment `biller_response`? | Echo full `biller_response` from fetch | Omit or send empty, no bill data returned |

For `VALIDATE_AND_PAY`, the poll response (`message` = `"Bill details fetched successfully"`) only contains:

```json
{
  "bill_fetch_response": { "ref_id": "...", "approval_ref_num": "...", "response_code": "000" },
  "additional_info": { "tag": [...] }
}
```

Proceed to bill payment with the customer's original input params and omit `biller_response`.

## Response envelope and errors

Success responses are wrapped in:

```jsonc
{
  "status": "OK",          // string — see status values per endpoint below
  "message": "...",        // human-readable description
  "data": { ... }          // payload
}
```

Error responses (4xx / 5xx) use `{message, code, type}` only, with no `status` or `data`:

```jsonc
// 400 Bad Request
{
  "message": "bill_fetch_request.agent_id : is missing in the request.",
  "code": "bill_fetch_request.agent_id_missing",
  "type": "invalid_request_error"
}

// 401 Unauthorized
{
  "message": "authentication Failed",
  "code": "request_failed",
  "type": "authentication_error"
}

// 429 Rate Limit
{
  "message": "Too many requests from IP. Check headers",
  "code": "request_failed",
  "type": "rate_limit_error"
}

// 500 Internal Server Error
{
  "message": "internal Server Error",
  "code": "internal_error",
  "type": "api_error"
}
```

| HTTP Status | `type` | `code` example | Cause |
|---|---|---|---|
| 400 | `invalid_request_error` | `bill_fetch_request.agent_id_missing` | Missing required field or validation failure |
| 401 | `authentication_error` | `request_failed` | Invalid or missing auth headers |
| 404 | `invalid_request_error` | `not_found` | Resource not found, e.g. a biller with no logo uploaded (`GET /v1/billers/{biller_id}/logo`) |
| 429 | `rate_limit_error` | `request_failed` | Exceeded 100 requests per 60 seconds |
| 500 | `api_error` | `internal_error` | Downstream NBBL error or internal error |

For 400 errors, `message` names the failing field (e.g. `"bill_fetch_request.agent_id : is missing in the request"`). All APIs are rate limited to 100 requests per 60 seconds.

## Biller categories

`GET /v1/billers/categories` takes no body. Response `data` is a `string[]` of category labels.

```http
GET /v1/billers/categories
```

```json
{
  "status": "OK",
  "message": "Biller categories fetched successfully",
  "data": [
    "Broadband Postpaid", "Cable TV", "Clubs and Associations", "Credit Card",
    "DTH", "Donation", "Education", "Electricity", "Fastag", "Gas",
    "Hospital", "Hospital and Pathology", "Insurance", "LPG Gas",
    "Landline Postpaid", "Loan Repayment", "Mobile Postpaid",
    "Municipal Services", "Municipal Taxes", "Recurring Deposit",
    "Rental", "Subscription", "Water"
  ]
}
```

## Biller info

Use it to discover `biller_id`, the customer input fields (account number, consumer number), supported payment modes, and whether bill fetch is mandatory (`fetch_requirement`).

```http
POST /v1/billers/info
Content-Type: application/json

{
  "biller_fetch_request": {
    "biller_id": ["UPCL123"],
    "biller_category_name": ["Electricity"]
  }
}
```

Response includes `biller_customer_params`, `biller_payment_modes`, `fetch_requirement` and `payment_amount_exactness`. Cache the categories and biller info: the data changes rarely, so do not call them on every user request.

Full request schema:

```jsonc
{
  "biller_fetch_request": {                    // optional — omit to fetch all billers
    "biller_id": ["UPCL123"],                  // optional — array, max 100 entries
    "biller_category_name": ["Electricity"]    // optional — array, max 50 entries; union with biller_id if both provided
  }
}
```

Response `data` is an array of `BillerInfoResponse`:

```jsonc
[
  {
    "biller_id": "UPCL123",
    "biller_alias_name": "UPCL",
    "biller_name": "Uttarakhand Power Corporation Ltd",
    "biller_category_name": "Electricity",
    "biller_mode": "ONLINE",
    "biller_accepts_adhoc": false,
    "biller_coverage": "NA",
    "fetch_requirement": "MANDATORY",                  // MANDATORY | OPTIONAL | NOT_SUPPORTED
    "payment_amount_exactness": "Exact",               // Exact | Exact and above | Exact and below
    "support_bill_validation": "MANDATORY",            // MANDATORY | OPTIONAL | NOT_SUPPORTED
    "biller_effctv_from": "2023-01-01",
    "biller_effctv_to": "9999-12-31",
    "biller_customer_params": [
      {
        "param_name": "Consumer Number",
        "data_type": "NUMERIC",
        "optional": false,
        "min_length": 8,
        "max_length": 12,
        "regex": "^[0-9]{8,12}$",
        "visibility": true
      }
    ],
    "biller_payment_modes": [
      {
        "payment_mode": "Internet Banking",
        "min_limit": 100,
        "max_limit": 500000,
        "support_pending_status": "Yes"          // Yes | No
      }
    ],
    "biller_payment_channels": [
      {
        "payment_channel": "INT",
        "min_limit": 100,
        "max_limit": 500000,
        "support_pending_status": "true"
      }
    ],
    "biller_response_params": {
      "amount_options": [
        { "amount_breakup_set": ["TotalAmount", "Arrears"] }
      ]
    },
    "support_pending_status": "true",
    "support_deemed": "false",
    "biller_time_out": "60000",
    "biller_ownership": "PSU",                 // Government | PSU | Private
    "status": "ACTIVE",
    "plan_mdm_requirement": "NOT_SUPPORTED",   // MANDATORY | OPTIONAL | NOT_SUPPORTED
    "biller_description": null,                // optional descriptive text
    "biller_additional_info": [],              // additional info params in fetch/validation response
    "biller_additional_info_payment": [],      // additional info params in payment response
    "plan_additional_info": [],                // additional info params in Plan MDM
    "interchange_fee_conf": [],                // interchange fee configuration details
    "interchange_fee": []                      // interchange fee details (fee codes, direction, ranges)
  }
]
```

### Biller logo

Call the logo API with the `biller_id` from biller info. It returns a URL to the logo image, not the image.

```http
GET /v1/billers/{biller_id}/logo
```

Response (HTTP 200):

```json
{
  "status": "OK",
  "message": "Biller logo fetched successfully",
  "data": {
    "biller_id": "UPCL123",
    "logo_url": "https://<cdn-host>/billers/UPCL123.png"
  }
}
```

| Path param | Type | Rules |
|---|---|---|
| `biller_id` | string | The BBPS biller ID from biller info. Letters and digits only. |

| Field | Type | Description |
|---|---|---|
| `biller_id` | string | The biller ID the logo belongs to |
| `logo_url` | string | URL of the biller's current logo image. Load the image from this URL |

| HTTP Status | `code` | When |
|---|---|---|
| 400 | validation error | `biller_id` has characters other than letters and digits |
| 404 | `not_found` | Unknown `biller_id`, or the biller has no logo uploaded (`message`: `"No logo uploaded for biller <biller_id>"`) |
| 429 | `request_failed` | More than 20 logo requests in 60 seconds |

Treat 404 as "no logo" and show a placeholder (the biller's initials or a category icon) instead of failing the screen. This API has a lower rate limit (20 requests per 60 seconds) than the others. Cache `logo_url` per `biller_id`, refresh it occasionally, and never call the API on every render of a biller list.

## Bill fetch

Skip this step for `DIRECT_PAY` billers (both `fetch_requirement` and `support_bill_validation` are `NOT_SUPPORTED`).

```http
POST /v1/billers/request/bill-fetch
Content-Type: application/json

{
  "bill_fetch_request": {
    "agent_id": "AGENT001",
    "biller_id": "UPCL123",
    "customer_info": {
      "customer_mobile": "9999999999",
      "customer_email": "customer@example.com"
    },
    "input_params": {
      "input": [
        { "param_name": "Consumer Number", "param_value": "12345678" }
      ]
    },
    "agent_device_info": {
      "init_channel": "INTB",  // Supported: MOBB | INTB | AGT
      "ip": "192.168.1.1",
      "mac": "01:23:45:67:89:AB"
      // Required fields by init_channel:
      // INTB → ip, mac
      // MOBB → ip, imei, os, app
      // AGT  → terminal_id, mobile, geo_code, postal_code
    }
  }
}
```

Full request schema:

```jsonc
{
  "bill_fetch_request": {
    "agent_id": "AGENT001",              // required
    "biller_id": "UPCL123",             // required
    "customer_info": {                    // mandatory for FETCH_AND_PAY
      "customer_mobile": "9999999999",   // required for FETCH_AND_PAY
      "customer_email": "c@ex.com",      // optional
      "aadhaar": "655675523712",         // optional
      "pan": "ABCDE1234F"               // optional
    },
    "input_params": {
      "input": [
        { "param_name": "Consumer Number", "param_value": "12345678" }
        // param_name must match param_name from biller_customer_params
      ]
    },
    "agent_device_info": {               // mandatory for FETCH_AND_PAY; optional for VALIDATE_AND_PAY
      "init_channel": "INTB",            // Supported: MOBB | INTB | AGT
      "ip": "192.168.1.1",
      "mac": "01:23:45:67:89:AB"
      // Required sub-fields by init_channel:
      //
      // INTB     Internet Banking (Post-login)
      //          Bill Pay section accessed after logging in to the AI's website.
      //          Required: ip, mac
      //
      // MOBB     Mobile Banking (Post-login)
      //          Payment after logging in to the customer's own bank's mobile banking app.
      //          Required: ip, imei, os, app
      //
      // AGT      Agent
      //          Assisted, human-operated outlet (retail store, CSP) where an operator
      //          collects payment on the customer's behalf.
      //          Required: terminal_id, mobile, geo_code, postal_code
    }
}
```

Response (HTTP 202):

```json
{
  "status": "ACCEPTED",
  "message": "Bill fetch request accepted for processing",
  "data": {
    "ref_id": "REF20241201001",
    "status": "PROCESSING",
    "flow": "FETCH_AND_PAY"
  }
}
```

`data` fields:

```jsonc
{
  "ref_id": "REF20241201001",   // store this — used in poll and payment
  "status": "PROCESSING",
  "flow": "FETCH_AND_PAY"       // FETCH_AND_PAY | VALIDATE_AND_PAY | DIRECT_PAY
}
```

Store `ref_id`: it is needed for polling and becomes `bill_fetch_ref_id` in payment. Store `flow`: it says which fields to expect in the poll response (`FETCH_AND_PAY` | `VALIDATE_AND_PAY` | `DIRECT_PAY`).

Synchronous response (HTTP 200, only if enabled for the merchant): `data.status` is `SUCCESS` or `FAILED`, and `data.result` is identical to the `data` object of the bill fetch status API. Skip polling and use `data.result`. Top-level `status` is `"OK"` and `message` is `"Bill details fetched successfully"` or `"Bill request failed"`.

```json
{
  "status": "OK",
  "message": "Bill details fetched successfully",
  "data": {
    "ref_id": "REF20241201001",
    "status": "SUCCESS",
    "flow": "FETCH_AND_PAY",
    "result": {
      "bill_fetch_response": {
        "ref_id": "REF20241201001",
        "approval_ref_num": "NBBL_APPR_001",
        "response_code": "000",
        "response_reason": "Success"
      },
      "bill_details": {
        "customer_params": {
          "tag": [{ "name": "Consumer Number", "value": "12345678" }]
        }
      },
      "biller_response": {
        "customer_name": "John Doe",
        "amount": "1200.00",
        "due_date": "2024-12-31",
        "bill_number": "BILL2024001",
        "bill_period": "NOV-2024"
      }
    }
  }
}
```

```jsonc
{
  "ref_id": "REF20241201001",
  "status": "SUCCESS",          // SUCCESS | FAILED
  "flow": "FETCH_AND_PAY",      // FETCH_AND_PAY | VALIDATE_AND_PAY
  "result": { ... }             // identical to the Status Poll Response `data` below
}
```

On failure the response is still HTTP 200, with `message` = `"Bill request failed"`, `data.status` = `"FAILED"`, and the failure details in `data.result.bill_fetch_response`.

### Bill fetch status poll

Skip if the fetch returned HTTP 200. Poll with the backoff below. Continue while `message` is `"Request is still being processed"`. Stop on `"Bill details fetched successfully"` or `"Bill request failed"`. If still processing after your retry limit, treat it as a timeout and raise a support ticket.

```http
POST /v1/billers/response/bill-fetch
Content-Type: application/json

{ "ref_id": "REF20241201001" }
```

Success response (HTTP 200):

```json
{
  "status": "OK",
  "message": "Bill details fetched successfully",
  "data": {
    "bill_fetch_response": {
      "ref_id": "REF20241201001",
      "approval_ref_num": "NBBL_APPR_001",
      "response_code": "000",
      "response_reason": "Success"
    },
    "bill_details": {
      "customer_params": {
        "tag": [{ "name": "Consumer Number", "value": "12345678" }]
      }
    },
    "biller_response": {
      "customer_name": "John Doe",
      "amount": "1200.00",
      "due_date": "2024-12-31",
      "bill_number": "BILL2024001",
      "bill_period": "NOV-2024"
    }
  }
}
```

Poll response `data` schema:

```jsonc
{
  "bill_fetch_response": {
    "ref_id": "REF20241201001",
    "approval_ref_num": "NBBL_APPR_001",
    "response_code": "000",               // "000" = success; see NBBL error codes
    "response_reason": "Success",
    "compliance_resp_cd": "",
    "compliance_reason": ""
  },
  "bill_details": {
    "customer_params": {
      "tag": [{ "name": "Consumer Number", "value": "12345678" }]
    }
  },
  "biller_response": {
    "customer_name": "John Doe",
    "amount": "1200.00",                  // rupees (decimal)
    "due_date": "2024-12-31",
    "bill_date": "2024-11-01",
    "bill_number": "BILL2024001",
    "bill_period": "NOV-2024",
    "tag": [{ "name": "Additional Field", "value": "value" }]
  },
  "additional_info": {
    "tag": [{ "name": "key", "value": "val" }]
  }
}
```

Amounts are in rupees: `"1200.00"` is ₹1200.00.

## Cashfree PG order with the `bbps` block

Before bill payment, create a Cashfree PG order with a `bbps` block. It links the PG order to the bill fetch and is required. Use the same three headers as above, with `x-api-version: 2025-01-01`. Base URLs are `https://sandbox.cashfree.com` and `https://api.cashfree.com`.

```http
POST /pg/orders
x-client-id: <your-client-id>
x-client-secret: <your-client-secret>
x-api-version: 2025-01-01
Content-Type: application/json

{
  "order_amount": 1200.00,             // bill amount in INR (use biller_response.amount directly)
  "order_currency": "INR",
  "customer_details": {
    "customer_id": "CUST001",
    "customer_phone": "9999999999"
  },
  "bbps": {
    "bill_fetch_ref_id": "REF20241201001",   // ref_id from bill fetch
    "biller_id": "UPCL123",
    "agent_id": "AGENT001"
  }
}
```

Schema:

```jsonc
{
  "order_amount": 1200.00,       // required — bill amount in INR (use biller_response.amount directly)
  "order_currency": "INR",       // required
  "customer_details": { ... },   // required — standard PG customer object
  "bbps": {
    "bill_fetch_ref_id": "REF20241201001",   // required — ref_id from bill fetch
    "biller_id": "UPCL123",                  // required — biller ID
    "agent_id": "AGENT001"                   // required — Agent Institution ID
  }
}
```

All three fields in the `bbps` block are required; omitting one returns a validation error. After the PG order is created, render Cashfree Checkout or call the SDK with the payment session so the customer can pay. Initiate the bill payment only after the PG payment succeeds.

CONFLICT: this PG order example sends `x-api-version: 2025-01-01`, while `../../cashfree-payments/SKILL.md` names `2026-01-01` as the current PG version and `2025-01-01` as the previous one. Confirm which the `bbps` block needs.

## Bill payment

Use `ref_id` from the fetch as `bill_fetch_ref_id`. Echo `biller_response`, `bill_details` and `additional_info` exactly as received from the fetch status.

```http
POST /v1/billers/request/bill-payment
Content-Type: application/json

{
  "bill_payment_request": {
    "head": {
      "bill_fetch_ref_id": "REF20241201001",   // required — ref_id from bill fetch
      "pg_reference_id": "PG_ORDER_001"         // required — your internal order ID
    },
    "customer": {
      "mobile": "9999999999",
      "tag": [{ "name": "EMAIL", "value": "customer@example.com" }]  // optional — EMAIL | AADHAAR | PAN
    },
    "agent": {
      "id": "AGENT001",
      "device": {
        "tag": [
          { "name": "INITIATING_CHANNEL", "value": "INTB" },  // Supported: MOBB | INTB | AGT
          { "name": "IP", "value": "192.168.1.1" }
        ]
      }
    },
    "bill_details": {
      "biller": { "id": "UPCL123" },           // required — biller ID
      "customer_params": {
        "tag": [{ "name": "Consumer Number", "value": "12345678" }]
      }
    },
    "biller_response": { ... },                 // echo back from bill fetch status
    "additional_info": { "tag": [] },           // echo back from bill fetch status
    "payment_method": {
      "quick_pay": "No",                        // required — "Yes" if paying without prior fetch
      "split_pay": "No",                        // required
      "off_us_pay": "No",                       // required
      "payment_mode": "UPI"                     // must match biller_payment_modes
    },
    "amount": {
      "amt": {
        "amount": "1200.00",                    // rupees — must match bill amount for Exact billers
        "cust_conv_fee": "10.00",               // customer convenience fee (CCF1) in rupees
        "cou_cust_conv_fee": "15.00",           // COU convenience fee (CCF2) in rupees
        "currency": "356"                       // numeric INR code
      }
    },
    "payment_information": {
      "tag": [{ "name": "VPA", "value": "customer@upi" }]  // required — instrument details by payment mode
    }
  }
}
```

Full request schema:

```jsonc
{
  "bill_payment_request": {
    "head": {
      "bill_fetch_ref_id": "REF20241201001",   // required — ref_id from bill fetch
      "pg_reference_id": "PG_ORDER_001"         // required — Agent Institution's internal order ID
    },
    "customer": {
      "mobile": "9999999999",                  // required
      "tag": [                                 // optional — additional customer identifiers
        { "name": "EMAIL", "value": "c@example.com" }  // EMAIL | AADHAAR | PAN
      ]
    },
    "agent": {
      "id": "AGENT001",                        // required — Agent Institution ID
      "device": {                              // required
        "tag": [                               // at least one tag required
          { "name": "INITIATING_CHANNEL", "value": "INTB" },  // Supported values: MOBB | INTB | AGT
          { "name": "IP", "value": "192.168.1.1" }
          // Supported tag names: INITIATING_CHANNEL, IP, MOBILE, GEOCODE, POSTAL_CODE,
          //                      TERMINAL_ID, IMEI, MAC, OS, APP
          // Required tags by channel: INTB → IP, MAC | MOBB → IP, IMEI, OS, APP | AGT → TERMINAL_ID, MOBILE, GEOCODE, POSTAL_CODE
        ]
      }
    },
    "bill_details": {                          // required
      "biller": {
        "id": "UPCL123"                        // required — biller ID from Fetch Billers Info
      },
      "customer_params": {                     // required — customer identifiers for the bill
        "tag": [{ "name": "Consumer Number", "value": "12345678" }]
      }
    },
    "biller_response": {                       // echo back from bill fetch status (mandatory for Electricity, DTH, Gas etc.)
      "customer_name": "John Doe",
      "amount": "1200.00",                     // rupees — echo exactly as received from fetch response
      "due_date": "2024-12-31",
      "bill_date": "2024-11-01",
      "bill_number": "BILL2024001",
      "bill_period": "NOV-2024"
    },
    "additional_info": {                       // echo back from bill fetch status
      "tag": []
    },
    "payment_method": {
      "quick_pay": "No",                       // required — "Yes" if paying without prior fetch
      "split_pay": "No",                       // required
      "off_us_pay": "No",                      // required
      "payment_mode": "UPI"                    // required — must match biller_payment_modes
      // Supported: UPI, Internet Banking, Debit Card, Credit Card, IMPS, Cash, Wallet, NEFT, AEPS, Bharat QR
    },
    "amount": {
      "amt": {
        "amount": "1200.00",                   // required — rupees; must match bill amount for "Exact" billers
        "cust_conv_fee": "10.00",              // required — customer convenience fee (CCF1) in rupees; "0.00" if none
        "cou_cust_conv_fee": "15.00",          // required — COU convenience fee (CCF2) in rupees; "0.00" if none
        "currency": "356"                      // required — numeric INR code (not "INR")
      }
    },
    "payment_information": {                   // required — payment instrument details for the selected mode
      "tag": [                                 // at least one tag required
        { "name": "VPA", "value": "account@upi" }
        // Required tags by payment mode:
        // UPI: VPA
        // Card: CardNum, AuthCode
        // Bank transfer: IFSC, AccountNo
        // Wallet: WalletName, MobileNo
        // AEPS: Aadhaar, IIN
      ]
    }
  }
}
```

Response (HTTP 202):

```json
{
  "status": "ACCEPTED",
  "message": "Bill payment request accepted for processing",
  "data": {
    "bill_fetch_ref_id": "REF20241201001",
    "transaction_ref_id": "TXN20241201001",
    "status": "PROCESSING"
  }
}
```

```jsonc
{
  "bill_fetch_ref_id": "REF20241201001",
  "transaction_ref_id": "TXN20241201001",   // store this — used in status poll
  "status": "PROCESSING"
}
```

Synchronous response (HTTP 200, only if enabled): `data.status` is `SUCCESS` or `FAILED`, and `data.result` is identical to the bill payment status API's `data`. Skip polling. Top-level `status` is `"OK"` and `message` is `"Payment successful"` or `"Payment failed"`. On success `message = "Payment successful"`.

```json
{
  "status": "OK",
  "message": "Payment successful",
  "data": {
    "bill_fetch_ref_id": "REF20241201001",
    "transaction_ref_id": "TXN20241201001",
    "status": "SUCCESS",
    "result": {
      "bill_payment_response": {
        "head": { "bill_fetch_ref_id": "REF20241201001" },
        "reason": {
          "approval_ref_num": "APPR123456",
          "response_code": "000",
          "response_reason": "Successful"
        },
        "txn": { "transaction_ref_id": "TXN20241201001" },
        "bill_details": { "customer_params": { "tag": [{ "name": "Consumer Number", "value": "12345678" }] } },
        "biller_response": { "customer_name": "John Doe", "amount": "1200.00", "cust_conv_fee": "0.00" }
      }
    }
  }
}
```

```jsonc
{
  "bill_fetch_ref_id": "REF20241201001",
  "transaction_ref_id": "TXN20241201001",
  "status": "SUCCESS",          // SUCCESS | FAILED
  "result": { ... }             // identical to the Status Poll Response `data` below
}
```

On failure the response is still HTTP 200, with `message` = `"Payment failed"`, `data.status` = `"FAILED"`, and the reason in `data.result.bill_payment_response.reason`.

**NEVER resend a bill payment request after a client timeout or an HTTP 202.** It can create a duplicate payment. Poll the bill payment status API instead.

### Bill payment status poll

Skip if the payment request returned HTTP 200. Poll on the top-level `message`, not `data.*`. There is no `data.status` field in the poll response.

```jsonc
{
  "bill_fetch_ref_id": "REF20241201001",       // required
  "transaction_ref_id": "TXN20241201001"       // required
}
```

```http
POST /v1/billers/response/bill-payment
Content-Type: application/json

{
  "bill_fetch_ref_id": "REF20241201001",
  "transaction_ref_id": "TXN20241201001"
}
```

| `message` | Meaning |
|---|---|
| `"Payment is still being processed"` | Continue polling |
| `"Payment successful"` | Terminal, payment complete |
| `"Payment failed"` | Terminal, payment failed |

If still processing after your retry limit, treat it as a timeout and raise a support ticket.

Success response (HTTP 200):

```json
{
  "status": "OK",
  "message": "Payment successful",
  "data": {
    "bill_payment_response": {
      "head": { "bill_fetch_ref_id": "REF20241201001" },
      "reason": {
        "approval_ref_num": "APPR123456",
        "response_code": "000",
        "response_reason": "Successful"
      },
      "txn": { "transaction_ref_id": "TXN20241201001" },
      "bill_details": { "customer_params": { "tag": [{ "name": "Consumer Number", "value": "12345678" }] } },
      "biller_response": { "customer_name": "John Doe", "amount": "1200.00", "cust_conv_fee": "0.00" }
    }
  }
}
```

Full outer envelope:

```jsonc
{
  "status": "OK",                               // always "OK"
  "message": "Payment successful",             // THIS is the field to poll on
  "data": {
    "bill_payment_response": {                  // no data.status, no data.response wrapper
      "head": { "bill_fetch_ref_id": "REF20241201001" },
      "reason": {
        "approval_ref_num": "APPR123456",       // empty string on failure or while processing
        "response_code": "000",                 // "000" = success; "PENDING" = processing; empty on failure
        "response_reason": "Successful",
        "compliance_resp_cd": null,             // failure code from biller (see Section 14)
        "compliance_reason": null               // human-readable failure reason; on payment failures
                                                // often formatted as "ERR_CODE : description"
      },
      "txn": { "transaction_ref_id": "TXN20241201001" },
      "bill_details": { ... },                  // populated on SUCCESS; null while processing or on failure
      "biller_response": {                      // populated on SUCCESS; null while processing or on failure
        "customer_name": "John Doe",
        "amount": "1200.00",                    // rupees
        "cust_conv_fee": "0.00",               // convenience fee in rupees
        "due_date": "2024-12-31",
        "bill_number": "BILL2024001",
        "bill_period": "NOV-2024"
      },
      "additional_info": { ... }                // populated when biller returns it; null otherwise
    }
  }
}
```

## Polling strategy

Poll only after a 202. A 200 from a synchronous response is final. All async endpoints use exponential backoff, 5s → 15s → 30s → 1 min → 3 min:

| Attempt | Wait before this poll |
|---|---|
| 1 | 5 seconds |
| 2 | 15 seconds |
| 3 | 30 seconds |
| 4 | 1 minute |
| 5+ | 3 minutes |

| Endpoint | Continue polling while... | Terminal success | Terminal failure |
|---|---|---|---|
| Bill fetch response | `message` = `"Request is still being processed"` | `message` = `"Bill details fetched successfully"` | `message` = `"Bill request failed"` |
| Bill payment response | `message` = `"Payment is still being processed"` | `message` = `"Payment successful"` | `message` = `"Payment failed"` |
| Ticket status | `message` = `"Ticket request is still being processed"` | `message` = `"Ticket details fetched successfully"` | `message` = `"Ticket request failed"` |

If still processing after the retry limit: raise a support ticket (bill fetch or payment), or contact Cashfree support with the `ref_id` (ticket).

## Support tickets

A ticket is post-payment: `txn_reference_id` must reference a real completed transaction. Use a disposition code, not free text. Values like `COMPLAINT` are not accepted.

| Code | Description | Type |
|---|---|---|
| `D11` | Transaction successful, amount debited but service not received | Dispute |
| `D12` | Transaction successful, amount debited but service disconnected/stopped | Dispute |
| `D13` | Transaction successful, amount debited but LPSC charges added in next bill | Dispute |
| `D21` | Erroneously paid in wrong account | Dispute |
| `D22` | Duplicate payment | Dispute |
| `D23` | Erroneously paid the wrong amount | Dispute |
| `D31` | Payment info not received from biller / delay in receiving | Complaint |
| `D32` | Bill paid but amount not adjusted or still showing due | Complaint |

```http
POST /v1/billers/request/ticket
Content-Type: application/json

{
  "ticket_raise_request": {
    "agent_id": "AGENT001",
    "txn_reference_id": "TXN20241201001",
    "disposition": "D11",
    "description": "Payment deducted but biller not updated",
    "customer_mobile": "9999999999",
    "customer_email_id": "customer@example.com",
    "customer_name": "John Doe"
  }
}
```

```jsonc
{
  "ticket_raise_request": {
    "agent_id": "AGENT001",                  // required
    "txn_reference_id": "TXN20241201001",    // required — completed transaction ref
    "disposition": "D11",                    // required — use D11–D32 codes (see table above)
    "description": "Payment deducted but biller not updated",  // required
    "customer_mobile": "9999999999",         // required (PII)
    "customer_email_id": "c@example.com",    // optional (PII)
    "customer_name": "John Doe"              // optional
  }
}
```

Response (HTTP 202):

```json
{
  "status": "ACCEPTED",
  "message": "Ticket raise request accepted",
  "data": {
    "ref_id": "TKT_REF_001",
    "status": "PROCESSING"
  }
}
```

```jsonc
{
  "ref_id": "TKT_REF_001",    // store for status poll
  "status": "PROCESSING"
}
```

Ticket status request, polled with the backoff above:

```http
POST /v1/billers/response/ticket-status
Content-Type: application/json

{ "ref_id": "TKT_REF_001" }
```

```jsonc
{ "ref_id": "TKT_REF_001" }
```

Response (HTTP 200):

```json
{
  "status": "OK",
  "message": "Ticket details fetched successfully",
  "data": {
    "ref_id": "TKT_REF_001",
    "ticket_id": "TKT001",
    "ticket_status": "ASSIGNED",
    "ticket_type": "DISPUTE",
    "assigned": "BILLER",
    "response_code": "000",
    "response_reason": "SUCCESS",
    "description": "Payment deducted but biller not updated"
  }
}
```

```jsonc
{
  "ref_id": "TKT_REF_001",
  "ticket_id": "TKT001",
  "ticket_status": "ASSIGNED",      // ASSIGNED | RESOLVED | REJECTED | REFUNDED
  "ticket_type": "DISPUTE",         // DISPUTE | COMPLAINT
  "assigned": "AGENT001",
  "response_code": "000",
  "response_reason": "Ticket created successfully",
  "description": "Payment deducted but biller not updated"
}
```

CONFLICT: the two ticket status examples show `assigned` as `"BILLER"` and `"AGENT001"`. Confirm what the field holds.

## Agent Institution wallet

`{agentId}` in both wallet APIs is the Agent Institution ID (`bbpsAgentInstituteId`, e.g. `AI15`), not the channel-level `agent_id` used in bill fetch and payment (which looks like `OU01XXXXINT001123456`).

Funding models:

- Prefunding: the wallet is funded in advance, payments debit it, and the balance never goes below zero.
- Shortfall (postfunding): Cashfree provides a credit line and payments draw against it. A negative balance is expected and is the amount to repay.

Balance, `GET /agent/{agentId}/wallet/balance`, returns the current balance in INR (negative possible on the shortfall model):

```jsonc
{
  "balance": 5000.00    // Current available balance in INR. Can be negative on the shortfall model.
}
```

Error example (400):

```jsonc
// No active wallet
{ "message": "No active wallet found for agentInstitutionId: AI15", "code": "wallet_not_found", "type": "invalid_request_error" }
```

Ledger, `POST /agent/{agentId}/wallet/ledger?page=0&size=20`. Query params: `page` (zero-indexed, default 0), `size` (default 20). All body fields are optional and an empty body returns all entries.

```jsonc
{
  "start_date_time": "2025-01-01 00:00:00",   // optional — format: yyyy-MM-dd HH:mm:ss
  "end_date_time": "2025-01-31 23:59:59",     // optional
  "sale_type": "DEBIT",                        // optional — CREDIT | DEBIT
  "utr": "UTR123456789"                        // optional — filter by UTR
}
```

Response (200 OK):

```jsonc
{
  "content": [
    {
      "id": 1001,                          // Unique ledger entry ID
      "wallet_id": 42,                     // Internal wallet ID
      "event": "BILL_PAYMENT_DEBIT",       // Ledger event type:
                                           //   BILL_PAYMENT_FREEZE   — amount held when payment is initiated
                                           //   BILL_PAYMENT_UNFREEZE — hold released on completion/timeout/failure
                                           //   BILL_PAYMENT_DEBIT    — actual debit on successful payment
                                           //   WALLET_SEED           — wallet top-up credit
      "event_id": "CH0162455XTQK9MIPNYZ", // transaction_ref_id from Bill Payment API — use to correlate entries
      "sale_type": "DEBIT",               // CREDIT = wallet top-up; DEBIT = bill payment
      "amount": 250.00,                    // Transaction amount in INR
      "closing_balance": 4750.00,         // Wallet balance after this transaction in INR (can be negative on shortfall model)
      "utr": "UTR123456789",              // Unique Transaction Reference number
      "added_on": "2025-01-15 10:30:00",
      "updated_on": "2025-01-15 10:30:05"
    }
  ],
  "size": 20,       // Entries per page
  "page": 0,        // Current page (zero-indexed)
  "last": true      // true = no more pages
}
```

## Compliance error codes

When a bill fetch, validation or payment fails at the biller or network level, the response carries `compliance_resp_cd` (machine-readable) and `compliance_reason` (human-readable; on payment failures often `"ERR_CODE : description"`).

Retry categories:

- `NON_RETRIABLE`: the same input fails again. Correct the customer details or inform the customer.
- `RETRIABLE`: temporary biller or network issue. Retry after a short delay.
- `CONDITIONAL`: inspect the inner error codes in `compliance_reason` before deciding.

Bill fetch (`BFR` prefix, Bill Fetch Response API):

| `compliance_resp_cd` | Reason | Category |
|---|---|---|
| `BFR001` | Incorrect or invalid customer account | `NON_RETRIABLE` |
| `BFR002` | Invalid combination of customer parameters | `NON_RETRIABLE` |
| `BFR003` | No bill data available | `NON_RETRIABLE` |
| `BFR004` | Payment received for the billing period, no bill due | `NON_RETRIABLE` |
| `BFR005` | Customer account is blocked or closed | `NON_RETRIABLE` |
| `BFR006` | Customer account is not activated | `NON_RETRIABLE` |
| `BFR007` | Bill due date has expired, bill details not available | `NON_RETRIABLE` |
| `BFR008` | Unable to get bill details from biller | `RETRIABLE` |
| `BFR009` | Scheduled downtime by biller, try again later | `RETRIABLE` |
| `BFR010` | Unscheduled downtime by biller, try again later | `RETRIABLE` |
| `BFR011` | Incomplete details in biller system, update customer profile | `NON_RETRIABLE` |
| `BFR012` | ePayment not enabled for the dealer | `NON_RETRIABLE` |
| `BFR013` | Maximum refill count reached | `NON_RETRIABLE` |
| `BFR014` | Consumer has reported loss of cylinder | `NON_RETRIABLE` |
| `BFR015` | Cannot take booking, consumer KYC not submitted | `NON_RETRIABLE` |
| `BFR016` | One prior booking is pending against this consumer | `NON_RETRIABLE` |
| `BFR017` | Price not yet set for nature or package code. Retry later. | `RETRIABLE` |
| `BFR018` | Day-end not done, try after some time | `RETRIABLE` |
| `BFR019` | Consumer number and distributor not matching | `NON_RETRIABLE` |
| `BFR020` | LPG ID not found | `NON_RETRIABLE` |
| `BFR021` | Vehicle registration number invalid or does not exist | `NON_RETRIABLE` |
| `BFR022` | FASTag inactive or blocked, recharge not allowed | `NON_RETRIABLE` |
| `BFR023` | FASTag exempted, recharge not allowed | `NON_RETRIABLE` |

Bill validation (`BVR` prefix, Bill Fetch Response API, `VALIDATE_AND_PAY` flow):

| `compliance_resp_cd` | Reason | Category |
|---|---|---|
| `BVR001` | Incorrect or invalid customer account | `NON_RETRIABLE` |
| `BVR002` | Invalid combination of customer parameters | `NON_RETRIABLE` |
| `BVR003` | Customer account is blocked or closed | `NON_RETRIABLE` |
| `BVR004` | Customer account is not activated | `NON_RETRIABLE` |
| `BVR005` | Invalid amount | `NON_RETRIABLE` |
| `BVR006` | Customer account deactivated, pay to activate | `NON_RETRIABLE` |
| `BVR007` | Incomplete details in biller system, update profile | `NON_RETRIABLE` |
| `BVR008` | Customer account valid but no bill due | `NON_RETRIABLE` |
| `BVR009` | Technical exception from biller | `RETRIABLE` |

Payment posting (`BPR` prefix, Bill Payment Response API):

| `compliance_resp_cd` | Reason | Category |
|---|---|---|
| `BPR001` | Incorrect or invalid customer account | `NON_RETRIABLE` |
| `BPR002` | Invalid combination of customer parameters | `NON_RETRIABLE` |
| `BPR003` | Customer account is blocked or closed | `NON_RETRIABLE` |
| `BPR004` | Customer account is not activated | `NON_RETRIABLE` |
| `BPR005` | Payment cannot be accepted at this time | `RETRIABLE` |
| `BPR006` | Payment request has been exceeded for the day. Retry the next day. | `NON_RETRIABLE` |
| `BPR007` | Repeat payment request | `NON_RETRIABLE` |
| `BPR008` | Due date expired, re-fetch to get current outstanding | `RETRIABLE` |
| `BPR009` | Scheduled downtime by biller, try again later | `RETRIABLE` |
| `BPR010` | Unscheduled downtime by biller, try again later | `RETRIABLE` |
| `BPR011` | Payment amount different from current outstanding | `RETRIABLE` |
| `BPR012` | FASTag top-up failed, try again later | `RETRIABLE` |

Infrastructure (`BOU`/`COU` prefix): transport or switch-level failures between operating units, not a biller decision.

| `compliance_resp_cd` | Reason | Category |
|---|---|---|
| `BOU001` | Send failed to BOU | `RETRIABLE` |
| `BOU002` | Inner error codes from BOU negative acknowledgement | `CONDITIONAL` |
| `BOU003` | Timeout at BOU | `RETRIABLE` |
| `BOU004` | BOU reversal retry failure | `NON_RETRIABLE` |
| `BOU005` | BOU reversal response timeout | `NON_RETRIABLE` |
| `BOU006` | Connect timeout at BOU | `RETRIABLE` |
| `BOU007` | Read timeout at BOU | `RETRIABLE` |
| `BOU008` | Unable to connect to BOU | `RETRIABLE` |
| `BOU009` | Pending transaction timeout at BOU | `RETRIABLE` |
| `COU001` | Send failed to COU | `RETRIABLE` |
| `COU002` | Inner error codes from COU negative acknowledgement | `CONDITIONAL` |
| `COU003` | COU reversal retry failure | `NON_RETRIABLE` |
| `COU006` | Connect timeout at COU | `RETRIABLE` |
| `COU007` | Read timeout at COU | `RETRIABLE` |
| `COU008` | Unable to connect to COU | `RETRIABLE` |

## Webhooks

Webhooks are optional and complement polling. They are configured in the BBPS COU merchant dashboard (not an API) under Webhooks, Configuration:

1. Click Add webhook and enter your HTTPS endpoint URL.
2. Test the endpoint. Cashfree sends a sample payload and you can continue only when the endpoint answers HTTP 2xx.
3. Pick the version (`2026-01-01`) and the events to receive.
4. Optionally set a retry policy for failed deliveries, then save.

You can edit, deactivate or delete an endpoint from the same table. Webhooks run on your Payment Gateway account: if Payment Gateway is not activated, the tab shows an error and you must contact Cashfree support. Webhooks, Logs lists each delivery with its status; filter by status and webhook type, or search by entity ID (`bill_fetch_ref_id`, `ref_id` or `transaction_ref_id`).

| Dashboard event | `event` in payload | Sent when | Reference ID in payload | `webhook_id` format |
|---|---|---|---|---|
| `BBPS_BILL_PAYMENT_STATUS` | `BILL_PAYMENT_STATUS` | a bill payment gets a result | `transaction_ref_id` (+ `bill_fetch_ref_id`) | `BILL_PAYMENT_<id>` |
| `BBPS_BILL_FETCH_STATUS` | `BILL_FETCH_STATUS` | a bill fetch gets a result | `bill_fetch_ref_id` | `BILL_FETCH_<id>` |
| `BBPS_BILL_VALIDATION_STATUS` | `BILL_VALIDATION_STATUS` | a bill validation (`VALIDATE_AND_PAY`) gets a result | `ref_id` | `BILL_VALIDATION_<id>` |
| `BBPS_BILLER_MDM_UPDATED` | `BILLER_MDM_UPDATED` | a periodic run finds billers updated in the last 24 hours (up to 50 billers per webhook) | `billers[]` (same shape as biller info) | - |

The dashboard lists events with a `BBPS_` prefix. The `event` field in the payload uses the plain name.

Request: `POST` to your endpoint, `Content-Type: application/json`. Fields with no value are left out. Retries resend the same payload with the same `webhook_id`.

| Header | Description |
|---|---|
| `X-Webhook-Timestamp` | Unix time in milliseconds when the webhook was signed |
| `X-Webhook-Signature` | Lowercase hex HMAC-SHA256 of `<X-Webhook-Timestamp>.<raw request body>`, keyed with your Payment Gateway API client secret |
| `x-webhook-version` | The version selected for the endpoint, e.g. `2026-01-01` |

The HMAC key is the client secret of your Payment Gateway API key. If you reset the key, webhooks use the new secret from the next delivery.

`BILL_PAYMENT_STATUS` example (fields with no value are left out):

```json
{
  "webhook_id": "BILL_PAYMENT_1234",
  "version": "1.0",
  "event": "BILL_PAYMENT_STATUS",
  "status": "SUCCESS",
  "agent_id": "AGENT001",
  "bill_fetch_ref_id": "REF20241201001",
  "transaction_ref_id": "TXN20241201001",
  "approval_ref_num": "APPR123456",
  "response_code": "000",
  "response_reason": "Successful",
  "bill_details": { "customer_params": { "tag": [{ "name": "Consumer Number", "value": "12345678" }] } },
  "biller_response": { "customer_name": "John Doe", "amount": "1200.00", "cust_conv_fee": "0.00" }
}
```

| Field | Type | Description |
|---|---|---|
| `webhook_id` | string | ID of this notification |
| `version` | string | Payload version, `"1.0"` |
| `event` | string | `"BILL_PAYMENT_STATUS"` |
| `status` | string | Payment status, e.g. `SUCCESS`, `FAILED` |
| `agent_id` | string | Agent ID used for the payment |
| `bill_fetch_ref_id` | string | `ref_id` of the bill fetch |
| `transaction_ref_id` | string | Transaction reference from the bill payment request |
| `approval_ref_num` | string | Approval reference from the biller |
| `response_code` | string | `"000"` on success |
| `response_reason` | string | e.g. `"Successful"` |
| `compliance_resp_cd` | string | Compliance error code on failure (see "Compliance error codes") |
| `compliance_reason` | string | Compliance error reason on failure |
| `bill_details` | object | `customer_params.tag[]`, as in the bill payment status response |
| `biller_response` | object | `customer_name`, `amount`, `cust_conv_fee`, `due_date`, `bill_date`, `bill_number`, `bill_period`, ... |

`BILL_FETCH_STATUS` has the same fields without `transaction_ref_id`, and may carry `additional_info.tag[]`:

```json
{
  "webhook_id": "BILL_FETCH_5678",
  "version": "1.0",
  "event": "BILL_FETCH_STATUS",
  "status": "SUCCESS",
  "agent_id": "AGENT001",
  "bill_fetch_ref_id": "REF20241201001",
  "approval_ref_num": "NBBL_APPR_001",
  "response_code": "000",
  "response_reason": "Successful",
  "bill_details": { "customer_params": { "tag": [{ "name": "Consumer Number", "value": "12345678" }] } },
  "biller_response": {
    "customer_name": "John Doe",
    "amount": "1200.00",
    "due_date": "2024-12-31",
    "bill_number": "BILL2024001",
    "bill_period": "NOV-2024"
  }
}
```

`BILL_VALIDATION_STATUS` (for `VALIDATE_AND_PAY` billers) has `webhook_id`, `version`, `event` (`"BILL_VALIDATION_STATUS"`), `status`, `agent_id`, `ref_id`, `approval_ref_num`, `response_code`, `response_reason`, `compliance_resp_cd`, `compliance_reason`, `additional_info`. It has no `bill_details` or `biller_response`, like the validation poll response.

`BILLER_MDM_UPDATED` is sent by a periodic run when billers were updated in the last 24 hours. Large updates are split into webhooks of up to 50 billers. Each `billers[]` entry has the shape of `BillerInfoResponse`. Refresh your cached biller info with it.

```json
{
  "webhook_id": "<id>",
  "version": "1.0",
  "event": "BILLER_MDM_UPDATED",
  "billers": [
    {
      "biller_id": "UPCL123",
      "biller_name": "Example Electricity Board",
      "biller_category_name": "Electricity",
      "fetch_requirement": "MANDATORY",
      "payment_amount_exactness": "Exact"
    }
  ]
}
```

**ALWAYS verify every webhook** over the raw request body, before JSON parsing or re-serialising (re-serialised JSON will not match). Compute the HMAC over `<X-Webhook-Timestamp>.<raw body>` with your Payment Gateway client secret.

```javascript
const crypto = require('crypto');

// rawBody: the request body exactly as received (string/Buffer), before JSON parsing
function verifyBbpsWebhook(rawBody, headers, clientSecret) {
  const timestamp = headers['x-webhook-timestamp'];
  const received = headers['x-webhook-signature'] || '';
  const expected = crypto
    .createHmac('sha256', clientSecret)
    .update(`${timestamp}.${rawBody}`)
    .digest('hex');
  return received.length === expected.length &&
    crypto.timingSafeEqual(Buffer.from(received), Buffer.from(expected));
}
```

```python
import hashlib, hmac

def verify_bbps_webhook(raw_body: bytes, timestamp: str, signature: str, client_secret: str) -> bool:
    message = timestamp.encode() + b"." + raw_body
    expected = hmac.new(client_secret.encode(), message, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)
```

```java
Mac mac = Mac.getInstance("HmacSHA256");
mac.init(new SecretKeySpec(clientSecret.getBytes(StandardCharsets.UTF_8), "HmacSHA256"));
String expected = HexFormat.of().formatHex(
    mac.doFinal((timestamp + "." + rawBody).getBytes(StandardCharsets.UTF_8)));
boolean valid = MessageDigest.isEqual(
    expected.getBytes(StandardCharsets.UTF_8), signature.getBytes(StandardCharsets.UTF_8));
```

Handling rules:

- Answer HTTP 2xx as soon as the signature is verified, and process asynchronously.
- Deduplicate on `webhook_id` + `status`: retries can deliver the same webhook again.
- Webhooks are a faster path, not a guarantee. Keep the status APIs as the fallback when a webhook is late or missing.

## Field rules

- `payment_information` is required: pass instrument details as `tag[]` for the payment mode (`VPA` for UPI, `CardNum` + `AuthCode` for card, `IFSC` + `AccountNo` for bank transfer, `WalletName` + `MobileNo` for wallet, `Aadhaar` + `IIN` for AEPS).
- `payment_method` needs all three flags `quick_pay`, `split_pay`, `off_us_pay` (typically all `"No"`). `quick_pay` is `"Yes"` when paying without a prior fetch. `payment_mode` must match `biller_payment_modes`. Supported modes: UPI, Internet Banking, Debit Card, Credit Card, IMPS, Cash, Wallet, NEFT, AEPS, Bharat QR.
- `amount.amt.currency` is the numeric INR code `"356"`, not `"INR"`. `amount.amt.amount` must match the bill amount for `Exact` billers. `cust_conv_fee` (CCF1) and `cou_cust_conv_fee` (CCF2) are required, `"0.00"` if none.
- `bill_details.biller.id` is required in the payment request.
- All amounts are in rupees as decimals (`"1200.00"`), never paise.
- `bill_fetch_ref_id` links fetch to payment and all later calls.
- `agent.device.tag` supports the names `INITIATING_CHANNEL`, `IP`, `MOBILE`, `GEOCODE`, `POSTAL_CODE`, `TERMINAL_ID`, `IMEI`, `MAC`, `OS`, `APP`. Required tags by channel: `INTB` needs IP, MAC; `MOBB` needs IP, IMEI, OS, APP; `AGT` needs TERMINAL_ID, MOBILE, GEOCODE, POSTAL_CODE.
