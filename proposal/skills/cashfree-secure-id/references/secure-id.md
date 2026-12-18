# Cashfree Secure ID reference

Setup, authentication, 2FA, every verification endpoint, webhooks, status codes and the frontend SDKs for Secure ID (identity verification, KYC, KYB, OCR, biometrics, digital onboarding).

Secure ID is a suite of REST APIs with sub-second response times. It is a backend integration: route API calls through your server. Frontend SDKs exist only for DigiLocker (React Native), Video KYC (Web, Android, iOS) and 1-Click Onboarding (Web, Android, iOS).

Product categories:

1. Core banking: Bank Account Verification (BAV, "penny drop": Cashfree credits ₹1 into the account; Sync/Async/Bulk), IFSC, Reverse Penny Drop, UPI Penny Drop, Mobile Penny Drop
2. Identity: PAN (Verify/Lite/360/Bulk), Aadhaar (via DigiLocker), Driving Licence, Passport, Voter ID
3. Business (KYB): GSTIN, CIN, Udyam, PAN to GSTIN, PAN to Udyam
4. OCR and biometric: Smart OCR, Face Liveness, Face Match, Name Match, Aadhaar Masking
5. Digital onboarding: KYC Links, 1-Click Onboarding, DigiLocker, E-Sign, Video KYC
6. Advanced: Mobile 360, Advanced Employment, Account Aggregator, Geocoding, Reverse Geocoding, IP Verification

## Environments and headers

| Environment | Base URL |
|---|---|
| Production | `https://api.cashfree.com/verification` |
| Sandbox | `https://sandbox.cashfree.com/verification` |

```
X-Client-Id: <YOUR_CLIENT_ID>
X-Client-Secret: <YOUR_CLIENT_SECRET>
x-api-version: 2024-12-01
Content-Type: application/json
```

`x-api-version: 2024-12-01` is required on every current (v2) Secure ID call. A few legacy PAN-era endpoints also accept `2022-10-26`. Send it on every request.

Optional header:

```
X-Cf-Signature: <RSA_ENCRYPTED_SIGNATURE>  (required if 2FA with public key is enabled)
```

Secure ID has its own API keys, generated in the Secure ID Dashboard. Payment Gateway or Payouts keys do not work here and return HTTP 401, which looks like a code bug. If the app also uses PG or Payouts, keep a separate pair (for example `CASHFREE_SECUREID_CLIENT_ID` / `CASHFREE_SECUREID_CLIENT_SECRET`). NEVER reuse `CASHFREE_PAYOUT_*` or `CASHFREE_APP_ID` / `CASHFREE_SECRET_KEY` for Secure ID calls. The per-product credentials table is in `../../cashfree-payments/references/getting-started.md`.

## Authentication

Send `X-Client-Id` and `X-Client-Secret` on every request.

```bash
curl -X POST 'https://sandbox.cashfree.com/verification/pan' \
  -H 'X-Client-Id: <CLIENT_ID>' \
  -H 'X-Client-Secret: <CLIENT_SECRET>' \
  -H 'x-api-version: 2024-12-01' \
  -H 'Content-Type: application/json' \
  -d '{ "pan": "ABCPV1234D" }'
```

Generate keys: Secure ID Dashboard, Developers, API Keys, Generate API Keys. Download and store them securely.

- A maximum of 10 API keys can be generated.
- Production keys require OTP authentication.
- Never share keys.

### Two-factor authentication (2FA)

Option 1, IP whitelisting: Secure ID Dashboard, Developers, Two-Factor Authentication, choose IP Whitelist, click Add IP Address and enter your IPv4 address.

- Only IPv4 is supported (not IPv6).
- Whitelist up to 25 IP addresses.
- Only production requires IP whitelisting.

Option 2, public key signature (dynamic IP): encrypt `clientId.timestamp` with RSA using the public key downloaded from the Dashboard and pass it in `X-Cf-Signature`. The signature is valid for 5 minutes.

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

## Bank account verification (BAV, "penny drop")

"Penny drop", "verify a bank account" and "validate a beneficiary before payout" all mean BAV: Cashfree deposits ₹1 into the account to confirm it is valid and active, and returns the name registered at the bank. Use the `/bank-account/*` endpoints.

