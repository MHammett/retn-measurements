#!/usr/bin/env python3
"""Eighth pass, round 4: how users in RETN-served countries reach US networks, and what RETN carries.

Probes: ordinary connected public probes, one per network where possible, in UA, KZ, UZ, AM, GE, MD, AZ, KG (counts in PLAN).
Targets (IPv4 traceroute): the first host of eight US-registered AS9002 customers (CAIDA: Google AS19527, Akamai AS16625, Fastly AS54113,
Riot Games AS6507, Valve AS32590, SpaceX/Starlink AS14593, Incapsula AS19551, RETN US LLC AS14947) and three controls that are not
AS9002 customers (1.1.1.1, 8.8.8.8, s3.us-east-1.amazonaws.com).
Question: per country, how many paths to US networks cross AS9002, which carrier takes them after RETN, and what do the paths that
do not cross RETN look like in round-trip time (the alternatives that exist today)?
Usage: python3 -I eighth_round4.py plan|create|collect --out DIR [--confirm-credits N]
"""
import argparse, collections, json, os, statistics, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import eighth_jobs as J
import traces as T
from eighth_scrub_probe_ips import clean
from hopmap import HopMapper

API = J.API
COUNTRIES = {"UA": 10, "KZ": 8, "UZ": 3, "AM": 4, "GE": 6, "MD": 5, "AZ": 3, "KG": 1}
CUSTOMERS = {19527: "Google LLC (AS9002 customer)", 16625: "Akamai (customer)", 54113: "Fastly (customer)", 6507: "Riot Games (customer)",
             32590: "Valve (customer)", 14593: "SpaceX (customer)", 19551: "Incapsula (customer)", 14947: "RETN US LLC"}
CONTROLS = {"1.1.1.1": "Cloudflare DNS (control)", "8.8.8.8": "Google DNS (control)", "s3.us-east-1.amazonaws.com": "Amazon S3 us-east-1 (control)"}


