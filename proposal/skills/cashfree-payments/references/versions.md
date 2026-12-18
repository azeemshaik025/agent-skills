# Cashfree SDK and API versions

Current versions, version history, breaking changes and the upgrade-planning workflow for Cashfree PG backend SDKs, the PG REST API (`x-api-version`), web SDKs, mobile SDKs and Subscriptions. This file covers intra-Cashfree version upgrades only. Payouts versions: `../cashfree-payouts/references/versions.md`. Verification / Secure ID versions: `../cashfree-secure-id/references/versions.md`. Switching from another gateway (the `migrate-from-*` files): `references/migrate-from-razorpay.md`, `references/migrate-from-payu.md`, `references/migrate-from-juspay.md`. First-time integration: `references/backend-sdks.md`, `references/rest-api.md`.

Every entry is dated "as-of" and carries a source. Registries move: re-verify an entry with an old as-of date against the live registry (npm, PyPI, Maven Central, pkg.go.dev, Packagist, NuGet) before quoting it as current.

## Current versions

### Two version axes

A Cashfree integration has two independently versioned things. Reason about both on every upgrade.

1. **SDK version**: the library release (for example `cashfree-pg` 5.x to 6.x). Governs method signatures, constructor shape, min runtime, import path.
2. **REST API version**: the `x-api-version` date string (for example `2023-08-01` to `2025-01-01`). Governs request/response shape, IDs, fields, endpoints.

Bumping the SDK does not change `x-api-version` automatically, and the reverse also holds.

### Cross-cutting truths

1. The GitHub "Releases" tab is incomplete. For every PG SDK repo it stops at a 5.x version, yet git tags and the language registries go to 6.x. Trust git tags and the published registry version over the Releases tab.
2. Registry version can differ from the newest git tag. Python tags reach 6.0.5 but PyPI stops at 6.0.1. .NET tags reach 6.0.7 and NuGet has v6 only under the renamed package `cashfree-dotnet-pg`. State both and flag the gap.
3. Every current SDK major (v5+/v6) is version-less: Node, Python, Java, Go, .NET and PHP all use the instance-constructor style. Build a client with credentials, then call methods without a leading `x-api-version` argument. Pin the version via the client's `XApiVersion` field. The version-first call (`PGCreateOrder("2023-08-01", req, …)`) is the pre-v5 legacy style. Each README still shows it, but only under a "Version < 5" section, and the current method signatures do not accept it (verified against live SDK source and READMEs, as-of 2026-06-25; for example Java 6.0.2 `Cashfree.java` exposes only `PGCreateOrder(request, …)`). PHP v6 also exposes the instance constructor.
4. `2026-01-01` is the current published REST API version (v6). Re-verified against the live docs on 2026-10-16: the docs state "Cashfree API v2026-01-01 is now available", `2025-01-01` is filed under `previous/`, and the v6 SDK default (`x-api-version = 2026-01-01`) matches the docs. `2026-01-01` carries breaking response-schema changes vs v5, so pin `2025-01-01` only for backward compat until you migrate. Earlier base data (as-of 2026-06-23) treated `2025-01-01` as latest because the docs had not yet published `2026-01-01`.

### Backend SDKs (as-of 2026-06-23, versions re-verified 2026-10-16)

| Lang | Registry | Latest **published** | Newest git tag | Mismatch |
|---|---|---|---|---|
| Node | npm `cashfree-pg` | **6.0.6** | 6.0.6 | No (but newest *GitHub Release* is only 5.1.3) |
| Python | PyPI `cashfree-pg` | **6.0.1** | 6.0.5 | **Yes**: 6.0.2–6.0.5 tagged, not on PyPI (newest GitHub Release only 5.0.5) |
| Java | Maven Central `com.cashfree.pg.java:cashfree_pg` | **6.0.2** | 6.0.2 | No (search.maven.org solr is stale at 5.0.1: use maven-metadata.xml; newest GitHub Release only 5.0.1) |
| Go | pkg.go.dev `github.com/cashfree/cashfree-pg/v6` | **v6.0.5** | v6.0.5 | No (newest GitHub Release only v5.1.0) |
| PHP | Packagist `cashfree/cashfree-pg` | **6.0.5** | 6.0.5 | No (caveat below; newest GitHub Release = 6.0.1) |
| .NET | NuGet `cashfree-dotnet-pg` | **6.0.7** | 6.0.7 | No: v6 is published under the new `cashfree-dotnet-pg` package; the old `cashfree_pg` package tops out at 5.0.6 |

All v6 SDKs default `x-api-version` to `2026-01-01`.

Call style on the current majors. The pre-v5 version-first style (`PGCreateOrder("2023-08-01", request, …)`, credentials set statically) is only for users on old majors:

| Lang | Current-major call style | Pin the version via | Version-first (pre-v5) |
|---|---|---|---|
| Node | `new Cashfree(env,id,secret)` → `PGCreateOrder(request)` | `cashfree.XApiVersion = "…"` | < 5 only |
| Python | `Cashfree(XClientId=…)` → `PGCreateOrder(req, None, None)` | `XApiVersion` | < 5 only |
| Java | `new Cashfree(env,id,secret,null,null,null)` → `PGCreateOrder(request, …)` | `cashfree.XApiVersion = "…"` | < 5 only |
| Go | `PGCreateOrder(&request, …)` | client config | < v5 only |
| .NET | `new Cashfree(env,id,secret,null,null,null,null)` → `PGCreateOrder(req, …)` | client field | < 5 only |
| PHP | `new \Cashfree\Cashfree($SANDBOX,id,secret,"","","",true)` → `$cashfree->PGCreateOrder($request)` | — | < 5 only |

Minimum runtime:

| Lang | Min runtime | Source |
|---|---|---|
| Node | **Not declared** (no `engines` in package.json; effectively Node 14+ via `axios`) | package.json @ 6.0.4 |
| Python | **≥ 3.9** | setup.py `PYTHON_REQUIRES=">=3.9"` @ 6.0.5 |
| Java | **8 (1.8)**, unchanged 4.x→6.x | pom `<java.version>1.8</java.version>` @ 6.0.2 |
| Go | **1.18** | go.mod `go 1.18` @ v6.0.5 |
| PHP | **^8.1** (6.0.0 / 6.0.5); **^7.2 ‖ ^8.0** (6.0.1 and ≤ 5.x) | composer.json |
| .NET | netstandard2.0/2.1, .NET FW 4.7+, .NET 6.0 (published 5.0.6); +net8.0 in 6.0.7 | csproj |

Publication ceilings to honor when advising a target:

- .NET v6 is on NuGet only as `cashfree-dotnet-pg` (latest `6.0.7`; install with `dotnet add package cashfree-dotnet-pg`). The old `cashfree_pg` is frozen at 5.0.6 (2025-04-08).
- PyPI `cashfree-pg` tops at 6.0.1.
- PHP: **6.0.1 was published later (2026-05-19) than 6.0.5 (2026-05-18)** and has a broader PHP constraint (`^7.2 ‖ ^8.0`), while 6.0.5 requires `^8.1`. `composer require cashfree/cashfree-pg:^6.0` resolves to 6.0.5 and fails to install on PHP < 8.1. Pin 6.0.1 for PHP 7.2–8.0.
- Java verification 3.0.0 is not on Maven Central. Do not advise a target the user cannot install.

### REST API

Current published: `2026-01-01` (v6). Previous: `2025-01-01` (v5). Version switcher options in the public docs: `2026-01-01`, `2025-01-01`, `2023-08-01`, `2022-09-01`, `2022-01-01`, `2021-05-21`. The version is set per request via the `x-api-version: <DATE>` header and is independent of the SDK version.

| Layer | Treats as current | Evidence |
|---|---|---|
| **Published REST API** (docs + version switcher) | `2026-01-01` (v6) | overview "v2026-01-01 is now available"; Create Order page current version `2026-01-01`; `2025-01-01` filed under `previous/` |
| **First-party SDK source** (Node, Python, Go, PHP, etc.) | `2026-01-01` (hardcoded default) | Go `configuration.go` `XApiVersion = "2026-01-01"`; Node `configuration.ts` ("OpenAPI document: 2026-01-01"); PHP `Cashfree.php` `public $XApiVersion = "2026-01-01"` |

Use `2026-01-01` for header values and curl examples. Docs caveat: some pages (for example Pay Order, Authentication) still show `2025-01-01` defaults in their examples, so send `x-api-version` explicitly if you need certainty. Pin `2025-01-01` explicitly if you depend on the previous v5 contract.

### Web SDKs (as-of 2026-06-23)

"v3" is not a semver. The `v3` in `https://sdk.cashfree.com/js/v3/cashfree.js` denotes the API version line (2022-09-01) the SDK pairs with, not the JS file's version. The artifact ships as npm `@cashfreepayments/cashfree-js` 1.0.x. The CDN exposes only the `/js/v3/` path and always serves the latest of the v3 line: there is no pinnable sub-version on the CDN (docs `payments/online/element/overview.mdx`).

| Package | Current | Newest git tag | Notes |
|---|---|---|---|
| `@cashfreepayments/cashfree-js` | 1.0.7 (npm, latest) | none (repo `cashfree/cashfree-js` has no tags/releases; dated from npm publish history) | CDN `/js/v3/` serves latest of the v3 line (unversioned) |
| `@cashfreepayments/pg-react` | 1.0.3 | v1.0.3 | Repo `cashfree/pg-react` (created 2025-05-14). Depends on `@cashfreepayments/cashfree-js ^1.0.5`; peers `react`/`react-dom ^19.1.0` (React 19 required), `@reduxjs/toolkit`, `react-redux`. Provides `<Cashfree>` + `CardNumber`/`CardHolder`/`CardExpiry`/`CardCVV`/`SaveInstrument` with an `onComplete` callback |
| `@cashfreepayments/pg-svelte` | 1.0.5 | v1.0.5 | Repo `cashfree/pg-svelte` (created 2025-04-03). Depends on `@cashfreepayments/cashfree-js ^1.0.5`; peer `svelte ^5.0.0` (Svelte 5 required). API: `<Cashfree bind:this {mode} on:complete>` + element components; pay via `component.pay({ paymentSessionId, redirectTarget, redirect })` → `{ error?, redirect?, paymentDetails? }` |

