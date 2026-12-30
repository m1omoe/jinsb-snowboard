#!/usr/bin/env python3
"""Split a full SnowBoard theme into several <2MB jinsb packages.

jinsb caps each package at 2 MB, so a full theme (thousands of icons)
is chunked across packages in one source. Install and enable every
part; each part hooks the icon model and only answers for its own
bundle ids, passing everything else through to the next part.
Part 1 keeps the base id so it updates the single-package install,
and carries the slim/common icon set first when --priority is given.
"""
import argparse, base64, hashlib, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_theme import collect, bake, MAX_PACKAGE

ap = argparse.ArgumentParser()
ap.add_argument("theme")
ap.add_argument("--name", required=True)
ap.add_argument("--out", required=True)
ap.add_argument("--version", default="0.2.0")
ap.add_argument("--size", type=int, default=180)
ap.add_argument("--max-package", type=int, default=840000,
                help="per-package byte cap (connector push limit is 863179)")
ap.add_argument("--priority", help="package json whose theme keys go in part 1 first")
args = ap.parse_args()

here = os.path.dirname(os.path.abspath(__file__))
template = open(os.path.join(here, "..", "tweaks", "SnowBoard", "tweak.js")).read()
raw = collect(args.theme)
theme = {bid: base64.b64encode(bake(raw[bid], args.size)).decode() for bid in sorted(raw)}
print(len(theme), "icons baked")

# Group bundles sharing one image together so dedupe aliases land in
# the same part.
import hashlib as _h
order = sorted(theme, key=lambda b: (_h.sha256(theme[b].encode()).hexdigest(), b))
if args.priority:
    if args.priority.endswith(".json"):
        prio_pkg = json.load(open(args.priority))
        import re
        m = re.search(r"const THEME = (\{.*?\});\n", prio_pkg["script"], re.S)
        prio = [b for b in json.loads(m.group(1)) if b in theme]
    else:
        prio = [b for b in sorted(collect(args.priority)) if b in theme]
    order = prio + [b for b in order if b not in set(prio)]
    print(len(prio), "priority icons first")

# Greedy chunking by embedded size; leave room for engine + JSON overhead.
LIMIT = args.max_package - 120_000
chunks, cur, cur_size = [], [], 0
seen_hash = {}
for bid in order:
    h = _h.sha256(theme[bid].encode()).hexdigest()
    n = len(bid) + (len(seen_hash[h]) + 8 if h in seen_hash else len(theme[bid]) + 6)
    seen_hash.setdefault(h, bid)
    if cur and cur_size + n > LIMIT:
        chunks.append(cur); cur, cur_size = [], 0
    cur.append(bid); cur_size += n
if cur: chunks.append(cur)
print(len(chunks), "parts:", [len(c) for c in chunks])

icon = base64.b64encode(open(os.path.join(here, "..", "source", "icon.png"), "rb").read()).decode()
pkg_dir = os.path.join(args.out, "packages"); os.makedirs(pkg_dir, exist_ok=True)
entries = []
for i, chunk in enumerate(chunks):
    part = i + 1
    pid = "com.m1omoe.snowboard.jinsb" if part == 1 else f"com.m1omoe.snowboard.jinsb.part{part}"
    name = f"SnowBoard 全量 {part}/{len(chunks)}"
    desc = (f"{args.name} full theme ({len(theme)} icons) for jinsb, part {part} of "
            f"{len(chunks)} ({len(chunk)} icons). Install and enable every part. "
            f"Theme by Chclt via smartisan-re; unofficial SnowBoard port.")
    part_theme, seen = {}, {}
    for b in chunk:
        h = _h.sha256(theme[b].encode()).hexdigest()
        if h in seen: part_theme[b] = "@" + seen[h]
        else: seen[h] = b; part_theme[b] = theme[b]
    script = (template.replace("/*__THEME_NAME__*/", args.name)
              .replace("/*__PART__*/0", str(i))
              .replace("/*__THEME__*/{}",
                       json.dumps(part_theme, separators=(",", ":"))))
    assert "/*__THEME" not in script and "/*__PART" not in script
    package = {"id": pid, "name": name, "version": args.version, "author": "m1omoe",
               "description": desc, "section": "Home Screen",
               "prefs": [{"title": f"Theme: {args.name} part {part}/{len(chunks)} ({len(chunk)} icons)",
                          "kind": "note"},
                         {"key": "clockCalendar", "title": "Theme Clock & Calendar (static)",
                          "kind": "switch", "default": False},
                         {"key": "repaintSeconds", "title": "Repair sweep (seconds, 0 = off)",
                          "kind": "slider", "default": 10 if part == 1 else 0, "min": 0, "max": 30, "step": 5}],
               "script": script}
    data = json.dumps(package, ensure_ascii=False, indent=1).encode()
    assert len(data) <= min(MAX_PACKAGE, args.max_package), (part, len(data))
    rel = f"packages/{pid}-{args.version}.json"
    open(os.path.join(args.out, rel), "wb").write(data)
    entries.append({"id": pid, "name": name, "version": args.version, "author": "m1omoe",
                    "description": desc, "section": "Home Screen", "file": rel,
                    "sha256": hashlib.sha256(data).hexdigest(), "iconData": icon})
    print(part, len(chunk), "icons", len(data), "bytes")
repo = {"name": "SnowBoard for jinsb",
        "description": f"SnowBoard icon theming for jinsb. {args.name} full theme "
                       f"({len(theme)} icons) split into {len(chunks)} packages - "
                       f"install and enable all of them. Unofficial port.",
        "packages": entries, "iconData": icon}
json.dump(repo, open(os.path.join(args.out, "repo.json"), "w"), ensure_ascii=False, indent=1)
print("repo.json written,", len(entries), "packages")
