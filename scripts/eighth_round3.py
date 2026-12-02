#!/usr/bin/env python3
"""Eighth pass, round 3: live targets, home-network probes, Urals and Siberia probes. plan, create, collect.

V  traceroute from 40 of round 2's US probes to two live hosts: www.telecomarmenia.am (212.73.65.244, AS12297) and www.gov.uz
   (93.188.84.190, AS8193), because round 2's test addresses in Armenia and Uzbekistan never answered.
W  traceroute from probes tagged "home" (50 US, one per network; 20 Ukrainian) to Central Asian, Caucasus and US content targets.
X  ping the five unplaced handoff addresses from Russian probes east of the Urals, plus Moscow, St Petersburg and Kazakhstan.
Costs (one-off): traceroute 60 credits a result, ping 6.
Usage: python3 -I eighth_round3.py plan|create|collect --out DIR [--confirm-credits N]
"""
import argparse, collections, json, os, statistics, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import eighth_jobs as J
import traces as T
from eighth_scrub_probe_ips import clean
from hopmap import HopMapper

API = J.API
LIVE = {"212.73.65.244": "www.telecomarmenia.am (AS12297)", "93.188.84.190": "www.gov.uz (AS8193)"}
HOP_TARGETS = ["178.210.33.195", "195.16.47.147", "2a01:620:1:2291::2", "2a01:620:1:9035::2"]
W_US_TARGETS = {"178.88.0.1": "Kazakhtelecom", "91.185.0.1": "Transtelecom KZ", "212.42.96.1": "ElCat KG", "212.73.65.244": "Telecom Armenia", "93.188.84.190": "gov.uz"}
W_UA_TARGETS = ["s3.us-east-1.amazonaws.com", "www.microsoft.com", "www.netflix.com", "www.google.com"]
EIGHTH = J.EIGHTH