def probes(cc, n):
    out, url = [], f"{API}/probes/?country_code={cc}&status=1&is_public=true&page_size=500&fields=id,asn_v4,is_anchor"
    while url and len(out) < 2000:
        j = J.http(url); out += j["results"]; url = j.get("next")
    best = {}
    for p in sorted(out, key=lambda p: (p.get("is_anchor", False), p["id"])):
        if p.get("asn_v4") and p["asn_v4"] not in best:
            best[p["asn_v4"]] = p["id"]
    ids = list(best.values())
    return ids[:: max(1, len(ids) // n)][:n] if len(ids) > n else ids


def build():
    pr = {cc: probes(cc, n) for cc, n in COUNTRIES.items()}
    allp = [i for v in pr.values() for i in v]
    tg = {}
    for asn, nm in CUSTOMERS.items():
        tg[J.first_addr(asn)] = nm; time.sleep(0.5)
    tg.update(CONTROLS)
    return {"probes": pr, "targets": tg, "credits": len(allp) * len(tg) * 60, "n_probes": len(allp)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["plan", "create", "collect"])
    ap.add_argument("--out", required=True)
    ap.add_argument("--confirm-credits", type=int, default=0)
    ap.add_argument("--cache", default=os.path.expanduser("~/.cache/retn-baseline"))
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    pf = os.path.join(a.out, "plan.json")
    if a.mode == "plan":
        p = build(); json.dump(p, open(pf, "w"), indent=1)
        print({k: len(v) for k, v in p["probes"].items()}, "targets", len(p["targets"]), "probes", p["n_probes"], "credits", p["credits"])
        return
    p = json.load(open(pf))
    mp = os.path.join(a.out, "measurements.json")
    if a.mode == "create":
        key = os.environ.get("RIPE_ATLAS_KEY") or os.environ.get("ATLAS_API_KEY")
        if not key:
            sys.exit("no key; nothing created")
        if a.confirm_credits != p["credits"]:
            sys.exit(f"Refusing: --confirm-credits must equal {p['credits']}")
        ids = [i for v in p["probes"].values() for i in v]
        made = []
        for t in p["targets"]:
            d = {"type": "traceroute", "af": 4, "target": t, "protocol": "ICMP", "resolve_on_probe": not t[0].isdigit(),
                 "description": f"retn-round4 {t}", "tags": ["retn-round4"]}
            body = {"definitions": [d], "probes": [{"requested": len(ids), "type": "probes", "value": ",".join(map(str, ids))}], "is_oneoff": True}
            r = J.http(f"{API}/measurements/", key, body)
            made.append({"target": t, "msm_ids": r["measurements"]})
            json.dump(made, open(mp, "w"), indent=1); time.sleep(1)
        print(len(made), "measurements recorded")
        return
    made = json.load(open(mp))
    os.makedirs(os.path.join(a.out, "raw"), exist_ok=True)
    mapper = HopMapper(a.cache, workers=1)
    mapper.load_carrier_prefixes(); mapper.load_ix_prefixes(); mapper.load_as2org()
    pcc = {i: cc for cc, ids in p["probes"].items() for i in ids}
    geo = {}
    tr = []
    for m in made:
        for mid in m["msm_ids"]:
            res = J.http(f"{API}/measurements/{mid}/results/?format=json")
            json.dump(clean(res), open(os.path.join(a.out, "raw", f"{mid}.json"), "w"))
            for r in res:
                i = r["prb_id"]
                if i not in geo:
                    j = J.http(f"{API}/probes/{i}/")
                    geo[i] = j.get("asn_v4"); time.sleep(0.2)
                pm = {i: {"kind": "probe", "asn_v4": geo[i], "asn_v6": geo[i], "country": pcc.get(i)}}
                t = T.normalize_atlas(r, pm, "round4", None); t["cc"] = pcc.get(i); tr.append(t)
            time.sleep(0.4)
    mapper.prefetch_network_info(h["addr"] for t in tr for h in t["hops"] if h["addr"])
    for t in tr:
        T.annotate(t, mapper)
    for t in tr:
        T.redact(t)
    with open(os.path.join(a.out, "traces.jsonl"), "w") as f:
        for t in tr:
            f.write(json.dumps(t) + "\n")
    names = p["targets"]
    def grp(t):
        return "customers" if "customer" in names.get(t["target"], "") or "RETN US" in names.get(t["target"], "") else "controls"
    md = ["# Round 4: users in RETN-served countries reaching US networks", "",
          "Share of traceroutes that cross AS9002, by country and target group. Customers = eight US-registered AS9002 customers (CAIDA); controls = 1.1.1.1, 8.8.8.8, Amazon S3.", "",
          "| Country | Probes | Group | Traces | Reached | Cross AS9002 | Most common network after AS9002 | Median RTT crossing (ms) | Median RTT not crossing (ms) |", "|---|---:|---|---:|---:|---:|---|---:|---:|"]
    for cc in COUNTRIES:
        for g in ("customers", "controls"):
            s = [t for t in tr if t["cc"] == cc and grp(t) == g]
            if not s:
                continue
            cr = [t for t in s if t["crosses_9002"]]; nc = [t for t in s if not t["crosses_9002"]]
            nxt = collections.Counter(t["next_after_9002"] for t in cr).most_common(2)
            med = lambda L: f"{statistics.median([t['final_rtt'] for t in L if t['final_rtt'] is not None]):.0f}" if any(t["final_rtt"] is not None for t in L) else "n/a"
            md.append(f"| {cc} | {len(p['probes'][cc])} | {g} | {len(s)} | {sum(t['dest_reached'] for t in s)} | {len(cr)} ({100.0*len(cr)/len(s):.0f}%) | {', '.join(f'{k} {v}' for k, v in nxt) or 'none'} | {med(cr)} | {med(nc)} |")
    md += ["", "## By target (all countries)", "", "| Target | Traces | Cross AS9002 | Countries crossing | Median RTT crossing | Median RTT not crossing |", "|---|---:|---:|---|---:|---:|"]
    for t0, nm in names.items():
        s = [t for t in tr if t["target"] == t0]
        cr = [t for t in s if t["crosses_9002"]]; nc = [t for t in s if not t["crosses_9002"]]
        cc_ = collections.Counter(t["cc"] for t in cr)
        med = lambda L: f"{statistics.median([t['final_rtt'] for t in L if t['final_rtt'] is not None]):.0f}" if any(t["final_rtt"] is not None for t in L) else "n/a"
        md.append(f"| {nm} ({t0}) | {len(s)} | {len(cr)} ({100.0*len(cr)/max(1,len(s)):.0f}%) | {', '.join(f'{k} {v}' for k, v in cc_.most_common(5))} | {med(cr)} | {med(nc)} |")
    # same-country, same-target comparison where both kinds of path exist
    md += ["", "## Same country and target: paths through RETN against paths that avoid it", "", "| Country | Target | Through RETN (n, median ms) | Avoiding RETN (n, median ms) | Difference (ms) |", "|---|---|---|---|---:|"]
    diffs = []
    for cc in COUNTRIES:
        for t0, nm in names.items():
            s = [t for t in tr if t["cc"] == cc and t["target"] == t0 and t["final_rtt"] is not None]
            cr = [t["final_rtt"] for t in s if t["crosses_9002"]]; nc = [t["final_rtt"] for t in s if not t["crosses_9002"]]
            if len(cr) >= 2 and len(nc) >= 2:
                d = statistics.median(nc) - statistics.median(cr); diffs.append(d)
                md.append(f"| {cc} | {nm} | {len(cr)}, {statistics.median(cr):.0f} | {len(nc)}, {statistics.median(nc):.0f} | {d:+.0f} |")
    if diffs:
        md.append(f"\nAcross {len(diffs)} country-target cells with at least two paths of each kind, the median difference (avoiding minus through RETN) is {statistics.median(diffs):+.0f} ms.")
    open(os.path.join(a.out, "summary.md"), "w", encoding="utf-8").write("\n".join(md) + "\n")
    print("\n".join(md))


if __name__ == "__main__":
    main()