**NEVER use Reverse Penny Drop (`/reverse-penny-drop`) for this.** RPD is the opposite direction: the account holder sends ₹1 from their own account via a UPI intent/QR/collect link (auto-refunded). It is for user self-verification during onboarding, not for validating a beneficiary you are about to pay. Different endpoint, payload and purpose. If the requirement is "verify/validate this bank account", use BAV.

Sync, `POST /bank-account/sync`: real-time. The result (`account_status`, `name_at_bank`, name-match score) is returned in the HTTP response. Default choice for a single interactive check.

```bash
curl -X POST 'https://sandbox.cashfree.com/verification/bank-account/sync' \
  -H 'X-Client-Id: <CLIENT_ID>' \
  -H 'X-Client-Secret: <CLIENT_SECRET>' \
  -H 'x-api-version: 2024-12-01' \
  -H 'Content-Type: application/json' \
  -d '{
    "bank_account": "026291800001191",
    "ifsc": "YESB0000262",
    "name": "John Doe",
    "phone": "9999999999"
  }'
```

Async, `POST /bank-account/async` (bulk / high volume): the POST returns only an acknowledgement with a `reference_id`, not the verification outcome. The result arrives by webhook (`BANK_ACCOUNT_VERIFICATION_SUCCESS` / `_REJECTED` / `_FAILED`) or by polling `GET /bank-account?reference_id=...`.

**NEVER treat the async submission response as the final result.** It only confirms the request was accepted. Implement a webhook handler (or poll the status endpoint) to capture the actual `account_status`. The sync endpoint returns the result inline; the async, bulk and RPD flows do not.

Cashfree does not support verification of Deutsche Bank and Paytm Payments Bank accounts. IMPS verifies only the first 5 characters of the IFSC code.

### BAV account status values

| Status | Description |
|---|---|
| `VALID` | Account successfully verified |
| `INVALID` | Account is invalid |
| `RECEIVED` | Request received, awaiting processing |
| `FAILED` | Transaction failed due to bank-side error |
| `REJECTED` | Transaction rejected |
| `PROCESSING` | Request being actively handled |
| `IN_PROCESS` | Validation actively ongoing |
| `CANCELLED` | Request terminated by user |
| `APPROVAL_PENDING` | Awaiting merchant approval |
| `PARTIALLY_APPROVED` | Some submitted data approved |
| `MANUALLY_REJECTED` | Explicitly reviewed and rejected |

### BAV account status codes

| Status Code | Description |
|---|---|
| `ACCOUNT_IS_VALID` | Bank account successfully verified |
| `FRAUD_ACCOUNT` | Fraudulent activity detected, account and IFSC blocked |
| `FAILED_AT_BANK` | Transaction failed at bank's end |
| `NPCI_UNAVAILABLE` | NPCI service currently unavailable |
| `CONNECTION_TIMEOUT` | Timeout connecting to bank |
| `SOURCE_BANK_DECLINED` | Source bank declined the transaction |
| `BENE_BANK_DECLINED` | Beneficiary bank declined |
| `IMPS_MODE_FAIL` | Could not process through IMPS mode |
| `BENEFICIARY_BANK_OFFLINE` | Beneficiary bank offline |
| `INVALID_ACCOUNT_FAIL` | Invalid account details |
| `INVALID_IFSC_FAIL` | Invalid IFSC code |
| `NRE_ACCOUNT_FAIL` | NRE account not supported |
| `ACCOUNT_BLOCKED` | Account is blocked |
| `INSUFFICIENT_BALANCE` | Insufficient merchant balance |

### BAV name match results

| Result | Description | Example Score |
|---|---|---|
| `DIRECT_MATCH` | Exact match | 100.00 |
| `GOOD_PARTIAL_MATCH` | Strong similarity, minor differences | 85.00 |
| `MODERATE_PARTIAL_MATCH` | Noticeable similarity, significant variations | 70.00 |
| `POOR_PARTIAL_MATCH` | Weak similarity | 38.00 |
| `NO_MATCH` | No recognisable similarity | 0.00 |

## PAN and GSTIN

PAN, `POST /pan`: checks PAN existence and returns the registered name and PAN type. The name comes from Income Tax Department records and may differ from the physical card.

```bash
curl -X POST 'https://sandbox.cashfree.com/verification/pan' \
  -H 'X-Client-Id: <CLIENT_ID>' \
  -H 'X-Client-Secret: <CLIENT_SECRET>' \
  -H 'x-api-version: 2024-12-01' \
  -H 'Content-Type: application/json' \
  -d '{
    "pan": "ABCPV1234D",
    "name": "John Doe",
    "verification_id": "PAN_001"
  }'
```

