#!/usr/bin/env python3
"""Check every API link in UPSTREAM.md, drop dead or blocklisted ones.

Removed: HTTP 404/410, domains that no longer exist, hosts on a malware/phishing list.
Kept but reported: 403/429/5xx, timeouts, TLS errors (often bot protection, not death).
"""
import json, re, socket, time, urllib.request, urllib.error
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlsplit, quote

ROOT = Path(__file__).resolve().parent.parent
UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64; rv:140.0) Gecko/20100101 Firefox/140.0", "Accept": "text/html,*/*"}
LISTS = {
    "URLhaus (malware)": "https://malware-filter.gitlab.io/malware-filter/urlhaus-filter-domains.txt",
    "Phishing.Database": "https://raw.githubusercontent.com/Phishing-Database/Phishing.Database/master/phishing-domains-ACTIVE.txt",
}
SHARED = {"github.com", "gitlab.com", "docs.google.com", "sites.google.com", "drive.google.com",
          "raw.githubusercontent.com", "pastebin.com", "telegra.ph", "getpocket.com", "rapidapi.com", "www.postman.com", "documenter.getpostman.com"}
# Domains found taken over (gambling spam, parking redirects, unrelated content).
HIJACKED = {
    "waifu.pics": "now serves gambling spam",
    "http2.pro": "now serves gambling spam",
    "www.ipvigilante.com": "now serves gambling spam",
    "scraperbox.com": "now serves gambling spam",
    "shoutcloud.io": "now serves gambling spam",
    "www.icndb.com": "now serves gambling spam",
    "www.tronalddump.io": "now serves gambling spam",
    "aniapi.com": "parked-domain redirect script",
    "rates.hirak.site": "parked-domain redirect script",
    "iplocation.hirak.site": "parked-domain redirect script",
    "faceapi.hirak.site": "parked-domain redirect script",
    "ocr.hirak.site": "parked-domain redirect script",
    "translate.hirak.site": "parked-domain redirect script",
    "api.aakhilv.me": "parked-domain redirect script",
    "wiki.drivet.xyz": "parked-domain redirect script",
    "techy-api.vercel.app": "forwards to an unrelated blogspot page",
    "sawolabs.com": "domain now serves unrelated content",
    "opengraphr.com": "domain now serves unrelated content",
    "covid19api.com": "domain now serves unrelated content",
}
PARKED = re.compile(r"location\.replace\('[^']*\?ch=1&js=")
ROW = re.compile(r"^\| \[(.*?)\]\(\s*(\S+?)\s*\)\s*\|")

def get(url, timeout=20):
    safe = quote(url, safe=":/?&=#%+,;@!$'()*-._~[]")
    return urllib.request.urlopen(urllib.request.Request(safe, headers=UA), timeout=timeout)

def load_lists():
    out = {}
    for name, url in LISTS.items():
        text = get(url, 120).read().decode("utf-8", "replace")
        out[name] = {l.strip().lower() for l in text.splitlines() if l.strip() and l[0] not in "#!"}
        assert len(out[name]) > 100, f"{name} looks broken"
        print(name, len(out[name]), flush=True)
    return out

def nxdomain(host):
    try:
        r = get(f"https://dns.google/resolve?name={quote(host)}&type=A")
        return json.load(r).get("Status") == 3
    except Exception:
        return False

def check(url):
    host = (urlsplit(url).hostname or "").lower()
    result = ("review", "unknown")
    for attempt in range(2):
        try:
            with get(url) as r:
                if PARKED.search(r.read(4000).decode("utf-8", "replace")):
                    return ("dead", "parked-domain redirect script", host)
                final = (urlsplit(r.geturl()).hostname or "").lower()
                return ("ok", str(r.status), final)
        except urllib.error.HTTPError as e:
            result = ("dead" if e.code in (404, 410) else "review", f"HTTP {e.code}")
        except Exception as e:
            result = ("review", f"{type(e).__name__}: {str(e)[:90]}")
        time.sleep(2)
    if result[1].startswith(("URLError", "OSError")) and nxdomain(host):
        result = ("dead", "domain does not exist")
    return (*result, host)

def main():
    lines = (ROOT / "UPSTREAM.md").read_text(encoding="utf-8").split("\n")
    rows = {i: m.groups() for i, l in enumerate(lines) if (m := ROW.match(l))}
    lists = load_lists()
    bad = {}
    for url in {u for _, u in rows.values()}:
        host = (urlsplit(url).hostname or "").lower()
        hits = [n for n, s in lists.items() if host in s and host not in SHARED]
        if host in HIJACKED:
            hits.append(HIJACKED[host])
        if hits:
            bad[url] = ", ".join(hits)
    todo = sorted({u for _, u in rows.values() if u.startswith(("http://", "https://")) and u not in bad})
    print("checking", len(todo), "urls", flush=True)
    with ThreadPoolExecutor(32) as pool:
        res = dict(zip(todo, pool.map(check, todo)))
    dead = {u: r[1] for u, r in res.items() if r[0] == "dead"}
    assert len(dead) < len(todo) * 0.4, "too many failures, probably a network problem"
    drop = {i for i, (_, u) in rows.items() if u in bad or u in dead}

    def section(title, items):
        out = [f"## {title} ({len(items)})", "", "| API | URL | Why |", "|:--|:--|:--|"]
        return out + [f"| {n.replace('|', '/')} | `{u}` | {w.replace('|', '/')} |" for n, u, w in items] + [""]

    flagged = [(n, u, bad[u]) for n, u in rows.values() if u in bad]
    gone = [(n, u, dead[u]) for n, u in rows.values() if u in dead]
    review = [(n, u, res[u][1]) for n, u in rows.values() if u in res and res[u][0] == "review"]
    moved = [(n, u, "redirects to " + res[u][2]) for n, u in rows.values()
             if u in res and res[u][0] == "ok"
             and res[u][2].split(".")[-2:] != (urlsplit(u).hostname or "").lower().split(".")[-2:]]
    report = ["# Link check report", "", f"{len(rows)} rows, {len(drop)} removed.", ""]
    report += section("Removed: blocklisted or hijacked", flagged) + section("Removed: dead", gone)
    report += section("Kept: could not verify", review) + section("Kept: redirects to another domain", moved)
    (ROOT / "link-report.md").write_text("\n".join(report), encoding="utf-8")
    (ROOT / "UPSTREAM.md").write_text("\n".join(l for i, l in enumerate(lines) if i not in drop), encoding="utf-8")
    print(f"rows={len(rows)} removed={len(drop)} flagged={len(flagged)} dead={len(gone)} review={len(review)} moved={len(moved)}")
    for f in flagged: print("FLAG", f)

if __name__ == "__main__":
    main()
