# Cashfree Payouts reference

Environments, auth, beneficiaries, transfers, batch, webhooks, status codes and the legacy V1 APIs for Cashfree Payouts.

## Environments and headers

V2 APIs (recommended):

| Environment | Base URL |
|---|---|
| Production | `https://api.cashfree.com/payout` |
| Sandbox | `https://sandbox.cashfree.com/payout` |

Required headers (V2):

```
x-client-id: <YOUR_CLIENT_ID>
x-client-secret: <YOUR_CLIENT_SECRET>
x-api-version: 2024-01-01
Content-Type: application/json
```

V1 legacy APIs use different base URLs and Bearer token auth (see "V1 legacy APIs").

Payouts has its own API keys, generated in the Payouts Dashboard. Payment Gateway or Secure ID keys do not work here and return HTTP 401. If the app also uses PG or Secure ID, keep a separate pair (for example `CASHFREE_PAYOUT_CLIENT_ID` / `CASHFREE_PAYOUT_CLIENT_SECRET`), use it only for Payouts calls, and send `x-api-version: 2024-01-01` on every request. The per-product credentials table is in `../../cashfree-payments/references/getting-started.md`.

## Authentication

V2 sends `x-client-id` and `x-client-secret` on every request. No token generation.

```bash
curl -X POST 'https://sandbox.cashfree.com/payout/transfers' \
  -H 'x-client-id: <CLIENT_ID>' \
  -H 'x-client-secret: <CLIENT_SECRET>' \
  -H 'x-api-version: 2024-01-01' \
  -H 'Content-Type: application/json' \
  -d '{ ... }'
```

Generate API keys:

1. Log in to the Merchant Dashboard.
2. Go to Payouts Dashboard, then Developers.
3. Click API Keys, then Generate API Keys.
4. Download and store the keys securely.

- A maximum of 10 API keys can be generated.
- Production keys require OTP authentication.

### Two-factor authentication (2FA)

Production requires one of these. Sandbox does not.

- IP whitelisting: whitelist up to 25 IPv4 addresses in Dashboard, Developers, Two-Factor Authentication.
- Public key signature (dynamic IP): encrypt `clientId.timestamp` with your RSA public key and send it as the `X-Cf-Signature` header.

PHP:
```php
public static function getSignature() {
    $clientId = "<your clientId here>";
    $publicKey = openssl_pkey_get_public(file_get_contents("/path/to/public_key.pem"));
    $encodedData = $clientId . "." . strtotime("now");
    openssl_public_encrypt($encodedData, $encrypted, $publicKey, OPENSSL_PKCS1_OAEP_PADDING);
    return base64_encode($encrypted);
}
```

Java:
```java
private static String generateEncryptedSignature(String clientIdWithEpochTimestamp) {
    byte[] keyBytes = Files.readAllBytes(new File("/path/to/public_key.pem").toPath());
    String publicKeyContent = new String(keyBytes)
        .replaceAll("[\\t\\n\\r]", "")
        .replace("-----BEGIN PUBLIC KEY-----", "")
        .replace("-----END PUBLIC KEY-----", "");
    KeyFactory kf = KeyFactory.getInstance("RSA");
    X509EncodedKeySpec keySpecX509 = new X509EncodedKeySpec(Base64.getDecoder().decode(publicKeyContent));
    RSAPublicKey pubKey = (RSAPublicKey) kf.generatePublic(keySpecX509);
    final Cipher cipher = Cipher.getInstance("RSA/ECB/OAEPWithSHA-1AndMGF1Padding");
    cipher.init(Cipher.ENCRYPT_MODE, pubKey);
    return Base64.getEncoder().encodeToString(cipher.doFinal(clientIdWithEpochTimestamp.getBytes()));
}
```

Node.js:
```javascript
const { Payouts } = require("cashfree-sdk");

const payoutsInstance = new Payouts({
    env: "TEST",
    clientId: "<CLIENT_ID>",
    clientSecret: "<CLIENT_SECRET>",
    pathToPublicKey: "/path/to/your/public/key/file.pem",
});
```

Python:
```python
from cashfree_sdk.payouts import Payouts
Payouts.init("<client_id>", "<client_secret>", "PROD", public_key=b'public key')
```

