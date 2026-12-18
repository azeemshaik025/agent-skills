# Mobile SDKs

Cashfree checkout in Android, iOS, Flutter, React Native, Cordova and Capacitor apps: install, session, web checkout, UPI Intent, callbacks, backend verification, common mistakes. For browsers use `references/web-checkout.md`.

Backend-only SDK use is in `references/backend-sdks.md`; server-to-server calls without SDK UI use the REST API (`references/rest-api.md`). This file replaces the old mobile SDK SKILL and REFERENCE docs. Webhooks: `references/webhooks.md`.

## Architecture

```
1. Create Order (your backend server)
       ↓
2. Open Checkout (mobile SDK on device)
       ↓
3. Confirm Payment (your backend server + webhooks)
```

- Step 1: always server-side. Backend calls `POST /orders`, receives `payment_session_id`, sends it and `order_id` to the app.
- Step 2: always client-side. The SDK uses `payment_session_id` to open checkout.
- Step 3: always server-side. Backend verifies via `GET /orders/{order_id}` and webhooks.

| Object | Description |
|---|---|
| **Order** | Created server-side via `POST /orders`. Returns `payment_session_id`. |
| **CFSession** | SDK session object. Wraps `payment_session_id`, `order_id`, environment. Built per platform. |
| **CFWebCheckoutPayment** | SDK checkout object for the full payment page (all methods). |
| **CFUPIIntentCheckoutPayment** | SDK checkout object for native UPI app selection. |
| **onVerify callback** | Payment likely succeeded. Must verify from backend. |
| **onError callback** | Payment failed or errored. |

| Platform | Package | Latest SDK |
|---|---|---|
| **Android** | `com.cashfree.pg:api` (Maven) | `2.4.0` (Android SDK 19+) |
| **iOS** | `CashfreePG` (SPM / CocoaPods) | `2.4.0` (iOS 11+) |
| **Flutter** | `flutter_cashfree_pg_sdk` (pub.dev) | `2.4.0+52` |
| **React Native** | `react-native-cashfree-pg-sdk` (npm) | `2.4.0` |
| **Cordova** | `cordova-plugin-cashfree-pg` (npm) | `1.1.0` |

| Flow | Description | Use case |
|---|---|---|
| **Web Checkout** | WebView-based page with all payment methods (cards, UPI, NB, wallets, EMI, paylater) | Default choice |
| **UPI Intent** | Native screen showing installed UPI apps | Native UPI-only experience |

Decision rules:
- All payment methods: Web Checkout (`CFWebCheckoutPayment`).
- Native UPI app selection: UPI Intent (`CFUPIIntentCheckoutPayment`).
- Android native: `com.cashfree.pg:api` via Gradle. iOS native: `CashfreePG` via SPM or CocoaPods. Flutter: `flutter_cashfree_pg_sdk` via pub.dev.
- React Native / Expo: `react-native-cashfree-pg-sdk`. For Expo run `npx expo prebuild`; Expo Go is NOT supported.
- Cordova / Ionic: `cordova-plugin-cashfree-pg`.
- Capacitor / Ionic Capacitor: `capacitor-plugin-cashfree-pg` (dedicated Capacitor 7+ plugin; install alongside `cashfree-pg-api-contract`).

Register the callback BEFORE `doPayment()`, in the right lifecycle method:
- Android: `onCreate()`
- iOS: `viewDidLoad()`
- Flutter: `initState()`
- React Native: `componentDidMount()` (remove in `componentWillUnmount()`)
- Cordova: `onDeviceReady()`

## Security rules

- **NEVER** expose `x-client-secret` in mobile app code. The SDK authenticates via `payment_session_id`.
- **NEVER** call `POST /orders` from the mobile app. Create orders server-side only.
- **CRITICAL:** **NEVER** fulfill on the `onVerify` callback alone. Verify via `GET /orders/{order_id}` from the backend. `onVerify` does NOT guarantee success.
- **NEVER** skip webhook signature verification.

## Core flow: web checkout

