# Near-duplicate text across files: 8-word shingles shared between files.
import collections, itertools, pathlib, re, sys
root = pathlib.Path(sys.argv[1]); K = 8
sh = {}
for p in sorted(root.rglob("*.md")):
    w = re.findall(r"[a-z0-9_]+", p.read_text().lower())
    sh[str(p.relative_to(root))] = {" ".join(w[i:i+K]) for i in range(len(w) - K + 1)}
owners = collections.Counter(s for v in sh.values() for s in v)
tot = sum(len(v) for v in sh.values()); shared = sum(1 for v in sh.values() for s in v if owners[s] > 1)
print(f"shingles {tot}, in more than one file {shared} ({100*shared/tot:.1f}%)")
pairs = []
for a, b in itertools.combinations(sh, 2):
    i = len(sh[a] & sh[b])
    if i: pairs.append((i / min(len(sh[a]), len(sh[b])), i, a, b))
for c, i, a, b in sorted(pairs, reverse=True)[:8]:
    print(f"{100*c:5.1f}% of smaller file shared ({i} shingles): {a} <> {b}")
