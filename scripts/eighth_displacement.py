#!/usr/bin/env python3
"""Eighth pass: is traffic being pushed toward Russian-aligned carriers? A daily indicator and a 90-day history.

daily:   for 14 national networks in the countries RETN serves, RIPEstat asn-neighbours (type left) weighted by RIS adjacency power: share
         RETN, share registered in Russia (CAIDA as-org2info), share registered in China and Hong Kong, share allied. One line a day in
         <out>/displacement-log.md and a JSON snapshot. If RETN's role shrinks and the traffic moves to Russian-registered carriers, the RETN
         share falls and the Russian share rises in these rows.
history: RIPEstat asn-neighbours-history (about 90 days to the latest date): per week, how many left neighbours registered in Russia each network had
         and whether RETN was present, to show the trend before the order.
Usage: python3 -I eighth_displacement.py daily|history --out ../data/snapshots
"""
import argparse, collections, datetime as dt, json, os, sys, time, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hopmap import HopMapper

UA = "research-baseline/1.0"
NETS = {9198: "Kazakhtelecom KZ", 35168: "TNS-Plus KZ", 41798: "Transtelecom KZ", 28910: "Uzbektelekom UZ", 8449: "ElCat KG", 51346: "Tojiktelecom TJ",
        12297: "Telecom Armenia AM", 8932: "Ucom AM", 25454: "Orange Moldova MD", 8926: "Moldtelecom MD", 31252: "StarNet MD", 15895: "Kyivstar UA",
        3326: "DATAGROUP UA", 6849: "Ukrtelecom UA"}
ALLIED = set("US CA GB IE AT BE BG HR CY CZ DK EE FI FR DE GR HU IT LV LT LU MT NL PL PT RO SK SI ES SE NO IS LI CH TR JP KR AU NZ".split())


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=240) as r:
        return json.loads(r.read())


def retn_set():
    import re
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "cone", "retn_asns.md")
    return set(int(x) for x in re.findall(r"\| AS(\d+) \|", open(p, encoding="utf-8").read())) | {9002}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["daily", "history"])
    ap.add_argument("--out", required=True)
    ap.add_argument("--cache", default=os.path.expanduser("~/.cache/retn-baseline"))
    a = ap.parse_args()
    mapper = HopMapper(a.cache, workers=1, skip_network_info=True); mapper.load_as2org()
    cc = lambda x: mapper.as2org.get(x, ("", "??"))[1]
    retn = retn_set()
    day = time.strftime("%Y-%m-%d", time.gmtime())
    os.makedirs(a.out, exist_ok=True)
    if a.mode == "daily":
        rows, snap = [], {}
        for asn, nm in NETS.items():
            try:
                left = [n for n in get(f"https://stat.ripe.net/data/asn-neighbours/data.json?resource=AS{asn}")["data"]["neighbours"] if n["type"] == "left"]
            except Exception as e:
                rows.append(f"{nm} n/a"); continue
            tot = sum(n.get("power", 0) for n in left) or 1
            g = collections.Counter()
            for n in left:
                c = cc(n["asn"])
                k = "RETN" if n["asn"] in retn else "RU" if c == "RU" else "CN" if c in ("CN", "HK") else "allied" if c in ALLIED else "other"
                g[k] += n.get("power", 0)
            snap[str(asn)] = {"name": nm, "left": len(left), **{k: round(100.0 * g[k] / tot, 1) for k in ("RETN", "RU", "CN", "allied", "other")}}
            time.sleep(1)
        json.dump(snap, open(os.path.join(a.out, f"displacement_{day}.json"), "w"), indent=1)
        lp = os.path.join(a.out, "displacement-log.md")
        prev = open(lp).read() if os.path.exists(lp) else ("# Displacement indicator (one line a day, eighth_displacement.py)\n\nEach cell: RETN% / Russian-registered% of the network's visible upstream (RIPEstat left neighbours, RIS power). "
                                                           "If RETN's role shrinks and traffic moves to Russian carriers, RETN falls and the Russian share rises.\n\n| Date | " + " | ".join(NETS.values()) + " |\n|---|" + "---|" * len(NETS) + "\n")
        if f"| {day} |" not in prev:
            cells = [f"{snap[str(k)]['RETN']:.0f} / {snap[str(k)]['RU']:.0f}" if str(k) in snap else "n/a" for k in NETS]
            open(lp, "w").write(prev + f"| {day} | " + " | ".join(cells) + " |\n")
        print(open(lp).read())
        return
    md = ["# Eighth pass: Russian-registered upstreams of these networks over the last 90 days (RIPEstat asn-neighbours-history)", "",
          "Left neighbours present in each week, by registrant country; one row per network. 'RU' = neighbours registered in Russia; 'RETN' = any RETN ASN.", "",
          "| Network | Window | First week: RU / RETN present | Last week: RU / RETN present | RU neighbours that appeared | RU neighbours that left |", "|---|---|---|---|---:|---:|"]
    for asn, nm in NETS.items():
        try:
            h = get(f"https://stat.ripe.net/data/asn-neighbours-history/data.json?resource=AS{asn}")["data"]
        except Exception as e:
            md.append(f"| {nm} | failed | | | | |"); continue
        t1 = h["latest_time"]; t0 = max(h["earliest_time"], (dt.datetime.fromisoformat(t1) - dt.timedelta(days=90)).isoformat())
        P = lambda s: dt.datetime.fromisoformat(s)
        nb = {x["neighbour"]: [(P(t["starttime"]), P(t["endtime"])) for t in x["timelines"]] for x in h["neighbours"]}
        def at(day_):
            ru = sum(1 for n, tl in nb.items() if cc(n) == "RU" and any(a_ <= day_ <= b_ for a_, b_ in tl))
            rt = any(n in retn and any(a_ <= day_ <= b_ for a_, b_ in tl) for n, tl in nb.items())
            return ru, rt
        d0, d1 = P(t0) + dt.timedelta(days=3), P(t1) - dt.timedelta(days=3)
        a0, a1 = at(d0), at(d1)
        appeared = sum(1 for n, tl in nb.items() if cc(n) == "RU" and min(x[0] for x in tl) > P(t0) + dt.timedelta(days=7))
        left = sum(1 for n, tl in nb.items() if cc(n) == "RU" and max(x[1] for x in tl) < P(t1) - dt.timedelta(days=7))
        md.append(f"| {nm} | {t0[:10]} to {t1[:10]} | {a0[0]} / {'yes' if a0[1] else 'no'} | {a1[0]} / {'yes' if a1[1] else 'no'} | {appeared} | {left} |")
        time.sleep(1)
    open(os.path.join(a.out, "displacement-history.md"), "w", encoding="utf-8").write("\n".join(md) + "\n")
    print("\n".join(md))


if __name__ == "__main__":
    main()
