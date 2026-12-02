#!/usr/bin/env python3
"""Eighth pass: IPv6 from ordinary US probes to Central Asian and Caucasus national networks (all earlier US-to-region tests were IPv4).

60 US probes with working IPv6, one per network; IPv6 traceroute to the first host of the first IPv6 prefix announced by each target
network (those that announce one). Cost 60 credits a result.
Usage: python3 -I eighth_v6.py plan|create|collect --out DIR [--confirm-credits N]
"""
import argparse, collections, ipaddress, json, os, statistics, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import eighth_jobs as J
import traces as T
from hopmap import HopMapper

API = J.API
NETS = {9198: "Kazakhtelecom KZ", 41798: "Transtelecom KZ", 28910: "Uzbektelekom UZ", 8193: "Uztelecom UZ", 8449: "ElCat KG", 51346: "Tojiktelecom TJ",
        12297: "Telecom Armenia AM", 35805: "Silknet GE", 29049: "Delta Telecom AZ", 15895: "Kyivstar UA", 3326: "DATAGROUP UA"}


def first_v6(asn):
    j = J.http(f"https://stat.ripe.net/data/announced-prefixes/data.json?resource=AS{asn}&min_peers_seeing=10")["data"]["prefixes"]
    v6 = sorted((p["prefix"] for p in j if ":" in p["prefix"]), key=lambda p: (int(p.split("/")[1]), p))
    if not v6:
        return None
    n = ipaddress.ip_network(v6[0], strict=False)
    return str(n.network_address + 1)


def probes(n=60):
    out, url = [], f"{API}/probes/?country_code=US&status=1&is_public=true&tags=system-ipv6-works&page_size=500&fields=id,asn_v6,asn_v4"
    while url and len(out) < 3000:
        j = J.http(url); out += j["results"]; url = j.get("next")
    best = {}
    for p in sorted(out, key=lambda p: p["id"]):
        a = p.get("asn_v6") or p.get("asn_v4")
        if a and a not in best:
            best[a] = p["id"]
    ids = list(best.values())
    return ids[:: max(1, len(ids) // n)][:n]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["plan", "create", "collect"])
    ap.add_argument("--out", required=True)
    ap.add_argument("--confirm-credits", type=int, default=0)
    ap.add_argument("--cache", default=os.path.expanduser("~/.cache/retn-baseline"))
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    pf, mp = os.path.join(a.out, "plan.json"), os.path.join(a.out, "measurements.json")
    if a.mode == "plan":
        tg = {}
        for asn, nm in NETS.items():
            t = first_v6(asn); time.sleep(0.5)
            if t:
                tg[t] = f"AS{asn} {nm}"
        ids = probes()
        p = {"targets": tg, "probes": ids, "credits": len(ids) * len(tg) * 60}
        json.dump(p, open(pf, "w"), indent=1)
        print(len(tg), "targets,", len(ids), "probes,", p["credits"], "credits;", tg)
        return
    p = json.load(open(pf))
    if a.mode == "create":
        key = os.environ.get("RIPE_ATLAS_KEY") or os.environ.get("ATLAS_API_KEY")
        if not key:
            sys.exit("no key; nothing created")
        if a.confirm_credits != p["credits"]:
            sys.exit(f"Refusing: --confirm-credits must equal {p['credits']}")
        made = []
        for t in p["targets"]:
            d = {"type": "traceroute", "af": 6, "target": t, "protocol": "ICMP", "description": f"retn-v6 {t}", "tags": ["retn-v6"]}
            body = {"definitions": [d], "probes": [{"requested": len(p["probes"]), "type": "probes", "value": ",".join(map(str, p["probes"]))}], "is_oneoff": True}
            r = J.http(f"{API}/measurements/", key, body)
            made.append({"target": t, "msm_ids": r["measurements"]}); json.dump(made, open(mp, "w"), indent=1); time.sleep(1)
        print(len(made), "measurements recorded")
        return
    made = json.load(open(mp))
    os.makedirs(os.path.join(a.out, "raw"), exist_ok=True)
    from eighth_scrub_probe_ips import clean
    mapper = HopMapper(a.cache, workers=1)
    mapper.load_carrier_prefixes(); mapper.load_ix_prefixes(); mapper.load_as2org()
    tr, asn_of = [], {}
    for m in made:
        for mid in m["msm_ids"]:
            res = J.http(f"{API}/measurements/{mid}/results/?format=json")
            json.dump(clean(res), open(os.path.join(a.out, "raw", f"{mid}.json"), "w"))
            for r in res:
                i = r["prb_id"]
                if i not in asn_of:
                    j = J.http(f"{API}/probes/{i}/"); asn_of[i] = j.get("asn_v6") or j.get("asn_v4"); time.sleep(0.2)
                pm = {i: {"kind": "probe", "asn_v4": asn_of[i], "asn_v6": asn_of[i], "country": "US"}}
                tr.append(T.normalize_atlas(r, pm, "v6", None))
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
    md = ["# IPv6 from ordinary US probes to Central Asian, Caucasus and Ukrainian networks", "",
          "| Target | Traces | Reached | Cross AS9002 | Russian-registered network on path | Median RTT (ms) |", "|---|---:|---:|---:|---:|---:|"]
    hand = collections.Counter()
    for tgt, nm in names.items():
        g = [t for t in tr if t["target"] == tgt]
        s = T.summarize(g)
        rtt = f"{s['median_rtt_ms']:.0f}" if s["median_rtt_ms"] is not None else "n/a"
        md.append(f"| {nm} ({tgt}) | {s['traces']} | {s['completed']} | {s['cross_9002']} | {s['russian_any']} | {rtt} |")
        for t in g:
            hs = t["hops"]
            i = next((i for i, h in enumerate(hs) if h.get("ru") and h.get("asn") != t.get("src_asn")), None)
            if i is not None:
                before = next((h["label"] for h in reversed(hs[:i]) if h.get("kind") in ("carrier", "asn") and h.get("asn") != hs[i]["asn"]), "none mapped")
                ix = next((h["label"] for h in hs[max(0, i - 3): i + 1] if h.get("kind") == "ix"), "no exchange LAN visible")
                hand[(nm, before, hs[i]["label"], ix)] += 1
    md += ["", "First Russian-registered network on path:", "", "| Target | Network before | Russian-registered network | Exchange LAN | Traces |", "|---|---|---|---|---:|"]
    for (nm, b, ru, ix), n in sorted(hand.items(), key=lambda kv: (kv[0][0], -kv[1])):
        md.append(f"| {nm} | {b} | {ru} | {ix} | {n} |")
    open(os.path.join(a.out, "summary.md"), "w", encoding="utf-8").write("\n".join(md) + "\n")
    print("\n".join(md))


if __name__ == "__main__":
    main()
