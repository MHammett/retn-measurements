#!/usr/bin/env python3
"""Follow-on analysis for AS9002 (RETN): cone by country group, RETNNet, US customers, single-homed.

Reuses the parsers in retn_cone.py. Extra input beyond retn_cone.py:
  - CAIDA serial-1 ppdc-ases (provider/peer-observed customer cones, the basis of CAIDA ASRank)
  - RIPEstat announced-prefixes JSON for AS9002, RIPE NCC delegated-ripencc-latest
Usage: python3 -I retn_analysis.py --rel R --ppdc P --org O --pfx X --ripestat J --delegated D --out DIR
"""
import argparse, bisect, collections, csv, ipaddress, json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import retn_cone as rc

EU = set("AT BE BG HR CY CZ DK EE FI FR DE GR HU IE IT LV LT LU MT NL PL PT RO SK SI ES SE".split())
OTHER_CIS = set("AM AZ KG MD TJ TM UZ".split())  # CIS members/associates other than RU, BY, KZ; GE and UA listed apart

def group(cc):
    if cc in ("RU", "BY", "KZ", "UA", "US"): return cc
    if cc in OTHER_CIS: return "Other CIS (AM AZ KG MD TJ TM UZ)"
    if cc == "GE": return "GE"
    if cc in EU: return "EU-27"
    if cc in ("CN", "HK"): return "CN/HK"
    return "Rest of world"
ORDER = ["RU", "BY", "KZ", "Other CIS (AM AZ KG MD TJ TM UZ)", "GE", "UA", "EU-27", "CN/HK", "US", "Rest of world"]

def load_ppdc(path):
    cones = {}
    for line in rc.open_any(path):
        if line.startswith("#"): continue
        p = line.split()
        cones[int(p[0])] = set(map(int, p[1:]))  # includes the ASN itself
    return cones

def share_table(asns, org, addrs):
    n = collections.Counter(); a = collections.Counter()
    for x in asns:
        g = group(org.get(x, ("", "??"))[1]); n[g] += 1; a[g] += addrs.get(x, 0)
    tn, ta = sum(n.values()), sum(a.values())
    rows = ["| Group | ASNs | % of ASNs | IPv4 originated | % of IPv4 |", "|---|---:|---:|---:|---:|"]
    for g in ORDER:
        rows.append(f"| {g} | {n[g]:,} | {100*n[g]/max(tn,1):.1f}% | {a[g]:,} | {100*a[g]/max(ta,1):.1f}% |")
    rows.append(f"| **Total** | {tn:,} | 100% | {ta:,} | 100% |")
    return "\n".join(rows)