### Step 1: create the order (backend)

```
POST /orders
Headers: x-client-id, x-client-secret, x-api-version: 2026-01-01
```

```json
{
  "order_amount": 100.00,
  "order_currency": "INR",
  "customer_details": {
    "customer_id": "customer_123",
    "customer_phone": "9999999999"
  },
  "order_meta": {
    "return_url": "https://yoursite.com/return?order_id=order_123"
  }
}
```

Extract `payment_session_id` and `order_id` and send them to the app.

### Step 2: open checkout

Android (Kotlin):

```kotlin
// Install: implementation 'com.cashfree.pg:api:2.4.0' in build.gradle

// Set callback in onCreate (BEFORE doPayment)
CFPaymentGatewayService.getInstance().setCheckoutCallback(this)

// Create session + initiate checkout
val cfSession = CFSessionBuilder()
    .setEnvironment(CFSession.Environment.SANDBOX) // or .PRODUCTION
    .setPaymentSessionID(paymentSessionId)
    .setOrderId(orderId)
    .build()

val cfWebCheckoutPayment = CFWebCheckoutPaymentBuilder()
    .setSession(cfSession)
    .build()

CFPaymentGatewayService.getInstance().doPayment(this@YourActivity, cfWebCheckoutPayment)
```

```kotlin
// Implement CFCheckoutResponseCallback in your Activity
override fun onPaymentVerify(orderID: String) {
    // Verify from backend — don't fulfill here
}

override fun onPaymentFailure(cfErrorResponse: CFErrorResponse, orderID: String) {
    // Handle failure
}
```

### Step 3: handle the callback

- `onVerify(orderID)`: payment likely succeeded. MUST verify from the backend before fulfilling.
- `onError(errorResponse, orderID)`: payment failed. Show an appropriate message.

| Platform | Success callback | Failure callback |
|---|---|---|
| Android (Kotlin/Java) | `onPaymentVerify(orderID: String)` | `onPaymentFailure(error, orderID)` |
| iOS (Swift) | `verifyPayment(order_id: String)` | `onError(error, order_id)` |
| Flutter | `verifyPayment(String orderId)` | `onError(CFErrorResponse, String)` |
| React Native | `onVerify(orderID: string)` | `onError(error, orderID)` |
| Cordova | `onVerify(result.orderID)` | `onError(error.orderID)` |

### Step 4: verify payment (backend, MANDATORY)

The app passes the `order_id` to your backend, which fetches the real order status from Cashfree. Never fulfill on the mobile callback alone.

```
SDK fires onVerify(orderID)
    → Mobile app calls your backend: GET /api/verify?order_id=xxx
        → Your backend calls Cashfree: GET /pg/orders/{order_id}
            → Check order_status == "PAID"
                → Fulfill or reject
```

Your backend calls `GET /orders/{order_id}` (or the SDK equivalent):

```javascript
// Node.js backend (cashfree-pg v5)
const response = await cashfree.PGFetchOrder(orderId);
const status = response.data.order_status; // "PAID" | "ACTIVE" | "EXPIRED"
```

```python
# Python backend (cashfree-pg v6+)
response = cashfree.PGFetchOrder(order_id, None, None)
status = response.data.order_status
```

```java
// Java backend
ApiResponse<OrderEntity> response = cashfree.PGFetchOrder(orderId, null, null, null);
String status = response.getData().getOrderStatus(); // "PAID"
```

```go
// Go backend (cashfree-pg v6+)
response, _, err := cashfree.PGFetchOrder(orderId, nil, nil, nil)
```

As an endpoint the app calls:

```javascript
// Node.js (cashfree-pg v5)
app.get('/api/verify', async (req, res) => {
  const response = await cashfree.PGFetchOrder(req.query.order_id);
  res.json({ order_status: response.data.order_status });
});
```

```python
# Python (Flask) — cashfree-pg v6+
@app.route('/api/verify')
def verify():
    response = cashfree.PGFetchOrder(request.args['order_id'], None, None)
    return jsonify({"order_status": response.data.order_status})
```

