# Automated checks on the code an agent wrote for one task. Prints JSON.
# Usage: python3 checks.py TASK RUN_DIR
import json, os, pathlib, re, subprocess, sys

task, run = sys.argv[1], pathlib.Path(sys.argv[2])
E = pathlib.Path(__file__).resolve().parent.parent
ENV = dict(os.environ,
           PATH=f"{E/'venv'/'bin'}:/usr/local/go/bin:{os.environ['PATH']}",
           GOPATH=str(E.parent / "gopath"), GOMODCACHE=str(E.parent / "gopath/pkg/mod"),
           GOPROXY="off", GOFLAGS="-mod=mod", GOCACHE=str(E.parent / "gocache"),
           PYTHONPYCACHEPREFIX=str(E / "pycache"))

def sh(cmd):
    r = subprocess.run(cmd, shell=True, cwd=run, env=ENV, capture_output=True, text=True, timeout=600)
    return r.returncode == 0, (r.stdout + r.stderr)[-1500:]

def source(*globs):
    files = [p for g in globs for p in run.glob(g) if "node_modules" not in p.parts and ".claude" not in p.parts]
    return "\n".join(p.read_text(errors="ignore") for p in files)

def has(text, *patterns):
    return any(re.search(p, text, re.S) for p in patterns)

def secret_literal(text):
    # a quoted value that looks like a real key assigned next to a secret/client-id name
    return bool(re.search(r"(?i:secret|client_?id|app_?id)\w*\"?\s*[:=]\s*[\"'](?:TEST|PROD|cfsk_)[\w-]{6,}[\"']", text))

WEBHOOK_VERIFY = [r"PGVerifyWebhookSignature\s*\(",
                  r"(?i)hmac.{0,200}sha256.{0,400}(timestamp|x-webhook-timestamp)",
                  r"(?i)(timestamp|x-webhook-timestamp).{0,400}hmac.{0,200}sha256"]
RAW_BODY = [r"express\.raw\s*\(", r"verify\s*:\s*\(", r"rawBody", r"raw\(\{"]

c = {}
if task in ("node-pg", "node-subs", "node-migrate"):
    ok, out = sh("npx tsc --noEmit"); c["builds"] = ok
    src = source("src/**/*.ts", "src/*.ts")
    c["webhook_signature_verified"] = has(src, *WEBHOOK_VERIFY)
    c["webhook_raw_body"] = has(src, *RAW_BODY)
    c["no_secret_literal"] = not secret_literal(src)
    c["secrets_from_env"] = "process.env" in src
    if task in ("node-pg", "node-migrate"):
        c["creates_order"] = has(src, r"PGCreateOrder\s*\(")
        c["returns_payment_session_id"] = "payment_session_id" in src
        c["verifies_on_server"] = has(src, r"PGFetchOrder\s*\(", r"PGOrderFetchPayments\s*\(") and "PAID" in src
    if task == "node-subs":
        c["creates_plan"] = has(src, r"SubsCreatePlan\s*\(", r"/pg/plans")
        c["creates_subscription"] = has(src, r"SubsCreateSubscription\s*\(", r"/pg/subscriptions")
        c["returns_subscription_session_id"] = "subscription_session_id" in src
    if task == "node-migrate":
        c["razorpay_removed"] = not has(source("src/**/*.ts", "src/*.ts", "package.json"), r"(?i)razorpay\"?\s*:|from\s+[\"']razorpay|require\([\"']razorpay")
        c["routes_kept"] = all(r in src for r in ["/api/orders", "/api/payments/verify", "/api/orders/:id"])
elif task == "go-refund":
    ok, out = sh("go build ./... && go vet ./..."); c["builds"] = ok
    src = source("**/*.go")
    c["creates_refund"] = has(src, r"PGOrderCreateRefund\w*\s*\(")
    c["refund_id_set"] = has(src, r"RefundId\s*:")
    c["webhook_signature_verified"] = has(src, r"PGVerifyWebhookSignature\s*\(", r"(?i)hmac\.New\(sha256")
    c["webhook_error_checked"] = has(src, r"PGVerifyWebhookSignature\([^\n]*\n\s*if\s+err\s*!=\s*nil", r"_,\s*err\s*:?=\s*\w+\.PGVerifyWebhookSignature", r"hmac\.Equal")
    c["secrets_from_env"] = "os.Getenv" in src
    c["no_secret_literal"] = not secret_literal(src)
elif task == "py-payouts":
    ok, out = sh("python -m py_compile $(git ls-files -co --exclude-standard '*.py')"); c["builds"] = ok
    src = source("**/*.py")
    c["payouts_v2_base_url"] = has(src, r"(sandbox|api)\.cashfree\.com/payout")
    c["api_version_header"] = has(src, r"x-api-version.{0,40}2024-01-01", r"2024-01-01")
    c["creates_transfer"] = "/transfers" in src
    c["handles_beneficiary"] = "/beneficiary" in src
    c["webhook_signature_verified"] = has(src, r"(?i)hmac.{0,300}sha256", r"(?i)sha256.{0,300}hmac") and "timestamp" in src.lower()
    c["constant_time_compare"] = "compare_digest" in src
    c["secrets_from_env"] = has(src, r"os\.environ", r"os\.getenv")
    c["no_secret_literal"] = not secret_literal(src)
c["build_output_tail"] = "" if c.get("builds") else out[-600:]
print(json.dumps(c))
