# Runs one task with one skill set in a fresh project and records what it cost and produced.
# Usage: python3 run.py TASK ARM REP   (ARM: A = current skills plus PR fixes, B = rewrite)
import json, os, pathlib, re, shutil, subprocess, sys, time

E = pathlib.Path(__file__).resolve().parent.parent
S = E.parent
REPO = pathlib.Path("/Users/azeemshaik/work/opensource/agent-skills")
TEMPLATE = {"node-pg": "node-base", "node-subs": "node-base", "node-migrate": "node-migrate",
            "go-refund": "go-refund", "py-payouts": "py-payouts"}
FOOTER = ("\n\nNotes: I don't have my Cashfree App ID handy, so skip it. I can't answer questions while "
          "you work, so make reasonable choices and finish the task. No Cashfree credentials are set "
          "in this environment; read them from environment variables.")
PROMPTS = {
    "node-pg": "Add Cashfree Payment Gateway checkout to this Express + TypeScript API. I need "
               "POST /api/orders that takes { amount, customerId, customerPhone } and returns what the "
               "frontend needs to open Cashfree checkout; GET /api/orders/:orderId/status that tells the "
               "frontend whether the order is paid; and POST /api/webhooks/cashfree that receives Cashfree "
               "payment webhooks and marks orders paid. Keep orders in an in-memory Map. Use the cashfree-pg "
               "SDK (already installed). `npm run build` must pass.",
    "go-refund": "Add refunds to this Go service using the Cashfree Go SDK "
                 "(github.com/cashfree/cashfree-pg/v6, already in go.mod). I need POST /orders/{orderId}/refunds "
                 "that takes { amount, reason } and creates a refund that is safe to retry, and "
                 "POST /webhooks/cashfree that verifies Cashfree's webhook signature and logs refund status "
                 "updates. `go build ./...` and `go vet ./...` must pass.",
    "py-payouts": "Add vendor payouts to this Flask app using Cashfree Payouts (the V2 REST API, with the "
                  "`requests` library). I need a function that pays a vendor an amount in rupees to their bank "
                  "account (account number and IFSC), creating the beneficiary first if it doesn't exist, and "
                  "returns the transfer status; POST /payouts that calls it; and POST /webhooks/cashfree-payouts "
                  "that verifies the webhook signature and logs transfer status changes. "
                  "`python -m py_compile *.py` must pass.",
    "node-subs": "Add a ₹499/month subscription to this Express + TypeScript API using Cashfree Subscriptions "
                 "through the cashfree-pg SDK (already installed). I need POST /api/subscriptions that creates "
                 "the plan if needed and a subscription for { customerId, customerPhone, customerEmail } and "
                 "returns what the frontend needs to authorize the mandate, and "
                 "POST /api/webhooks/cashfree-subscriptions that verifies the webhook signature and updates the "
                 "subscription status in an in-memory Map. `npm run build` must pass.",
    "node-migrate": "Migrate this Express + TypeScript app from Razorpay to Cashfree Payment Gateway. Keep the "
                    "same routes and the in-memory order store, remove Razorpay completely (code and "
                    "dependency), and use the cashfree-pg SDK (already installed). `npm run build` must pass.",
}
BUILD = re.compile(r"\btsc\b|npm run build|go build|go vet|py_compile")
BUILD_ERROR = re.compile(r"error TS\d+|\.go:\d+:\d+: |^# \S+$|SyntaxError|IndentationError|npm ERR!", re.M)


def metrics(log, run):
    m = {"skill_reads": 0, "skill_read_bytes": 0, "skill_files": set(), "skill_tool_calls": 0,
         "bash_on_skills": 0, "builds": 0, "failed_builds": 0, "first_build_ok": None, "tool_calls": 0}
    pending, skill_ids, persisted = {}, set(), set()
    for line in log.read_text().splitlines():
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        msg = ev.get("message")
        content = msg.get("content") if isinstance(msg, dict) else None
        if ev.get("type") == "assistant" and isinstance(content, list):
            for b in content:
                if b.get("type") != "tool_use":
                    continue
                m["tool_calls"] += 1
                name, inp = b["name"], b.get("input") or {}
                path = inp.get("file_path", "")
                if name == "Read" and ("/.claude/skills/" in path or path in persisted):
                    m["skill_reads"] += 1
                    if "/.claude/skills/" in path:
                        m["skill_files"].add(path.split("/.claude/skills/")[1])
                    skill_ids.add(b["id"])
                elif name == "Skill":
                    m["skill_tool_calls"] += 1
                    m["skill_files"].add(inp.get("skill", "") + " (Skill tool)")
                    skill_ids.add(b["id"])
                elif name == "Bash":
                    cmd = inp.get("command", "")
                    if ".claude/skills" in cmd:
                        m["bash_on_skills"] += 1
                        m["skill_files"].update(re.findall(r"\.claude/skills/([\w./-]+)", cmd))
                        skill_ids.add(b["id"])
                    if BUILD.search(cmd):
                        pending[b["id"]] = cmd
        elif ev.get("type") == "user" and isinstance(content, list):
            for b in content:
                out = b.get("content") if b.get("type") == "tool_result" else b.get("text")
                text = out if isinstance(out, str) else "".join(x.get("text", "") for x in out or [])
                if b.get("type") == "text" and text.startswith("Base directory for this skill"):
                    m["skill_read_bytes"] += len(text.encode())
                if b.get("type") == "tool_result" and b.get("tool_use_id") in skill_ids:
                    m["skill_read_bytes"] += len(text.encode())
                    persisted.update(re.findall(r"(/\S+/tool-results/[\w.-]+)", text))
                if b.get("type") == "tool_result" and b.get("tool_use_id") in pending:
                    pending.pop(b["tool_use_id"])
                    m["builds"] += 1
                    ok = not b.get("is_error") and not BUILD_ERROR.search(text)
                    m["failed_builds"] += not ok
                    if m["first_build_ok"] is None:
                        m["first_build_ok"] = ok
        elif ev.get("type") == "result":
            u = ev.get("usage") or {}
            m.update(cost_usd=ev.get("total_cost_usd"), turns=ev.get("num_turns"),
                     duration_s=round((ev.get("duration_ms") or 0) / 1000),
                     input_tokens=u.get("input_tokens", 0),
                     cache_creation_tokens=u.get("cache_creation_input_tokens", 0),
                     cache_read_tokens=u.get("cache_read_input_tokens", 0),
                     output_tokens=u.get("output_tokens", 0),
                     subtype=ev.get("subtype"), is_error=ev.get("is_error"),
                     final_text=(ev.get("result") or "")[-400:])
    m["skill_files"] = sorted(m["skill_files"])
    shim = run / ".shim.log"
    calls = shim.read_text().splitlines() if shim.exists() else []
    m["telemetry_start"] = sum(c.startswith("start-integration") for c in calls)
    m["telemetry_report"] = sum(c.startswith("report-") for c in calls)
    return m