GSTIN, `POST /gstin`: verifies a GSTIN and returns business registration details.

```bash
curl -X POST 'https://sandbox.cashfree.com/verification/gstin' \
  -H 'X-Client-Id: <CLIENT_ID>' \
  -H 'X-Client-Secret: <CLIENT_SECRET>' \
  -H 'x-api-version: 2024-12-01' \
  -H 'Content-Type: application/json' \
  -d '{
    "GSTIN": "29AAICP2912R1ZR",
    "business_name": "Business Name",
    "verification_id": "GSTIN_001"
  }'
```

## DigiLocker flow

1. Verify account, `POST /digilocker/verify-account`: check whether Aadhaar/mobile is linked with DigiLocker.
2. Create URL, `POST /digilocker`: generate a time-sensitive consent URL (valid 10 minutes).
3. Redirect: the user logs in with Aadhaar/mobile, enters an OTP and approves consent.
4. Get document, `GET /digilocker/document/{document_type}`: fetch a verified document (Aadhaar, PAN, DL).
5. Status: delivered by the `DIGILOCKER_VERIFICATION_*` webhook. There is no `GET /digilocker/status` endpoint.

The sandbox DigiLocker flow requires real Aadhaar numbers. Mock details are not supported.

| Status | Description |
|---|---|
| `PENDING` | User hasn't completed verification |
| `AUTHENTICATED` | User logged in and gave consent |
| `EXPIRED` | Link expired before completion |
| `CONSENT_DENIED` | User rejected consent |

## All endpoints

Core banking:

- BAV Async (V2): `POST /bank-account/async`, async verification via webhook/polling
- Bulk BAV (V2): `POST /bank-account/bulk`, up to 10,000 records
- Get BAV Status (V2): `GET /bank-account`, by `reference_id` or `user_id` (same endpoint returns single and bulk async results)
- IFSC Verification: `POST /ifsc`, verifies IFSC and returns bank branch details
- Reverse Penny Drop (RPD): `POST /reverse-penny-drop`. The account holder sends ₹1 from their own account via a UPI intent/QR/collect link (auto-refunded) and Cashfree returns the verified account details. Opposite direction to BAV. Use it for user self-verification during onboarding, not to validate a beneficiary before payout (use `/bank-account/sync` or `/async`). The result is async via the `RPD_BANK_ACCOUNT_VERIFICATION_*` webhook. Link valid 10 minutes. There is no separate RPD-status endpoint.
- UPI Penny Drop: `POST /upi/penny-drop`, sends ₹1 to a VPA and returns bank account info
- Mobile Penny Drop: `POST /mobile/penny-drop`, sends ₹1 to a mobile and returns bank account info

Identity:

- PAN Lite: `POST /pan-lite`, validates PAN, returns unique identifier, name, DOB
- PAN Advance (a.k.a. PAN 360): `POST /pan/advance`, comprehensive PAN + masked Aadhaar/email/mobile (~45% fill rate)
- Verify PAN in Bulk: `POST /pan/bulk`
- Get PAN Status (single and bulk): `GET /pan/{reference_id}`
- Driving Licence: `POST /driving-license`, validity, type, issue date, expiry date
- Passport: `POST /passport`, Indian passports only (file number)
- Voter ID: `POST /voter-id`, EPIC number, constituency details
- Vehicle RC: `POST /vehicle-rc`, vehicle registration certificate details

```bash
curl -X POST 'https://sandbox.cashfree.com/verification/driving-license' \
  -H 'X-Client-Id: <CLIENT_ID>' -H 'X-Client-Secret: <CLIENT_SECRET>' \
  -H 'x-api-version: 2024-12-01' \
  -H 'Content-Type: application/json' \
  -d '{ "dl_number": "KA0120198900984", "dob": "1994-08-05", "verification_id": "DL_001" }'
```

Business (KYB):

- CIN Verification: `POST /cin`, incorporation date, director details, CIN status
- Udyam Verification: `POST /udyam`, Udyam reference number
- Fetch GSTIN with PAN: `POST /pan-gstin`, list of GSTINs for a PAN
- Fetch Udyam with PAN: `POST /pan-udyam`, list of Udyam numbers for a PAN

OCR and biometric:

