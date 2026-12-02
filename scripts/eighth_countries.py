#!/usr/bin/env python3
"""Eighth pass, tasks 3 and 4: upstream mix by country on RETN's RTT map, and RETN's US-registered customers.

Inputs (CAIDA 2026-11-01, downloaded by hand into --work): as-rel2, ppdc-ases; as-org2info from the shared cache;
OFAC's own SDN and consolidated (non-SDN) CSV files in --work. RIPEstat asn-neighbours is queried (cached, 0.5 s gap;
the shared http helper backs off on 429 and stops on 403).
Classification of every neighbour is by CAIDA as-org2info registrant country, not a fixed list.
Usage: python3 -I eighth_countries.py --work ~/Claude/research-cache-8 --out ../data/2026-11-29/eighth
"""
import argparse, bz2, collections, csv, io, json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import Cache, get_json, log
from hopmap import HopMapper
import traces as T

MAP_COUNTRIES = ["AE", "AM", "AT", "BE", "BG", "CH", "CN", "CZ", "DE", "DK", "EE", "ES", "FI", "FR", "GE", "GR", "HR", "HU", "IE", "IT", "JP",
                 "KR", "KZ", "LT", "LV", "MD", "NL", "PH", "PL", "RO", "RS", "RU", "SE", "SG", "SK", "TR", "TW", "UA", "GB", "US", "UZ", "HK"]
CHINESE = {"CN", "HK"}   # CMI and other Chinese carriers register in Hong Kong; reported together, noted in the text
RETN_RE = re.compile(r"^(RETN|RETNNET|JSC \"RETNNET\")", re.I)
# Well-known Russian state-controlled operators, matched on the registered organization name (not verified in this pass).
STATE_RE = re.compile(r"ROSTELECOM|TRANSTELECOM|TRANS-?TELE|RUSSIAN RAILWAYS|\bRZD\b|GAZPROM|VGTRK|ROSKOSMOS|ROSATOM|ROSTEC|ROSNEFT|\bFSB\b|MINISTRY|STATE UNITARY", re.I)
LEGAL = re.compile(r"\b(PAO|OAO|ZAO|AO|OOO|PJSC|JSC|CJSC|LLC|LTD|LIMITED|GMBH|INC|CORP|CORPORATION|COMPANY|THE|OF|SA|AG|PUBLIC|JOINT|STOCK|LIABILITY|AND)\b")


def norm(s):
    s = re.sub(r"[^A-Z0-9 ]+", " ", s.upper())
    s = LEGAL.sub(" ", s)
    return re.sub(r"\s+", " ", s).strip()


def load_rel(path):
    prov, cust, peers = collections.defaultdict(set), collections.defaultdict(set), collections.defaultdict(set)
    for line in bz2.open(path, "rt", encoding="utf-8"):
        if line.startswith("#"):
            continue
        a, b, r = line.split("|")[:3]
        a, b = int(a), int(b)
        if r == "-1":
            cust[a].add(b); prov[b].add(a)
        elif r == "0":
            peers[a].add(b); peers[b].add(a)
    return prov, cust, peers


def load_cone(path):
    size = {}
    for line in bz2.open(path, "rt", encoding="utf-8"):
        if line.startswith("#") or not line.strip():
            continue
        p = line.split()
        size[int(p[0])] = len(p) - 1
    return size


def load_sdn(work):
    names = {}
    for fn, tag in (("sdn.csv", "SDN"), ("cons_prim.csv", "non-SDN consolidated list")):
        with open(os.path.join(work, fn), encoding="utf-8", errors="replace", newline="") as f:
            for row in csv.reader(f):
                if len(row) > 3 and row[1].strip():
                    prog = row[3].strip() if len(row) > 3 else ""
                    names.setdefault(norm(row[1]), []).append((row[1].strip(), tag, prog))
                    # a.k.a. names live in the remarks column (index 11), pulled out below
                    if len(row) > 11:
                        for m in re.findall(r"a\.k\.a\. '([^']+)'", row[11]):
                            names.setdefault(norm(m), []).append((row[1].strip(), tag, prog))
    return names


def sanction_status(org, sdn):
    n = norm(org)
    if len(n) < 6:
        return None
    hit = sdn.get(n)
    if hit:
        return f"{hit[0][0]} ({hit[0][1]}, program {hit[0][2]})"
    return None