CONFLICT: the Node.js and Python snippets above use the older `cashfree-sdk` / `cashfree_sdk.payouts` packages, while `versions.md` lists the current payout SDKs as npm `cashfree-payout` and PyPI `cashfree_payout`. Confirm which package an agent should install.

## Payout methods

| Method | Speed | Limit | Required details |
|---|---|---|---|
| IMPS | Instant | ₹5 lakhs/payout | Beneficiary ID, name, email, phone, bank account, IFSC |
| NEFT | Up to 2 hrs (Mon-Sat) | Default for >₹2 lakhs | Beneficiary ID, name, email, phone, bank account, IFSC |
| UPI | 24×7 | ₹1 lakh | Beneficiary ID, name, email, phone, VPA |
| Card | Instant-48 hrs | All credit cards | Beneficiary ID, name, email, phone, tokenised card number |
| Paytm wallet | - | ₹1 lakh (KYC required) | Phone number |
| Amazon Pay wallet | - | ₹10,000 | Phone number |

## Beneficiaries

```bash
curl -X POST 'https://sandbox.cashfree.com/payout/beneficiary' \
  -H 'x-client-id: <CLIENT_ID>' \
  -H 'x-client-secret: <CLIENT_SECRET>' \
  -H 'x-api-version: 2024-01-01' \
  -H 'Content-Type: application/json' \
  -d '{
    "beneficiary_id": "JOHN18011343",
    "beneficiary_name": "John Doe",
    "beneficiary_instrument_details": {
      "bank_account_number": "00111122233",
      "bank_ifsc": "HDFC0000001",
      "vpa": "test@upi"
    },
    "beneficiary_contact_details": {
      "beneficiary_email": "johndoe@cashfree.com",
      "beneficiary_phone": "9876543210",
      "beneficiary_city": "Bangalore",
      "beneficiary_state": "Karnataka"
    }
  }'
```

- Get: `GET /payout/beneficiary?beneficiary_id=JOHN18011343`
- Remove: `DELETE /payout/beneficiary?beneficiary_id=JOHN18011343`

Beneficiary errors:

| HTTP Status | Error Code | Description |
|---|---|---|
| 201 | - | Beneficiary created successfully |
| 400 | `beneficiary_id_invalid` | Invalid characters in beneficiary_id |
| 400 | `bank_ifsc_invalid` | Invalid IFSC code |
| 400 | `bank_account_number_invalid` | Non-alphanumeric account number |
| 409 | `beneficiary_id_already_exists` | Duplicate beneficiary_id |
| 409 | `beneficiary_already_exists` | Duplicate bank_account + IFSC combination |
| 422 | `bank_account_number_same_as_source` | Account matches source account |
| 422 | `vba_beneficiary_not_allowed` | Virtual bank account not allowed |

## Transfers (V2)

```bash
curl -X POST 'https://sandbox.cashfree.com/payout/transfers' \
  -H 'x-client-id: <CLIENT_ID>' \
  -H 'x-client-secret: <CLIENT_SECRET>' \
  -H 'x-api-version: 2024-01-01' \
  -H 'Content-Type: application/json' \
  -d '{
    "transfer_id": "TRANSFER_001",
    "transfer_amount": 100.00,
    "transfer_currency": "INR",
    "transfer_mode": "banktransfer",
    "beneficiary_details": {
      "beneficiary_id": "JOHN18011343"
    },
    "transfer_remarks": "Payout for order"
  }'
```

`transfer_mode` values: `banktransfer`, `imps`, `neft`, `rtgs`, `upi`, `paytm`, `amazonpay`, `card`, `cardupi`.

The body is nested. `beneficiary_details` is an object: pass the `beneficiary_id` of an existing beneficiary, or inline `beneficiary_name` + `beneficiary_instrument_details` + `beneficiary_contact_details`. Amount is `transfer_amount` and remarks is `transfer_remarks`. There are no flat `amount`/`remarks` fields.

Transfers are async by default. You get `RECEIVED` immediately and the final status by webhook.

Get transfer status. It is a query parameter (`?transfer_id=` or `?cf_transfer_id=`), not a path segment:

```bash
curl -X GET 'https://sandbox.cashfree.com/payout/transfers?transfer_id=TRANSFER_001' \
  -H 'x-client-id: <CLIENT_ID>' \
  -H 'x-client-secret: <CLIENT_SECRET>' \
  -H 'x-api-version: 2024-01-01'
```

