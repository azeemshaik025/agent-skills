# Web checkout (cashfree.js v3)

Browser checkout with cashfree.js v3: Drop-in, Elements (headless), redirect, saved cards, SPA wiring, CSP, error codes. Covers React, Vue, Next.js, Angular. For mobile apps use `references/mobile.md`.

Scope (this file replaces the old web SDK SKILL and REFERENCE docs):
- Use v3 only (`sdk.cashfree.com/js/v3/cashfree.js`). Checkout JS v1/v2 is deprecated; migrate to v3 before extending. Remove `checkout.cashfree.com/v1/*` and `v2/*` tags if they are still in the HTML.
- No browser, no SDK: backend-only integrations use `references/rest-api.md`. A zero-JS alternative is `references/payment-links.md`.
- Translating from Razorpay `checkout.js`: see `references/migrate-from-razorpay.md` for the option map (§4 backend re-verify, §5 Checkout JS to Cashfree.js mapping).

## Load and initialize

```html
<script src="https://sdk.cashfree.com/js/v3/cashfree.js"></script>
```

Creates a global `Cashfree` constructor. Initialize with a mode:

```javascript
const cashfree = Cashfree({ mode: "sandbox" });   // or "production"
```

```javascript
const cashfree = Cashfree({ mode: "sandbox" });  // "sandbox" | "production"
```

Initialize with `Cashfree({ mode })` **once** at module load (first paint in SPAs), never per click. The instance is reusable across checkouts. Re-instantiating is harmless but wasteful and breaks instance state.

```javascript
// ✅ Module / page load — done once
const cashfree = Cashfree({ mode: "sandbox" });

// ❌ Inside a click handler — re-instantiates on every click,
//    breaks instance state, wastes memory.
button.addEventListener("click", () => {
    const cashfree = Cashfree({ mode: "sandbox" });   // do NOT do this
    cashfree.checkout({ paymentSessionId });
});
```

| Method | Purpose |
|---|---|
| `cashfree.checkout(options)` | Drop-in checkout, Cashfree-rendered UI |
| `cashfree.create(componentType, options)` | Create an Element component (headless) |
| `cashfree.pay(options)` | Submit a headless payment using mounted components |
| `cashfree.version` | SDK version string |

Nothing client-side is a secret. The only token in the browser is `payment_session_id` (short-lived, order-scoped). Your backend creates the order and passes the session id down.

## Pick a mode

| Mode | What it looks like | When to pick |
|---|---|---|
| **Drop-in** (prebuilt UI) | Cashfree renders a full payment UI in a modal or redirect page. You pass `paymentSessionId` and a mode. | Fastest to ship. 80% of merchants. No PCI burden. |
| **Elements / Headless** | You build the UI and mount Cashfree components (`cardNumber`, `cardCvv`, etc.) into your DOM. Cashfree handles card data compliance. | SPAs with strict design systems. OneClick / custom checkout. |
| **Pure redirect** | No JS. Backend redirects the customer to the Cashfree-hosted page via `payment_session_id`'s payment URL. | Non-JS / legacy stacks; minimal-JS SSR apps. Usually done with Payment Links instead (`references/payment-links.md`). |

Pick the SDK call from the user's intent. The wrong call silently ignores what you built.

| User says... | Use this call | Do NOT use |
|---|---|---|
| "popup / modal / Drop-in / open a Cashfree payment box" | `cashfree.checkout({ redirectTarget: "_modal" })` | `cashfree.pay()` |
| "inline form / custom card fields / Elements / my own design" | `cashfree.pay({ paymentMethod: cardNumber, paymentSessionId })` | `cashfree.checkout()` |
| "redirect to a Cashfree-hosted page" | `cashfree.checkout({ redirectTarget: "_self" })` | `cashfree.pay()` |
| "saved card / OneClick" | `cashfree.pay({ paymentMethod: { card: { instrument_id, channel: "link" } } })` | `cashfree.checkout()` |

