#!/usr/bin/env python3
"""Daily snapshot of public facts about AS9002, for before and after January 1, 2027. Free, no key, public data only.

Saves to <out>/<UTC date>/:
  neighbours.json      RIPEstat asn-neighbours for AS9002, AS57304 (RetnNet), AS25462 and AS14947 (RETN US LLC)
  prefixes.json        RIPEstat announced-prefixes for AS9002 (default peer threshold)
  routing_status.json  RIPEstat routing-status for RETN US LLC's prefix 209.46.48.0/22
  lg_paths.json        RIPEstat looking-glass (RIS collectors' stored paths, not a router looking glass) for one fixed AS9002 prefix
  ix/                  output of eighth_ix.py (PeeringDB, SIX csv row, NYIIX NY row)
  summary.md           the watch tables
and appends one dated line to <out>/depeering-log.md. Also neighbours_history_AS9002.json on the first run or with --history.

IMPORTANT, found on November 30, 2026: RIPEstat lists the same ASN more than once, once per side (type left, right or
uncertain). Of the 5,663 entries for AS9002, 2,946 are distinct ASNs and 2,618 of them appear twice or more. Lumen, for example, is
both a left neighbour (power 94,569) and a right neighbour (107,191). This script records every entry; do not collapse by ASN.
Stops on 403 or 429. Usage: python3 -I eighth_snapshot.py --out ../data/snapshots [--history]
"""
import argparse, collections, json, os, subprocess, sys, time, urllib.request, urllib.error

UA = "research-baseline/1.0"
CONTENT = {20473: "Vultr", 16509: "Amazon", 32787: "Akamai Prolexic", 13335: "Cloudflare", 20940: "Akamai", 54113: "Fastly", 14593: "SpaceX",
           19551: "Imperva Incapsula", 16625: "Akamai", 19527: "Google LLC", 32590: "Valve", 32934: "Meta", 15169: "Google", 21859: "Zenlayer",
           2906: "Netflix", 14061: "DigitalOcean", 714: "Apple", 6507: "Riot Games", 8075: "Microsoft", 63949: "Akamai Linode", 22616: "Zscaler", 62044: "Zscaler"}
CARRIERS = {3356: "Lumen", 2914: "NTT", 3257: "GTT", 6939: "Hurricane Electric", 6461: "Zayo"}
OTHERS = {202756: "RFE/RL", 15895: "Kyivstar"}
LG_PREFIX = "87.245.224.0/19"              # fixed across runs
LG_BEFORE = [3356, 2914, 3257, 6939, 6461, 174, 701, 7018]
RETN_US_PREFIX = "209.46.48.0/22"


def get(url):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=240) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        if e.code in (403, 429):
            sys.exit(f"STOP: HTTP {e.code} from {url}")
        raise


def sides(entries):
    """asn -> {type: power}"""
    d = collections.defaultdict(dict)
    for x in entries:
        d[x["asn"]][x["type"]] = x.get("power", 0)
    return d


