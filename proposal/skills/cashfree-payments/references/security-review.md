# Security review

Workflow for auditing and fixing security issues in a Cashfree payment-flow integration, on request ("security review my Cashfree integration", "is my payment flow secure", "scan my payment dependencies"). The agent is an auditor: it reads the merchant's integration code, reports vulnerabilities with `file:line` and a concrete exploit, and proposes fixes as diffs.

## Scope

Audit only the Cashfree payment flow and its immediate data flow: order create/verify, webhooks, refunds, secrets, SDK/dependency posture. Do not wander into unrelated code and do not flood the developer with findings outside the payment path.

- A version upgrade plan goes to `references/versions.md`. Sandbox-to-production steps go to `references/go-live.md`.
- Non-payment issues (a SQL injection in a search route, an IDOR on a profile endpoint) are **report-only**. List them once as an out-of-scope FYI. Do not fix, refactor or touch those files unless the developer explicitly asks in a separate go-ahead.
- If you find no Cashfree payment code, say so and stop.

## Modes

Run both unless the developer scopes it.

- **Mode A**: integration security audit. Logic and semantic vulnerabilities in how Cashfree was wired. These never go stale.
- **Mode B**: dependency and version posture. A stale or deprecated Cashfree SDK or API version, plus companion packages checked against live vulnerability databases via a shell-out scanner.

## Find the payment flow first

Locate the payment touchpoints. Audit those files plus the code that feeds them (the amount handler, the verify step). Prefer the knowledge graph or grep over reading the whole repo. Signals to grep for:

- Imports: `cashfree-pg`, `cashfree_pg`, `@cashfreepayments/cashfree-js`, `github.com/cashfree/cashfree-pg`, any mobile SDK coordinate.
- SDK/API calls: `PGCreateOrder`, `PGFetchOrder`, `PGOrderFetchPayments`, `/pg/orders`, `/pg/orders/{id}`, refund/settlement calls.
- Session and redirect: `payment_session_id`, `return_url`, `notify_url`.
- Webhook routes: handlers that read `x-webhook-signature` / `x-webhook-timestamp`, or a route named `webhook`/`callback`.
- Secrets: `x-client-secret`, `CASHFREE_SECRET_KEY`, `XClientSecret`.

## Mode A: integration audit

Walk this catalog against the detected code. For each hit record `file:line`, severity and a one-line exploit. Items 1–4, 8–9 and 12 are where real payment fraud happens; prioritise them. Code is Node-first (`cashfree-pg`); the heuristic and fix translate to other languages.

| # | Vulnerability | Severity |
|---|---|---|
| 1 | Trusting client-side payment status instead of server-side re-verify (`PGFetchOrder` / GET order) | Critical |
| 2 | Treating the `return_url` redirect as proof of payment | Critical |
| 3 | Amount or currency taken from the client and not recomputed/verified server-side | Critical |
| 4 | Webhook signature not verified at all | Critical |
| 5 | Signature verified on parsed/re-serialized JSON rather than the **raw** request body | High |
| 6 | Signature compared with a non-constant-time string compare | Medium |
| 7 | No webhook timestamp / replay protection | High |
| 8 | `x-client-secret` exposed in frontend or mobile code | Critical |
| 9 | Hardcoded `PROD_` keys or secrets committed to version control | Critical |
| 10 | Secrets written to logs | High |
| 11 | Missing idempotency: duplicate capture or reused `order_id` | High |
| 12 | PCI hygiene: logging or storing PAN, CVV, or raw token data | Critical |
| 13 | Missing HTTPS or no domain/app whitelisting | High |
| 14 | Authorization gaps on refund / easy-split / payout (IDOR on `order_id`, refund without an auth check) | High |
| 15 | Insecure deserialization of the webhook payload | Medium |
| 16 | Error handling that leaks stack traces or secrets to the client | Medium |
| 17 | SSRF risk via reflected `notify_url` / `return_url` | Medium |
| 18 | Weak or guessable `order_id` generation | Medium |

### Detail per item

**1. Client-side payment status (Critical).** Detect: the order is marked paid from a value the browser/app sent (query param, POST body, SDK callback result) with no server call to Cashfree.

Insecure:

```js
app.get("/payment/return", (req, res) => {
  if (req.query.order_status === "PAID") fulfillOrder(req.query.order_id); // attacker sets ?order_status=PAID
});
```

Secure: re-verify server-side and trust only Cashfree's response.

```js
const resp = await cashfree.PGFetchOrder(orderId);
if (resp.data.order_status === "PAID") fulfillOrder(orderId);
```

**2. `return_url` redirect as proof of payment (Critical).** Detect: fulfilment happens inside the `return_url` handler with no `PGFetchOrder` / webhook confirmation. The `return_url` is only a redirect; it fires even if payment failed or the user navigates there directly. Fix: treat `return_url` as "show a status page" and gate fulfilment on `PGFetchOrder` (sync) or the verified webhook (async). Never neither.

