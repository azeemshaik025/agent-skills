# Static metrics for an installed skills tree: size, code blocks, and repeated text.
# Usage: python3 static.py <skills-dir> [<CLAUDE.md>]
import collections, json, pathlib, re, sys

root = pathlib.Path(sys.argv[1])
files = sorted(p for p in root.rglob("*") if p.is_file())
out = {"files": len(files), "bytes": sum(p.stat().st_size for p in files)}
if len(sys.argv) > 2:
    out["claude_md_bytes"] = pathlib.Path(sys.argv[2]).stat().st_size

skills = [p for p in files if p.name == "SKILL.md"]
out["skill_md"] = len(skills)
out["top_level_skills"] = sum(1 for p in skills if len(p.relative_to(root).parts) == 2)
desc = 0
for p in skills:
    if len(p.relative_to(root).parts) != 2:
        continue
    m = re.match(r"^---\n(.*?)\n---\n", p.read_text(), re.S)
    desc += len(m.group(1)) if m else 0
out["top_level_frontmatter_bytes"] = desc

langs = collections.Counter()
units = collections.defaultdict(set)  # normalized unit -> files containing it
unit_size = {}
lines = collections.defaultdict(set)
for p in files:
    text = p.read_text()
    for lang in re.findall(r"^```(\w+)", text, re.M):
        langs[lang] += 1
    # a unit is a fenced code block or a blank-line-separated paragraph
    for u in re.split(r"\n\s*\n", re.sub(r"```.*?```", lambda m: "\n\n" + m.group(0).replace("\n\n", "\n") + "\n\n", text, flags=re.S)):
        n = re.sub(r"\s+", " ", u).strip()
        if len(n) >= 120:
            units[n].add(p); unit_size[n] = len(u)
    for l in text.splitlines():
        n = re.sub(r"\s+", " ", l).strip()
        if len(n) >= 40:
            lines[n].add(p)

out["code_blocks"] = dict(langs.most_common())
rep = {u: f for u, f in units.items() if len(f) > 1}
out["repeated_units"] = len(rep)
out["repeated_unit_extra_bytes"] = sum(unit_size[u] * (len(f) - 1) for u, f in rep.items())
tot_lines = sum(len(f) for f in lines.values())
rep_lines = sum(len(f) for f in lines.values() if len(f) > 1)
out["lines_40plus_total"] = tot_lines
out["lines_40plus_in_more_than_one_file"] = rep_lines
top = sorted(rep.items(), key=lambda kv: -unit_size[kv[0]] * (len(kv[1]) - 1))[:5]
out["top_repeats"] = [{"copies": len(f), "bytes": unit_size[u], "start": u[:70]} for u, f in top]
print(json.dumps(out, indent=1))