### Transfer status values

| Status | Description | Final? |
|---|---|---|
| `RECEIVED` | Transfer received for processing | No |
| `PENDING` | Awaiting bank confirmation | No |
| `SUCCESS` | Transfer completed, account debited | No* |
| `FAILED` | Transfer failed | Yes |
| `REVERSED` | Bank reversed the transfer | Yes |
| `REJECTED` | Rejected by Cashfree (risk, blacklist, limits) | Yes |
| `APPROVAL_PENDING` | Requires manual approval in Dashboard | No |
| `QUEUED` | Queued for processing | No |
| `MANUALLY_REJECTED` | Rejected by merchant/team member | Yes |

*SUCCESS can become REVERSED if the beneficiary bank reverses the transfer.

### Status codes

| Status Code | Description |
|---|---|
| `SENT_TO_BANK` | Sent to partner bank, awaiting confirmation |
| `COMPLETED` | Funds credited to end beneficiary (acknowledged) |
| `SENT_TO_BENEFICIARY` | Debited from source, waiting for beneficiary bank credit |
| `IMPS_MODE_FAIL` | Beneficiary doesn't support IMPS, try NEFT |
| `BENE_BANK_DECLINED` | Beneficiary bank declined |
| `INSUFFICIENT_BALANCE` | Low balance in Cashfree Wallet/Bank Account |
| `INVALID_BENE_ACCOUNT_OR_IFSC` | Invalid account or IFSC |
| `INVALID_BENE_VPA` | Invalid UPI VPA |
| `ACCOUNT_BLOCKED` | Beneficiary account is blocked |
| `BENE_BLACKLISTED` | Beneficiary blacklisted by Risk team |
| `VELOCITY_CHECK_FAILED` | Transfer count/amount breached limits |
| `SCHEDULED_FOR_NEXT_WORKINGDAY` | NEFT/RTGS scheduled for next working day |

- `acknowledged = 1`: beneficiary bank confirmed credit to the end user.
- `acknowledged = 0`: only the debit succeeded, credit pending. Wait for the `TRANSFER_ACKNOWLEDGED` webhook.

## Batch transfer (V2)

Sends money to many beneficiaries in one call. The body has a top-level `batch_transfer_id` and a `transfers` array. Each entry has the same nested shape as a single transfer: `transfer_id`, `transfer_amount`, optional `transfer_currency`/`transfer_mode`, and a nested `beneficiary_details` (a `beneficiary_id` for a pre-added beneficiary, or inline `beneficiary_name` + `beneficiary_instrument_details`). V2 has no `batch_format`, `delete_bene`, or flat `amount`/`bank_account`/`ifsc`/`name` field.

```bash
curl -X POST 'https://sandbox.cashfree.com/payout/transfers/batch' \
  -H 'x-client-id: <CLIENT_ID>' \
  -H 'x-client-secret: <CLIENT_SECRET>' \
  -H 'x-api-version: 2024-01-01' \
  -H 'Content-Type: application/json' \
  -d '{
    "batch_transfer_id": "BATCH_001",
    "transfers": [
      {
        "transfer_id": "TXN_001",
        "transfer_amount": 100,
        "transfer_mode": "imps",
        "beneficiary_details": {
          "beneficiary_id": "JOHN18011343"
        }
      },
      {
        "transfer_id": "TXN_002",
        "transfer_amount": 200,
        "transfer_mode": "imps",
        "beneficiary_details": {
          "beneficiary_name": "User Two",
          "beneficiary_instrument_details": {
            "bank_account_number": "00111122234",
            "bank_ifsc": "ICIC0000009"
          }
        }
      }
    ]
  }'
```

**On a 5XX response, do NOT initiate another transaction.** Check status with Get Batch Transfer Status first.

Get Batch Transfer Status: `GET /payout/transfers/batch?batch_transfer_id=BATCH_001` (query parameter, accepts `batch_transfer_id` or `cf_batch_transfer_id`).

## Webhooks

Configure: Merchant Dashboard, Payouts Dashboard, Developers, Webhooks. Click Add Webhook URL, enter an HTTPS endpoint, select webhook version V2 (recommended), click Test & Add Webhook.