def group_of(asn, cc, retn_asns):
    if asn in retn_asns:
        return "RETN"
    if cc == "RU":
        return "Russian"
    if cc == "US":
        return "US"
    if cc in CHINESE:
        return "Chinese"
    return "other"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--cache", default=os.path.expanduser("~/.cache/retn-baseline"))
    ap.add_argument("--top", type=int, default=5)
    ap.add_argument("--no-ripestat", action="store_true")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    mapper = HopMapper(a.cache, workers=1, skip_network_info=True)
    mapper.load_as2org()
    org = mapper.as2org   # asn -> (name, cc)
    prov, cust, peers = load_rel(os.path.join(a.work, "20261101.as-rel2.txt.bz2"))
    cone = load_cone(os.path.join(a.work, "20261101.ppdc-ases.txt.bz2"))
    sdn = load_sdn(a.work)
    retn_asns = set(int(x) for x in re.findall(r"\| AS(\d+) \|", open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../cone/retn_asns.md"), encoding="utf-8").read()))
    retn_asns |= {9002}
    log(f"{len(org)} orgs, {len(cust)} providers, {len(cone)} cones, {len(sdn)} sanctions names, {len(retn_asns)} RETN ASNs")
    cc = lambda x: org.get(x, ("", "??"))[1]
    nm_raw = lambda x: org.get(x, (f"AS{x}", "??"))[0] or f"AS{x}"
    # registry names that do not look like organizations are shown as the ASN only (individuals' networks)
    nm = lambda x: f"AS{x}" if T.looks_personal(f"AS{x} {nm_raw(x)}") else nm_raw(x)

    # ---- task 4: US-registered customers of AS9002 (CAIDA p2c, AS9002 provider), companies only
    us_all = sorted(c for c in cust[9002] if cc(c) == "US")
    us_rows, us_omitted = [], 0
    for c in us_all:
        name = nm_raw(c)
        if T.looks_personal("AS%d %s" % (c, name)) and not any(w in name.upper() for w in ("RETN",)):
            us_omitted += 1
            continue
        others = sorted(p for p in prov[c] if p != 9002)
        us_rows.append((c, name, len(prov[c]), "RETN only" if not others else "also " + ", ".join(f"AS{p}" for p in others[:6]) + ("..." if len(others) > 6 else "")))
    # RFE/RL
    rfe = [x for x, (n, c_) in org.items() if re.search(r"RADIO FREE|RFE/?RL", n, re.I)]
    rfe_rows = []
    for x in rfe:
        rel = "provider of the AS (transit)" if 9002 in prov[x] else "peer (p2p)" if 9002 in peers[x] else "customer of AS9002? " + str(x in cust[9002]) if False else ("no CAIDA link to AS9002" )
        rfe_rows.append((x, nm_raw(x), cc(x), "AS9002 is a CAIDA-inferred provider (transit)" if 9002 in prov[x] else "AS9002 is a CAIDA-inferred peer" if 9002 in peers[x] else "no CAIDA relationship with AS9002",
                         sorted(prov[x]), len(peers[x])))

    # ---- task 3
    by_country_behind = collections.defaultdict(list)
    for c in cust[9002]:
        if c in retn_asns:
            continue
        by_country_behind[cc(c)].append(c)
    nat = collections.defaultdict(list)
    for asn, (n, c_) in org.items():
        if asn in cone:
            nat[c_].append(asn)
    md = ["# Eighth pass, tasks 3 and 4 (generated by eighth_countries.py)", ""]
    rs_cache = Cache(os.path.expanduser("~/.cache/retn-baseline/ripestat8"))

    def neighbours(asn):
        def fetch():
            return get_json(f"https://stat.ripe.net/data/asn-neighbours/data.json?resource=AS{asn}", min_gap=0.5)
        return rs_cache.get(f"nbr{asn}", fetch, max_age=86400)

    flagged = {}   # asn -> (reason, name)
    result = {}
    for country in MAP_COUNTRIES:
        behind = by_country_behind.get(country, [])
        # behind-AS9002 networks: CAIDA provider links by group of the provider's registrant country
        link = collections.Counter(); sole = 0
        for c in behind:
            ps = prov[c]
            if ps == {9002}:
                sole += 1
            for p in ps:
                link[group_of(p, cc(p), retn_asns)] += 1
        tot = sum(link.values())
        top = sorted(nat.get(country, []), key=lambda x: -cone[x])[: a.top]
        nrows = []
        for asn in top:
            if a.no_ripestat:
                break
            try:
                j = neighbours(asn)["data"]["neighbours"]
            except Exception as e:  # keep going; record the miss
                nrows.append((asn, nm(asn), None, str(e)[:80])); continue
            left = [n for n in j if n["type"] == "left"]
            wsum = sum(n.get("power", 0) for n in left) or 0
            g = collections.Counter()
            named = collections.Counter()
            for n in left:
                grp = group_of(n["asn"], cc(n["asn"]), retn_asns)
                g[grp] += n.get("power", 0); named[n["asn"]] += n.get("power", 0)
                if grp == "Russian":
                    nmn = nm(n["asn"])
                    why = []
                    s = sanction_status(nmn, sdn)
                    if s:
                        why.append("name-only candidate match to OFAC entry " + s + "; identity not verified")
                    if STATE_RE.search(nmn):
                        why.append("state-controlled operator by name (ownership not verified here)")
                    if why:
                        flagged[n["asn"]] = ("; ".join(why), nmn)
            top3 = ", ".join(f"AS{x} {nm(x)[:28]} {100.0 * p / wsum:.0f}%" for x, p in named.most_common(3)) if wsum else "none"
            nrows.append((asn, nm(asn), (len(left), wsum, {k: g[k] for k in g}), top3))
        result[country] = {"behind": len(behind), "sole": sole, "links": dict(link), "nat": nrows}
    # sanctions check for the Russian-registered customers and neighbours seen in the by-country tables
    # ---- write
    def p(x, d):
        return f"{100.0 * x / d:.0f}%" if d else "n/a"
    md += ["## 1. Upstream mix by country on RETN's RTT map", "",
           "Countries come from the node codes on https://rtt.retn.net/api/map/rtt (UK is GB; CN.HKG is Hong Kong, shown as HK). Group = registrant country of the neighbour's ASN in CAIDA as-org2info (2026-11-01): Russian (RU), US, Chinese (CN and HK together), RETN (the ASNs in cone/retn_asns.md), other.", "",
           "A. Networks directly behind AS9002 (CAIDA-inferred customers of AS9002 registered in the country, RETN's own ASNs excluded): share of their provider links by group. Counted by link, not by traffic; RETN appears in every row because they are its customers.", "",
           "| Country | Customers of AS9002 | RETN only provider | Provider links | Russian | US | Chinese | RETN | Other |", "|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for country in MAP_COUNTRIES:
        r = result[country]; l = r["links"]; t = sum(l.values())
        md.append(f"| {country} | {r['behind']} | {r['sole']} | {t} | {p(l.get('Russian', 0), t)} | {p(l.get('US', 0), t)} | {p(l.get('Chinese', 0), t)} | {p(l.get('RETN', 0), t)} | {p(l.get('other', 0), t)} |")
    md += ["", f"B. The {a.top} largest national networks by CAIDA customer-cone size (registrant country = the row's country): share of the visible upstream (RIPEstat asn-neighbours, type left, weighted by RIPE RIS adjacency power). Peers are included as RIPEstat reports them.", "",
           "| Country | Network | Left neighbours | Russian | US | Chinese | RETN | Other | Largest three neighbours |", "|---|---|---:|---:|---:|---:|---:|---:|---|"]
    for country in MAP_COUNTRIES:
        for asn, name, d, top3 in result[country]["nat"]:
            if d is None:
                md.append(f"| {country} | AS{asn} {name[:40]} | query failed | | | | | | {top3} |")
            else:
                n, w, g = d
                md.append(f"| {country} | AS{asn} {name[:40]} | {n} | {p(g.get('Russian', 0), w)} | {p(g.get('US', 0), w)} | {p(g.get('Chinese', 0), w)} | {p(g.get('RETN', 0), w)} | {p(g.get('other', 0), w)} | {top3} |")
    md += ["", "C. Russian-registered neighbours seen in table B that match an OFAC list entry by normalized name, or look state-controlled by name. These are candidates from automated name matching; the checked status is in eighth-pass-countries-and-customers.md.", ""]
    for asn, (why, name) in sorted(flagged.items()):
        md.append(f"- AS{asn} {name}: {why}")
    md += ["", "## 2. RETN's US-registered customers (CAIDA, AS9002 as provider)", "",
           f"CAIDA as-rel2 2026-11-01 infers {len(us_all)} US-registered customers of AS9002 (RETN's own ASNs included). {len(us_rows)} have a company name and are listed; {us_omitted} have a registry name that does not look like a company and are omitted. Inference from BGP, not contracts.", "",
           "| ASN | Company (registry name) | Providers in CAIDA | Other providers |", "|---:|---|---:|---|"]
    for c, name, n, oth in us_rows:
        md.append(f"| AS{c} | {name} | {n} | {oth} |")
    md += ["", "## 3. RFE/RL and AS9002", ""]
    if rfe_rows:
        for x, name, c_, rel, provs, npeers in rfe_rows:
            md.append(f"- AS{x} {name} ({c_}): {rel}. CAIDA providers: {', '.join('AS%d %s' % (q, nm(q)[:25]) for q in provs) or 'none'}; peers: {npeers}.")
    else:
        md.append("- No AS registered to RFE/RL found in as-org2info by name.")
    open(os.path.join(a.out, "eighth-countries.md"), "w", encoding="utf-8").write("\n".join(md) + "\n")
    json.dump({"result": result, "flagged": flagged, "us_customers": us_rows}, open(os.path.join(a.out, "eighth-countries.json"), "w"), indent=1, default=str)
    print("\n".join(md))


if __name__ == "__main__":
    main()