**NEVER mix Elements with `cashfree.checkout()`.** Mounting `cardNumber`, `cardCvv`, `cardExpiry`, `cardHolder` and then calling `cashfree.checkout()` opens a Drop-in modal that ignores the form. The two are mutually exclusive. An Elements submit handler MUST call `cashfree.pay(...)`.

## Drop-in flow

1. Backend creates the order with `POST /pg/orders` and returns `payment_session_id` + `order_id` to the frontend. See `references/rest-api.md` or `references/backend-sdks.md`.
2. Load the SDK and call `.checkout()`:

```html
<script src="https://sdk.cashfree.com/js/v3/cashfree.js"></script>
<script>
// Initialise ONCE at module load — never inside the click handler.
const cashfree = Cashfree({ mode: "sandbox" });

async function pay(paymentSessionId, orderId) {
    const result = await cashfree.checkout({
        paymentSessionId: paymentSessionId,
        redirectTarget: "_modal",                  // _modal | _self | _top | _blank
    });

    // ⚠️ The Promise has THREE terminal states — handle all of them.
    // Treating only `result.error` will misreport a closed modal as a failure.

    if (result.error) {
        // SDK / network error OR user dismissed the modal without paying.
        // This is NOT necessarily a payment failure — DO NOT toast "Payment failed".
        // Surface a neutral "Payment was not completed" and let the user retry.
        showToast("Payment was not completed.");
        return;
    }

    if (result.redirect) {
        // Page is navigating away (only fires for _self / _top, or in-app browsers).
        // Stop here — the return_url handler will pick up the flow on the way back.
        return;
    }

    if (result.paymentDetails) {
        // The user submitted a payment attempt. The attempt may have SUCCEEDED OR
        // FAILED at the bank — `result.paymentDetails` only proves they tried.
        // Always backend-verify before fulfilling.
        const verify = await fetch(`/verify/${orderId}`).then((r) => r.json());
        if (verify.status === "PAID") showThankYouPage();
        else showRetryUI(verify.status);
    }
}
</script>
```

| Field on `result` | What it means | What to do |
|---|---|---|
| `result.error` is set | SDK error OR user closed the modal without paying | Show neutral "not completed", offer retry. Do not label it "payment failed" |
| `result.redirect === true` | Page is navigating to a Cashfree-hosted URL (`_self` / `_top` / in-app browser fallback) | Stop the client-side flow, wait for `return_url` |
| `result.paymentDetails` is set | A payment attempt was submitted (may have approved OR failed at the bank) | Backend-verify `GET /pg/orders/{order_id}` before fulfilling |

### `cashfree.checkout(options)`

```typescript
type CheckoutOptions = {
    paymentSessionId: string;              // REQUIRED — from POST /pg/orders
    redirectTarget?: "_self" | "_modal" | "_top" | "_blank";  // default "_modal"
    returnUrl?: string;                    // overrides the order's return_url for this session only
    appearance?: {                         // optional branding
        width?: string;                    // e.g. "600px"
        height?: string;
    };
};
```

```typescript
type CheckoutResult = {
    error?: {
        code:    string;  // e.g. "session_expired", "user_cancelled"
        message: string;
    };
    redirect?: boolean;  // true for _self/_top (navigation in progress)
    paymentDetails?: {    // present on modal completion
        paymentMessage?: string;
    };
};
```

| `redirectTarget` | Behaviour | Promise resolves when / what you do |
|---|---|---|
| `"_modal"` | Opens an overlay on the current page | Resolves when the modal closes (success, failure, or user-dismissed). Backend-verify; show the result in-page |
| `"_self"` | Navigates the current tab to Cashfree's hosted checkout; returns via the order's `return_url` | May never resolve from your code's view (the page unloads). Handle in the return-URL route; backend-verify |
| `"_top"` | Navigates the top-level window (use when checkout is inside an iframe) | Same as `_self`. Return-URL route |
| `"_blank"` | Opens a new tab (rare; popup blockers are common) | Resolves immediately (detached flow). Use sparingly |