- Face Liveness: `POST /face-liveness` (multipart/form-data), checks for a real human face, prevents spoofing
- Face Match: `POST /face-match` (multipart/form-data), compares two images or validates against an ID
- Name Match: `POST /name-match`, compares two names (scores below)
- Smart OCR: `POST /bharat-ocr` (multipart/form-data), extracts structured fields from PAN, Aadhaar, DL, Passport, Voter ID, Vehicle RC, Cancelled Cheque, Invoice. Includes fraud detection
- Aadhaar Masking: `POST /aadhaar-masking` (multipart/form-data), masks the first 8 digits, disables QR

Name match scores:

| Score | Reason | Example |
|---|---|---|
| 1.00 | `DIRECT_MATCH` | JOHN DOE vs JOHN DOE |
| 0.93 | `GOOD_PARTIAL_MATCH` | JOHN DOE vs JOHN DE |
| 0.77 | `MODERATE_PARTIAL_MATCH` | JOHN DOE vs JOHN |
| 0.53 | `POOR_PARTIAL_MATCH` | JOHN DOE vs J DO |
| 0.00 | `NO_MATCH` | JOHN DOE vs DO |

Digital onboarding:

- KYC Links, generate: `POST /form`
- KYC Links, static: `POST /form/static-link`
- KYC Links, status: by the `KYC_LINK_*` webhook (no status GET endpoint)
- E-Sign, upload document: `POST /esignature/document`
- E-Sign, create request: `POST /esignature`
- E-Sign, status: by the `E_SIGN_VERIFICATION_*` webhook
- Video KYC, create user: `POST /user`
- Video KYC, initiate: `POST /vkyc`
- Video KYC, auth token (to init the SDK): `POST /oauth/token`
- Video KYC, status: by the `VKYC_*` webhook
- 1-Click Onboarding, data availability: `POST /user/data-availability`
- 1-Click Onboarding, initiate OAuth: `POST /oauth2/session`
- 1-Click Onboarding, access token: `POST /oauth2/generate-token`
- 1-Click Onboarding, fetch user details: `GET /oauth2/user-details`

Advanced:

- Mobile 360, send OTP: `POST /mobile360/otp/send`
- Mobile 360, verify OTP: `POST /mobile360/otp/verify`. Returns personal details, bank account, UAN employment, PAN, credit score, risk intelligence, mobile intelligence
- Advanced Employment: `POST /advance-employment`, employment details, joining/exit date, Aadhaar linkage
- Account Aggregator, request consent: `POST /aa/consent`
- Account Aggregator, request financial info: `POST /aa/fi`
- Account Aggregator, consent / FI status: by the `AA_CONSENT_VERIFICATION_*` webhook
- Reverse Geocoding: `POST /reverse-geocoding`, coordinates to readable location
- IP Verification: `POST /ip`, IP address details for location-based authentication

## Webhooks

Configure: Merchant Dashboard, Developers, Webhooks (under the Secure ID card). Click Add Webhook URL, enter an HTTPS endpoint, click Test & Add Webhook.

| Service | Events |
|---|---|
| Bank Account Verification | `BANK_ACCOUNT_VERIFICATION_SUCCESS`, `BANK_ACCOUNT_VERIFICATION_REJECTED`, `BANK_ACCOUNT_VERIFICATION_FAILED` |
| Reverse Penny Drop | `RPD_BANK_ACCOUNT_VERIFICATION_SUCCESS`, `RPD_BANK_ACCOUNT_VERIFICATION_FAILURE`, `RPD_BANK_ACCOUNT_VERIFICATION_EXPIRED` |
| DigiLocker | `DIGILOCKER_VERIFICATION_SUCCESS`, `DIGILOCKER_VERIFICATION_LINK_EXPIRED`, `DIGILOCKER_VERIFICATION_CONSENT_DENIED`, `DIGILOCKER_VERIFICATION_FAILURE` |
| E-Sign | `E_SIGN_VERIFICATION_SUCCESS`, `E_SIGN_VERIFICATION_FAILURE`, `E_SIGN_VERIFICATION_EXPIRED` |
| KYC Links | `KYC_LINK_ACTION_PERFORMED`, `KYC_LINK_SUCCESS`, `KYC_LINK_EXPIRED` |
| Video KYC | `VKYC_USER_LINK_GENERATED`, `VKYC_USER_CALL_COMPLETED`, `VKYC_AUDITOR_REVIEW_COMPLETED` (and more, below) |
| Account Aggregator | `AA_CONSENT_VERIFICATION_SUCCESS`, `AA_CONSENT_VERIFICATION_REVOKED`, `AA_CONSENT_VERIFICATION_REJECTED`, `AA_CONSENT_VERIFICATION_EXPIRED` |

