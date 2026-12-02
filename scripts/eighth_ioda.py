#!/usr/bin/env python3
"""Eighth pass: IODA (Georgia Tech) internet-outage signals for the networks and countries RETN serves: a daily baseline, no key.

For each network and country, over the last 24 hours: BGP (visible /24 prefixes), active probing (responsive /24s) and, where available, darknet
background traffic. Reports mean and minimum, and the number of 5-minute points. Appends one dated line to <out>/ioda-log.md. If a
network or country loses routing or reachability around January 1 (for example if RETN is the only path), these signals drop.
Usage: python3 -I eighth_ioda.py --out ../data/snapshots
"""
import argparse, json, os, statistics, sys, time, urllib.request

UA = "research-baseline/1.0"
ASNS = {9198: "Kazakhtelecom", 35168: "TNS-Plus", 41798: "Transtelecom KZ", 28910: "Uzbektelekom", 8449: "ElCat", 51346: "Tojiktelecom", 12297: "Telecom Armenia",
        8932: "Ucom", 25454: "Orange Moldova", 31252: "StarNet", 15895: "Kyivstar", 3326: "DATAGROUP", 9002: "RETN"}
COUNTRIES = {"KZ": "Kazakhstan", "UZ": "Uzbekistan", "KG": "Kyrgyzstan", "TJ": "Tajikistan", "AM": "Armenia", "MD": "Moldova", "UA": "Ukraine", "GE": "Georgia"}


def sig(kind, code, ds, t0, t1):
    url = f"https://api.ioda.inetintel.cc.gatech.edu/v2/signals/raw/{kind}/{code}?from={t0}&until={t1}&datasource={ds}"
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=90) as r:
            d = json.loads(r.read())
        vals = [v for v in d["data"][0][0]["values"] if v is not None] if d.get("data") and d["data"][0] else []
        return (round(statistics.mean(vals)), min(vals), max(vals), len(vals)) if vals else None
    except Exception as e:
        return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    t1 = int(time.time()); t0 = t1 - 86400
    day = time.strftime("%Y-%m-%d", time.gmtime())
    rows = {}
    for kind, items in (("asn", ASNS), ("country", COUNTRIES)):
        for code, nm in items.items():
            rows[f"{kind}:{code}"] = {"name": nm, "bgp": sig(kind, code, "bgp", t0, t1), "ping": sig(kind, code, "ping-slash24", t0, t1)}
            time.sleep(0.5)
    os.makedirs(a.out, exist_ok=True)
    json.dump(rows, open(os.path.join(a.out, f"ioda_{day}.json"), "w"), indent=1)
    lp = os.path.join(a.out, "ioda-log.md")
    head = "# IODA signals, last 24 hours (one line a day, eighth_ioda.py)\n\nEach cell: BGP visible /24s (mean, minimum) / responsive /24s from active probing (mean, minimum).\n\n"
    cols = list(rows)
    prev = open(lp).read() if os.path.exists(lp) else head + "| Date | " + " | ".join(f"{rows[c]['name']} ({c})" for c in cols) + " |\n|---|" + "---|" * len(cols) + "\n"
    if f"| {day} |" not in prev:
        cells = []
        for c in cols:
            b, p = rows[c]["bgp"], rows[c]["ping"]
            cells.append(f"{b[0]},{b[1]} / {p[0]},{p[1]}" if b and p else (f"{b[0]},{b[1]} / n/a" if b else "n/a"))
        open(lp, "w").write(prev + f"| {day} | " + " | ".join(cells) + " |\n")
    print(open(lp).read())


if __name__ == "__main__":
    main()