| Event | Description |
|---|---|
| `TRANSFER_SUCCESS` | Transfer successful, funds sent to beneficiary bank |
| `TRANSFER_ACKNOWLEDGED` | Beneficiary bank confirmed credit to end user |
| `TRANSFER_FAILED` | Transfer attempt failed |
| `TRANSFER_REVERSED` | Beneficiary bank reversed the transfer |
| `TRANSFER_REJECTED` | Cashfree rejected the transfer |
| `BULK_TRANSFER_REJECTED` | One or more transfers in batch rejected |
| `BENEFICIARY_INCIDENT` | Service disruption for beneficiary bank/payment mode |
| `CREDIT_CONFIRMATION` | Funds credited to your account balance |
| `LOW_BALANCE_ALERT` | Account balance below threshold |

### Signature verification (V2, HMAC-SHA256)

**Always verify the signature** before processing. Use the oldest active client secret. The signed string is `x-webhook-timestamp` + raw body, HMAC-SHA256, base64, compared with `x-webhook-signature`.

```javascript
// Node.js (Express)
const crypto = require("crypto");

app.post("/payout-webhook", express.raw({ type: "application/json" }), (req, res) => {
    const timestamp = req.headers["x-webhook-timestamp"];
    const signature = req.headers["x-webhook-signature"];
    const rawBody = req.body.toString();

    const computedSignature = crypto
        .createHmac("sha256", process.env.CASHFREE_PAYOUT_CLIENT_SECRET)
        .update(timestamp + rawBody)
        .digest("base64");

    if (computedSignature === signature) {
        const payload = JSON.parse(rawBody);
        // Route by payload.type
        res.status(200).send("OK");
    } else {
        res.status(400).send("Invalid signature");
    }
});
```

```python
import base64, hashlib, hmac

def verify_payout_webhook(request):
    raw_body = request.data.decode('utf-8')
    timestamp = request.headers['x-webhook-timestamp']
    signature = request.headers['x-webhook-signature']

    sign_data = timestamp + raw_body
    message = bytes(sign_data, 'utf-8')
    secret = bytes("<client-secret>", 'utf-8')

    computed = base64.b64encode(
        hmac.new(secret, message, digestmod=hashlib.sha256).digest()
    ).decode("utf-8")

    return computed == signature
```

### V2 payloads

TRANSFER_ACKNOWLEDGED:
```json
{
  "data": {
    "transfer_id": "JUNOB2018",
    "cf_transfer_id": "123456",
    "status": "SUCCESS",
    "status_code": "COMPLETED",
    "beneficiary_details": {
      "beneficiary_id": "JOHN18011",
      "beneficiary_instrument_details": {
        "bank_account_number": "7766671501729",
        "bank_ifsc": "SBIN0000003"
      }
    },
    "transfer_amount": 1,
    "transfer_service_charge": 1,
    "transfer_service_tax": 0.18,
    "transfer_mode": "BANK",
    "transfer_utr": "TESTR92023012200543116",
    "fundsource_id": "CASHFREE_1"
  },
  "event_time": "2024-07-25T17:43:37",
  "type": "TRANSFER_ACKNOWLEDGED"
}
```

TRANSFER_SUCCESS:
```json
{
  "data": {
    "transfer_id": "JUNOB2018",
    "cf_transfer_id": "123456",
    "status": "SUCCESS",
    "status_code": "SENT_TO_BENEFICIARY",
    "beneficiary_details": { "beneficiary_id": "JOHN18011" },
    "transfer_amount": 1,
    "transfer_mode": "BANK",
    "transfer_utr": "TESTR92023012200543116"
  },
  "event_time": "2024-07-25T17:43:37",
  "type": "TRANSFER_SUCCESS"
}
```

TRANSFER_FAILED:
```json
{
  "data": {
    "transfer_id": "JUNOB2018",
    "status": "FAILED",
    "status_code": "IMPS_MODE_FAIL",
    "status_description": "The beneficiary account does not support IMPS transfers.",
    "transfer_amount": 1,
    "transfer_mode": "BANK"
  },
  "event_time": "2024-07-25T17:43:37",
  "type": "TRANSFER_FAILED"
}
```

TRANSFER_REVERSED:
```json
{
  "data": {
    "transfer_id": "JUNOB2018",
    "status": "REVERSED",
    "status_code": "INVALID_ACCOUNT_FAIL",
    "transfer_amount": 1,
    "transfer_mode": "BANK"
  },
  "event_time": "2024-07-25T17:43:37",
  "type": "TRANSFER_REVERSED"
}
```