Verified V3 method shapes (read from docs, not inferred): `load({ mode })` → `cashfree`; hosted: `cashfree.checkout({ paymentSessionId, redirectTarget })`; headless/Elements: `cashfree.create("cardNumber"|"cardCvv"|"cardHolder"|"cardExpiry"|"savePaymentInstrument", opts)` then `cashfree.pay({…})`; subscriptions: `subscriptionsCheckout` (present in the served bundle). Public surface is stable: `load`, `create`, `pay`, `checkout`, `subscriptionsCheckout`.

### Mobile SDKs (as-of 2026-06-23)

Primary source: `cashfree/docs` → `payments/developers/changelog/{android,ios,flutter,react-native,cordova}.mdx` (Cashfree's own dated per-version notes), corroborated with Maven Central, pub.dev, npm, CocoaPods trunk and the SDK repos.

| Platform | Package | Current | Notes |
|---|---|---|---|
| Android | `com.cashfree.pg:api` | 2.5.0 via Maven Central (2026-06-17) | Source repo: none public (registry-only); docs changelog stops at 2.4.0 |
| iOS | `CashfreePG` (repo `core-ios-sdk`) | 2.4.1 via CocoaPods/SPM (2026-06-16) | Newest git tag `ui-2.4.1`; docs changelog stops at 2.4.0. Repo carries two tag families: `ui-*` (the published `CashfreePG`/UI artifact, which the docs track) and `api-*` (core). SPM products: `CashfreePG` / `CashfreePGCoreSDK` / `CashfreePGUISDK`. Verified init at `ui-2.4.1`: `payment_session_id`, `order_id`, `CFENVIRONMENT` |
| Flutter | `flutter_cashfree_pg_sdk` (repo `flutter-cashfree-pg-sdk`) | 2.4.0+52 via pub.dev (2026-05-22) | Newest git tag 2.4.0+52. Verified init at `2.4.0+52`: `orderId`, `paymentSessionId`, `CFEnvironment` |
| React Native | `react-native-cashfree-pg-sdk` | 2.4.0 via npm (2026-05-21) | Newest git tag v2.4.0. **Requires the peer package `cashfree-pg-api-contract`** for contract types. Verified init at `v2.4.0`: `new CFSession(paymentSessionId, orderId, CFEnvironment.PRODUCTION|SANDBOX)` + `CFPaymentGatewayService.doWebPayment(session)` |
| Cordova | `cordova-plugin-cashfree-pg` | 1.1.0 via npm (2026-05-26) | Newest git tag v1.1.0; docs changelog stops at 1.0.12. The correct package is `cordova-plugin-cashfree-pg`; `cordova-plugin-cashfree` is a stale, unrelated 1.0.2 (2020). Do not use the latter |
| Capacitor | `capacitor-plugin-cashfree-pg` | 0.1.0 via npm (2026-05-26) | Pre-1.0 / early-access. No docs `.mdx` changelog page exists. Install alongside `cashfree-pg-api-contract` |

Convention for mobile: "Breaking?" is Yes only where the docs note an explicit deprecation/replacement or an enforced platform/min-OS bump. Platform/toolchain bumps (Android API level, Xcode, min iOS) are drop-in at the call-site and breaking at build/host-config level.

### Subscriptions versioning

There are two products.

1. **New mandate-based Subscriptions API** is part of the PG REST `x-api-version` line, not a separate version line. It lives in the same PG OpenAPI specs as Orders/Payments. Paths (`/subscriptions`, `/plans`, `/subscriptions/{id}/payments`, `/subscriptions/{id}/refunds`, `/subscriptions/pay/...`) sit under base `https://api.cashfree.com/pg` and are versioned by the shared `x-api-version` date header (`2023-08-01` → `2025-01-01`). There is no independent "Subscriptions API version" number. Verified: `/subscriptions` + `/plans` are present in `openapi/payments/v2023-08-01.yaml` and `v2025-01-01.yaml`, absent from `v2022-09-01.yaml`.
2. **Legacy "Subscriptions v1"** is a separate, older API. Host/path: `https://api.cashfree.com/api/v2/subscriptions/...` (`https://test.cashfree.com` for test). OpenAPI `openapi/subscriptions/subscriptionsv1.yml`, title "Cashfree Subscription API". Independent of the PG `x-api-version`. Filed under docs `.../previous/subscriptionsv1/` (superseded).
3. **SDKs**: PG backend SDKs added the subscription method family (`subs*`) in 4.2.0. They are thin wrappers (API version passed as the first arg in the legacy style). The mobile `android-subscription-sdk` sample uses a different artifact, `com.cashfree.subscription:coresdk:0.0.1` (web-checkout wrapper: `CFSubscriptionPaymentService.doPayment(url)`), unrelated to the PG SDKs.

## Version history

Each component has a timeline table (`version | date | breaking? | headline`). The upgrade workflow walks these tables. Rule: a migration from X to Y must surface every `Breaking? = Yes` row strictly between X and Y (exclusive of X, inclusive of Y), in order.

### The 3.x to 4.0.0 boundary (all backend languages, 22 Jan 2024)

Every language's 4.0.0 carries the note "SDK now supports our new version of APIs": the cut-over from the legacy PG API surface to the new PG APIs. The default `x-api-version` moved `2022-09-01` → `2023-08-01`, with new method names like `PGCreateOrder`, new models and a new endpoint host. 4.0.0 is a hard break vs 3.x in every language.

### REST API timeline (newest to oldest)

| x-api-version | label | date | breaking? | headline |
|---|---|---|---|---|
| `2026-01-01` | v6 | ~2026 | **Yes** | Current/latest **published** REST version. New: Order Pay Authorise-Only, controlled subscription payments, `par` field, device-context headers, `offer_filters`, `upi_app_priority`, settlement-status filter, Partner/PA-Partner auth. Breaking response changes: Get Settlements by Order ID nested object, Get All Settlements paginated, Get Order Extended `offer`→`offers`, `bbps` removed from Create Order, Create Subscription body restructured. SDK v6 default |
| `2025-01-01` | v5 | unknown | delta **undocumented** | **Previous** published REST version. Disputes, Utilities, Downtimes, Simulation, Easy-Split consolidated in the v5 OpenAPI; webhooks carry `x-idempotency-key`. No release-notes/migration doc for v4→v5 |
| `2023-08-01` | v4 | ~2024-01-23 | **Yes** | Cashfree IDs integer→string; `refund_` prefix dropped from `cf_refund_id`; payments/refunds/settlements URLs removed from order entity; `notify_url` dropped from Create Order; new Customer + Order Termination + SPOS APIs; new `x-deprecated-at` header |
| `2022-09-01` | v3 | unknown | **Yes (vs v1/v2)** | The "new APIs" generation: JSON (not form-encoded), `payment_session_id` replaces `order_token`/`payment_link`, JS SDK v3 checkout, entity-based responses, offers/eligibility/BNPL/cardless-EMI, first-party SDKs |
| `2022-01-01` | — | unknown | unverified | Listed as a prior version; no release-notes file in the repo |
| `2021-05-21` | — | unknown | n/a (earliest) | Oldest listed `x-api-version`; no release-notes file |

Subscriptions on the same line:

| x-api-version | date | breaking? | headline |
|---|---|---|---|
| `2022-09-01` (and earlier) | — | — | No new-style Subscriptions API; `/subscriptions` & `/plans` absent |
| `2023-08-01` | (version id) | **Yes** (new surface) | New mandate-based Subscriptions API under `/pg` (subscriptions, plans, payments, refunds) |
| `2025-01-01` (v5) | (version id) | No (additive) | Adds 6 "controlled" pre-debit notify+execute endpoints for UPI mandates |
| `2026-01-01` (v6, latest) | ~2026 | **Yes** | Create Subscription body restructured; adds `subscription_tags` + `subscription_payment_splits` (`customer_bank_account_holder_name` is retained: still in the v6 schema, mandatory for TPV); controlled subscription payments extended (adds card mandates alongside UPI Autopay; eNACH/PNACH not supported); subscription support on Create Payment Link. Re-verified 2026-10-16 |

Deprecation and sunset:

- `2022-09-01`, `2023-08-01` and now `2025-01-01` are filed under `api-reference/payments/previous/`; `2026-01-01` is `latest`. Previous overview pages steer new integrations to the latest version.
- The `2023-08-01` release added the `x-deprecated-at` response header. Deprecation dates are delivered at runtime per call, not as a static published table.
- No published sunset dates were found for any version. `2021-05-21` and `2022-01-01` have no docs folders/specs (only listed by name), which implies they are oldest/least-supported, but no formal sunset date is stated.

### Node SDK (`cashfree-pg`)

`current: 6.0.6 via npm (re-verified 2026-10-16); newest git tag: 6.0.6; mismatch: no (newest GitHub Release is only 5.1.3)`

| version | date | breaking? | headline |
|---|---|---|---|
| 6.0.6 | 2026 (npm; latest as-of 2026-10-16) | No (patch over 6.0.x) | Current npm latest; same `2026-01-01` spec line as 6.0.4 |
| 6.0.4 | 2026-05-18 (npm) | **Yes** (major) | Generated from OpenAPI document version `2026-01-01`; major bump. No GitHub Release object for the tag |
| 5.1.3 | 2026-04-22 | No | Patch over 5.1.x |
| 5.1.0 | 2025-10-08 (npm) | No | Feature bump (5.0.8 → 5.1.0); thin auto-notes |
| 5.0.7 | 2025 (first 5.x on npm) | **Yes** | New instance client; `x-api-version` dropped from method args |
| 4.2.0 | 2024-07-12 | No | Adds Subscription APIs + bug fixes |
| 4.0.10 | 2024-03-19 | No | Easy Split APIs + Order Termination API |
| 4.0.0 | 2024-01-22 | **Yes** | Cut-over to new PG APIs (3.x→4.x boundary) |
| 3.2.15 | 2024-02-05 | No | Last 3.x (legacy API surface) |

### Python SDK (`cashfree-pg`)

`current: 6.0.1 via PyPI; newest git tag: 6.0.5; mismatch: yes (6.0.2–6.0.5 tagged but not on PyPI; newest GitHub Release only 5.0.5)`

| version | date | breaking? | headline |
|---|---|---|---|
| 6.0.1 | 2026-05-18 (PyPI) | **Yes** (major) | New OpenAPI spec (`2026-01-01`); notes sparse |
| 6.0.0 | 2026-05-18 (PyPI) | **Yes** (major) | Major bump to new spec |
| 5.0.5 | 2026-01-21 (PyPI) | **Yes** | Instance constructor added; instance-style calls omit the version (legacy static style still passes it first) |
| 4.5.1 | 2025-10-31 | No | Feature bump; thin auto-notes |
| 4.2.0 | 2024-07-12 | No | Subscription APIs |
| 4.0.10 | 2024-03-19 | No | Easy Split + Order Termination |
| 4.0.0 | 2024-01-22 | **Yes** | Cut-over to new PG APIs (boundary) |
| 3.2.12 | 2024-01-29 | No | Last 3.x (legacy) |

### Java SDK (`com.cashfree.pg.java:cashfree_pg`)

`current: 6.0.2 via Maven Central; newest git tag: 6.0.2; mismatch: no (use maven-metadata.xml — search.maven.org solr is stale at 5.0.1; newest GitHub Release only 5.0.1)`

| version | date | breaking? | headline |
|---|---|---|---|
| 6.0.2 | 2026-05-26 (Maven) | **Yes** (major) | New API spec; major bump |
| 6.0.0/6.0.1 | 2026 (Maven) | **Yes** (major) | Major bump |
| 5.0.1 | 2025-12-18 | No | Patch over 5.0.0; thin auto-notes |
| 5.0.0 | ~2025-04-01 (Maven) | **Yes** | New `new Cashfree(id, secret, …)` instance; `x-api-version` dropped from args |
| 4.5.0 | 2025-02-25 | No | Feature bump |
| 4.2.4 | 2024-10-07 | No | Patch |
| 4.2.0 | 2024-07-12 | No | Subscription APIs |
| 4.0.1 | 2024-01-22 | **Yes** | Cut-over to new PG APIs (boundary) |
| 3.2.12 | 2024-01-29 | No | Last 3.x (legacy) |

### Go SDK (`github.com/cashfree/cashfree-pg`)

`current: v6.0.5 via pkg.go.dev; newest git tag: v6.0.5; mismatch: no (newest GitHub Release only v5.1.0)`

Module-path note: v6 requires importing `github.com/cashfree/cashfree-pg/v6` (Go semantic-import-versioning).

| version | date | breaking? | headline |
|---|---|---|---|
| v6.0.5 | 2026-05-12 | **Yes** (major) | `/v6` module path; new spec |
| v6.0.0 | 2026 | **Yes** (major) | Major bump → `/v6` import path |
| v5.1.0 | 2026-02-20 | No | Feature bump; thin auto-notes |
| v5.0.6 | 2025-04-08 | No | Patch (5.0.1–5.0.6 same-day patch train) |
| v5.0.0 | 2025-04-07 | **Yes** | No-version call form; version no longer required as 1st arg |
| v4.3.10 | 2025-01-09 | No | Patch |
| v4.2.0 | 2024-07-12 | No | Subscription APIs |
| v4.0.1 | 2024-01-22 | **Yes** | Cut-over to new PG APIs (boundary) |
| v3.2.14 | 2024-02-01 | No | Last 3.x (legacy) |

Caveat: the Go module proxy lists v5.1.4–v5.1.9 that are absent from the GitHub tag list (max v5.1.0). They are possibly retracted or proxy artifacts, not in the timeline above, and need follow-up.

### PHP SDK (`cashfree/cashfree-pg`)

`current: 6.0.5 via Packagist; newest git tag: 6.0.5; mismatch: no (caveat below; newest GitHub Release = 6.0.1)`

| version | date | breaking? | headline |
|---|---|---|---|
| 6.0.5 | 2026-05-18 | **Yes** (major) | New spec; requires PHP ^8.1 |
| 6.0.1 | 2026-05-19 | **Yes** (major) | Same major; PHP `^7.2 ‖ ^8.0` build |
| 6.0.0 | 2026-05-18 | **Yes** (major) | Major bump; PHP ^8.1 |
| 5.0.3 | 2025-04-04 | No* | Major bump but **call signature unchanged**; thin auto-notes |
| 4.2.0 | 2024-07-12 | No | Subscription APIs |
| 4.0.10 | 2024-03-19 | No | Easy Split + Order Termination |
| 4.0.0 | 2024-01-22 | **Yes** | Cut-over to new PG APIs (boundary) |
| 3.2.12 | 2024-01-29 | No | Last 3.x (legacy) |

### .NET SDK (`cashfree_pg`, v6 as `cashfree-dotnet-pg`)

`current: 6.0.7 via NuGet under the NEW package cashfree-dotnet-pg (re-verified 2026-10-16); old cashfree_pg package tops out at 5.0.6`

Base data as-of 2026-06-23 recorded no 6.x on NuGet, before the renamed package shipped.

| version | date | breaking? | headline |
|---|---|---|---|
| 6.0.7 | published on NuGet as `cashfree-dotnet-pg` (latest as-of 2026-10-16) | **Yes** (major) | New spec; adds `net8.0`. First v6 release on NuGet, under the renamed package |
| 6.0.0–6.0.6 | tagged (git) | **Yes** (major) | Major bump; superseded by 6.0.7 on NuGet |
| 5.0.6 | 2025-04-08 | No | **Latest of the old `cashfree_pg` package.** Patch over 5.x |
| 5.0.0 | 2025 | **Yes** | New `new Cashfree(env,id,secret,…)` instance; version dropped from args |
| 4.3.11 | 2025-01-17 | No | Patch |
| 4.2.0 | 2024-07-12 | No | Subscription APIs |
| 4.0.0 | 2024-01-22 | **Yes** | Cut-over to new PG APIs (boundary) |
| 3.2.12 | 2024-01-29 | No | Last 3.x (legacy) |

### Web SDK timeline (`@cashfreepayments/cashfree-js`)

`current: 1.0.7 via npm (@cashfreepayments/cashfree-js, latest); newest git tag: none (repo has no tags/releases); CDN /js/v3/ serves latest of the v3 line (unversioned)`

Dated from npm publish history.

| version | date (npm) | breaking? | headline |
|---|---|---|---|
| 1.0.7 | 2026-03-26 | No | Retry logic on load/network failure; timeout tuning (dist-only) |
| 1.0.6 | 2026-01-30 | No | Packaging/formatting refresh |
| 1.0.5 | 2024-07-02 | No | v3 JS descriptions/metadata |
| 1.0.2 | 2023-03-17 | No | Add ESM build |
| 1.0.1 | 2023-03-17 | No | Package rename to `@cashfreepayments/cashfree-js` |
| 1.0.0 | 2023-03-17 | No | First publish |

No breaking change exists within the v3 / 1.0.x line.

`@cashfreepayments/pg-react`: `current: 1.0.3 via npm (@cashfreepayments/pg-react); newest git tag: v1.0.3; mismatch: no`

| version | date | breaking? | headline |
|---|---|---|---|
| 1.0.3 | 2025-05-20 | No | Latest published; same deps as 1.0.1 |
| 1.0.1 | 2025-05-20 | No | First npm publish |

No breaking changes (deps + component API identical across published versions). `1.0.0`/`1.0.2` exist as git tags/releases but are not reachable as npm `latest`. Host requirement: React 19.

`@cashfreepayments/pg-svelte`: `current: 1.0.5 via npm (@cashfreepayments/pg-svelte); newest git tag: v1.0.5; mismatch: no`

| version | date | breaking? | headline |
|---|---|---|---|
| 1.0.5 | 2025-05-21 | No | Latest published; same deps/peers as 1.0.4 |
| 1.0.4 | 2025-04-17 | No | First npm publish |

No breaking changes (deps/peers identical between published versions). `1.0.0`–`1.0.3` exist only as git tags. Host requirement: Svelte 5.

### Android (`com.cashfree.pg:api`)

`current: 2.5.0 via Maven Central (2026-06-17); source repo: none public (registry-only); docs changelog stops at 2.4.0`

| version | date | breaking? | headline |
|---|---|---|---|
| 2.5.0 | 2026-06-17 (Maven) | unknown | Published to Maven; **not yet in docs changelog** (no notes) |
| 2.4.0 | 2026-05-22 | **Yes** | Android 16 migration; UPI Intent app reordering |
| 2.3.3 | 2026-05-04 | No | Subscription Card Component (non-PCI) |
| 2.3.0 | 2026-03-11 | No | CRED card tokenisation |
| 2.2.9 | 2026-02-02 | No | Subscription payments (Card, eNACH, UPI Intent) |
| 2.2.8 | 2025-07-23 | **Yes** | Compatibility update to Android API level 35 |
| 2.2.0 | 2025-03-25 | No | PayFast in WebCheckout |
| 2.1.26 | 2025-02-12 | No | Subscription checkout support |
| 2.1.18 | 2024-07-19 | No | Card Component for non-PCI merchants |
| 2.0.6 | 2023-03-02 | No | Card tokenisation + saved cards for Drop |
| 2.0.0 | 2022-10-02 | **Yes** | UPI Intent bottom-sheet; **order token → Session ID**; WebCheckout mode |

Intermediate QoS/fix releases (2.1.x/2.2.x) are omitted; all "No". See `android.mdx`.

### iOS (`CashfreePG`)

`current: 2.4.1 via CocoaPods/SPM (2026-06-16); newest git tag: ui-2.4.1; docs changelog stops at 2.4.0`

| version | date | breaking? | headline |
|---|---|---|---|
| 2.4.1 | 2026-06-16 | unknown | Published; **not in docs changelog** (no notes) |
| 2.4.0 | 2026-05-20 | No | Back-button on bank page |
| 2.2.0 | 2025-03-25 | **Yes** | PayFast in WebCheckout; framework built with **Xcode 16** |
| 2.1.0 | 2025-01-06 | **Yes** | Deprecation message for Drop Payments at init |
| 2.0.18 | 2024-09-23 | **Yes** | Min iOS → **12**, swift_version → **5.10**; new UPI apps |
| 2.0.4 | 2023-02-25 | No | WebCheckout payment mode added |
| 2.0.0 | 2022-11-25 | **Yes** | Deprecate `setOrderToken()`; add `payment_session_id`; headless OTP |
| 1.1.0 | 2022-04-07 | **Yes** | Single callback for all payment modes; 2FA in Element |
| 1.0.0 | 2022-03-28 | No | First beta |

### Flutter (`flutter_cashfree_pg_sdk`)

`current: 2.4.0+52 via pub.dev (2026-05-22); newest git tag: 2.4.0+52; mismatch: no`

| version | date | breaking? | headline |
|---|---|---|---|
| 2.4.0+52 | 2026-05-22 | **Yes** | Android 16 migration; UPI Intent reorder; iOS FlutterImplicitEngineDelegate + bank back button |
| 2.3.2+49 | 2026-04-02 | No | Subscription Element API support |
| 2.2.9+47 | 2025-07-24 | **Yes** | Android compatibility → API level 35 |
| 2.2.3+41 | — | **Yes** | Deprecation message for Drop Payments at init |
| 2.1.1+31 | — | **Yes** | Fix namespace build issue with Android compileSdk 34 |
| 2.0.18+21 / 2.0.17+20 | — | **Yes** | Android compileSdk → 34 |
| 2.0.0+3 | — | **Yes** | Support for `payment_session_id` (token→session) |
| 0.0.1+1 | — | No | Initial release |

### React Native (`react-native-cashfree-pg-sdk`)

`current: 2.4.0 via npm (2026-05-21); newest git tag: v2.4.0; mismatch: no`

| version | date | breaking? | headline |
|---|---|---|---|
| 2.4.0 | 2026-05-21 | **Yes** | Android 16 migration; UPI Intent reorder; iOS bank back button |
| 2.3.1 | 2026-05-05 | No | Subscription custom card component (non-PCI) |
| 2.3.0 | 2026-03-24 | No | Subscription payment support |
| 2.2.5 | 2025-07-25 | **Yes** | Android 15 compatibility; Expo compatibility |
| 2.2.0 | 2025-03-27 | No | PayFast in WebCheckout |
| 2.1.8 | 2024-01-22 | No | Headless UPI payment |
| 2.0.5 | 2023-03-30 | No | WebCheckout support |
| 2.0.1 | 2022-12-15 | **Yes** | Token → Session ID; `cashfree-pg-api-contract` → v2.0.0 |
| 1.0.0 | 2022-07-05 | No | Initial release |

### Cordova

`current: cordova-plugin-cashfree-pg 1.1.0 via npm (2026-05-26); newest git tag: v1.1.0; docs changelog stops at 1.0.12`

| version | date | breaking? | headline |
|---|---|---|---|
| 1.1.0 | 2026-05-26 | unknown | Published; not in docs changelog (no notes) |
| 1.0.12 | 2026-03-03 | No | New iOS PSP UPI apps |
| 1.0.11 | 2025-08-04 | No | Subscription checkout support |
| 1.0.10 | 2025-08-01 | **Yes** | Android 15 migration |
| 1.0.8 | 2025-04-01 | No | PayFast in WebCheckout |

Capacitor: `current: capacitor-plugin-cashfree-pg 0.1.0 via npm (2026-05-26); pre-1.0 / early-access`. See the Capacitor row under Mobile SDKs for details.

### Backend SDK subscription methods

| version | date | breaking? | headline |
|---|---|---|---|
| 4.2.0 | 2024-07-12 | No (additive) | "SDK now supports Subscription APIs": adds the `subs*` method family (default `x-api-version` 2023-08-01) |
| 5.1.3 | 2026-04-22 | No (for subs) | Same 11 `subs*` methods, unchanged; SDK documented `x-api-version` was 2025-01-01 |
| 6.0.x (latest Node 6.0.6) | 2026 | **Yes** (major) | v6 major; SDK default `x-api-version` now `2026-01-01` (restructured Create Subscription body). Re-verified 2026-10-16 |

## Breaking changes

Each entry lists what changed, what to fix in your code, what to test, and backward compatibility.

### REST API

#### `2023-08-01` (v4)

- **Breaking?** Yes: ID types and order-entity shape change.
- What changed:
  - Cashfree IDs are now strings (`cf_order_id`, `cf_payment_id`, `cf_refund_id`, `cf_link_id`, `cf_settlement_id`, `cf_terminal_id`, …), previously integers.
  - `cf_refund_id` loses its `refund_` prefix: old `"refund_41805719"` → new `"41805719"`.
  - Order entity slimmed: `payments`, `refunds`, `settlements` URL objects removed from the order response.
  - `customer_uid` added under `customer_details` (via the new Create Customer API).
  - `order_status` gains `TERMINATED` and `TERMINATION_REQUESTED`.
  - `notify_url` no longer supported in Create Order: configure webhooks from the dashboard instead.
  - New response header `x-deprecated-at` (deprecation date for the version you are calling).
  - New APIs: Order Termination (`PATCH /orders/{order_id}`), Customer management (`POST /customers`), SPOS/terminal, disputes.
- What to fix:
  - Send `x-api-version: 2023-08-01`.
  - Treat all `cf_*` IDs as strings in models, DB columns and comparisons (stop parsing to int).
  - Remove any code assuming the `refund_` prefix on `cf_refund_id`.
  - Stop reading `payments`/`refunds`/`settlements` URLs off the order entity: call the dedicated endpoints.
  - Remove `notify_url` from Create Order payloads; move webhook config to the dashboard.
  - Handle the two new `order_status` values.
- What to test: ID round-tripping as strings end to end (create → fetch → webhook → reconciliation); refund-ID matching against stored records (prefix change); webhook delivery now that `notify_url` is ignored; order-status state machine with `TERMINATED` / `TERMINATION_REQUESTED`.
- Backward compat: breaking. Old callers keep old behavior only by keeping the old `x-api-version`. New types/shape apply only when you send `2023-08-01`.
- Source: `cashfree/docs` → `api-reference/payments/previous/v2023-08-01/release-notes.mdx` · `payments/migration/overview.mdx` · legacy changelog `https://cashfree-checkoutcartimages-prod.cashfree.com/pgnextgenapi-changelog.html` (single dated entry 2024-01-23) · OpenAPI `openapi/payments/v2023-08-01.yaml` (as-of 2026-06-23).

#### `2022-09-01` (v3, the "new APIs" generation)

- **Breaking?** Yes vs V1/V2.
- What changed:
  - The v2/v3 → "new APIs" cutover. Merchants on V1/V2 must migrate; merchants already on V3 only have the smaller v3→v4 delta.
  - `payment_session_id` replaces `order_token` and `payment_link` in the Create Order response: you can no longer redirect to checkout from the API alone; you must use JS SDK v3.
  - New Order Pay API takes `payment_session_id` (not `order_token`).
  - JSON payloads replace form-encoded data; entity-based responses.
  - New payment methods: BNPL, Cardless EMI, wider card-EMI banks; offer suite + customer eligibility APIs.
  - New first-party SDKs (Go/Java/Node/PHP/C#/Python), all using `payment_session_id`.
  - Domain/app-package whitelisting required for checkout.
- What to fix:
  - Set `x-api-version: 2022-09-01`.
  - Replace all `order_token`/`payment_link` usage with `payment_session_id` + JS SDK v3 checkout.
  - Switch Order Pay to send `payment_session_id`.
  - Convert request bodies form-encoded → JSON; adapt response parsing to entity shapes.
  - Submit domain/app-package whitelisting before go-live.
- What to test: full checkout via `payment_session_id` + JS SDK (redirect + component flows); JSON request/response on every endpoint; whitelisting enforcement.
- Source: `cashfree/docs` → `payments/migration/migration.mdx` · `payments/migration/overview.mdx` · `api-reference/payments/previous/v2022-09-01/overview.mdx` · OpenAPI `openapi/payments/v2022-09-01.yaml` (as-of 2026-06-23).
- The SDK 4.0.0 line aligned to the `2023-08-01` surface (the migration guide's SDK examples pass `"2023-08-01"`): the v3 → v4 transition, not `2022-09-01`.

#### `2025-01-01` (v5, previous published version)

- **Breaking?** Unknown: there is no release-notes or migration doc for v4 (2023-08-01) → v5 (2025-01-01) in `cashfree/docs` (no `latest/release-notes.mdx`; `/payments/online/changelog` is 404).
- What changed (observable from the OpenAPI only): the v5 surface consolidates Disputes, Utilities, Downtimes, Simulation and Easy-Split as first-class tag groups; webhooks carry `x-idempotency-key`. Exact field-level deltas vs v4 are unpublished.
- What to fix / test / backward compat: not documented, so nothing can be stated authoritatively. Still a valid pin for integrations that want the pre-`2026-01-01` contract.
- Source: `cashfree/docs` → `api-reference/payments/previous/v2025-01-01/overview.mdx` · OpenAPI `openapi/payments/v2025-01-01.yaml` · `https://www.cashfree.com/docs/api-reference/payments/previous/v2025-01-01` (as-of 2026-06-23, now filed under `previous/`).

#### `2026-01-01` (v6, current latest)

- **Breaking?** Yes: several response schemas differ from `2025-01-01`. Code that reads the previous response structure breaks after upgrading.
- What changed (from the live overview):
  - New endpoint: Order Pay Authorise-Only (authorise a card payment without immediate capture; requires the `AUTHORIZE_ONLY` flag on the merchant account).
  - Controlled subscription payments: two-step flow for UPI Autopay and card mandates (pre-debit notification then trigger debit; eNACH/PNACH not supported).
  - New fields/headers: device-context headers on Order Pay and Get Eligible Payment Methods; `offer_filters` and `upi_app_priority` on Create Order; settlement-status filter on Get All Settlements; subscription support on Create Payment Link; `par` field for card payments.
  - Auth: Partner and PA-Partner authentication now works on more endpoints (including Collect-from-India import settlement APIs).
  - Breaking response changes: Get Settlements by Order ID returns a nested object; Get All Settlements returns a paginated list; Mark Order for Settlement returns HTTP 200 (was 202) with a body; Get Order Extended changes `offer` → `offers` array.
  - Removed: `bbps` on Create Order.
  - Subscriptions: Create Subscription uses a restructured body and adds `subscription_tags` and `subscription_payment_splits`. `customer_bank_account_holder_name` is retained: it is still in the v6 schema, mandatory for TPV. The overview's "removed" note is contradicted by the live schema, verified 2026-10-16.
- What to fix: send `x-api-version: 2026-01-01` (or rely on the v6 SDK default); update settlement, order-extended and subscription response parsing; drop `bbps` from Create Order; handle the new HTTP 200 on Mark Order for Settlement.
- What to test: every settlement read, Get Order Extended `offers`, subscription create/manage, webhook payloads (updated examples in v6).
- Backward compat: pin `x-api-version: 2025-01-01` to stay on the previous contract until you migrate.
- Source: `https://www.cashfree.com/docs/api-reference/payments/overview` ("Cashfree API v2026-01-01 is now available") · `https://www.cashfree.com/docs/api-reference/payments/latest/orders/create` (current version `2026-01-01`), re-verified 2026-10-16.

### Backend SDKs

Common: sources are the GitHub tags/releases/contents (via `gh api`) and the language registries, cross-checked against registry web pages.

#### Node `cashfree-pg` 4.0.0 (2024-01-22, boundary)

- **Breaking?** Yes: new PG API endpoint set; new method names/models vs 3.x. Retargeted to the new PG APIs (`pg-new-apis-endpoint`).
- What to fix: migrate 3.x method/model names to the new PG API methods; set `x-api-version: 2023-08-01`.
- What to test: full re-test (different API surface).
- Backward compat: min API version `2023-08-01`; not drop-in from 3.x.
- Source: https://github.com/cashfree/cashfree-pg-sdk-nodejs/releases/tag/4.0.0 (as-of 2026-06-23).

#### Node `cashfree-pg` 5.0.0 (2025; first published as 5.0.7 on npm)

- **Breaking?** Yes: client construction and call signature both change.
- What changed: v4 used static config + version-first calls (`Cashfree.XClientId=…; Cashfree.PGCreateOrder("2023-08-01", request)`). v5 introduces `const cashfree = new Cashfree(Cashfree.SANDBOX, "<id>", "<secret>")` then `cashfree.PGCreateOrder(request)`: `x-api-version` is removed from the call.
- What to fix: adopt the `new Cashfree(env, id, secret)` constructor; drop the api-version string from every `PGxxx(...)` call. The legacy static style still appears in the README as an alternative, so old code that passes the version may keep compiling: verify against your pinned version.
- What to test: order create/fetch, `PGVerifyWebhookSignature` on the raw body, and that the baked-in default api-version returns the field set you expect.
- Backward compat: min Node not enforced (no `engines`); min API version `2023-08-01`; **not drop-in** from v4.
- Source: https://github.com/cashfree/cashfree-pg-sdk-nodejs (README @ 5.0.7 vs 4.2.0) · https://www.npmjs.com/package/cashfree-pg (as-of 2026-06-23).

#### Node `cashfree-pg` 6.0.x (2026-05-18; npm 6.0.4)

- **Breaking?** Yes: major version generated from OpenAPI document version `2026-01-01`; SDK default `XApiVersion` = `2026-01-01`.
- What changed: npm `cashfree-pg` publishes `6.0.4`, matching git tag `6.0.4`. The tag's generated `index.ts` identifies OpenAPI document version `2026-01-01`, and `api.ts` sets `Cashfree.XApiVersion = "2026-01-01"`.
- What to fix: bump `cashfree-pg` to `^6`; keep the v5+ instance call style (`const cashfree = new Cashfree(env, id, secret)` then `cashfree.PGCreateOrder(request, ...)`); set `cashfree.XApiVersion = "2025-01-01"` before calls only if you need the previous v5 contract instead of the current published `2026-01-01` default.
- What to test: order create/fetch, every other method you call, webhook signature verification, and the `x-api-version` actually sent on the wire.
- Backward compat: no declared Node `engines` requirement in `package.json`; call signatures are unchanged from v5 for the checked methods (`PGCreateOrder(request, x_request_id?, x_idempotency_key?, options?)`, `PGFetchOrder(order_id, ...)`, `PGVerifyWebhookSignature(signature, rawBody, timestamp)`); behavior changes can come from the generated `2026-01-01` API surface/default version.
- Source: https://www.npmjs.com/package/cashfree-pg/v/6.0.4 · https://github.com/cashfree/cashfree-pg-sdk-nodejs/tree/6.0.4 · https://raw.githubusercontent.com/cashfree/cashfree-pg-sdk-nodejs/6.0.4/index.ts · https://raw.githubusercontent.com/cashfree/cashfree-pg-sdk-nodejs/6.0.4/api.ts · https://raw.githubusercontent.com/cashfree/cashfree-pg-sdk-nodejs/6.0.4/package.json (as-of 2026-06-29).

#### Python `cashfree-pg` 4.0.0 (2024-01-22, boundary)

- **Breaking?** Yes: new PG APIs vs 3.x. Fix: migrate method/model names; `x-api-version: 2023-08-01`. Test: full re-test. Backward compat: not drop-in from 3.x.
- Source: https://github.com/cashfree/cashfree-pg-sdk-python/releases/tag/4.0.0 (as-of 2026-06-23).

#### Python `cashfree-pg` 5.0.x (2026-01-21; PyPI 5.0.5)

- **Breaking?** Yes: the call style changed.
- What changed: v4 used static class config (`Cashfree.XClientId=…`) + `Cashfree().PGCreateOrder(x_api_version, req, None, None)` (version first). v5+ switches to a configured instance: `cashfree = Cashfree(XEnvironment=…, XClientId=…, XClientSecret=…)` then `cashfree.PGCreateOrder(req, None, None)`, version-less (verified against `cashfree_pg/api_client.py`: `def PGCreateOrder(self, create_order_request=None, …)`, version taken from `self.XApiVersion`). The v5+ method signature has no leading version argument; the README shows the version-first call only under its "Version < 5" section.
- What to fix: migrate to the instance constructor and drop the version first-arg from every method. To pin the previous v5 (2025-01-01) contract, set `cashfree.XApiVersion = "2025-01-01"`.
- What to test: order create/fetch; that the instance carries credentials; webhook verification.
- Backward compat: Python ≥ 3.9; min API version `2023-08-01`; not source-compatible with v4 version-first calls: the version-first signature is gone in v5+.
- Source: https://github.com/cashfree/cashfree-pg-sdk-python (README @ 6.0.1, both styles shown) · https://pypi.org/project/cashfree-pg/ (as-of 2026-06-23).

#### Python `cashfree-pg` 6.0.x (2026-05-18; PyPI 6.0.1)

- **Breaking?** Yes: regenerated against the `2026-01-01` spec.
- What changed: new spec models; SDK default `x-api-version` = `2026-01-01`. Call style is unchanged from 5.x (version-less instance style).
- What to fix: bump to `cashfree-pg>=6,<7`; re-run tests; decide pin `2025-01-01` (set `cashfree.XApiVersion`) vs the SDK default `2026-01-01`.
- What to test: model (de)serialization for every method you use; webhook verification.
- Backward compat: Python ≥ 3.9; call convention unchanged from 5.x. PyPI tops at 6.0.1: 6.0.2–6.0.5 are tagged but unpublished.
- Source: https://pypi.org/project/cashfree-pg/ (6.0.1), as-of 2026-06-23. Field-level delta unverified (notes sparse).

#### Java 4.0.1 (2024-01-22, boundary)

- **Breaking?** Yes: new PG APIs. Fix: migrate from 3.x; `x-api-version: 2023-08-01`. Backward compat: Java 8; not drop-in from 3.x.
- Source: https://github.com/cashfree/cashfree-pg-sdk-java/releases/tag/4.0.1 (as-of 2026-06-23).

#### Java 5.0.0 (~2025-04-01)

- **Breaking?** Yes: credential setup + call signature change.
- What changed: v4: `Cashfree.XClientId=…; Cashfree cashfree = new Cashfree(); cashfree.PGCreateOrder(xApiVersion, request, …)` (version 1st arg). v5+: `Cashfree cashfree = new Cashfree(Cashfree.SANDBOX, "<id>", "<secret>", null,null,null); cashfree.PGCreateOrder(request, null,null,null)`: version removed (verified against `Cashfree.java`: only the version-less signature exists; pin via the `XApiVersion` field). The version-first call is the pre-v5 style: the README shows it only under "Version < 5"; it will not compile against the v5+ method signatures.
- What to fix: pass credentials into `new Cashfree(id, secret, …)`; remove the `xApiVersion` first argument from every call.
- What to test: `ApiResponse<OrderEntity>` order create/fetch; `ApiException` handling; default api-version behavior.
- Backward compat: Java 8 (unchanged); min API version `2023-08-01`; not drop-in.
- Source: https://github.com/cashfree/cashfree-pg-sdk-java (README @ 5.0.0 vs 4.2.4) · https://central.sonatype.com/artifact/com.cashfree.pg.java/cashfree_pg (as-of 2026-06-23).

#### Java 6.0.x (2026-05-26; Maven 6.0.2)

- **Breaking?** Yes (major; new spec). Fix: bump to `6.0.2`; re-test; decide api-version pin. Test: all called methods; webhook verify. Backward compat: Java 8; call signature unchanged from 5.x.
- Source: https://central.sonatype.com/artifact/com.cashfree.pg.java/cashfree_pg (as-of 2026-06-23). Field-level delta unverified.

#### Go v4.0.1 (2024-01-22, boundary)

- **Breaking?** Yes: new PG APIs. Fix: migrate from 3.x; `x-api-version: 2023-08-01`. Backward compat: Go 1.18; not drop-in from 3.x.
- Source: https://github.com/cashfree/cashfree-pg/releases/tag/v4.0.1 (as-of 2026-06-23).

#### Go v5.0.0 (2025-04-07)

- **Breaking?** Yes: the primary call form drops the version argument.
- What changed: v4 `cashfree.PGCreateOrder(&version, &request, nil, nil, nil)` (version pointer 1st arg). v5+ `cashfree.PGCreateOrder(&request, nil, nil, nil)`. The legacy form is still shown as an alternative in v5/v6 READMEs (appears overloaded/both-supported).
- What to fix: drop the leading `&version` from calls.
- What to test: `(response, httpResponse, err)` order create/fetch; credential config via `cashfree.XClientId = &clientId`; error path.
- Backward compat: Go 1.18; min API version `2023-08-01`; not drop-in.
- Source: https://github.com/cashfree/cashfree-pg (README @ v5.0.0 vs v4.2.0) (as-of 2026-06-23).

#### Go v6.0.0 (2026; latest v6.0.5, 2026-05-12)

- **Breaking?** Yes: major, with an import path change. The module path becomes `/v6`; new spec; import path `github.com/cashfree/cashfree-pg/v6`.
- What to fix: update the import to `…/cashfree-pg/v6` and bump `go.mod`; `go get github.com/cashfree/cashfree-pg/v6@v6.0.5`.
- What to test: compile (import path), all called methods, webhook verify.
- Backward compat: Go 1.18; call signature unchanged from v5; not drop-in (import path).
- Source: https://pkg.go.dev/github.com/cashfree/cashfree-pg/v6 (as-of 2026-06-23).

#### PHP 4.0.0 (2024-01-22, boundary)

- **Breaking?** Yes: new PG APIs. Fix: migrate from 3.x. Backward compat: not drop-in from 3.x.
- Source: https://github.com/cashfree/cashfree-pg-sdk-php/releases/tag/4.0.0 (as-of 2026-06-23).

#### PHP 6.0.x (2026-05)

- **Breaking?** Yes: minimum PHP raised (runtime requirement + version-less call style).
- What changed: like the other v5+ SDKs, current PHP uses the instance / version-less style, verified against `lib/Cashfree.php` source: constructor `new \Cashfree\Cashfree($XEnvironment, $XClientId, $XClientSecret, $XPartnerApiKey, $XPartnerMerchantId, $XClientSignature, $XEnableErrorAnalytics)`, an instance field `public $XApiVersion = "2026-01-01"` for pinning, and `PGCreateOrder($create_order_request, $x_request_id = null, $x_idempotency_key = null, $http_client = null)`, with no leading `$x_api_version` argument. The README still documents the static `\Cashfree\Cashfree::$XClientId = …` + version-first call under its "Version < 5" section. The 6.0.0/6.0.5 bump also raises min PHP to ^8.1 and targets a new spec.
- What to fix: bump your PHP runtime to 8.1+ for 6.0.0/6.0.5 (or pin `6.0.1` to stay on PHP 7.2–8.0). If migrating off a pre-v5 SDK, switch to the instance constructor and drop the `$x_api_version` first argument from every call; pin via `$cashfree->XApiVersion = "2025-01-01"` if you need the previous v5 (2025-01-01) contract.
- What to test: order create/fetch; `guzzlehttp/guzzle ^7.3` satisfied; webhook handling.
- Backward compat: PHP ^8.1 (6.0.0/6.0.5) or ^7.2‖^8.0 (6.0.1, ≤5.x). Within the v5+ line the call signature is stable; the version-first→version-less change matters only when migrating up from a pre-v5 SDK.
- Source: https://github.com/cashfree/cashfree-pg-sdk-php (composer.json @ 6.0.5 vs 6.0.1) · https://packagist.org/packages/cashfree/cashfree-pg (as-of 2026-06-23).
- Docs bug: the README at tag 6.0.5 contains copy-pasted JavaScript example syntax (`Cashfree.PGCreateOrder(request).then(...)`). That is a documentation error, not the actual PHP API. The 6.0.1 and 5.0.3 READMEs show the correct PHP.

#### .NET 4.0.0 (2024-01-22, boundary)

- **Breaking?** Yes: new PG APIs. Fix: migrate from 3.x. Backward compat: not drop-in from 3.x.
- Source: https://github.com/cashfree/cashfree-pg-sdk-dotnet/releases/tag/4.0.0 (as-of 2026-06-23).

#### .NET 5.0.0 (2025)

- **Breaking?** Yes: credential setup + call signature change.
- What changed: v4 `var cashfree = new Cashfree(); cashfree.PGCreateOrder("2022-09-01", request, null,null,null)` (version 1st arg, static creds). v5+ `var cashfree = new Cashfree(Cashfree.SANDBOX, "<id>", "<secret>", null,null,null,null); cashfree.PGCreateOrder(request, null,null,null)`: version removed (version-less instance methods; the README shows version-first only under its "Version < 5" section).
- What to fix: use the `new Cashfree(env, id, secret, …)` constructor; remove the version first arg.
- What to test: order create/fetch; exception handling; default api-version; target-framework compatibility; **TLS 1.2+ on old .NET Framework** (see `references/backend-sdks.md`).
- Backward compat: netstandard2.0/2.1, .NET FW 4.7+, .NET 6.0; min API version `2023-08-01`; not drop-in.
- Source: https://github.com/cashfree/cashfree-pg-sdk-dotnet (README @ 5.0.6 vs 4.2.0) · https://www.nuget.org/packages/cashfree_pg (as-of 2026-06-23).

#### .NET 6.0.x (`cashfree-dotnet-pg` 6.0.7)

- **Breaking?** Yes: major; adds net8.0 target; the package id changed. Install with `dotnet add package cashfree-dotnet-pg`; the old `cashfree_pg` package is frozen at 5.0.6. Default `x-api-version` is `2026-01-01`, matching the published REST version.
- Source: https://www.nuget.org/packages/cashfree-dotnet-pg · https://github.com/cashfree/cashfree-pg-sdk-dotnet (csproj @ 6.0.7), re-verified 2026-10-16.

### Web

#### cashfree.js v1/v2 to v3 (the one real web transition)

- **Breaking?** Yes: legacy web checkout is deprecated. Platform transition tied to API `2022-09-01`.
- What changed: legacy V1/V2 web checkout (JS from `checkout.cashfree.com`) used `order_token`/`payment_link` and let you redirect to checkout straight from the API. V3 (`2022-09-01`) removed that: Create Order now returns `payment_session_id`, and you must use `cashfree.js` (`sdk.cashfree.com/js/v3/`) to start checkout. All `cf_*` IDs also became strings.
- What to fix: replace any `checkout.cashfree.com` script with `<script src="https://sdk.cashfree.com/js/v3/cashfree.js">` (or `npm i @cashfreepayments/cashfree-js`); stop reading `order_token`/`payment_link`, read `payment_session_id`; init `const cashfree = await load({ mode })` then `cashfree.checkout({ paymentSessionId, redirectTarget })`; treat `cf_*` IDs as strings.
- What to test: Order create returns `payment_session_id`; checkout for each `redirectTarget` (`_self`/`_blank`/`_top` redirect, `_modal`/inline DOM); the `checkout()` promise resolves for `_modal`/inline; string `cf_*` IDs round-trip.
- Backward compat: not backward compatible. V1/V2 merchants must migrate; V3 (2022-09-01) merchants are already on the current model.
- Source: `cashfree/docs` → `payments/migration/overview.mdx`, `payments/migration/migration.mdx`; method shapes in `payments/online/web/redirect.mdx` and `payments/online/element/sdks.mdx` (as-of 2026-06-23).

Sources for web version data: `gh api` (tags/releases/commits), the npm registry JSON API (`registry.npmjs.org/@cashfreepayments/cashfree-js`, `registry.npmjs.org/@cashfreepayments/pg-react`, `registry.npmjs.org/@cashfreepayments/pg-svelte`), the served `https://sdk.cashfree.com/js/v3/cashfree.js`, the `cashfree/docs` repo, and `gh api repos/cashfree/pg-react/{tags,releases}` / `gh api repos/cashfree/pg-svelte/{tags,releases}` (as-of 2026-06-23).

### Mobile

Shared 1.x → 2.x break (all platforms): order token → `payment_session_id`. Each platform's 2.0.0-era release replaced the legacy order-token session with a `payment_session_id`-based `CFSession`. This is the single cross-platform breaking migration. Source for all entries below: the platform `.mdx` named, as-of 2026-06-23.

| Entry | What changed | What to fix | What to test | Backward compat |
|---|---|---|---|---|
| Android 2.0.0 (2022-10-02, 1.x→2.x) | New UPI Intent bottom-sheet UI; order token replaced with `payment_session_id`; WebCheckout mode added | Build `CFSession` from `payment_session_id` (from Order-Create), not the legacy token | Session build + UPI Intent + WebCheckout flows | Not drop-in from 1.x. Source `android.mdx` v.2.0.0 |
| Android 2.2.8 (2025-07-23, build floor) | Compatibility to Android API level 35 | Bump `compileSdk`/`targetSdk` toolchain | Build at API 35; flows on Android 15 | Drop-in at call-site; toolchain bump. Source `android.mdx` v.2.2.8 |
| Android 2.4.0 (2026-05-22, build floor) | Android 16 migration; UPI Intent app reordering | Update toolchain for Android 16; validate UPI Intent ordering if you depend on it | Build/run on Android 16; UPI Intent app list | Drop-in at call-site; platform migration. Source `android.mdx` v.2.4.0 |
| iOS 2.0.0 (2022-11-25, 1.x→2.x) | `setOrderToken()` deprecated in `CFSession` builder; `payment_session_id` added; headless card OTP | Replace `setOrderToken(...)` with the `payment_session_id` session builder | Session via `payment_session_id`; card headless OTP | Not drop-in from 1.x. Source `ios.mdx` v.2.0.0 |
| iOS 2.0.18 (2024-09-23, OS/Swift floor) | Min iOS 12, swift_version 5.10; amazonpay/whatsapp/cred | Deployment target ≥ iOS 12; Swift toolchain ≥ 5.10 | Build on bumped toolchain; new UPI app launches | Drops < iOS 12. Source `ios.mdx` v.2.0.18 |
| iOS 2.1.0 (2025-01-06, deprecation signal) | Deprecation message for Drop Payments at init | Plan migration off the deprecated Drop initializer | Drop still works but warns | Drop-in (warning only); signals future removal. Source `ios.mdx` v.2.1.0 |
| iOS 2.2.0 (2025-03-25, build floor) | PayFast in WebCheckout; framework built with Xcode 16 | Build with Xcode-16-compatible toolchain (older Xcode may fail to link the xcframework) | Build under Xcode 16; WebCheckout PayFast | Drop-in at call-site; build-toolchain floor. Source `ios.mdx` v.2.2.0 |
| Flutter 2.0.0+3 (token→session, 1.x→2.x) | Support for `payment_session_id` | Build `CFSession` from `paymentSessionId`, not the legacy token | Session creation on both platforms | Not drop-in from 0.0.x/1.x. Source `flutter.mdx` v2.0.0+3 |
| Flutter 2.0.17+20 / 2.1.1+31 (compileSdk 34), 2.2.9+47 (API 35), 2.4.0+52 (Android 16) | compileSdk 34 (+ namespace fix at 2.1.1+31); API level 35; Android 16 migration (+ iOS `FlutterImplicitEngineDelegate`, additive) | Bump host Android compileSdk/AGP/namespace accordingly; for 2.4.0+52 custom-engine iOS embeds, validate `FlutterImplicitEngineDelegate` | Android Gradle build at the relevant level; iOS engine-delegate embedding | Drop-in at Dart call-site; raises Android toolchain floor. Source `flutter.mdx` |
| React Native 2.0.1 (2022-12-15, 1.x→2.x) | Order token → Session ID; `cashfree-pg-api-contract` bumped to v2.0.0 | Migrate to `payment_session_id` `CFSession`; bump the `cashfree-pg-api-contract` peer to 2.x | Session creation; `CFCallback`/`CFErrorResponse` | Not drop-in from 1.x. Source `react-native.mdx` v.2.0.1 |
| React Native 2.2.5 (Android 15/Expo), 2.4.0 (Android 16) | Android build floors | Bump host Android toolchain (API 35 / Android 16); for Expo re-verify config/plugin after 2.2.5 | Android builds; Expo prebuild; UPI Intent ordering | Drop-in at JS call-site. Source `react-native.mdx` v.2.2.5 / v.2.4.0 |
| Cordova 1.0.10 (2025-08-01, build floor) | Android 15 migration | Bump host Cordova Android platform/toolchain for Android 15 | Cordova Android build on Android 15 | Drop-in at JS call-site. Source `cordova.mdx` v.1.0.10 |

### Subscriptions

#### API `2023-08-01`: new mandate-based Subscriptions API (breaking vs legacy v1)

- **Breaking?** Yes: new surface; migration off legacy v1.
- What changed: RESTful Subscriptions under PG base `/pg`, `x-api-version: 2023-08-01`. Endpoints: `POST/GET /subscriptions`, `GET/POST /subscriptions/{id}`, `POST /subscriptions/{id}/manage` (CANCEL/PAUSE/ACTIVATE/CHANGE_PLAN), `GET/POST /plans`, `GET /plans/{id}`, `/subscriptions/{id}/payments[...]`, `/subscriptions/{id}/refunds[...]`, `POST /subscriptions/pay`, `/subscriptions/eligibility/payment_methods`. Distinct from legacy v1 (`/api/v2/subscriptions`, host without `/pg`).
- What to fix: if migrating off legacy v1, change host/path from `api.cashfree.com/api/v2/subscriptions/...` to `api.cashfree.com/pg` + the new resource paths; send `x-api-version: 2023-08-01` + `x-client-id`/`x-client-secret`; move from v1 verb endpoints (activate/pause/cancel/charge) to the resource + `/manage` model; map plan creation to `POST /plans`.
- What to test: create plan → create subscription (mandate auth) → fetch → raise payment (`/subscriptions/pay`) → manage (pause/activate/cancel) → fetch payments/refunds; verify the post-auth redirection payload; sandbox first.
- Backward compat: additive at PG-API level (no PG endpoints removed); not a drop-in for legacy v1 (different host/paths/model: treat as a migration). Legacy v1 is still documented under `.../previous/subscriptionsv1/`.
- Source: `cashfree/docs` → `openapi/payments/v2023-08-01.yaml`, `api-reference/payments/previous/v2023-08-01/subscription` (as-of 2026-06-23).

#### API `2025-01-01`: controlled pre-debit notify + execute (non-breaking, UPI only)

- **Breaking?** No: purely additive.
- What changed: 6 new endpoints vs `2023-08-01` (nothing removed): `POST /subscriptions/pay/controlled/notify-mandate`, `POST /subscriptions/pay/controlled/execute-mandate`, and four `GET .../controlled/notifications|executions[/{id}]`. Implements the RBI pre-debit-notification-then-charge flow. UPI mandates only (docs: eNACH/PNACH not supported; card "planned for a future release").
- What to fix: optional. To adopt: send `x-api-version: 2025-01-01`, call notify-mandate, then execute-mandate after the compliance window; poll status via the new GETs. Existing `2023-08-01` integrations need no change.
- What to test: for UPI-mandate subs: notify → wait window → execute → confirm status; confirm the non-controlled `/subscriptions/pay` path is unchanged; confirm eNACH/PNACH/card are not routed through controlled endpoints.
- Backward compat: fully backward compatible: additive endpoints; no removals/signature changes on existing subscription endpoints between `2023-08-01` and `2025-01-01`.
- Source: `cashfree/docs` → `openapi/payments/v2025-01-01.yaml`; `api-reference/payments/previous/v2025-01-01/subscription/payment/create-controlled-notification.mdx` (as-of 2026-06-23, now filed under `previous/`).

#### API `2026-01-01`: Create Subscription restructured (breaking)

- **Breaking?** Yes: the Create Subscription request body is restructured.
- What changed: Create Subscription uses a new body shape and adds `subscription_tags` and `subscription_payment_splits`. `customer_bank_account_holder_name` is retained: the live v6 schema still lists it, mandatory for TPV; Cashfree's overview release note that calls it "removed" is contradicted by the actual schema, verified 2026-10-16. Controlled subscription payments are extended to card mandates (in addition to UPI Autopay); eNACH/PNACH remain unsupported. Create Payment Link now supports subscriptions.
- What to fix: send `x-api-version: 2026-01-01` (or rely on the v6 SDK default); migrate the Create Subscription payload to the new shape. Do **not** drop `customer_bank_account_holder_name`: it is still valid in v6.
- What to test: create/fetch/manage subscription on the new body; controlled notify+execute for card mandates; subscription webhooks (updated payloads in v6).
- Backward compat: pin `x-api-version: 2025-01-01` to keep the previous Create Subscription contract until you migrate.
- Source: `https://www.cashfree.com/docs/api-reference/payments/overview` (v2026-01-01 "now available"), re-verified 2026-10-16.

#### SDK 4.2.0: PG SDKs gain subscription methods

- **Breaking?** No (additive).
- What changed: added the `subs*` family (Node `api.ts` @4.2.0, 11 methods): `subsCreatePlan`, `subsFetchPlan`, `subsCreateSubscription`, `subsFetchSubscription`, `subsManageSubscription`, `subsCreatePayment`, `subsFetchSubscriptionPayment`, `subsFetchSubscriptionPayments`, `subsManageSubscriptionPayment`, `subsCreateRefund`, `subsFetchSubscriptionRefund` (+ helpers `subscriptionDocumentUpload`, `subscriptionEligibility`). The naming is `subs*`, not `PGCreateSubscription`.
- What to fix: upgrade SDK ≥ 4.2.0; call `subs*`, passing the API version as the first arg in the legacy style.
- What to test: plan/subscription/payment/refund flows against sandbox.
- Backward compat: additive; the `subs*` set is identical 4.2.0 → 5.1.3 (no renames/removals), so subscription code survives the 4.x→5.x bump: only the default `x-api-version` you pass changed.
- Source: `cashfree/cashfree-pg-sdk-nodejs` release 4.2.0 + `api.ts` @4.2.0/5.1.3 (as-of 2026-06-23).

Subscriptions sources: `cashfree/docs` (OpenAPI specs + API-reference `.mdx`), the PG SDK source/releases and the `android-subscription-sdk` sample. Every version/endpoint/method claim was checked against a spec, source file or release note.

## Upgrade-planning workflow

Use this to plan a Cashfree SDK or REST API upgrade, for example "upgrade `cashfree-pg` from 4.x to 6.x" or "move `x-api-version` `2022-09-01` to the latest". It is the reasoning layer; the sections above are the facts. If an entry looks stale (check its as-of date), re-verify against the live registry before relying on a plan. For a factual "what changed in version Z" lookup with no upgrade intent, read the sections above directly.

### Entry schema

Each versioned change above follows this schema:

```markdown
### <Component> <version> — <release date>
- **Type:** Breaking | Feature | Fix | Deprecation | Security
- **Breaking?:** Yes/No — if Yes, exactly what breaks
- **What changed:** <concise description>
- **What to fix (your code):** <concrete action when upgrading INTO this version, or "Nothing">
- **What to test:** <checklist of things to re-verify>
- **Backward compat:** <min runtime · min API version · drop-in vs not>
- **Source:** <URL> — as-of <YYYY-MM-DD>
```

Each component opens with a version timeline table, which the workflow walks to compute a multi-step upgrade (for example 4.0 → 6.0):

```markdown
| version | date | breaking? | headline |
```

### Algorithm

1. Identify the component and language. Map the dependency to its data:

| Dependency / signal | Data in this file |
|---|---|
| `cashfree-pg` (npm/PyPI), `com.cashfree.pg.java:cashfree_pg`, `github.com/cashfree/cashfree-pg`, `cashfree/cashfree-pg` (Packagist), `cashfree_pg` (NuGet) | Backend SDK sections |
| `x-api-version` header / `XApiVersion` (PG) | REST API sections |
| `@cashfreepayments/cashfree-js`, `pg-react`, `pg-svelte`, `sdk.cashfree.com/js/v3` | Web sections |
| `com.cashfree.pg:api`, `CashfreePG`, `flutter_cashfree_pg_sdk`, `react-native-cashfree-pg-sdk`, `cordova-plugin-cashfree-pg`, `capacitor-plugin-cashfree-pg` | Mobile sections |
| `cashfree-payout` / `cashfree_payout` / payout SDKs | `../cashfree-payouts/references/versions.md` |
| `cashfree-verification` / `cashfree_verification` / KYC SDKs | `../cashfree-secure-id/references/versions.md` |
| subscriptions / `subs*` methods / mandates | Subscriptions sections |

2. Detect the current version. Do not ask if you can read it. Read the project's manifest:

| Language / platform | File | What to read |
|---|---|---|
| Node | `package.json` | `dependencies["cashfree-pg"]` (resolve `package-lock.json` for the exact installed version) |
| Python | `requirements.txt` / `pyproject.toml` / `poetry.lock` | `cashfree-pg==` |
| Java | `pom.xml` / `build.gradle` | `<artifactId>cashfree_pg</artifactId>` version |
| Go | `go.mod` | `github.com/cashfree/cashfree-pg/vN vX.Y.Z` (note the `/vN` major suffix) |
| PHP | `composer.json` / `composer.lock` | `cashfree/cashfree-pg` |
| .NET | `*.csproj` / `packages.config` | `cashfree_pg` |
| Mobile | `build.gradle`, `Podfile`/`Package.swift`, `pubspec.yaml`, `package.json` | the SDK coordinate |
| API version | source code | the `x-api-version` string / `XApiVersion` setting passed to the SDK or sent on requests |

   Also detect the call style in use (instance vs static/legacy version-first): it determines what the migration touches. If you cannot find the current version, ask the user for it and the target.

3. Confirm the target is real. Re-verify, do not trust memory.
   - Before quoting "latest", re-check the registry (npm/PyPI/Maven Central/pkg.go.dev/Packagist/NuGet) directly: registries move and this file may lag.
   - Honor the registry-vs-tag traps listed under "Publication ceilings". Example: .NET v6 ships under the renamed NuGet package `cashfree-dotnet-pg` (latest `6.0.7`); the old `cashfree_pg` package is frozen at 5.0.6. Java verification 3.0.0 is not on Maven Central. Surface the ceiling or the renamed package instead of advising a target the user cannot install.
4. Collect the breaking changes between current and target. From the component's timeline table, take every row with `breaking? = Yes` strictly after the current version and up to and including the target. Pull each one's detail block. Do the same on the API axis if `x-api-version` is also changing.
5. Synthesize the migration report in the format below.

### Output format

Produce a single report:

```
## Upgrade plan: <component> <from> → <to>   (+ x-api-version <from> → <to> if applicable)

### Summary
<1–3 sentences: how many breaking steps, the headline risks, whether it's drop-in.>

### Breaking changes you must handle (in order)
1. <version> — <what changed> [Source]
2. ...
(If none: "No breaking changes between these versions — this is a safe bump.")

### Migration steps
1. Bump the dependency: <exact install/edit command>.
2. <code change per breaking step — show a before/after diff>.
3. Decide x-api-version: <pin recommendation + why>.
...

### Test checklist
- [ ] <union of the "What to test" items from every step>
- [ ] Backend re-verify still passes (PGFetchOrder/GET order → PAID)
- [ ] Webhook signature verification on the raw body
- [ ] <runtime/build floor check, e.g. PHP ≥ 8.1, Android API level>

### Backward-compatibility & runtime warnings
- <min runtime bumps, import-path changes, not-drop-in notes, registry ceilings>

### Gaps / unverified
- <anything the changelog marked undocumented — e.g. the v4→v5 API delta — that the user must validate themselves>
```

Rules:

- **MUST** present breaking steps oldest to newest. A 4.x → 6.x jump walks through the 5.0.0 change; it does not skip to 6.x.
- Show diffs, not prose, for code changes: the user will edit real files.
- **NEVER** invent a fix for an undocumented delta. If the data says a step is undocumented (for example PG API v5 `2025-01-01`), say "validate against your own response contract" and do not fabricate field changes.
- Carry provenance: cite the entry, which carries the upstream Source URL and as-of date.
- State both axes (SDK and `x-api-version`) in every plan, even if only one changes.
- The plan is only as good as this data. Check as-of dates, and re-verify the target on the actual registry before calling it "latest".
- Respect publication ceilings: .NET v6 is on NuGet only under `cashfree-dotnet-pg`, not `cashfree_pg`; Java VRS 3.0.0 is not on Central; PyPI `cashfree-pg` tops at 6.0.1.

### Worked example: `cashfree-pg` (Node) 4.0.0 → 6.0.4

Detected: `package.json` → `cashfree-pg ^4.0.0`; calls use the static/legacy style (`Cashfree.PGCreateOrder("2023-08-01", …)`); `x-api-version 2023-08-01`. Target: latest (`6.0.6`, npm; as-of 2026-10-16).

Breaking steps between 4.0.0 and 6.0.x (from the Node section):

1. 5.0.0: instance client `new Cashfree(env, id, secret)`; calls drop the version arg.
2. 6.0.x: major bump to the new spec; SDK default `x-api-version` becomes `2026-01-01`.

Migration steps:

1. `npm i cashfree-pg@^6` (currently resolves to 6.0.6).
2. Pick a call style and apply it consistently:
   ```diff
   - Cashfree.XClientId = process.env.CASHFREE_APP_ID;
   - Cashfree.XClientSecret = process.env.CASHFREE_SECRET_KEY;
   - const res = await Cashfree.PGCreateOrder("2023-08-01", request);
   + const cashfree = new Cashfree(CFEnvironment.PRODUCTION,
   +   process.env.CASHFREE_APP_ID, process.env.CASHFREE_SECRET_KEY);
   + const res = await cashfree.PGCreateOrder(request);
   ```
   Or keep the legacy static style and pass `"2025-01-01"` first on every method. Do not mix.
3. Decide `x-api-version`. The v6 SDK defaults to `2026-01-01`, the published latest REST version (`2025-01-01` is the previous version). `2026-01-01` has breaking response-schema changes, so if your code still depends on the previous v5 contract, pin it until you migrate: `cashfree.XApiVersion = "2025-01-01"`.

Test checklist: order create/fetch → `PAID`; refund; webhook signature on raw body; every `PGxxx` you call (response models may have shifted at the major bump); the api-version actually sent on the wire.

Backward compat and warnings: not drop-in across the 5.0.0 boundary (constructor + call signature); Node engine not enforced by the SDK. Gap: the v4 → v5 REST API delta (`2023-08-01` → `2025-01-01`) is undocumented by Cashfree. Validate response shapes against your own contract and do not assume zero field changes.