**3. Amount / currency from the client (Critical).** Detect: `order_amount` is read from the request body/client and passed straight into `PGCreateOrder`. Insecure: `order_amount: req.body.amount` lets an attacker pay ₹1 for a ₹10,000 cart. Secure: compute the amount server-side from the cart/catalog; after payment, assert `resp.data.order_amount === expectedAmount` before fulfilling. Pin `order_currency` server-side too.

**4. Webhook signature not verified (Critical).** Detect: a webhook/callback route that parses the body and acts on it with no signature check. Secure (Node SDK):

```js
cashfree.PGVerifyWebhookSignature(req.headers["x-webhook-signature"], rawBody, req.headers["x-webhook-timestamp"]);
```

Reject with HTTP 401 on failure. Never fulfil on an unverified webhook.

**5. Signature on parsed JSON (High).** Detect: the handler verifies `req.body` (already parsed by `express.json()`) instead of the raw bytes. Re-serialising changes key order/whitespace, so the HMAC is computed over the wrong bytes (works by luck, fails silently, or tempts people to disable verification). Secure: capture the raw body, e.g. `express.raw({ type: "application/json" })` or `express.json({ verify: (req, _res, buf) => { req.rawBody = buf; } })`, and verify over `req.rawBody`.

**6. Non-constant-time compare (Medium).** Detect: `signature === expected` or `==` on the HMAC. Prefer the SDK verifier. If comparing manually, use `crypto.timingSafeEqual(Buffer.from(a), Buffer.from(b))` with a length guard.

**7. No timestamp / replay protection (High).** Detect: `x-webhook-timestamp` is ignored, so a captured valid webhook can be replayed. Fix: reject timestamps outside a small window (e.g. ±5 min) and/or dedupe on `cf_payment_id` / event id so a replay is a no-op.

**8. `x-client-secret` in frontend/mobile (Critical).** Detect: the secret key or a raw `PGCreateOrder` call appears in browser JS, a mobile app or any client bundle. The client must only receive the `payment_session_id`. Fix: move order creation to the backend and return only the session id.

**9. Hardcoded `PROD_` keys / secrets in VCS (Critical).** Detect: string literals matching `PROD_`/`TEST_` keys, or secrets in tracked files (`grep` the repo, check `.env` is git-ignored). Fix: move to env vars or a secrets manager; rotate any key that was committed (git history keeps it).

**10. Secrets in logs (High).** Detect: `console.log`/logger calls that print request headers, the secret, the full order request or card data. Fix: redact. Never log `x-client-secret`, card fields or full webhook payloads at info level.

**11. Missing idempotency / reused `order_id` (High).** Detect: fulfilment is not guarded against the same order or webhook being processed twice (webhooks can be redelivered). Fix: make fulfilment idempotent, keyed on `order_id`/`cf_payment_id`, and check "already fulfilled" before acting. Use a fresh unique `order_id` per attempt.

**12. PCI hygiene (Critical).** Detect: card number, CVV, expiry or raw token/cryptogram written to a DB, log or analytics event. Fix: never touch raw card data on your server. Use Cashfree.js Elements / the SDK and token-vault. Store only Cashfree references (`cf_payment_id`, instrument id).

**13. Missing HTTPS / whitelisting (High).** Detect: `http://` return/notify URLs, or a webhook endpoint served over HTTP. Fix: HTTPS everywhere; whitelist the production domain/app in the dashboard (`references/go-live.md`).

**14. Authorization gaps on refund / easy-split / payout (High).** Detect: a refund/payout endpoint that acts on an `order_id`/amount from the request without checking the caller owns that order (IDOR), or with no auth at all. Fix: authorize the caller against the order; validate the refund amount against the captured amount server-side.

**15. Insecure deserialization (Medium).** Detect: the raw webhook body fed into an unsafe deserializer (Java native deserialization, `pickle`, `yaml.load`). Fix: parse as plain JSON into a known schema only.

**16. Error handling leaks internals (Medium).** Detect: stack traces, SDK error objects or secrets returned in the HTTP response. Fix: log server-side, return a generic error to the client.

**17. SSRF via reflected `notify_url` / `return_url` (Medium).** Detect: these URLs come from client input and the server makes outbound requests with them, or they are set per request from untrusted input. Fix: set them server-side from config or an allowlist.

**18. Weak / guessable `order_id` (Medium).** Detect: sequential or predictable ids (e.g. `"order_" + counter`), which widen IDOR and enumeration. Fix: use a UUID or a cryptographically random id.

## Mode B: dependency and version posture

### Cashfree SDK staleness (no external tool)

Detect the installed Cashfree SDK/API version as the upgrade flow in `references/versions.md` does: read `package.json` / `pom.xml` / `go.mod` / `requirements.txt` / `composer.json` / `.csproj`, and the `x-api-version` in code. Flag:

- A version well behind the current published major. Hand off to `references/versions.md` for the upgrade plan.
- A runtime below the minimum-runtime floor in `references/versions.md` (e.g. old .NET Framework without TLS 1.2).
- A deprecated `x-api-version`. The API returns an `x-deprecated-at` header at runtime; surface it.

### Companion packages: shell out to a live scanner

