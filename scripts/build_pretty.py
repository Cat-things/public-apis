#!/usr/bin/env python3
"""Rebuild README.md + categories/ from UPSTREAM.md.

After syncing, optionally run scripts/check_links.py first to drop dead links.

Resync with upstream:
    git fetch upstream
    git show upstream/master:README.md > UPSTREAM.md
    python3 scripts/build_pretty.py
"""
import re, shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "categories"

GROUPS = {
    "💻 Dev stuff": ["MCP Servers", "Development", "Programming", "Continuous Integration", "Test Data", "Open Source Projects", "URL Shorteners", "Cloud Storage & File Sharing", "Documents & Productivity"],
    "🔒 Security & identity": ["Security", "Anti-Malware", "Authentication & Authorization", "Data Validation", "Email", "Phone", "Tracking"],
    "🎮 Fun & media": ["Animals", "Anime", "Games & Comics", "Entertainment", "Music", "Video", "Photography", "Art & Design", "Personality", "Social"],
    "📚 Knowledge & data": ["Books", "Dictionaries", "Science & Math", "Open Data", "Government", "Patent", "News", "Machine Learning", "Text Analysis"],
    "💸 Money & work": ["Finance", "Cryptocurrency", "Blockchain", "Currency Exchange", "Business", "Jobs", "Shopping"],
    "🌍 Real world": ["Weather", "Environment", "Geocoding", "Transportation", "Vehicle", "Food & Drink", "Health", "Sports & Fitness", "Events", "Calendar"],
}

def slug(name):
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")

def cells(line):
    return [c.strip() for c in re.split(r"(?<!\\)\|", line.strip().strip("|"))]

def parse(text):
    cats, name = {}, None
    for line in text.splitlines():
        m = re.match(r"^#{2,3} (.+?)\s*$", line)
        if m:
            name = m.group(1)
            continue
        if name and name != "APILayer APIs" and line.startswith("| ["):
            cats.setdefault(name, []).append(cells(line))
    return cats

def flag(v):
    return {"yes": "✅", "no": "❌", "unknown": "❔"}.get(v.strip("` ").lower(), v)

def auth(v):
    return "🆓 none" if v.strip("` ").lower() == "no" else "🔑 " + v

def table(name, rows):
    rows = sorted(rows, key=lambda r: re.sub(r"^\[", "", r[0]).lower())
    if name == "MCP Servers":
        out = ["| Name | What it does | Auth | Transport | Install |", "|:--|:--|:--|:--|:--|"]
        out += [f"| **{r[0]}** | {r[1]} | {auth(r[2])} | {r[3]} | {r[4]} |" for r in rows]
    else:
        out = ["| API | What it does | Auth | HTTPS | CORS |", "|:--|:--|:--|:-:|:-:|"]
        out += [f"| **{r[0]}** | {r[1]} | {auth(r[2])} | {flag(r[3])} | {flag(r[4])} |" for r in rows]
    return "\n".join(out)

def is_free(r):
    return r[2].strip("` ").lower() == "no"

def main():
    cats = parse((ROOT / "UPSTREAM.md").read_text(encoding="utf-8"))
    listed = [c for g in GROUPS.values() for c in g]
    extra = [c for c in cats if c not in listed]
    groups = {**GROUPS, **({"📦 Other": extra} if extra else {})}
    shutil.rmtree(OUT, ignore_errors=True)
    OUT.mkdir()
    total = sum(map(len, cats.values()))

    readme = ["# 📖 Public APIs, but readable", "",
              f"**{total:,} entries** across **{len(cats)} categories**. Pick a category, no endless scrolling.", "",
              "A reformatted fork of [public-apis/public-apis](https://github.com/public-apis/public-apis).", "",
              "## Table of contents", ""]
    readme += [f"- [{g}](#{re.sub(r'[^\w\- ]', '', g.lower()).replace(' ', '-')})" for g in groups]
    readme += ["- [How to read the tables](#how-to-read-the-tables)", ""]

    for group, names in groups.items():
        readme += [f"## {group}", "", "| Category | Entries | No key needed |", "|:--|--:|--:|"]
        for n in sorted(n for n in names if n in cats):
            rows, s = cats[n], slug(n)
            free = sum(map(is_free, rows))
            readme.append(f"| [**{n}**](categories/{s}.md) | {len(rows)} | {free} |")
            nav = "[⬅ All categories](../README.md)"
            page = [nav, "", f"# {n}", "", f"{len(rows)} entries, {free} need no key.", "", table(n, rows), "", nav, ""]
            (OUT / f"{s}.md").write_text("\n".join(page), encoding="utf-8")
        readme.append("")

    readme += ["## How to read the tables", "",
               "| Symbol | Meaning |", "|:-:|:--|",
               "| 🆓 | No auth needed |", "| 🔑 | Needs auth (the type is shown next to it) |",
               "| ✅ / ❌ | HTTPS or CORS supported / not supported |", "| ❔ | Unknown |", "",
               "## Credits", "",
               "All entries come from the [public-apis](https://github.com/public-apis/public-apis) contributors, with sponsorship from [APILayer](https://apilayer.com/). "
               "The original README is kept in [UPSTREAM.md](UPSTREAM.md). [MIT license](LICENSE).", "",
               "Dead links get removed by [scripts/check_links.py](scripts/check_links.py), see the [link report](link-report.md).", "",
               "To rebuild after syncing, see [scripts/build_pretty.py](scripts/build_pretty.py).", ""]
    (ROOT / "README.md").write_text("\n".join(readme), encoding="utf-8")

    # sanity check: every parsed row made it into a page
    written = sum(l.startswith("| **[") for p in OUT.glob("*.md") for l in p.read_text(encoding="utf-8").splitlines())
    source = sum(l.startswith("| [") for l in (ROOT / "UPSTREAM.md").read_text(encoding="utf-8").splitlines())
    bad = [(n, r) for n, rs in cats.items() for r in rs if len(r) < 5]
    print(f"categories={len(cats)} entries={total} written={written} source_rows={source} malformed={len(bad)}")

if __name__ == "__main__":
    main()
