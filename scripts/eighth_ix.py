#!/usr/bin/env python3
"""Eighth pass, task 5: AS9002 on US exchanges and their route servers, from public pages and exports. Repeatable.

Sources: PeeringDB netixlan (asn=9002); SIX Seattle's own participants.csv (rs2/rs3 columns = prefixes seen on its route
servers) and participants.json (IX-F format); NYIIX's public member pages (New York, Los Angeles, Philadelphia).
No looking-glass or route-server queries. Stops on 403 or 429 and says so. db.ix-f.net is skipped (expired certificate).
Usage: python3 -I eighth_ix.py --out ../data/2026-11-29/eighth/ix
"""
import argparse, csv, html, io, json, os, re, sys, time, urllib.request, urllib.error

UA = "research-baseline/1.0"


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=40) as r:
            return r.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as e:
        if e.code in (403, 429):
            print(f"STOP: {e.code} from {url}; not retrying")
        raise


def text(h):
    return html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", h)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    stamp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    res = {"checked_utc": stamp}
    pdb = json.loads(get("https://www.peeringdb.com/api/netixlan?asn=9002"))["data"]
    res["peeringdb_netixlan"] = [{k: x.get(k) for k in ("name", "speed", "is_rs_peer", "operational", "ipaddr4", "ipaddr6")} for x in pdb]
    res["peeringdb_us"] = [r for r in res["peeringdb_netixlan"] if re.search(r"NYIIX|SIX Seattle|Equinix (Miami|Ashburn|New York|Chicago|Dallas|Los Angeles|San Jose|Seattle)|Any2|Telehouse|FL-IX|DE-CIX New York|MegaIX", r["name"] or "")]
    rows = list(csv.reader(io.StringIO(get("https://www.seattleix.net/autogen/participants.csv"))))
    hdr = rows[0]
    row = next((r for r in rows[1:] if len(r) > 2 and r[2] == "9002"), None)
    res["six_csv"] = dict(zip(hdr, row)) if row else None
    if row:
        res["six_csv"] = {k: v for k, v in res["six_csv"].items() if k.startswith(("rs", "err", "xerr")) or k in ("Organization", "ASN", "IPv4", "IPv6", "Policy")}
    for loc, path in (("New York", "nyiix-new-york/nyiix-ny-members"), ("Los Angeles", "nyiix-la/nyiix-la-members"), ("Philadelphia", "nyiix-philadelphia/nyiix-pa-members")):
        t = text(get(f"https://www.nyiix.net/locations/{path}/"))
        m = re.search(r"(RETN[^|]{0,12}) 9002 (\w+) ([\d.]+) ([0-9A-Fa-f:]+) (Yes|No)", t)
        res.setdefault("nyiix", {})[loc] = ({"name": m.group(1).strip(), "policy": m.group(2), "ipv4": m.group(3), "ipv6": m.group(4), "route_server_column": m.group(5)} if m else None)
        time.sleep(1)
    json.dump(res, open(os.path.join(a.out, "ix_presence.json"), "w"), indent=1)
    print(json.dumps(res, indent=1)[:4000])


if __name__ == "__main__":
    main()