| `order_status` | Meaning |
|---|---|
| `PAID` | Payment completed, safe to fulfill |
| `ACTIVE` | Still awaiting payment |
| `EXPIRED` | No successful payment |

For payment-level status use `PGOrderFetchPayments(orderId)`:

| `payment_status` | Meaning |
|---|---|
| `SUCCESS` | Payment completed |
| `FAILED` | Payment failed |
| `PENDING` | Awaiting confirmation (late authorization) |
| `NOT_ATTEMPTED` | No attempt made |
| `USER_DROPPED` | User abandoned checkout |

### Step 5: process webhooks

Set `notify_url` in Create Order. Verify webhook signatures before processing. See `references/webhooks.md`.

### Callback to backend call, per platform

Android (Kotlin):
```kotlin
override fun onPaymentVerify(orderID: String) {
    // Call your backend
    yourApi.verifyOrder(orderID) { status ->
        if (status == "PAID") showSuccess() else showFailure()
    }
}
```

Android (Java):
```java
@Override
public void onPaymentVerify(String orderID) {
    // Call your backend endpoint with orderID
    yourApi.verifyOrder(orderID, new Callback() {
        public void onResult(String status) {
            if ("PAID".equals(status)) showSuccess(); else showFailure();
        }
    });
}
```

iOS (Swift):
```swift
func verifyPayment(order_id: String) {
    // Call your backend
    YourAPI.verifyOrder(orderId: order_id) { status in
        DispatchQueue.main.async {
            if status == "PAID" { self.showSuccess() } else { self.showFailure() }
        }
    }
}
```

Flutter (Dart):
```dart
void verifyPayment(String orderId) async {
  final status = await yourApi.verifyOrder(orderId);
  if (status == "PAID") {
    // show success
  } else {
    // show failure
  }
}
```

React Native (TypeScript):
```typescript
onVerify(orderID: string): void {
  fetch(`/api/verify?order_id=${orderID}`)
    .then(res => res.json())
    .then(data => {
      if (data.order_status === "PAID") { /* show success */ }
      else { /* show failure */ }
    });
}
```

Cordova (JavaScript):
```javascript
onVerify: function (result) {
  fetch('/api/verify?order_id=' + result.orderID)
    .then(res => res.json())
    .then(data => {
      if (data.order_status === "PAID") { /* success */ } else { /* failure */ }
    });
}
```

## Android

Installation:

```groovy
// build.gradle (app)
implementation 'com.cashfree.pg:api:2.4.0'
```

Complete sample (Java, web checkout):

```java
package com.cashfree.sdk_sample;

import android.os.Bundle;
import android.util.Log;
import androidx.appcompat.app.AppCompatActivity;
import com.cashfree.pg.api.CFPaymentGatewayService;
import com.cashfree.pg.core.api.CFSession;
import com.cashfree.pg.core.api.callback.CFCheckoutResponseCallback;
import com.cashfree.pg.core.api.exception.CFException;
import com.cashfree.pg.core.api.utils.CFErrorResponse;
import com.cashfree.pg.core.api.webcheckout.CFWebCheckoutPayment;

public class WebCheckoutActivity extends AppCompatActivity implements CFCheckoutResponseCallback {
    String orderID = "ORDER_ID";
    String paymentSessionID = "TOKEN";
    CFSession.Environment cfEnvironment = CFSession.Environment.PRODUCTION;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setContentView(R.layout.activity_checkout);
        try {
            CFPaymentGatewayService.getInstance().setCheckoutCallback(this);
            doWebCheckoutPayment();
        } catch (CFException e) {
            e.printStackTrace();
        }
    }

    private void doWebCheckoutPayment() throws CFException {
        CFSession cfSession = new CFSession.CFSessionBuilder()
            .setEnvironment(cfEnvironment)
            .setPaymentSessionID(paymentSessionID)
            .setOrderId(orderID)
            .build();

        CFWebCheckoutPayment cfWebCheckoutPayment = new CFWebCheckoutPayment.CFWebCheckoutPaymentBuilder()
            .setSession(cfSession)
            .build();

        CFPaymentGatewayService.getInstance().doPayment(this, cfWebCheckoutPayment);
    }

    @Override
    public void onPaymentVerify(String orderID) {
        Log.d("WebCheckout", "Verify payment: " + orderID);
    }

    @Override
    public void onPaymentFailure(CFErrorResponse cfErrorResponse, String orderID) {
        Log.e("WebCheckout", "Failed: " + cfErrorResponse.getMessage());
    }
}
```