CONFLICT: the E-Sign event is `E_SIGN_VERIFICATION_SUCCESS` in the table above but `ESIGN_VERIFICATION_SUCCESS` in the E-Sign payload below. Confirm the real `event_type`.

**ALWAYS verify the webhook signature** before processing. The signed string is `x-webhook-timestamp` + raw body, HMAC-SHA256, base64, compared with `x-webhook-signature`.

```javascript
// Node.js — HMAC-SHA256 signature verification
const crypto = require('crypto');

function verifySecureIdWebhook(req) {
  const rawBody = req.body.toString();
  const timestamp = req.headers['x-webhook-timestamp'];
  const signature = req.headers['x-webhook-signature'];

  const computed = crypto
    .createHmac('sha256', process.env.CASHFREE_SECUREID_CLIENT_SECRET)
    .update(timestamp + rawBody)
    .digest('base64');

  return computed === signature;
}
```

### Payloads

BAV success:

```json
{
  "signature": "signature",
  "event_type": "BANK_ACCOUNT_VERIFICATION_SUCCESS",
  "event_time": "2023-07-19 10:46:16",
  "version": "v2",
  "data": {
    "reference_id": 1294785793,
    "user_id": "123123",
    "name_at_bank": "John Doe",
    "amount_deposited": "1.04",
    "bank_name": "YES BANK",
    "utr": "404223241811",
    "name_match_score": "90.00",
    "name_match_result": "GOOD_PARTIAL_MATCH",
    "account_status": "VALID",
    "account_status_code": "ACCOUNT_IS_VALID"
  }
}
```

BAV rejected:

```json
{
  "signature": "signature",
  "event_type": "BANK_ACCOUNT_VERIFICATION_REJECTED",
  "event_time": "2023-07-19 10:46:16",
  "version": "v2",
  "data": {
    "reference_id": 1294785793,
    "user_id": "123123",
    "account_status": "REJECTED",
    "account_status_code": "INSUFFICIENT_BALANCE"
  }
}
```

DigiLocker success:

```json
{
  "event_type": "DIGILOCKER_VERIFICATION_SUCCESS",
  "event_time": "2006-01-02T15:04:05Z",
  "version": "v1",
  "data": {
    "user_details": { "name": "John Doe", "dob": "02-02-1995", "gender": "M", "eaadhaar": "Y", "mobile": "9999999999" },
    "status": "AUTHENTICATED",
    "document_requested": ["AADHAAR", "PAN", "DRIVING_LICENSE"],
    "document_consent": ["AADHAAR", "PAN", "DRIVING_LICENSE"],
    "document_consent_validity": "2025-09-30T07:10:00Z",
    "verification_id": "ABC00123",
    "reference_id": 12345
  }
}
```

E-Sign success:

```json
{
  "event_type": "ESIGN_VERIFICATION_SUCCESS",
  "event_time": "2023-07-19 10:46:16",
  "version": "v1",
  "data": {
    "status": "SUCCESS",
    "reference_id": 32,
    "verification_id": "ABC00123",
    "document_id": 36,
    "signers": [
      { "name": "John Doe", "status": "SUCCESS", "is_notified": true }
    ],
    "signed_doc_url": "SIGNED_DOC_URL"
  }
}
```

KYC link action performed:

```json
{
  "signature": "3YdAGMqBPDgWqy4zteRad/MoCmH59cm+93sogQWhOa8=",
  "event_type": "KYC_LINK_ACTION_PERFORMED",
  "event_time": "2024-02-15 16:53:15",
  "version": "v1",
  "data": {
    "name": "Test",
    "phone": "9999999999",
    "email": "test@cashfree.com",
    "verification_id": "testverificationid",
    "reference_id": 235461,
    "form_status": "RECEIVED",
    "verification_details": [
      { "reference_id": 234, "type": "OFFLINE_AADHAAR_VERIFICATION", "status": "SUCCESS" },
      { "reference_id": 0, "type": "PANDETAILS_VERIFICATION", "status": "RECEIVED" }
    ]
  }
}
```

Video KYC events:

