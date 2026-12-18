# Checks that every fact in the source skills survives in the rewrite.
# Facts: fenced code blocks (whitespace-normalized), backticked spans, URLs, and
# UPPER_CASE values (statuses, events, error codes). Old skill paths are ignored
# because the rewrite moves files on purpose.
# Usage: python3 coverage.py SRC_FILE... --dst DST_FILE... [--show N]
import re, sys

args = sys.argv[1:]
show = 25
if "--show" in args:
    i = args.index("--show"); show = int(args[i + 1]); del args[i:i + 2]
split = args.index("--dst")
src, dst = args[:split], args[split + 1:]

CODE = re.compile(r"^```[^\n]*\n(.*?)^```", re.S | re.M)
FRONT = re.compile(r"\A---\n.*?\n---\n", re.S)
OLD_PATH = re.compile(r"^[\w./-]+\.md$|SKILL\.md|REFERENCE\.md|references/|^(pg|getting-started|eligible-payment-modes|secure-id|subscriptions|cross-border|payouts|settlements-and-reconciliation|auto-collect|bbps-cou|migrate-from-\w+|changelog|upgrade-advisor|security-review|validation-and-testing|common-mistakes|progress-and-skill-feedback)(/[\w-]+)*/?$")

# Emphasis, headings and generic protocol words: not facts an agent needs.
EMPHASIS = set("AFTER ALWAYS ANSWER BEFORE BOTH BREAKING CRITICAL FIRST IMPORTANT LATER MANDATORY "
               "MUST NEVER ONCE ONLY README REFERENCE REST SKILL WITHOUT HTTP HTTPS JSON HTML "
               "POST PATCH DELETE JOHN".split())

PATHS = re.compile(r"[\w./-]*(?:SKILL\.md|REFERENCE\.md|references/[\w.-]+\.md)")

def norm(s):
    return re.sub(r"\s+", " ", s).strip()

def facts(text):
    text = FRONT.sub("", text)
    code = {norm(PATHS.sub("<path>", c)) for c in CODE.findall(text) if norm(c)}
    prose = CODE.sub("", text)
    ticks = {norm(t) for t in re.findall(r"`([^`\n]+)`", prose)}
    ticks = {t for t in ticks if t and not OLD_PATH.search(t)}
    urls = {u.rstrip(".,;:'\"") for u in re.findall(r"https?://[^\s)>\]`|*]+", text)}
    caps = set(re.findall(r"\b[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+\b|\b[A-Z]{4,}\b", prose)) - EMPHASIS
    return {"code blocks": code, "backticked": ticks, "urls": urls, "UPPER_CASE values": caps}

def read(paths):
    return "\n".join(FRONT.sub("", open(p, encoding="utf8").read()) for p in paths)

s, d_text = facts(read(src)), read(dst)
d = facts(d_text)
flat = norm(d_text)
ok = True
for k in s:
    if k == "code blocks":
        missing = sorted(s[k] - d[k])
    else:
        missing = sorted(f for f in s[k] if f not in flat)
    n = len(s[k])
    print(f"{k:18} {n - len(missing):5}/{n:<5} kept" + (f"  MISSING {len(missing)}" if missing else ""))
    for m in missing[:show]:
        print("   -", m[:110])
    ok &= not missing
sys.exit(0 if ok else 1)