def home_probes(cc, n):
    out, url = [], f"{API}/probes/?country_code={cc}&tags=home&status=1&is_public=true&page_size=500&fields=id,asn_v4,geometry"
    while url and len(out) < 3000:
        j = J.http(url); out += j["results"]; url = j.get("next")
    best = {}
    for p in sorted(out, key=lambda p: p["id"]):
        if p.get("asn_v4") and p["asn_v4"] not in best:
            best[p["asn_v4"]] = p["id"]
    ids = list(best.values())
    return ids[:: max(1, len(ids) // n)][:n]


def ru_probes_east():
    out, url = [], f"{API}/probes/?country_code=RU&status=1&is_public=true&page_size=500&fields=id,asn_v4,geometry,tags"
    while url and len(out) < 2000:
        j = J.http(url); out += j["results"]; url = j.get("next")
    east, west = [], []
    for p in out:
        g = (p.get("geometry") or {}).get("coordinates")
        if not g:
            continue
        (east if g[0] > 55 else west).append((g[0], p["id"]))
    east.sort(reverse=True)
    pick = [i for _, i in east[::max(1, len(east) // 8)][:8]]
    return pick, [i for _, i in west[:0]]


def build():
    r2 = json.load(open(os.path.join(EIGHTH, "round2", "plan.json")))
    lp = json.load(open(os.path.join(EIGHTH, "locate", "plan.json")))
    usv = r2["U"]["probes"]["178.88.0.1"][:40]
    jobs = {"V": {"type": "traceroute", "targets": list(LIVE), "probes": {t: usv for t in LIVE}}}
    us = home_probes("US", 50); ua = home_probes("UA", 20)
    wp = {t: us for t in W_US_TARGETS}
    wp.update({t: ua for t in W_UA_TARGETS})
    jobs["W"] = {"type": "traceroute", "targets": list(W_US_TARGETS) + W_UA_TARGETS, "probes": wp, "us_home": us, "ua_home": ua, "names": W_US_TARGETS}
    east, _ = ru_probes_east()
    base4 = [i for c in ("RU", "KZ", "FI") for i in lp["probes_v4"].get(c, [])][:12]
    base6 = [i for c in ("RU", "KZ", "FI") for i in lp["probes_v6"].get(c, [])][:12]
    xp = {t: (list(dict.fromkeys(east + base6)) if ":" in t else list(dict.fromkeys(east + base4))) for t in HOP_TARGETS}
    jobs["X"] = {"type": "ping", "targets": HOP_TARGETS, "probes": xp, "east_probes": east}
    for j in jobs.values():
        j["credits"] = sum(len(p) for p in j["probes"].values()) * J.COST[j["type"]]
    return jobs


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
        jobs = build(); json.dump(jobs, open(pf, "w"), indent=1)
        for k, j in jobs.items():
            print(k, j["type"], len(j["targets"]), "targets,", sum(len(p) for p in j["probes"].values()), "results,", j["credits"], "credits")
        print("total", sum(j["credits"] for j in jobs.values()))
        return
    jobs = json.load(open(pf)); total = sum(j["credits"] for j in jobs.values())
    mp = os.path.join(a.out, "measurements.json")
    if a.mode == "create":
        key = os.environ.get("RIPE_ATLAS_KEY") or os.environ.get("ATLAS_API_KEY")
        if not key:
            sys.exit("no key; nothing created")
        if a.confirm_credits != total:
            sys.exit(f"Refusing: --confirm-credits must equal {total}")
        made = []
        for k, j in jobs.items():
            for t in j["targets"]:
                ids = j["probes"][t]
                d = {"type": j["type"], "af": 6 if ":" in t else 4, "target": t, "description": f"retn-round3 {k} {t}", "tags": ["retn-round3", f"job-{k.lower()}"]}
                if j["type"] == "ping":
                    d.update({"packets": 3, "size": 48})
                else:
                    d.update({"protocol": "ICMP", "resolve_on_probe": not t[0].isdigit() and ":" not in t})
                body = {"definitions": [d], "probes": [{"requested": len(ids), "type": "probes", "value": ",".join(map(str, ids))}], "is_oneoff": True}
                r = J.http(f"{API}/measurements/", key, body)
                made.append({"job": k, "target": t, "msm_ids": r["measurements"]})
                json.dump(made, open(mp, "w"), indent=1); time.sleep(1)
        print(len(made), "measurements recorded")
        return
    made = json.load(open(mp))
    os.makedirs(os.path.join(a.out, "raw"), exist_ok=True)
    mapper = HopMapper(a.cache, workers=1)
    mapper.load_carrier_prefixes(); mapper.load_ix_prefixes(); mapper.load_as2org()
    geo, by = {}, collections.defaultdict(list)
    for m in made:
        for mid in m["msm_ids"]:
            res = J.http(f"{API}/measurements/{mid}/results/?format=json")
            json.dump(clean(res), open(os.path.join(a.out, "raw", f"{mid}.json"), "w"))
            by[m["job"]].append((m, res)); time.sleep(0.4)

    def pg(i):
        if i not in geo:
            j = J.http(f"{API}/probes/{i}/")
            g = (j.get("geometry") or {}).get("coordinates") or [None, None]
            geo[i] = (g[1], g[0], j.get("country_code"), j.get("asn_v4"))
        return geo[i]
    md = []
    allres = [(k, m, r) for k in ("V", "W") for m, res in by.get(k, []) for r in res]
    pm = {}
    for k, m, r in allres:
        g = pg(r["prb_id"]); pm[r["prb_id"]] = {"kind": "probe", "asn_v4": g[3], "asn_v6": g[3], "country": g[2]}
    tr = []
    for k, m, r in allres:
        t = T.normalize_atlas(r, pm, f"round3-{k}", None); t["job"] = k; tr.append(t)
    mapper.prefetch_network_info(h["addr"] for t in tr for h in t["hops"] if h["addr"])
    for t in tr:
        T.annotate(t, mapper)
    for t in tr:
        T.redact(t)
    with open(os.path.join(a.out, "traces.jsonl"), "w") as f:
        for t in tr:
            f.write(json.dumps(t) + "\n")
    names = dict(W_US_TARGETS); names.update(LIVE)
    def table(title, sel):
        md.extend([f"## {title}", "", "| Target | Traces | Reached | Cross AS9002 | Russian-registered network on path | Median RTT (ms) |", "|---|---:|---:|---:|---:|---:|"])
        hand = collections.Counter()
        for tgt in dict.fromkeys(t["target"] for t in sel):
            g = [t for t in sel if t["target"] == tgt]; s = T.summarize(g)
            rtt = f"{s['median_rtt_ms']:.0f}" if s["median_rtt_ms"] is not None else "n/a"
            md.append(f"| {names.get(tgt, tgt)} ({tgt}) | {s['traces']} | {s['completed']} | {s['cross_9002']} | {s['russian_any']} | {rtt} |")
            for t in g:
                hs = t["hops"]
                i = next((i for i, h in enumerate(hs) if h.get("ru") and h.get("asn") != t.get("src_asn")), None)
                if i is None:
                    continue
                before = next((h["label"] for h in reversed(hs[:i]) if h.get("kind") in ("carrier", "asn") and h.get("asn") != hs[i]["asn"]), "none mapped")
                hand[(names.get(tgt, tgt), before, hs[i]["label"])] += 1
        md.extend(["", "First Russian-registered network on path (network before, Russian network):", "", "| Target | Network before | Russian-registered network | Traces |", "|---|---|---|---:|"])
        for (nm, b, ru), n in sorted(hand.items(), key=lambda kv: (kv[0][0], -kv[1])):
            md.append(f"| {nm} | {b} | {ru} | {n} |")
        md.append("")
    table("Job V: live hosts in Armenia and Uzbekistan, from ordinary US probes", [t for t in tr if t["job"] == "V"])
    ush = set(jobs["W"]["us_home"]); uah = set(jobs["W"]["ua_home"])
    table("Job W (US home-tagged probes, one per network)", [t for t in tr if t["job"] == "W" and int(t["probe_id"]) in ush and t["target"] in W_US_TARGETS])
    table("Job W (Ukrainian home-tagged probes)", [t for t in tr if t["job"] == "W" and int(t["probe_id"]) in uah and t["target"] in W_UA_TARGETS])
    if "X" in by:
        md.extend(["## Job X: pings to the unplaced handoff addresses from Russia east of the Urals and others", "", "| Target | Answered | Nearest probes (RTT ms, country, lat, lon) |", "|---|---:|---|"])
        for m, res in by["X"]:
            best = []
            for r in res:
                rt = [x["rtt"] for x in r.get("result", []) if isinstance(x, dict) and "rtt" in x]
                if rt:
                    best.append((min(rt), r["prb_id"]))
            best.sort()
            near = ", ".join("%.1f %s %.1f,%.1f" % (rt, pg(pid)[2], pg(pid)[0], pg(pid)[1]) for rt, pid in best[:4])
            md.append(f"| {m['target']} | {len(best)} of {len(res)} | {near} |")
    open(os.path.join(a.out, "summary.md"), "w", encoding="utf-8").write("\n".join(md) + "\n")
    print("\n".join(md))


if __name__ == "__main__":
    main()
