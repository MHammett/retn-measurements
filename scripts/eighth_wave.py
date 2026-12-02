#!/usr/bin/env python3
"""Eighth pass, tests 2 to 5: four more reachability jobs. plan, create, collect.

r  regional matrix: probes in UZ, KG, TJ, KZ to the national networks of the region and to Turkey, Germany, Russia (two), China, India, Singapore.
d  downstream sweep: one connected probe in each direct-customer network of AS9002 (CAIDA), to 12 targets in the US, Europe, Asia, Russia,
   Turkey and Central Asia.
k  every connected probe in Kazakhstan and Ukraine to the same 23 US targets as the all-probes test.
v  reverse direction: probes in the US, Europe and Asia to the first host of six networks that depend on RETN.
Costs: 60 credits a traceroute result (one-off). IPv4, hostnames resolved on the probe.
Usage: python3 -I eighth_wave.py plan|create|collect --jobs rdkv --out DIR [--confirm-credits N]
"""
import argparse, collections, csv, json, os, statistics, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import eighth_jobs as J
import eighth_allprobes as AP
import eighth_builtin as B
import traces as T
from hopmap import HopMapper

API = J.API
NAT = {9198: "Kazakhtelecom KZ", 41798: "Transtelecom KZ", 28910: "Uzbektelekom UZ", 8449: "ElCat KG", 51346: "Tojiktelecom TJ"}
FAR = {3320: "Deutsche Telekom DE", 9121: "Turk Telekom TR", 12389: "Rostelecom RU", 20485: "TTK RU", 4134: "China Telecom CN", 9498: "Bharti Airtel IN", 7473: "Singtel SG"}
REV = {8449: "ElCat KG", 41750: "Mega-Line KG", 28910: "Uzbektelekom UZ", 51346: "Tojiktelecom TJ", 31252: "StarNet MD", 9198: "Kazakhtelecom KZ"}


def probes_of(cc):
    out, url = [], f"{API}/probes/?country_code={cc}&status=1&is_public=true&page_size=500&fields=id,asn_v4,is_anchor"
    while url:
        j = J.http(url); out += j["results"]; url = j.get("next")
    return out


