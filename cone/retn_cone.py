#!/usr/bin/env python3
"""Map AS9002 (RETN)'s customer cone by country, from CAIDA public data.

Inputs (downloaded automatically, newest available):
  - CAIDA AS relationships, serial-2 (p2c/p2p links)
  - CAIDA AS-to-organization (org country)
  - CAIDA Routeviews prefix2as (originated IPv4 address counts)

Outputs (in --out):
  - direct_customers.csv: each direct customer, country, other providers,
    whether RETN is its only provider, IPv4 addresses it originates
  - cone.csv: every ASN in RETN's customer cone, with country and addresses
  - summary.md: counts and address shares by country, for direct customers,
    single-homed customers and the whole cone

Usage: python3 retn_cone.py --asn 9002 --out ./out [--cache ./cache]
Run on live CAIDA files Nov 28, 2026: all three files parse. NOTE: cone() here is a naive
transitive closure of every inferred p2c edge. On live data it gave 60,661 ASNs for AS9002
against 12,144 in CAIDA's observed-path cone (ppdc-ases, the basis of ASRank), so treat it
as an upper bound. retn_analysis.py uses ppdc-ases for cone figures.
"""
import argparse, bz2, collections, csv, gzip, io, ipaddress, json, os, re, sys, urllib.request

BASE = "https://publicdata.caida.org/datasets"

def fetch(url, cache):
    os.makedirs(cache, exist_ok=True)
    path = os.path.join(cache, url.rsplit("/", 1)[1])
    if not os.path.exists(path):
        print("downloading", url, file=sys.stderr)
        with urllib.request.urlopen(url, timeout=120) as r, open(path, "wb") as f:
            f.write(r.read())
    return path

def listing(url):
    with urllib.request.urlopen(url, timeout=60) as r:
        return r.read().decode("utf-8", "replace")

def latest(url, pattern):
    names = sorted(set(re.findall(pattern, listing(url))))
    if not names:
        sys.exit(f"no files matching {pattern} at {url}")
    return names[-1]

def open_any(path):
    if path.endswith(".bz2"):
        return io.TextIOWrapper(bz2.open(path), encoding="utf-8", errors="replace")
    if path.endswith(".gz"):
        return io.TextIOWrapper(gzip.open(path), encoding="utf-8", errors="replace")
    return open(path, encoding="utf-8", errors="replace")

def load_rel(path):
    """Return customers[provider] and providers[customer] from as-rel2 lines a|b|rel|src."""
    customers, providers = collections.defaultdict(set), collections.defaultdict(set)
    for line in open_any(path):
        if line.startswith("#"):
            continue
        a, b, rel = line.split("|")[:3]
        if rel == "-1":  # a is provider of b
            customers[int(a)].add(int(b)); providers[int(b)].add(int(a))
    return customers, providers

def load_org(path):
    """Return asn -> (org name, country) from as-org2info.jsonl."""
    orgs, asn_org = {}, {}
    for line in open_any(path):
        try:
            rec = json.loads(line)
        except ValueError:
            continue
        if rec.get("type") == "Organization":
            orgs[rec["organizationId"]] = (rec.get("name", ""), rec.get("country", ""))
        elif rec.get("type") == "ASN":
            asn_org[int(rec["asn"])] = (rec.get("organizationId"), rec.get("name", ""))
    out = {}
    for asn, (oid, asname) in asn_org.items():
        name, cc = orgs.get(oid, ("", ""))
        out[asn] = (name or asname, cc or "??")
    return out

def load_pfx2as(path):
    """Return asn -> IPv4 addresses originated (MOAS split evenly; overlaps counted once per ASN)."""
    per_asn = collections.defaultdict(list)
    for line in open_any(path):
        parts = line.split()
        if len(parts) < 3:
            continue
        net = f"{parts[0]}/{parts[1]}"
        origins = re.split(r"[_,]", parts[2])
        for o in origins:
            if o.isdigit():
                per_asn[int(o)].append((ipaddress.ip_network(net, strict=False), len(origins)))
    out = {}
    for asn, nets in per_asn.items():
        total = 0.0
        for n, k in ipaddress_collapse(nets):
            total += n.num_addresses / k
        out[asn] = int(total)
    return out

def ipaddress_collapse(nets):
    """Drop prefixes covered by a shorter prefix from the same ASN."""
    nets = sorted(nets, key=lambda x: (x[0].network_address, x[0].prefixlen))
    kept, last = [], None
    for n, k in nets:
        if last is not None and n.subnet_of(last):
            continue
        kept.append((n, k)); last = n
    return kept