**NEVER** recite CVEs from memory. Run the ecosystem's own advisory tool so the data is current, then triage to packages in the payment path (crypto, HTTP client, signature/JWT, serialization). Pick the tool by the lockfile present; prefer the ecosystem-native tool and fall back to `osv-scanner` / `trivy fs .`.

| Ecosystem | Primary command | Fallback |
|---|---|---|
| Node / npm | `npm audit --json` | `osv-scanner --lockfile=package-lock.json` |
| Python | `pip-audit -f json` | `osv-scanner --lockfile=requirements.txt` |
| Java / Maven | `mvn org.owasp:dependency-check-maven:check` or `trivy fs .` | `osv-scanner` |
| Go | `govulncheck ./...` | `osv-scanner --lockfile=go.mod` |
| PHP | `composer audit --format=json` | `osv-scanner --lockfile=composer.lock` |
| .NET | `dotnet list package --vulnerable --format json` | `osv-scanner` |
| Any / mixed | `osv-scanner` (OSV.dev) | `trivy fs .` |

```bash
npm audit --json                               # Node
pip-audit -f json                              # Python
govulncheck ./...                              # Go (reachability-aware)
composer audit --format=json                   # PHP
dotnet list package --vulnerable --format json # .NET
osv-scanner --lockfile=<lockfile>              # any ecosystem
trivy fs .                                      # any ecosystem, filesystem scan
```

Rules:

- Cite only scanner output, never a CVE ID from memory.
- Triage hard to the payment path. Classify each advisory as (a) **actionable**: the package is imported by or reachable from payment-flow code (crypto, the HTTP client that calls Cashfree, signature/JWT, serialization of payment data); or (b) **noise**: the advisory is in a framework/library feature the payment flow never uses (an unused Spring/Flask/Express sub-component, a transitive dep no payment code reaches). Act only on (a). List (b) at most as a one-line FYI count ("N further advisories outside the payment path"). Never bump or change deps just to clear noise. Prefer a reachability-aware scanner (`govulncheck`, `osv-scanner --call-analysis`) when available.
- Parse the JSON and keep severity (CRITICAL/HIGH first). For each kept advisory report package, installed version, fixed version, severity and a one-line reason, citing the advisory id from the scanner output.
- Propose the minimum version bump that clears the advisory, as a diff on the manifest/lockfile. If the fix is a major bump that may break the build, say so and let the developer decide; do not auto-apply. Re-run the scanner after the bump to confirm.
- Degrade gracefully. With no scanner installed, say so, offer the one-line install (e.g. `go install golang.org/x/vuln/cmd/govulncheck@latest`, `pip install pip-audit`, `brew install osv-scanner`), and meanwhile report SDK staleness plus the Mode A audit. With no network, say the scanner needs network for the live DB; do not pretend a clean result.

## Output format

Produce one report, findings ranked most-severe first:

```
## Payment-flow security review

### Findings (N)
1. [Critical] <title> — <file:line>
   Exploit: <one concrete sentence: input/state → wrong outcome>
   Fix: <what to change, 1 line> (diff below)
2. ...
(If none: "No payment-flow vulnerabilities found in the audited files: <list>.")

### Dependency posture
- Cashfree SDK: <name> <version> — <current / stale / below runtime floor / deprecated api-version>
- Scanner: <tool run> — <N actionable advisories in payment-path packages, or "clean", or "not run: reason"> (<M further advisories outside the payment path — not actioned>)

### Secret rotation (include whenever a secret was found committed)
- <secret> was committed to the repo. Removing it from the code does NOT remove it from git history — **rotate it in the Cashfree dashboard** and move the new value to env/secrets. (Omit this section only if no committed secret was found.)

### Out of scope (reported, not fixed)
- <non-payment issue — file:line — severity> — outside the payment flow; left untouched. Fix on request.
(Omit this section if nothing out-of-scope was noticed.)

### Suggested fixes
<one diff block per payment-flow finding the developer accepts>
```

- Every finding needs `file:line` and a concrete exploit scenario. No vague "this might be insecure".
- Show fixes as diffs, not prose.

## Fix workflow

1. Report first. Do not edit until the developer picks what to fix.
2. Apply accepted fixes as minimal diffs scoped to the payment flow only. Out-of-scope findings stay report-only unless the developer explicitly asks in a separate go-ahead.
3. Dependency fixes: propose the version bump or safer alternative for actionable (payment-path) advisories; apply only on confirmation, since a bump can break the build.
4. If any secret was found committed, **ALWAYS** surface the rotation reminder. Deleting it from source does not purge git history, so the live key must be rotated.
5. After fixing, re-verify with `references/testing.md`. Do not call the integration "secure" or "production-ready" without listing exactly what was checked and what remains.

## Guardrails

- Payment-flow scope only. Never expand into whole-codebase linting.
- Never fabricate CVE IDs. Cite live scanner output only, and act only on advisories reachable from the payment path.
- Destructive or auto-applied fixes need explicit confirmation.
- Re-verify after every fix and report honestly what passed and what did not.
- This is risk reduction, not a compliance certification. Say so if asked whether the integration is "PCI compliant".