def main():
    ap = argparse.ArgumentParser()
    for k in ("rel", "ppdc", "org", "pfx", "ripestat", "delegated", "out"): ap.add_argument("--" + k, required=True)
    ap.add_argument("--asn", type=int, default=9002)
    a = ap.parse_args()
    A = a.asn
    customers, providers = rc.load_rel(a.rel)
    org = rc.load_org(a.org)
    addrs = rc.load_pfx2as(a.pfx)
    ppdc = load_ppdc(a.ppdc)
    direct = customers[A]
    full_tc = rc.cone(A, customers)
    full_pp = ppdc[A] - {A}
    single = {c for c in direct if providers[c] == {A}}
    out = {}
    out["counts"] = dict(direct=len(direct), tc_cone=len(full_tc), ppdc_cone=len(full_pp), single=len(single),
                         ppdc_in_tc=len(full_pp & full_tc), ppdc_not_tc=len(full_pp - full_tc),
                         direct_not_in_ppdc=len(direct - full_pp))
    os.makedirs(a.out, exist_ok=True)
    w = lambda name, text: open(os.path.join(a.out, name), "w").write(text)
    with open(os.path.join(a.out, "cone_ppdc.csv"), "w", newline="") as f:
        cw = csv.writer(f); cw.writerow(["asn", "org", "country", "ipv4_addresses"])
        for c in sorted(full_pp, key=lambda x: -addrs.get(x, 0)):
            n, cc = org.get(c, ("", "??")); cw.writerow([c, n, cc, addrs.get(c, 0)])
    w("share_direct.md", share_table(direct, org, addrs))
    w("share_cone_ppdc.md", share_table(full_pp, org, addrs))
    w("share_cone_transitive.md", share_table(full_tc, org, addrs))
    w("share_single.md", share_table(single, org, addrs))

    # a. top 25 direct customers by originated IPv4
    top = sorted(direct, key=lambda x: -addrs.get(x, 0))[:25]
    rows = ["| # | ASN | Organisation (as2org) | Country | IPv4 originated | Other providers (CAIDA) |", "|---:|---:|---|---|---:|---:|"]
    for i, c in enumerate(top, 1):
        n, cc = org.get(c, ("", "??"))
        rows.append(f"| {i} | AS{c} | {n} | {cc} | {addrs.get(c,0):,} | {len(providers[c])-1} |")
    w("top25.md", "\n".join(rows))

    # c. RETNNet / RETN-named orgs
    names = {}
    for line in rc.open_any(a.org):
        try: r = json.loads(line)
        except ValueError: continue
        if r.get("type") == "ASN": names[int(r["asn"])] = (r.get("name", ""), r.get("organizationId"))
    oid = {}
    for line in rc.open_any(a.org):
        r = json.loads(line)
        if r.get("type") == "Organization": oid[r["organizationId"]] = r
    pat = re.compile(r"retn|рет[нт]", re.I)
    rows = ["| ASN | AS name | Org | Org country | In direct custs | In PPDC cone | Providers (CAIDA) |", "|---:|---|---|---|---|---|---|"]
    retn_asns = []
    for x, (nm, o) in sorted(names.items()):
        on = oid.get(o, {}).get("name", "")
        if pat.search(nm) or pat.search(on) or o == "ORG-RL19-RIPE" or o == "ORG-CA1293-RIPE":
            retn_asns.append(x)
            rows.append(f"| AS{x} | {nm} | {on} ({o}) | {oid.get(o,{}).get('country','')} | {x in direct} | {x in full_pp} | {' '.join(map(str, sorted(providers.get(x, ()))))} |")
    w("retn_asns.md", "\n".join(rows))
    out["retnnet_ru_in_cone"] = [x for x in retn_asns if oid.get(names[x][1], {}).get("country") == "RU" and x in full_pp]
    ru_all = sorted(x for x in full_pp if org.get(x, ("", ""))[1] == "RU")
    out["ru_in_ppdc_cone"] = len(ru_all)

    # c2. RU-registered prefixes announced by AS9002 (RIPEstat) vs delegated-ripencc
    rs = json.load(open(a.ripestat))["data"]
    ripestat_pfx = {p["prefix"] for p in rs["prefixes"] if p["prefix"] not in ("0.0.0.0/0", "::/0")}
    rv_pfx = set()
    for line in rc.open_any(a.pfx):
        p = line.split()
        if len(p) >= 3 and str(A) in re.split(r"[_,]", p[2]): rv_pfx.add(f"{p[0]}/{p[1]}")
    deleg = []
    for line in rc.open_any(a.delegated):
        p = line.rstrip("\n").split("|")
        if len(p) >= 7 and p[2] == "ipv4" and p[1] != "*":
            s0 = int(ipaddress.IPv4Address(p[3])); deleg.append((s0, s0 + int(p[4]) - 1, p[1], p[6]))
    deleg.sort(); starts = [d[0] for d in deleg]
    rows = ["| Prefix | Addresses | In RIPEstat | In Routeviews pfx2as | RIPE NCC delegated country (status) |", "|---|---:|---|---|---|"]
    cc_addr = collections.Counter()
    for pf in sorted(ripestat_pfx | rv_pfx, key=lambda x: (":" in x, ipaddress.ip_network(x))):
        net = ipaddress.ip_network(pf); flags = (pf in ripestat_pfx, pf in rv_pfx)
        if net.version == 6:
            rows.append(f"| {pf} | IPv6 | {'yes' if flags[0] else 'no'} | {'n/a' if True else ''} | not checked (IPv4 only) |"); continue
        s0, e0 = int(net.network_address), int(net.broadcast_address)
        i = bisect.bisect_right(starts, s0) - 1
        hit = deleg[i] if i >= 0 and deleg[i][1] >= s0 else None
        cc = f"{hit[2]} ({hit[3]})" if hit else "no RIPE NCC delegation record (not RIPE space, or not in file)"
        cc_addr[hit[2] if hit else "none"] += net.num_addresses
        rows.append(f"| {pf} | {net.num_addresses:,} | {'yes' if flags[0] else 'no'} | {'yes' if flags[1] else 'no'} | {cc} |")
    out["as9002_v4_by_delegated_country"] = dict(cc_addr)
    w("as9002_prefixes.md", "\n".join(rows))
    out["ripestat_window"] = [rs["query_starttime"], rs["query_endtime"]]

    # d. US direct customers and their other providers
    us = sorted((c for c in direct if org.get(c, ("", ""))[1] == "US"), key=lambda x: -addrs.get(x, 0))
    rows = ["| ASN | Organisation | IPv4 originated | RETN only provider? | Other CAIDA providers |", "|---:|---|---:|---|---|"]
    for c in us:
        others = sorted(providers[c] - {A})
        shown = " ".join(f"AS{p}" for p in others[:8]) + (f" (+{len(others)-8} more)" if len(others) > 8 else "")
        rows.append(f"| AS{c} | {org[c][0]} | {addrs.get(c,0):,} | {'**yes**' if not others else 'no'} | {shown or 'none inferred'} |")
    w("us_direct.md", "\n".join(rows))
    out["us_direct"] = len(us); out["us_single"] = sum(1 for c in us if providers[c] == {A})

    # e. single-homed by country
    cnt = collections.Counter(org.get(c, ("", "??"))[1] for c in single)
    ad = collections.Counter()
    for c in single: ad[org.get(c, ("", "??"))[1]] += addrs.get(c, 0)
    rows = ["| Country | Single-homed ASNs | IPv4 originated |", "|---|---:|---:|"]
    for cc, n in cnt.most_common(): rows.append(f"| {cc} | {n} | {ad[cc]:,} |")
    w("single_by_country.md", "\n".join(rows))
    ts = sorted(single, key=lambda x: -addrs.get(x, 0))[:15]
    rows = ["| ASN | Organisation | Country | IPv4 originated |", "|---:|---|---|---:|"]
    for c in ts: rows.append(f"| AS{c} | {org.get(c,('',''))[0]} | {org.get(c,('','??'))[1]} | {addrs.get(c,0):,} |")
    w("single_top15.md", "\n".join(rows))
    out["single_total_ipv4"] = sum(addrs.get(c, 0) for c in single)
    out["direct_total_ipv4"] = sum(addrs.get(c, 0) for c in direct)
    # parse sanity
    out["rows"] = dict(rel_p2c_edges=sum(len(v) for v in customers.values()), asns_in_as2org=len(org),
                       asns_in_pfx2as=len(addrs), ppdc_asns=len(ppdc))
    w("numbers.json", json.dumps(out, indent=1, default=list))
    print(json.dumps(out, indent=1, default=list))

if __name__ == "__main__":
    main()