def cone(asn, customers):
    seen, stack = set(), [asn]
    while stack:
        for c in customers.get(stack.pop(), ()):
            if c not in seen and c != asn:
                seen.add(c); stack.append(c)
    return seen

def table(rows, total_n, total_addr):
    lines = ["| Country | ASNs | Share of ASNs | IPv4 addresses | Share of addresses |", "|---|---|---|---|---|"]
    for cc, (n, addr) in sorted(rows.items(), key=lambda kv: -kv[1][0])[:25]:
        lines.append(f"| {cc} | {n} | {100*n/max(total_n,1):.1f}% | {addr:,} | {100*addr/max(total_addr,1):.1f}% |")
    return "\n".join(lines)

def by_country(asns, org, addrs):
    rows = collections.defaultdict(lambda: [0, 0])
    for a in asns:
        cc = org.get(a, ("", "??"))[1]
        rows[cc][0] += 1; rows[cc][1] += addrs.get(a, 0)
    return rows

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--asn", type=int, default=9002)
    ap.add_argument("--out", default="out")
    ap.add_argument("--cache", default="cache")
    ap.add_argument("--rel"); ap.add_argument("--org"); ap.add_argument("--pfx")
    args = ap.parse_args()

    rel = args.rel or fetch(f"{BASE}/as-relationships/serial-2/" +
                            latest(f"{BASE}/as-relationships/serial-2/", r"\d{8}\.as-rel2\.txt\.bz2"), args.cache)
    org = args.org or fetch(f"{BASE}/as-organizations/" +
                            latest(f"{BASE}/as-organizations/", r"\d{8}\.as-org2info\.jsonl\.gz"), args.cache)
    if args.pfx:
        pfx = args.pfx
    else:
        base = f"{BASE}/routing/routeviews-prefix2as/"
        year = latest(base, r'href="(\d{4})/"'); month = latest(f"{base}{year}/", r'href="(\d{2})/"')
        pfx = fetch(f"{base}{year}/{month}/" + latest(f"{base}{year}/{month}/", r"routeviews-rv2-\d{8}-\d{4}\.pfx2as\.gz"), args.cache)

    customers, providers = load_rel(rel)
    orgs = load_org(org)
    addrs = load_pfx2as(pfx)

    direct = customers.get(args.asn, set())
    full = cone(args.asn, customers)
    single = {c for c in direct if providers.get(c) == {args.asn}}
    os.makedirs(args.out, exist_ok=True)

    with open(os.path.join(args.out, "direct_customers.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["asn", "org", "country", "ipv4_addresses", "retn_only_provider", "other_providers"])
        for c in sorted(direct, key=lambda x: -addrs.get(x, 0)):
            name, cc = orgs.get(c, ("", "??"))
            others = sorted(providers.get(c, set()) - {args.asn})
            w.writerow([c, name, cc, addrs.get(c, 0), c in single, " ".join(map(str, others))])
    with open(os.path.join(args.out, "cone_transitive_closure.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["asn", "org", "country", "ipv4_addresses"])
        for c in sorted(full, key=lambda x: -addrs.get(x, 0)):
            name, cc = orgs.get(c, ("", "??"))
            w.writerow([c, name, cc, addrs.get(c, 0)])

    def section(title, asns):
        rows = by_country(asns, orgs, addrs)
        tot = sum(addrs.get(a, 0) for a in asns)
        return f"## {title}\n\n{len(asns)} ASNs, {tot:,} originated IPv4 addresses.\n\n{table(rows, len(asns), tot)}\n"

    us = [c for c in direct if orgs.get(c, ("", ""))[1] == "US"]
    with open(os.path.join(args.out, "summary_auto.md"), "w") as f:
        f.write(f"# AS{args.asn} customer cone by country\n\nData: {os.path.basename(rel)}, {os.path.basename(org)}, {os.path.basename(pfx)}.\n"
                "Country is the CAIDA as2org organization country (where the registrant is, not where the network operates).\n"
                "Relationships are CAIDA's inferences from public BGP data, not contracts.\n\n")
        f.write(section("Direct customers", direct) + "\n")
        f.write(section("Direct customers with RETN as their only provider", single) + "\n")
        f.write(section("Whole customer cone, NAIVE transitive closure of inferred p2c edges (upper bound; see retn_analysis.py for the ppdc cone)", full) + "\n")
        f.write(f"## US-registered direct customers\n\n{len(us)} ASNs: " + ", ".join(f"AS{a} ({orgs[a][0]})" for a in sorted(us)) + "\n")
    print(open(os.path.join(args.out, "summary_auto.md")).read())

if __name__ == "__main__":
    main()