### Handle the return

For `_self` / `_top`, Cashfree redirects the browser to the order's `return_url` with `order_id` as a query param. The return-URL handler MUST call your backend to re-verify (`GET /pg/orders/{order_id}`). Never trust a query-string success signal. For `_modal`, the Promise carries the terminal state; still verify from the backend.

If the app uses only `redirectTarget: "_modal"`, delete the `DOMContentLoaded` "check for `?order_id`" block. It is unreachable because Cashfree never navigates the browser in modal mode. Keep it only if `_self` / `_top` is used somewhere in the same app.

```javascript
// ❌ Remove this if you only use redirectTarget: "_modal"
document.addEventListener("DOMContentLoaded", () => {
    const urlOrderId = new URLSearchParams(location.search).get("order_id");
    if (urlOrderId) verifyOrder(urlOrderId);
});
```

### Backend verification (every mode)

```javascript
// Backend — GET /verify/:orderId
app.get("/verify/:orderId", async (req, res) => {
    const order = await cashfree.PGFetchOrder(req.params.orderId);
    if (order.data.order_status === "PAID") {
        await fulfillOrder(req.params.orderId);
        return res.json({ status: "PAID" });
    }
    res.json({ status: order.data.order_status });  // ACTIVE / EXPIRED / TERMINATED
});
```

The backend re-fetch is Cashfree's equivalent of a signature-verified success callback (see `references/migrate-from-razorpay.md` §4).

```
[browser: cashfree.checkout/pay resolves] → [browser: call your /verify/:orderId] →
[server: cashfree.PGFetchOrder(orderId)] → [decide based on order_status]
```

Also use `references/webhooks.md` as a second source of truth for payment state.

## Elements (headless)

Use when Drop-in's look does not match your design system, or for a OneClick-style flow with your own saved-cards selector.

```html
<form id="payment-form">
    <div id="card-holder"></div>
    <div id="card-number"></div>
    <div id="card-expiry"></div>
    <div id="card-cvv"></div>
    <label>
        <input type="checkbox" id="save-cb" />
        Save this card for later (RBI compliant tokenization)
    </label>
    <button type="submit" id="pay-btn" disabled>Pay</button>
</form>

<script src="https://sdk.cashfree.com/js/v3/cashfree.js"></script>
<script>
const cashfree = Cashfree({ mode: "sandbox" });

const style = { base: { fontSize: "16px", color: "#111" } };
const cardHolder = cashfree.create("cardHolder", { values: { placeholder: "Name" }, style });
const cardNumber = cashfree.create("cardNumber", { style });
const cardExpiry = cashfree.create("cardExpiry", { style });
const cardCvv    = cashfree.create("cardCvv",    { style });

cardHolder.mount("#card-holder");
cardNumber.mount("#card-number");
cardExpiry.mount("#card-expiry");
cardCvv.mount("#card-cvv");

// Enable the pay button when all components are complete.
const components = [cardHolder, cardNumber, cardExpiry, cardCvv];
const state = new Map();
components.forEach((c) => {
    c.on("change", (d) => {
        state.set(c, d.complete);
        document.getElementById("pay-btn").disabled = ![...state.values()].every(Boolean);
    });
});

document.getElementById("payment-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const save = document.getElementById("save-cb").checked;

    // ⚠️ For Elements you MUST call cashfree.pay() — NOT cashfree.checkout().
    // cashfree.checkout() opens a Drop-in modal and ignores the components you mounted.
    const result = await cashfree.pay({
        paymentMethod: cardNumber,                // pass any card component
        paymentSessionId: window.__paymentSessionId,
        savePaymentInstrument: save,              // RBI tokenization consent
    });

    // Same 3-state resolution as cashfree.checkout — handle all three.
    if (result.error) {
        showToast("Payment was not completed.");      // do NOT say "failed"
        return;
    }
    if (result.redirect) return;                      // 3DS redirect / in-app browser
    if (result.paymentDetails) {
        const v = await fetch(`/verify/${orderId}`).then((r) => r.json());
        if (v.status === "PAID") showThankYouPage();
    }
});
</script>
```