UPI Intent checkout (Kotlin):

```kotlin
// Theme (optional)
val cfTheme = CFIntentThemeBuilder()
    .setPrimaryTextColor("#000000")
    .setBackgroundColor("#FFFFFF")
    .build()

// Select specific UPI apps (optional — omit to show all)
val cfupiIntentCheckout = CFUPIIntentBuilder()
    .setOrder(Arrays.asList(CFUPIIntentCheckout.CFUPIApps.BHIM, CFUPIIntentCheckout.CFUPIApps.PHONEPE))
    // OR by package name:
    // .setOrderUsingPackageName(Arrays.asList("com.dreamplug.androidapp", "in.org.npci.upiapp"))
    .build()

val cfupiIntentCheckoutPayment = CFUPIIntentPaymentBuilder()
    .setSession(cfSession)
    .setCfUPIIntentCheckout(cfupiIntentCheckout)
    .setCfIntentTheme(cfTheme)
    .build()

CFPaymentGatewayService.getInstance().doPayment(this@YourActivity, cfupiIntentCheckoutPayment)
```

## iOS

Installation, Swift Package Manager (recommended):
1. Xcode → **File > Add Package Dependencies**.
2. Enter: `https://github.com/cashfree/core-ios-sdk.git`
3. Select **Up to Next Major Version**.
4. Add `CashfreePG` product.

CocoaPods:
```ruby
pod 'CashfreePG', '2.4.0'
```
Then: `pod install`

Configuration (required for UPI). Add to `info.plist`:
```xml
<key>LSApplicationQueriesSchemes</key>
<array>
    <string>amazonpay</string>
    <string>upi</string>
    <string>credpay</string>
    <string>bhim</string>
    <string>paytmmp</string>
    <string>phonepe</string>
    <string>tez</string>
    <string>navipay</string>
    <string>mobikwik</string>
    <string>myairtel</string>
    <string>popclubapp</string>
    <string>super</string>
    <string>kiwi</string>
    <string>simplypayupi</string>
    <string>whatsapp</string>
</array>
```

Complete sample (Swift, web checkout):

```swift
import CashfreeAnalyticsSDK
import CashfreePG
import CashfreePGCoreSDK
import CashfreePGUISDK

class ViewController: UIViewController, CFResponseDelegate {
    let pgService = CFPaymentGatewayService.getInstance()

    override func viewDidLoad() {
        super.viewDidLoad()
        pgService.setCallback(self) // Set callback in viewDidLoad
    }

    @IBAction func webCheckoutButtonTapped(_ sender: Any) {
        do {
            let session = try CFSession.CFSessionBuilder()
                .setPaymentSessionId(payment_session_id)
                .setOrderID(order_id)
                .setEnvironment(.SANDBOX) // or .PRODUCTION
                .build()
            let webCheckoutPayment = try CFWebCheckoutPayment.CFWebCheckoutPaymentBuilder()
                .setSession(session)
                .build()
            try pgService.doPayment(webCheckoutPayment, viewController: self)
        } catch let e {
            let err = e as! CashfreeError
            print(err.description)
        }
    }

    func onError(_ error: CFErrorResponse, order_id: String) {
        print("Error: \(error.message ?? "unknown")")
    }

    func verifyPayment(order_id: String) {
        print("Verify payment: \(order_id)")
        // Call your backend to verify via GET /orders/{order_id}
    }
}
```

UPI Intent checkout (Swift):