TRANSFER_REJECTED:
```json
{
  "data": {
    "transfer_id": "JUNOB2018",
    "status": "REJECTED",
    "status_code": "INVALID_MODE_FOR_PYID",
    "transfer_amount": 1,
    "transfer_mode": "BANK"
  },
  "event_time": "2024-07-25T17:43:37",
  "type": "TRANSFER_REJECTED"
}
```

BULK_TRANSFER_REJECTED:
```json
{
  "data": {
    "batch_transfer_id": "test_batch_transfer_id",
    "cf_batch_transfer_id": "123456",
    "status": "REJECTED"
  },
  "event_time": "2024-07-25T17:43:37",
  "type": "BULK_TRANSFER_REJECTED"
}
```

### V1 payloads (legacy)

TRANSFER_SUCCESS (V1):
```json
{
  "event": "TRANSFER_SUCCESS",
  "transferId": "TRANSFER_001",
  "referenceId": "123456",
  "utr": "P16111765023806",
  "acknowledged": 1,
  "eventTime": "2024-01-15T10:30:00Z",
  "signature": "base64_encoded_signature"
}
```

TRANSFER_FAILED (V1):
```json
{
  "event": "TRANSFER_FAILED",
  "transferId": "TRANSFER_001",
  "referenceId": "123456",
  "reason": "Beneficiary bank declined",
  "signature": "base64_encoded_signature"
}
```

TRANSFER_REVERSED (V1):
```json
{
  "event": "TRANSFER_REVERSED",
  "transferId": "TRANSFER_001",
  "referenceId": "123456",
  "eventTime": "2024-01-15T10:30:00Z",
  "reason": "Invalid account",
  "signature": "base64_encoded_signature"
}
```

CREDIT_CONFIRMATION (V1):
```json
{
  "event": "CREDIT_CONFIRMATION",
  "ledgerBalance": 50000,
  "amount": 10000,
  "utr": "UTR123456",
  "signature": "base64_encoded_signature"
}
```

LOW_BALANCE_ALERT (V1):
```json
{
  "event": "LOW_BALANCE_ALERT",
  "currentBalance": 500,
  "alertTime": "2024-01-15T10:30:00Z",
  "signature": "base64_encoded_signature"
}
```

## V1 legacy APIs

V1 base URLs: Production `https://payout-api.cashfree.com`, Sandbox `https://payout-gamma.cashfree.com`.

Call `/payout/v1/authorize` to get a Bearer token (valid for 6 minutes):

```bash
curl -X POST 'https://payout-api.cashfree.com/payout/v1/authorize' \
  -H 'X-Client-Id: <CLIENT_ID>' \
  -H 'X-Client-Secret: <CLIENT_SECRET>'
```

Response: `{ "data": { "token": "eyJ0eXA...", "expiry": 1564130052 } }`

Use it on later V1 requests as `Authorization: Bearer <token>`.

Direct transfer (V1) sends without pre-adding a beneficiary. This API will be retired soon: migrate to Transfers V2.

```bash
curl -X POST 'https://payout-api.cashfree.com/payout/v1/directTransfer' \
  -H 'Authorization: Bearer <TOKEN>' \
  -H 'Content-Type: application/json' \
  -d '{
    "amount": 100,
    "transferId": "DIRECT_001",
    "transferMode": "banktransfer",
    "beneDetails": {
      "bankAccount": "00111122233",
      "ifsc": "HDFC0000001",
      "name": "John Doe",
      "phone": "9876543210",
      "email": "johndoe@cashfree.com",
      "address1": "Bangalore"
    }
  }'
```

Card payout (V1):

```bash
curl -X POST 'https://payout-api.cashfree.com/payout/v1/cardPay' \
  -H 'Authorization: Bearer <TOKEN>' \
  -H 'Content-Type: application/json' \
  -d '{
    "amount": 100,
    "transferId": "CARD_001",
    "token": "4895379990484220",
    "name": "John Doe",
    "cardType": "credit",
    "networkType": "visa"
  }'
```

Get balance (V1):

```bash
curl -X GET 'https://payout-api.cashfree.com/payout/v1/getBalance' \
  -H 'Authorization: Bearer <TOKEN>'
```