Each component is a Cashfree-owned iframe. Card numbers and CVVs never touch your DOM, which keeps you out of PCI scope.

### `cashfree.create(componentType, options)`

| Component | Mounts what |
|---|---|
| `"cardHolder"` | Name-on-card text input |
| `"cardNumber"` | Full card number (PCI-safe iframe) |
| `"cardExpiry"` | MM/YY combined |
| `"cardCvv"` | 3–4 digit CVV (PCI-safe iframe) |
| `"savePaymentInstrument"` | Consent checkbox for RBI tokenization |
| `"paymentComponent"` | Full Drop-in container (alternative to `cashfree.checkout`) |

```typescript
type ComponentOptions = {
    values?: {
        placeholder?: string;
        default?: string;
    };
    style?: {
        base?:    Record<string, string>;  // default styles
        focus?:   Record<string, string>;  // on focus
        invalid?: Record<string, string>;  // invalid input
        complete?: Record<string, string>; // valid input
    };
    cvvLength?: 3 | 4;                     // for cardCvv — update on cardNumber change
    disabled?: boolean;
    // component-specific extras
};
```

| Method | Purpose |
|---|---|
| `.mount(selector)` | Attach to a DOM element by CSS selector or element reference |
| `.update(options)` | Change options at runtime (e.g. `cvvLength` after detecting card network) |
| `.on(event, handler)` | Listen for component events, e.g. `.on("change", handler)`, `.on("ready", handler)` |
| `.isComplete()` | Boolean: is the component's data valid? |
| `.destroy()` | Detach from DOM and clean up |

| Event | Payload | When |
|---|---|---|
| `"ready"` | `{ }` | Component mounted and interactive |
| `"change"` | `{ complete: boolean, value?: { cvvLength?: number }, error?: { message } }` | User input changed |
| `"focus"` | `{ }` | Iframe focused |
| `"blur"` | `{ }` | Iframe blurred |
| `"error"` | `{ code, message }` | Internal error (rare) |

`cardNumber` emits `value.cvvLength` on card-network detection (3 for Visa/Mastercard/RuPay, 4 for Amex). Update the CVV component:

```javascript
cardNumber.on("change", (d) => {
    if (d.value?.cvvLength) cardCvv.update({ cvvLength: d.value.cvvLength });
});
```

### `cashfree.pay(options)`

```typescript
type PayOptions = {
    paymentSessionId: string;
    paymentMethod: CashfreeComponent | { card?: {...}, upi?: {...}, netbanking?: {...} };
    savePaymentInstrument?: boolean;   // consent for tokenization
    returnUrl?: string;                 // for 3DS redirect fallback
};
```

Passing a component (e.g. `cardNumber`) tells the SDK to use all mounted card components. Passing a raw object is for non-Element paths (saved card via `instrument_id`, UPI, etc.):

```javascript
// Saved card
await cashfree.pay({
    paymentSessionId,
    paymentMethod: { card: { channel: "link", instrument_id: "54de..." } },
});

// UPI collect
await cashfree.pay({
    paymentSessionId,
    paymentMethod: { upi: { channel: "collect", upi_id: "user@ybl" } },
});
```

```typescript
type PayResult = {
    error?: { code: string; message: string };
    redirect?: boolean;                         // navigating to 3DS or bank
    paymentDetails?: Record<string, unknown>;    // best-effort summary
};
```

If 3DS is required, `cashfree.pay()` may:

1. Open a 3DS challenge iframe (browser-managed).
2. Navigate away (`result.redirect: true`).
3. On return (via `returnUrl` / the order's `return_url`), land back on your page.

In every case the authoritative answer is `GET /pg/orders/{order_id}` from the backend. Cashfree handles 3DS challenges inside the SDK; your code waits on the `cashfree.pay()` Promise.

## Saved cards (OneClick)

Combine Token Vault (`references/token-vault.md`, backend list / fetch / delete semantics and cryptogram details) with the web SDK for a saved-card selector.

```javascript
// 1. Backend fetches saved instruments for the logged-in customer.
const savedCards = await backend.get(`/saved-cards?customer_id=${customerId}`);
// -> [{ instrument_id, instrument_display, card_network, card_bank_name }, ...]

// 2. Render your own radio-button list.
// 3. When user picks a saved card, call the SDK with the instrument_id path:

const result = await cashfree.pay({
    paymentSessionId: window.__paymentSessionId,
    paymentMethod: {
        card: {
            channel: "link",
            instrument_id: pickedInstrumentId,
            // card_cvv: collectedCvv    // if network requires
        },
    },
});
```

Always verify on the backend after the Promise resolves. The same flow with a backend-fetched list:

```javascript
// 1) Fetch list from your backend (which called PGCustomerFetchInstruments)
const cards = await fetch(`/api/saved-cards?customerId=${customerId}`).then(r => r.json());

// 2) Render radio selector (your UI).

// 3) On submit
const result = await cashfree.pay({
    paymentSessionId,
    paymentMethod: {
        card: {
            channel: "link",
            instrument_id: picked.instrument_id,
            // card_cvv: collectedCvv  // if required by BIN
        }
    }
});
```

## SPA integration

- Load the script once. If you lazy-load on the checkout route, guard against double-loading with a promise cache or an `if (window.Cashfree)` check.
- Mount Elements after the framework has painted: `useEffect` (React), `onMounted` (Vue), `ngAfterViewInit` (Angular). Target a ref/id that exists in the DOM.
- **Always** unmount Elements on route change. Components are iframes; stale mounts leak event listeners. Call `.destroy()` or overwrite the mount point.
- The SDK is browser-only. Wrap it in a client-side boundary (`useEffect`, `ClientOnly` in Nuxt, `"use client"` in Next App Router). Never import it at the top level of a server component.
- Set `mode` from a server-injected config (e.g. `process.env.NEXT_PUBLIC_CASHFREE_MODE`) so server and client agree.
- Allow `https://sdk.cashfree.com` for `script-src`, `frame-src` for iframes and `connect-src` for fetch/XHR (see CSP below).

### React

```tsx
import { useEffect, useRef, useState } from "react";

declare global { interface Window { Cashfree?: any; } }

export function CheckoutForm({ paymentSessionId, customerId }: Props) {
    const numberRef = useRef<HTMLDivElement>(null);
    const cvvRef    = useRef<HTMLDivElement>(null);
    const expiryRef = useRef<HTMLDivElement>(null);
    const holderRef = useRef<HTMLDivElement>(null);
    const cashfreeRef = useRef<any>(null);
    const [ready, setReady] = useState(false);

    useEffect(() => {
        const s = document.createElement("script");
        s.src = "https://sdk.cashfree.com/js/v3/cashfree.js";
        s.async = true;
        s.onload = () => {
            const cf = window.Cashfree!({ mode: process.env.NEXT_PUBLIC_CASHFREE_MODE });
            cashfreeRef.current = cf;
            const number = cf.create("cardNumber");
            const cvv    = cf.create("cardCvv");
            const expiry = cf.create("cardExpiry");
            const holder = cf.create("cardHolder");
            number.mount(numberRef.current);
            cvv.mount(cvvRef.current);
            expiry.mount(expiryRef.current);
            holder.mount(holderRef.current);
            number.on("change", (d: any) => d.value?.cvvLength && cvv.update({ cvvLength: d.value.cvvLength }));
            cashfreeRef.current.number = number;
            setReady(true);
        };
        document.head.appendChild(s);
        return () => {
            // destroy components on unmount
            cashfreeRef.current?.number?.destroy?.();
        };
    }, []);

    const onSubmit = async (e: React.FormEvent) => {
        e.preventDefault();
        const res = await cashfreeRef.current.pay({
            paymentSessionId,
            paymentMethod: cashfreeRef.current.number,
        });
        if (res.error) return alert(res.error.message);
        const verify = await fetch(`/api/verify/${orderId}`).then(r => r.json());
        if (verify.status === "PAID") navigateToThanks();
    };

    return (
        <form onSubmit={onSubmit}>
            <div ref={holderRef} />
            <div ref={numberRef} />
            <div ref={expiryRef} />
            <div ref={cvvRef} />
            <button type="submit" disabled={!ready}>Pay</button>
        </form>
    );
}
```

### Vue 3 (Composition API)

```vue
<script setup>
import { onMounted, onBeforeUnmount, ref } from "vue";

const holder = ref(null);
const number = ref(null);
const expiry = ref(null);
const cvv    = ref(null);
let cashfree = null, numberComp = null;

onMounted(async () => {
    await loadScript("https://sdk.cashfree.com/js/v3/cashfree.js");
    cashfree = window.Cashfree({ mode: "sandbox" });
    numberComp = cashfree.create("cardNumber");
    numberComp.mount(number.value);
    cashfree.create("cardHolder").mount(holder.value);
    cashfree.create("cardExpiry").mount(expiry.value);
    cashfree.create("cardCvv").mount(cvv.value);
});

onBeforeUnmount(() => {
    numberComp?.destroy?.();
});

async function pay() {
    const res = await cashfree.pay({ paymentSessionId: props.paymentSessionId, paymentMethod: numberComp });
    if (res.error) return console.error(res.error);
    const r = await fetch(`/api/verify/${props.orderId}`).then(r => r.json());
    if (r.status === "PAID") emit("paid");
}
</script>
```

### Next.js (App Router)

Wrap the checkout component with `"use client"` and load the script on the route. Set `mode` from `process.env.NEXT_PUBLIC_CASHFREE_MODE`.

### Angular

Use `DomSanitizer` + `ViewChild` on divs. Load the script in `AfterViewInit` via a service that loads it once per app. Call `destroy()` in `ngOnDestroy`.

## Content Security Policy

Minimal additions for cashfree.js v3:

```
script-src  'self' https://sdk.cashfree.com;
connect-src 'self' https://api.cashfree.com https://sandbox.cashfree.com https://*.cashfree.com;
frame-src   https://sdk.cashfree.com https://*.cashfree.com https://*.razorpay.com-like-not-needed;
img-src     'self' data: https://sdk.cashfree.com;
style-src   'self' 'unsafe-inline' https://sdk.cashfree.com;
```

3DS redirects may hit various issuer / acquirer hosts. Some merchants widen `frame-src` to `https:` for the 3DS leg, then narrow it after measuring real domains in production logs.

## Security rules

- **NEVER** trust a client-side `result` as proof of payment. Backend-verify via `GET /pg/orders/{order_id}` and fulfill only when `order_status === "PAID"`. This is the most-violated rule in web integrations.
- **NEVER** send `x-client-secret` or `x-client-id` to the browser. The only client-side payload is `payment_session_id`.
- **NEVER** render a raw `card_number` into your DOM. Use Elements so card input stays in a Cashfree-owned iframe (SAQ-A PCI scope, not SAQ-D).
- Always unmount components on route change.
- Always set `mode: "sandbox"` vs `"production"` from a server-injected config. A hardcoded mode ships sandbox code to prod and vice versa.

## Testing in sandbox

- Load the SDK with `mode: "sandbox"` and create a sandbox order via the backend (amount ≥ ₹1).
- Drop-in: test card `4111 1111 1111 1111`, expiry `12/29`, CVV `123`; or UPI `testsuccess@gocash`.
- Elements: mount each component, verify the `change` event fires, submit to `cashfree.pay`. 3DS in sandbox typically auto-approves.
- Verify `GET /pg/orders/{order_id}` returns `PAID` before marking the flow done.
- Full test data (success/failure/UPI VPAs, simulated 3DS challenges): `references/testing.md`.

## Error codes

| `code` | Meaning | Fix |
|---|---|---|
| `session_expired` | `payment_session_id` older than ~15 min | Create a fresh order on checkout entry; do not cache the session id across page loads |
| `invalid_payment_session_id` | Malformed or wrong environment | Ensure SDK `mode` matches backend env |
| `user_cancelled` | Customer closed modal / tab | Treat as non-terminal; offer retry |
| `network_error` | Browser couldn't reach Cashfree | Retry with backoff; surface "try again" UI |
| `invalid_payment_method` | `cashfree.pay` called with wrong object | Pass a component or the right shape |
| `component_not_mounted` | `.pay` called before `.mount` completed | Wait for `"ready"` event before enabling pay button |
| `cvv_required` | Saved-card reuse requires CVV | Collect via `cardCvv` component |
| `3ds_failed` | Customer failed bank challenge | Retry or pick another method |

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| `Cashfree is not defined` in console | Script tag missing or blocked | Include `<script src="https://sdk.cashfree.com/js/v3/cashfree.js">`; check CSP |
| `cashfree is not defined` inside SSR handler | SDK imported server-side | Dynamic import + "use client" boundary |
| Elements don't appear on mount | Mounted before DOM was ready, or wrong selector | Mount inside `useEffect` / `onMounted`; verify the target id exists |
| `cashfree.checkout()` returns `result.error: "session_expired"` | `payment_session_id` older than ~15 min | Create a fresh order on checkout entry; don't cache session id across page loads |
| `result.redirect: true` but browser didn't navigate | `_self` mode used inside an iframe | Use `_top` instead, or avoid iframes on checkout pages |
| 3DS modal white-screens | Parent page CSP blocks `frame-src: https://*.cashfree.com` | Add Cashfree hosts to CSP |
| Iframe shows "Refused to display" in dev console | CSP `frame-src` missing | Add `https://*.cashfree.com` to frame-src |
| Customer sees "Payment successful" in modal but backend never fulfilled | Client-side callback was trusted | Always fetch `/verify/:orderId` from the backend; never fulfill on SDK result alone |
| 3DS opens then page navigates, backend never verifies | Return URL hit but handler not running verify | Route `/verify/:orderId` handler must re-fetch; don't read success from query string |
| SPA: mounting two checkout instances breaks the second | First instance not destroyed | Track instance in state, destroy on unmount, recreate per checkout |
| Double-mount warning in React StrictMode | Effect runs twice in dev | Guard with a ref; idempotent mount |
| Components re-mount on every parent re-render | Components created inside the render body | Create inside `useEffect` with empty dep array |
| Modal flashes then closes | Another overlay library fighting z-index | Inspect z-index; Cashfree modal uses a very high value; ensure no parent has `overflow: hidden` clipping |
| Saved-card flow asks for CVV every time | Network policy for that BIN | Add a CVV-only field; cannot skip without issuer support |
| Payment works in Chrome but not Safari | `SameSite=None; Secure` cookie not set, or ITP blocking | Serve checkout page over HTTPS; set cookies appropriately for cross-site context |
| `mode: "sandbox"` hit production endpoints | Backend uses production creds while frontend uses sandbox mode | Centralize env config; derive both from one source |
| Mixed sandbox/prod | Frontend mode != backend keys | Single env source of truth; block deploys that have mismatches |
| Cashfree v1/v2 script co-loaded with v3 | Legacy tags still in HTML | Remove `checkout.cashfree.com/v1/*` and `v2/*` tags |

## Links

- [Cashfree Web Checkout v3](https://www.cashfree.com/docs/payments/online/web/checkout)
- [Cashfree Elements / Headless SDK](https://www.cashfree.com/docs/payments/online/element/sdks)
- [Cashfree Drop-in GitHub — cashfree-dropjs](https://github.com/cashfree/cashfree-dropjs)
- Related: `references/token-vault.md`, `references/mobile.md`, `references/backend-sdks.md`, `references/rest-api.md`, `references/webhooks.md`, `references/troubleshooting.md`.