```swift
let upiIntentPayment = try CFUPIIntentCheckoutPayment.CFUPIIntentCheckoutPaymentBuilder()
    .setSession(session)
    .build()
try pgService.doPayment(upiIntentPayment, viewController: self)
```

## Flutter

Installation:

```yaml
# pubspec.yaml
dependencies:
  flutter_cashfree_pg_sdk: 2.4.0+52
```

iOS configuration: add the same `LSApplicationQueriesSchemes` to the iOS `info.plist` (see iOS above).

Complete sample (Dart, web checkout):

```dart
class _MyAppState extends State<MyApp> {
  var cfPaymentGatewayService = CFPaymentGatewayService();

  @override
  void initState() {
    super.initState();
    cfPaymentGatewayService.setCallback(verifyPayment, onError);
  }

  void verifyPayment(String orderId) {
    print("Verify payment: $orderId");
    // Call your backend to verify
  }

  void onError(CFErrorResponse errorResponse, String orderId) {
    print(errorResponse.getMessage());
  }

  webCheckout() async {
    try {
      var session = CFSessionBuilder()
          .setEnvironment(CFEnvironment.SANDBOX)
          .setOrderId(orderId)
          .setPaymentSessionId(paymentSessionId)
          .build();

      var cfWebCheckout = CFWebCheckoutPaymentBuilder().setSession(session!).build();
      cfPaymentGatewayService.doPayment(cfWebCheckout);
    } on CFException catch (e) {
      print(e.message);
    }
  }
}
```

UPI Intent checkout (Dart):

```dart
upiCheckout() async {
  try {
    var session = CFSessionBuilder()
        .setEnvironment(CFEnvironment.SANDBOX)
        .setOrderId(orderId)
        .setPaymentSessionId(paymentSessionId)
        .build();

    var cfUPIIntentCheckout = CFUPIIntentCheckoutPaymentBuilder()
        .setSession(session!)
        .build();
    cfPaymentGatewayService.doPayment(cfUPIIntentCheckout);
  } on CFException catch (e) {
    print(e.message);
  }
}
```

## React Native

Installation:

```bash
npm install react-native-cashfree-pg-sdk
# or: yarn add react-native-cashfree-pg-sdk

# Expo:
npx expo install react-native-cashfree-pg-sdk
npx expo install expo-dev-client
npx expo prebuild  # mandatory — Expo Go is NOT supported
npx expo run:android  # or run:ios
```

iOS configuration: add `LSApplicationQueriesSchemes` to `info.plist` (see iOS above), then:
```bash
cd ios && pod install --repo-update
```

Complete sample (TypeScript, web checkout):

```typescript
import {
  CFEnvironment,
  CFSession,
  CFThemeBuilder,
  CFWebCheckoutPayment,
  CFPaymentGatewayService,
  CFErrorResponse,
} from 'react-native-cashfree-pg-sdk';

export default class App extends Component {
  componentDidMount() {
    CFPaymentGatewayService.setCallback({
      onVerify(orderID: string): void {
        console.log('Verify payment:', orderID);
        // Call backend to verify
      },
      onError(error: CFErrorResponse, orderID: string): void {
        console.log('Error:', JSON.stringify(error), 'OrderID:', orderID);
      },
    });
  }

  componentWillUnmount() {
    CFPaymentGatewayService.removeCallback();
  }

  async startWebCheckout() {
    try {
      const session = new CFSession('payment_session_id', 'order_id', CFEnvironment.SANDBOX);
      const payment = new CFWebCheckoutPayment(session);
      CFPaymentGatewayService.doWebPayment(payment);
    } catch (e: any) {
      console.log(e.message);
    }
  }
}
```

UPI Intent checkout (TypeScript):