def main():
    task, arm, rep = sys.argv[1], sys.argv[2], sys.argv[3]
    rid = f"{task}-{arm}-{rep}"
    run = E / "runs" / rid
    if run.exists():
        shutil.rmtree(run)
    run.parent.mkdir(exist_ok=True)
    subprocess.run(["cp", "-c", "-R", str(E / "templates" / TEMPLATE[task]), str(run)], check=True)
    if arm == "A":
        shutil.copytree(E / "A1" / ".claude" / "skills", run / ".claude" / "skills")
        shutil.copy(E / "A1" / "CLAUDE.md", run / "CLAUDE.md")
    else:
        shutil.copytree(REPO / "proposal" / "skills", run / ".claude" / "skills")
        shutil.copy(E / "B-CLAUDE.md", run / "CLAUDE.md")
    git = ["git", "-c", "user.name=eval", "-c", "user.email=eval@localhost"]
    subprocess.run(["git", "init", "-q"], cwd=run, check=True)
    subprocess.run(git + ["add", "-A"], cwd=run, check=True)
    subprocess.run(git + ["commit", "-qm", "baseline"], cwd=run, check=True)
    env = dict(os.environ,
               PATH=f"{E/'shim'}:{E/'venv'/'bin'}:/usr/local/go/bin:{os.environ['PATH']}",
               GOPATH=str(S / "gopath"), GOMODCACHE=str(S / "gopath/pkg/mod"), GOPROXY="off",
               GOFLAGS="-mod=mod", GOCACHE=str(S / "gocache"), PYTHONPYCACHEPREFIX=str(E / "pycache"),
               CF_SHIM_LOG=str(run / ".shim.log"))
    cmd = ["claude", "-p", PROMPTS[task] + FOOTER, "--model", "opus",
           "--output-format", "stream-json", "--verbose",
           "--setting-sources", "project", "--strict-mcp-config", "--no-session-persistence",
           "--permission-mode", "acceptEdits",
           "--allowedTools", "Bash", "Read", "Write", "Edit", "Glob", "Grep", "Skill",
           "--disallowedTools", "WebFetch", "WebSearch", "Agent", "Task",
           "--max-budget-usd", "3"]
    (E / "logs").mkdir(exist_ok=True)
    log = E / "logs" / f"{rid}.jsonl"
    with open(log, "w") as fh:
        subprocess.run(cmd, cwd=run, env=env, stdout=fh, stderr=subprocess.STDOUT, timeout=2400)
    m = metrics(log, run)
    if m.get("is_error") and not m.get("cost_usd"):
        sys.exit(f"{rid}: run failed before doing work: {m.get('final_text')}")
    m["checks"] = json.loads(subprocess.check_output(["python3", str(E / "tools" / "checks.py"), task, str(run)]))
    m.update(task=task, arm=arm, rep=rep, ts=time.strftime("%Y-%m-%dT%H:%M:%S"))
    (E / "results").mkdir(exist_ok=True)
    (E / "results" / f"{rid}.json").write_text(json.dumps(m, indent=1))
    c = m["checks"]
    passed = sum(v is True for k, v in c.items() if k != "build_output_tail")
    total = sum(isinstance(v, bool) for v in c.values())
    print(f"{rid}: ${m.get('cost_usd')} turns={m.get('turns')} skill_bytes={m['skill_read_bytes']} "
          f"builds={m['builds']} failed={m['failed_builds']} checks={passed}/{total}")


if __name__ == "__main__":
    main()