def fmt(d):
    if not d:
        return "ABSENT"
    return ", ".join(f"{t} {d[t]:,}" for t in ("left", "right", "uncertain") if t in d)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--history", action="store_true")
    a = ap.parse_args()
    day = time.strftime("%Y-%m-%d", time.gmtime())
    now = time.strftime("%H:%M", time.gmtime())
    d = os.path.join(a.out, day)
    os.makedirs(d, exist_ok=True)
    nb = {}
    for asn in (9002, 57304, 25462, 14947):
        nb[f"AS{asn}"] = get(f"https://stat.ripe.net/data/asn-neighbours/data.json?resource=AS{asn}")["data"]
        time.sleep(1)
    json.dump(nb, open(os.path.join(d, "neighbours.json"), "w"))
    pf = get("https://stat.ripe.net/data/announced-prefixes/data.json?resource=AS9002")["data"]["prefixes"]
    json.dump(pf, open(os.path.join(d, "prefixes.json"), "w"))
    rs = get(f"https://stat.ripe.net/data/routing-status/data.json?resource={RETN_US_PREFIX}")["data"]
    json.dump(rs, open(os.path.join(d, "routing_status.json"), "w"))
    lg = get(f"https://stat.ripe.net/data/looking-glass/data.json?resource={LG_PREFIX}")["data"]
    json.dump(lg, open(os.path.join(d, "lg_paths.json"), "w"))
    if a.history or not os.path.exists(os.path.join(a.out, "neighbours_history_AS9002.json")):
        try:
            json.dump(get("https://stat.ripe.net/data/asn-neighbours-history/data.json?resource=AS9002")["data"], open(os.path.join(a.out, "neighbours_history_AS9002.json"), "w"))
        except Exception as e:
            print("history failed", e)
    here = os.path.dirname(os.path.abspath(__file__))
    subprocess.run([sys.executable, "-I", os.path.join(here, "eighth_ix.py"), "--out", os.path.join(d, "ix")], capture_output=True, text=True)
    subprocess.run([sys.executable, "-I", os.path.join(here, "eighth_displacement.py"), "daily", "--out", a.out], capture_output=True, text=True)   # displacement-log.md
    subprocess.run([sys.executable, "-I", os.path.join(here, "eighth_ioda.py"), "--out", a.out], capture_output=True, text=True)   # ioda-log.md

    n = nb["AS9002"]["neighbours"]
    s9 = sides(n)
    cnt = collections.Counter(x["type"] for x in n)
    lines = [f"# AS9002 snapshot {day} (UTC {now})", "",
             f"- RIPEstat asn-neighbours entries: {len(n)} (left {cnt['left']}, right {cnt['right']}, uncertain {cnt['uncertain']}); distinct ASNs {len(s9)}; announced prefixes {len(pf)}.",
             "- Entries are per side: one ASN can appear as left, right and uncertain at once. Presence below means any side.", "",
             "## US carriers", "", "| Carrier | Sides and power |", "|---|---|"]
    for asn, nm in CARRIERS.items():
        lines.append(f"| {nm} (AS{asn}) | {fmt(s9.get(asn))} |")
    lines += ["", "## US content and cloud networks", "", "| Network | Sides and power |", "|---|---|"]
    for asn, nm in CONTENT.items():
        lines.append(f"| {nm} (AS{asn}) | {fmt(s9.get(asn))} |")
    lines += ["", "## RFE/RL and Kyivstar", "", "| Network | Sides and power |", "|---|---|"]
    for asn, nm in OTHERS.items():
        lines.append(f"| {nm} (AS{asn}) | {fmt(s9.get(asn))} |")
    # RETN US LLC
    n14 = nb["AS14947"]["neighbours"]
    s14 = sides(n14)
    vis = rs.get("visibility", {}).get("v4", {})
    origins = [(o.get("origin"), o.get("route_objects")) for o in rs.get("origins", [])] if isinstance(rs.get("origins"), list) else rs.get("origins")
    lines += ["", f"## RETN US LLC (AS14947), prefix {RETN_US_PREFIX}", "",
              f"- Routing status: announced {'yes' if rs.get('announced_by') or rs.get('origins') else 'unknown'}; RIS peers seeing it {vis.get('ris_peers_seeing', 'n/a')} of {vis.get('total_ris_peers', 'n/a')}; origins {origins}.",
              f"- Neighbours of AS14947 (any side): {', '.join(f'AS{k} ({fmt(v)})' for k, v in sorted(s14.items(), key=lambda kv: -max(kv[1].values()))[:10]) or 'none'}."]
    # looking-glass path counts
    before = collections.Counter(); total = 0; peers = set()
    for rrc in lg.get("rrcs", []):
        for p in rrc.get("peers", []):
            path = [int(x) for x in str(p.get("as_path", "")).replace("{", "").replace("}", "").split() if x.isdigit()]
            if 9002 in path:
                total += 1
                i = len(path) - 1 - path[::-1].index(9002)
                if i > 0:
                    before[path[i - 1]] += 1
                    peers.add((rrc.get("rrc"), p.get("peer")))
    lines += ["", f"## Paths in RIPEstat's looking-glass for {LG_PREFIX} (fixed prefix), by the AS just before AS9002", "",
              f"{total} stored paths contain AS9002; {len(before)} distinct ASNs sit directly before it.", "", "| AS before AS9002 | Paths |", "|---|---:|"]
    for asn in LG_BEFORE:
        lines.append(f"| AS{asn} | {before.get(asn, 0)} |")
    lines.append(f"| all others ({len(before) - sum(1 for k in before if k in LG_BEFORE)} ASNs) | {sum(v for k, v in before.items() if k not in LG_BEFORE)} |")
    open(os.path.join(d, "summary.md"), "w").write("\n".join(lines) + "\n")
    # dated log line
    lp = os.path.join(a.out, "depeering-log.md")
    prev = open(lp).read() if os.path.exists(lp) else "# AS9002 depeering log (one line a day, written by eighth_snapshot.py)\n\nFormat: date UTC time | carriers present (of Lumen, NTT, GTT, HE, Zayo) | US content ASNs present of 22 | entries | RETN US LLC visible | AS before 9002 on the fixed prefix (3356/2914/3257/6939/6461/174/701/7018)\n\n"
    if f"| {day} " not in prev:
        pres = sum(1 for asn in CARRIERS if asn in s9)
        cont = sum(1 for asn in CONTENT if asn in s9)
        lg_s = "/".join(str(before.get(x, 0)) for x in LG_BEFORE)
        line = f"| {day} {now} | {pres} of 5 | {cont} of {len(CONTENT)} | {len(n)} | {vis.get('ris_peers_seeing', 'n/a')} of {vis.get('total_ris_peers', 'n/a')} RIS peers | {lg_s} |\n"
        open(lp, "w").write(prev + line)
    print("\n".join(lines))


if __name__ == "__main__":
    main()