```typescript
import {
  CFUPIIntentCheckoutPayment,
  CFThemeBuilder,
} from 'cashfree-pg-api-contract';

async startUPICheckout() {
  try {
    const session = new CFSession('payment_session_id', 'order_id', CFEnvironment.SANDBOX);
    const theme = new CFThemeBuilder()
      .setNavigationBarBackgroundColor('#E64A19')
      .setNavigationBarTextColor('#FFFFFF')
      .setPrimaryTextColor('#212121')
      .build();
    const upiPayment = new CFUPIIntentCheckoutPayment(session, theme);
    CFPaymentGatewayService.doUPIPayment(upiPayment);
  } catch (e: any) {
    console.log(e.message);
  }
}
```

## Cordova and Capacitor

Cordova:
```bash
npm install cordova-plugin-cashfree-pg
cordova plugin add cordova-plugin-cashfree-pg
```

Ionic Cordova:
```bash
ionic cordova plugin add cordova-plugin-cashfree-pg
```

Capacitor / Ionic Capacitor (Capacitor 7+). Use the dedicated Capacitor plugin (bundles Cashfree Android/iOS SDK 2.4.0), not the Cordova plugin:
```bash
npm install capacitor-plugin-cashfree-pg cashfree-pg-api-contract
npx cap sync
```

iOS configuration: add the same `LSApplicationQueriesSchemes` to `info.plist`, then: `cd ios && pod install --repo-update`

Complete sample (JavaScript, web checkout):

```javascript
document.addEventListener("deviceready", onDeviceReady, false);

function onDeviceReady() {
  const callbacks = {
    onVerify: function (result) {
      console.log("Verify payment:", result.orderID);
    },
    onError: function (error) {
      console.log("Error:", error.code, error.message, "OrderID:", error.orderID);
    },
  };
  CFPaymentGateway.setCallback(callbacks);

  document.getElementById("payButton").addEventListener("click", initiateWebPayment);
}

function initiateWebPayment() {
  CFPaymentGateway.doWebCheckoutPayment({
    theme: {
      navigationBarBackgroundColor: "#E64A19",
      navigationBarTextColor: "#FFFFFF",
    },
    session: {
      payment_session_id: "payment_session_id",
      orderID: "order_id",
      environment: "SANDBOX", // or "PRODUCTION"
    },
  });
}
```

UPI Intent checkout (JavaScript):

```javascript
function initiateUPIPayment() {
  CFPaymentGateway.doUPIPayment({
    theme: {
      navigationBarBackgroundColor: "#E64A19",
      navigationBarTextColor: "#FFFFFF",
      buttonBackgroundColor: "#FFC107",
      primaryTextColor: "#212121",
    },
    session: {
      payment_session_id: "payment_session_id",
      orderID: "order_id",
      environment: "SANDBOX",
    },
  });
}
```

## Common mistakes

| Mistake | Consequence | Fix |
|---|---|---|
| Setting callback AFTER `doPayment()` | Callback missed; no payment result | Always register callback BEFORE `doPayment()` |
| Wrong callback lifecycle method | Lost on activity/view restart | Android: `onCreate`, iOS: `viewDidLoad`, Flutter: `initState`, RN: `componentDidMount`, Cordova: `onDeviceReady` |
| Calling `POST /orders` from mobile app | Exposes `x-client-secret` in binary | Create orders from backend; send `payment_session_id` to app |
| Treating `onVerify` as payment confirmation | May fulfill failed payments | Verify via `GET /orders/{order_id}` from backend |
| Missing `LSApplicationQueriesSchemes` in iOS | No UPI apps shown in Intent checkout | Add all required URL schemes to `info.plist` |
| Not running `pod install` after dependency changes | Build fails with missing modules | `cd ios && pod install --repo-update` |
| Using Expo Go instead of dev client | Native modules not supported | `npx expo prebuild` + `npx expo run:android/ios` |
| Testing production from sideloaded APK | Cashfree Integrity blocks payment | Use Play Store Internal Testing track |
| Not removing RN callback in `componentWillUnmount` | Memory leak; stale callbacks | Call `CFPaymentGatewayService.removeCallback()` |
| Using the Cordova plugin under Capacitor | Plugin incompatible | Use the dedicated `capacitor-plugin-cashfree-pg` (Capacitor 7+) |
