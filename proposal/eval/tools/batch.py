# Runs every task x arm x repeat that has no result yet, two at a time, arms interleaved.
# Stops starting new runs if the first 10 results average over $1.
import json, pathlib, subprocess, sys
from concurrent.futures import ThreadPoolExecutor, as_completed

E = pathlib.Path(__file__).resolve().parent.parent
TASKS = ["node-pg", "go-refund", "py-payouts", "node-subs", "node-migrate"]
todo = [(t, a, str(r)) for r in (1, 2, 3) for t in TASKS for a in ("A", "B")
        if not (E / "results" / f"{t}-{a}-{r}.json").exists()]
print(f"{len(todo)} runs to do", flush=True)


def costs():
    return [json.loads(p.read_text()).get("cost_usd") or 0 for p in (E / "results").glob("*.json")]


def one(job):
    r = subprocess.run(["python3", str(E / "tools" / "run.py"), *job], capture_output=True, text=True)
    return (r.stdout + r.stderr).strip().splitlines()[-1:] or [f"{'-'.join(job)}: no output"]


with ThreadPoolExecutor(2) as pool:
    pending = {pool.submit(one, j): j for j in todo[:2]}
    queue = todo[2:]
    while pending:
        done = next(as_completed(pending))
        pending.pop(done)
        print(done.result()[0], flush=True)
        c = costs()
        if len(c) >= 10 and sum(c[:10]) / 10 > 1:
            print(f"STOP: first 10 runs average ${sum(c[:10]) / 10:.2f}", flush=True)
            queue = []
        if queue:
            j = queue.pop(0)
            pending[pool.submit(one, j)] = j
c = costs()
print(f"done: {len(c)} results, total ${sum(c):.2f}", flush=True)