def one_per_asn(ps, n):
    best = {}
    for p in sorted(ps, key=lambda p: (p.get("is_anchor", False), p["id"])):
        if p.get("asn_v4") and p["asn_v4"] not in best:
            best[p["asn_v4"]] = p
    L = list(best.values())
    return L[:: max(1, len(L) // n)][:n] if len(L) > n else L


def tg(d):
    out = {}
    for asn, nm in d.items():
        out[J.first_addr(asn)] = nm; time.sleep(0.4)
    return out


def build(jobs):
    plan = {}
    if "r" in jobs:
        pr = {}
        for cc, n in (("UZ", 8), ("KG", 10), ("TJ", 10), ("KZ", 8)):
            pr[cc] = [{"id": p["id"], "asn": p["asn_v4"], "cc": cc} for p in one_per_asn(probes_of(cc), n)]
        t = tg({**NAT, **FAR})
        plan["r"] = {"targets": t, "probes": [x for v in pr.values() for x in v]}
    if "d" in jobs:
        _, direct = B.asn_sets()
        allp, url = [], f"{API}/probes/?status=1&is_public=true&page_size=500&fields=id,asn_v4,country_code,is_anchor"
        while url and len(allp) < 30000:
            j = J.http(url); allp += j["results"]; url = j.get("next"); time.sleep(0.2)
        best = {}
        for p in sorted(allp, key=lambda p: (p.get("is_anchor", False), p["id"])):
            if p.get("asn_v4") in direct and p["asn_v4"] not in best:
                best[p["asn_v4"]] = {"id": p["id"], "asn": p["asn_v4"], "cc": p["country_code"]}
        t = {"1.1.1.1": "Cloudflare DNS (US)", "s3.us-east-1.amazonaws.com": "Amazon S3 us-east-1 (US)", "www.state.gov": "state.gov (US)", "198.41.0.4": "root server a (US)"}
        t.update(tg({3320: FAR[3320], 7473: FAR[7473], 4134: FAR[4134], 12389: FAR[12389], 9121: FAR[9121], 9198: NAT[9198], 28910: NAT[28910], 8449: NAT[8449]}))
        plan["d"] = {"targets": t, "probes": list(best.values())}
    if "k" in jobs:
        pk = [{"id": p["id"], "asn": p["asn_v4"], "cc": cc} for cc in ("KZ", "UA") for p in probes_of(cc)]
        plan["k"] = {"targets": dict(AP.TARGETS), "probes": pk}
    if "v" in jobs:
        pv = []
        for ccs, n in ((("US",), 60), (("DE", "NL", "GB", "FR"), 15), (("SG", "JP", "HK"), 10)):
            for cc in ccs:
                pv += [{"id": p["id"], "asn": p["asn_v4"], "cc": cc} for p in one_per_asn(probes_of(cc), n)]
        plan["v"] = {"targets": tg(REV), "probes": pv}
    for k, j in plan.items():
        j["credits"] = len(j["probes"]) * len(j["targets"]) * 60
    return plan


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["plan", "create", "collect"])
    ap.add_argument("--jobs", default="rdkv")
    ap.add_argument("--out", required=True)
    ap.add_argument("--confirm-credits", type=int, default=0)
    ap.add_argument("--cache", default=os.path.expanduser("~/.cache/retn-baseline"))
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    pf, mp = os.path.join(a.out, "plan.json"), os.path.join(a.out, "measurements.json")
    if a.mode == "plan":
        p = build(a.jobs); json.dump(p, open(pf, "w"), indent=1)
        for k, j in p.items():
            print(k, len(j["probes"]), "probes,", len(j["targets"]), "targets,", j["credits"], "credits")
        print("total", sum(j["credits"] for j in p.values()))
        return
    plan = json.load(open(pf)); sel = {k: plan[k] for k in a.jobs if k in plan}
    if a.mode == "create":
        key = os.environ.get("RIPE_ATLAS_KEY") or os.environ.get("ATLAS_API_KEY")
        if not key:
            sys.exit("no key; nothing created")
        total = sum(j["credits"] for j in sel.values())
        if a.confirm_credits != total:
            sys.exit(f"Refusing: --confirm-credits must equal {total}")
        made = json.load(open(mp)) if os.path.exists(mp) else []
        for k, j in sel.items():
            ids = [x["id"] for x in j["probes"]]
            for t in j["targets"]:
                d = {"type": "traceroute", "af": 4, "target": t, "protocol": "ICMP", "resolve_on_probe": not t[0].isdigit(), "description": f"retn-wave {k} {t}", "tags": ["retn-wave", f"wave-{k}"]}
                body = {"definitions": [d], "probes": [{"requested": len(ids), "type": "probes", "value": ",".join(map(str, ids))}], "is_oneoff": True}
                r = J.http(f"{API}/measurements/", key, body)
                made.append({"job": k, "target": t, "msm_ids": r["measurements"]}); json.dump(made, open(mp, "w"), indent=1); time.sleep(1)
        print(len(made), "measurements recorded")
        return
    made = [m for m in json.load(open(mp)) if m["job"] in sel]
    os.makedirs(os.path.join(a.out, "raw"), exist_ok=True)
    from eighth_scrub_probe_ips import clean
    mapper = HopMapper(a.cache, workers=1)
    mapper.load_carrier_prefixes(); mapper.load_ix_prefixes(); mapper.load_as2org()
    info = {k: {x["id"]: x for x in j["probes"]} for k, j in sel.items()}
    tr = []
    for m in made:
        for mid in m["msm_ids"]:
            res = J.http(f"{API}/measurements/{mid}/results/?format=json")
            json.dump(clean(res), open(os.path.join(a.out, "raw", f"{mid}.json"), "w"))
            for r in res:
                x = info[m["job"]].get(r["prb_id"], {"asn": None, "cc": "?"})
                pm = {r["prb_id"]: {"kind": "probe", "asn_v4": x["asn"], "asn_v6": x["asn"], "country": x["cc"]}}
                t = T.normalize_atlas(r, pm, f"wave-{m['job']}", None); t["job"] = m["job"]; t["cc"] = x["cc"]; t["tname"] = m["target"]
                tr.append(t)
            time.sleep(0.4)
    mapper.prefetch_network_info(h["addr"] for t in tr for h in t["hops"] if h["addr"])
    for t in tr:
        T.annotate(t, mapper)
    for t in tr:
        T.redact(t)
    with open(os.path.join(a.out, "traces.jsonl"), "w") as f:
        for t in tr:
            f.write(json.dumps(t) + "\n")
    names = {k: j["targets"] for k, j in sel.items()}
    TITLE = {"r": "Regional matrix: probes in UZ, KG, TJ, KZ to the region and beyond", "d": "Downstream sweep: one probe in each direct-customer network of AS9002",
             "k": "Every connected probe in Kazakhstan and Ukraine to 23 US targets", "v": "Reverse direction: probes in the US, Europe and Asia to RETN-dependent networks"}
    md = []
    med = lambda L: f"{statistics.median([t['final_rtt'] for t in L if t['final_rtt'] is not None]):.0f}" if any(t["final_rtt"] is not None for t in L) else "n/a"
    for k in sel:
        g = [t for t in tr if t["job"] == k]
        md += [f"# {TITLE[k]}", "", f"{len({t['probe_id'] for t in g})} probes answered of {len(sel[k]['probes'])}; {len(g)} traces; {len(sel[k]['targets'])} targets.", "",
               "## By probe country", "", "| Country | Probes | Traces | Cross AS9002 | Russian-registered network on path | Reached |", "|---|---:|---:|---:|---:|---:|"]
        bycc = collections.defaultdict(list)
        for t in g:
            bycc[t["cc"]].append(t)
        for cc, s in sorted(bycc.items(), key=lambda kv: -sum(t["crosses_9002"] for t in kv[1]) / len(kv[1])):
            md.append(f"| {cc} | {len({t['probe_id'] for t in s})} | {len(s)} | {sum(t['crosses_9002'] for t in s)} ({100.0 * sum(t['crosses_9002'] for t in s) / len(s):.0f}%) | {sum(bool(t['russian_carriers']) for t in s)} ({100.0 * sum(bool(t['russian_carriers']) for t in s) / len(s):.0f}%) | {sum(t['dest_reached'] for t in s)} |")
        md += ["", "## By target", "", "| Target | Traces | Cross AS9002 | Russian-registered network on path | Median RTT (ms) | Countries crossing |", "|---|---:|---:|---:|---:|---|"]
        for t0, nm in names[k].items():
            s = [t for t in g if t["tname"] == t0]
            if not s:
                continue
            cr = [t for t in s if t["crosses_9002"]]
            nmv = nm if isinstance(nm, str) else str(nm)
            md.append(f"| {nmv} ({t0}) | {len(s)} | {len(cr)} ({100.0 * len(cr) / len(s):.0f}%) | {sum(bool(t['russian_carriers']) for t in s)} | {med(s)} | {', '.join(f'{c} {n}' for c, n in collections.Counter(t['cc'] for t in cr).most_common(4))} |")
        byn = collections.defaultdict(list)
        for t in g:
            byn[(t["cc"], t["src_asn"])].append(t)
        top = sorted(byn.items(), key=lambda kv: (-sum(t["crosses_9002"] for t in kv[1]) / len(kv[1]), -len(kv[1])))[:40]
        md += ["", "## Source networks most dependent on AS9002 (top 40)", "", "| Country | Network | Probes | Traces | Cross AS9002 | First carrier | After AS9002 |", "|---|---|---:|---:|---:|---|---|"]
        for (cc, asn), s in top:
            cr = [t for t in s if t["crosses_9002"]]
            nm = mapper.asn_name(asn) if asn else "unknown"
            fc = collections.Counter(t["first_carrier"] for t in s).most_common(1)[0][0]
            nx = ", ".join(f"{a} {b}" for a, b in collections.Counter(t["next_after_9002"] for t in cr).most_common(2))
            md.append(f"| {cc} | AS{asn} {nm[:34]} | {len({t['probe_id'] for t in s})} | {len(s)} | {len(cr)} ({100.0 * len(cr) / len(s):.0f}%) | {fc} | {nx} |")
        md.append("")
    open(os.path.join(a.out, "summary.md"), "w", encoding="utf-8").write("\n".join(md) + "\n")
    print("\n".join(md[:70]))


if __name__ == "__main__":
    main()