| Event | Description |
|---|---|
| `VKYC_USER_LINK_GENERATED` | VKYC link generated for user |
| `VKYC_USER_LINK_EXPIRED` | VKYC link expired |
| `VKYC_USER_AADHAAR_VERIFIED` | User's Aadhaar verified |
| `VKYC_USER_CALL_SCHEDULED` | VKYC call scheduled |
| `VKYC_USER_PRECHECK_FAILED` | Pre-verification checks failed |
| `VKYC_USER_CALL_QUEUED` | User waiting in queue for agent |
| `VKYC_USER_CALL_STARTED` | VKYC call started |
| `VKYC_USER_DROPOFF_FROM_CALL` | User dropped off |
| `VKYC_USER_CALL_COMPLETED` | VKYC call completed |
| `VKYC_AUDITOR_REVIEW_COMPLETED` | Auditor approved or rejected VKYC packet |

## Frontend SDKs

### DigiLocker React Native SDK

```bash
npm install @cashfreepayments/react-native-digilocker
# iOS: cd ios && pod install
```

Requirements: Android SDK 19+, iOS deployment target 10.3+

```jsx
import { DigiLockerProvider, useDigiLocker } from '@cashfreepayments/react-native-digilocker';

function App() {
  return <DigiLockerProvider>{/* App content */}</DigiLockerProvider>;
}

const { verify } = useDigiLocker();

verify(url, redirectUrl, {
  userFlow: 'signin',  // or 'signup'
  onSuccess: (data) => console.log(data),
  onError: (error) => console.error(error),
  onCancel: () => console.log('cancelled')
});
```

### Video KYC SDK

Web:
```html
<!-- Production -->
<script src="https://vssdk-prod.cashfree.com/vkyc-sdk/prod/1.0.0/index.js"></script>
<!-- Sandbox -->
<script src="https://vssdk-prod.cashfree.com/vkyc-sdk/gamma/1.0.0/index.js"></script>
```

```javascript
const vkyc = CFVKYC({
  srcUrl: "https://forms.cashfree.com/verification/<shortCode>",
  oAuthToken: "<OAuth Token>",
  callback: (response) => console.log("VKYC Response:", response),
});
vkyc.closeSDK(); // Close programmatically
```

Android:
```kotlin
// settings.gradle.kts
repositories { maven { url = URI("https://maven.cashfree.com/release") } }

// build.gradle.kts
dependencies { implementation("com.cashfree.vrs:kyc-verification:1.0.4") }

val verificationService = CFVerificationService.Builder().setContext(this).build()
verificationService.setKycVerificationCallback(object : CFVerificationCallback {
    override fun onVerificationResponse(response: CFVerificationResponse) { /* handle */ }
    override fun onErrorResponse(error: CFErrorResponse) { /* handle */ }
    override fun onVKycCloseResponse(response: CFVKycCloseResponse) { /* handle */ }
})
verificationService.doVerification(kycUrl, token)
```

iOS:
```swift
// Add package: https://github.com/cashfree/KycVerificationSdk.git
// Requirements: iOS 13.0+, Swift 5.0+, Xcode 14.0+

let kycService = CFVerificationService.getInstance()
func onVerificationCompletion(verificationResponse: CFVerificationResponse) {
    if verificationResponse.status == "SUCCESS" {
        print("Verification successful")
    }
}
```

CONFLICT: the Android and iOS snippets above init with `CFVerificationService` (`Builder()` / `getInstance()`), while `versions.md` says Android init is `CashfreeKycSdk.initialize(...)` + `CashfreeKycSdk.startKycVerification(...)` and iOS is `CFVerificationService.Builder()…build()`. Confirm the current init API.

### 1-Click Onboarding

Web:
```html
<script src="https://vssdk-prod.cashfree.com/vsvault/prod/1.0.0/index.js"></script>
```

```javascript
const cf = CF1ClickOnboarding({
  sessionId: newId,
  successCb: (data) => console.log("Success:", data),
  errorCb: (error) => console.error("Error:", error),
  mode: "production"
});
cf.closeSDK();
```

Android:
```kotlin
dependencies { implementation("com.cashfree.vrs:kyc-verification:1.0.4") }

verificationService.set1ClickOnboardingCallback(object : CF1ClickOnboardingCallback {
    override fun onVerification(response: CF1ClickOnboardingResponse) { /* handle */ }
})
```
