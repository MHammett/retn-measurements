#!/usr/bin/env python3
"""Eighth pass, round 2: four RIPE Atlas follow-up jobs. plan, create, collect, with a credit check before any spend.

Jobs
  R  ping 10 RETN-named Russian router addresses (CAIDA router names, Feb 2024) from the 58 locate probes (gap 4.1 sites).
  H  traceroute the unplaced handoff hops from probes in Russia, Kazakhstan, Finland, the Baltics, Central Asia and Europe.
  U  traceroute from many ordinary US probes (one per network) to the largest national network of KZ, UZ, KG, TJ, AM, GE, AZ.
  L  ping the 10 handoff addresses again (the locate set), used for the January 2 and 15, 2027 repeats.
Costs (RIPE Atlas docs, one-off): ping 6 credits a result, traceroute 60.
Usage: python3 -I eighth_jobs.py plan|create|collect --jobs RHU --out DIR [--confirm-credits N] [--start-time UNIX] [--tag T]
"""
import argparse, collections, json, os, statistics, sys, time, urllib.request, urllib.error, bz2
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import traces as T
from eighth_scrub_probe_ips import clean
from hopmap import HopMapper

API = "https://atlas.ripe.net/api/v2"
UA = "research-baseline/1.0"
HERE = os.path.dirname(os.path.abspath(__file__))
EIGHTH = os.path.join(HERE, "..", "data", "2026-11-29", "eighth")
COST = {"ping": 6, "traceroute": 60}
RETN_RU = ["87.245.232.53", "87.245.234.197", "87.245.238.32", "87.245.232.238", "87.245.234.79", "46.46.128.66", "46.46.128.113",
           "185.22.182.25", "87.245.228.242", "87.245.244.16"]   # Chelyabinsk x2, Saratov x2, Moscow x3, St Petersburg x2, Nizhny Novgorod
HOPS_V4 = ["178.210.33.195", "178.210.33.239", "195.16.47.147"]
HOPS_V6 = ["2a01:620:1:2291::2", "2a01:620:1:9035::2"]
US_TARGET_ASNS = {9198: "Kazakhtelecom KZ", 41798: "Transtelecom KZ", 28910: "Uzbektelekom UZ", 8449: "ElCat KG", 51346: "Tojiktelecom TJ",
                  12297: "Telecom Armenia AM", 35805: "Silknet GE", 29049: "Delta Telecom AZ"}
H_COUNTRIES = ["RU", "KZ", "FI", "LV", "EE", "UZ", "UA", "DE", "GE", "AM", "TR"]
US_PROBES = 140


def http(url, key=None, data=None):
    h = {"User-Agent": UA, "Accept": "application/json"}
    if key:
        h["Authorization"] = f"Key {key}"
    if data is not None:
        h["Content-Type"] = "application/json"; data = json.dumps(data).encode()
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=h), timeout=90) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        if e.code in (403, 429):
            sys.exit(f"STOP: HTTP {e.code} from {url}; not retrying")
        sys.exit(f"HTTP {e.code} from {url}: {e.read()[:400]!r}")


def first_addr(asn):
    j = http(f"https://stat.ripe.net/data/announced-prefixes/data.json?resource=AS{asn}&min_peers_seeing=10")["data"]["prefixes"]
    v4 = [p["prefix"] for p in j if ":" not in p["prefix"]]
    v4.sort(key=lambda p: (int(p.split("/")[1]), p))
    return v4[0].split("/")[0].rsplit(".", 1)[0] + "." + str(int(v4[0].split("/")[0].rsplit(".", 1)[1]) + 1)


def us_probes():
    out, url = [], f"{API}/probes/?country_code=US&status=1&is_public=true&page_size=500&fields=id,asn_v4,is_anchor,geometry"
    while url and len(out) < 4000:
        j = http(url)
        out += j["results"]; url = j.get("next")
    best = {}
    for p in out:
        if p.get("asn_v4") and p["asn_v4"] not in best:
            best[p["asn_v4"]] = p
    ps = sorted(best.values(), key=lambda p: p["id"])
    step = max(1, len(ps) // US_PROBES)
    return [p["id"] for p in ps[::step][:US_PROBES]]


def build_plan():
    lp = json.load(open(os.path.join(EIGHTH, "locate", "plan.json")))
    allv4 = [i for v in lp["probes_v4"].values() for i in v]
    jobs = {"R": {"type": "ping", "targets": RETN_RU, "probes": {t: allv4 for t in RETN_RU}},
            "L": {"type": "ping", "targets": lp["targets"], "probes": {t: ([i for v in lp["probes_v6"].values() for i in v] if ":" in t else allv4) for t in lp["targets"]}}}
    hp4 = [i for c in H_COUNTRIES for i in lp["probes_v4"].get(c, [])]
    hp6 = [i for c in H_COUNTRIES for i in lp["probes_v6"].get(c, [])]
    jobs["H"] = {"type": "traceroute", "targets": HOPS_V4 + HOPS_V6, "probes": {t: (hp6 if ":" in t else hp4) for t in HOPS_V4 + HOPS_V6}}
    ut = {}
    for asn, name in US_TARGET_ASNS.items():
        ut[first_addr(asn)] = f"AS{asn} {name}"
        time.sleep(0.5)
    up = us_probes()
    jobs["U"] = {"type": "traceroute", "targets": list(ut), "target_names": ut, "probes": {t: up for t in ut}}
    for j in jobs.values():
        j["credits"] = sum(len(p) for p in j["probes"].values()) * COST[j["type"]]
    return jobs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["plan", "create", "collect"])
    ap.add_argument("--jobs", default="RHU")
    ap.add_argument("--out", required=True)
    ap.add_argument("--confirm-credits", type=int, default=0)
    ap.add_argument("--start-time", type=int, default=0)
    ap.add_argument("--tag", default="retn-round2")
    ap.add_argument("--cache", default=os.path.expanduser("~/.cache/retn-baseline"))
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    pf = os.path.join(a.out, "plan.json")
    if a.mode == "plan":
        jobs = build_plan()
        json.dump(jobs, open(pf, "w"), indent=1)
        for k, j in jobs.items():
            print(k, j["type"], len(j["targets"]), "targets,", sum(len(p) for p in j["probes"].values()), "results,", j["credits"], "credits")
        print("selected total", sum(jobs[k]["credits"] for k in a.jobs))
        return
    jobs = json.load(open(pf))
    total = sum(jobs[k]["credits"] for k in a.jobs)
    if a.mode == "create":
        key = os.environ.get("RIPE_ATLAS_KEY") or os.environ.get("ATLAS_API_KEY")
        if not key:
            sys.exit("no key; nothing created")
        if a.confirm_credits != total:
            sys.exit(f"Refusing: --confirm-credits must equal {total}")
        bal = http(f"{API}/credits/", key)["current_balance"]
        print("balance", bal, "spend", total)
        if bal < total:
            sys.exit("balance below estimate; nothing created")
        made = []
        mp = os.path.join(a.out, "measurements.json")
        if os.path.exists(mp):
            made = json.load(open(mp))
        for k in a.jobs:
            j = jobs[k]
            for t in j["targets"]:
                ids = j["probes"][t]
                d = {"type": j["type"], "af": 6 if ":" in t else 4, "target": t, "description": f"{a.tag} {k} {t}", "tags": [a.tag, f"job-{k.lower()}"]}
                if j["type"] == "ping":
                    d.update({"packets": 3, "size": 48})
                else:
                    d.update({"protocol": "ICMP"})
                body = {"definitions": [d], "probes": [{"requested": len(ids), "type": "probes", "value": ",".join(map(str, ids))}], "is_oneoff": True}
                if a.start_time:
                    body["start_time"] = a.start_time
                r = http(f"{API}/measurements/", key, body)
                made.append({"job": k, "target": t, "msm_ids": r["measurements"], "probes": len(ids)})
                json.dump(made, open(mp, "w"), indent=1)
                time.sleep(1)
        print(len([m for m in made if m["job"] in a.jobs]), "measurements recorded")
        return
    # collect
    made = [m for m in json.load(open(os.path.join(a.out, "measurements.json"))) if m["job"] in a.jobs]
    os.makedirs(os.path.join(a.out, "raw"), exist_ok=True)
    lp = json.load(open(os.path.join(EIGHTH, "locate", "plan.json")))
    pcc = {i: cc for v in ("probes_v4", "probes_v6") for cc, ids in lp[v].items() for i in ids}
    md, geo = [], {}
    mapper = HopMapper(a.cache, workers=1)
    mapper.load_carrier_prefixes(); mapper.load_ix_prefixes(); mapper.load_as2org()
    traces = []
    by = collections.defaultdict(list)
    for m in made:
        for mid in m["msm_ids"]:
            res = http(f"{API}/measurements/{mid}/results/?format=json")
            json.dump(clean(res), open(os.path.join(a.out, "raw", f"{mid}.json"), "w"))
            by[m["job"]].append((m, res))
            time.sleep(0.4)
    def probe_geo(i):
        if i not in geo:
            j = http(f"{API}/probes/{i}/")
            g = (j.get("geometry") or {}).get("coordinates") or [None, None]
            geo[i] = (g[1], g[0], j.get("country_code"), j.get("asn_v4"))
        return geo[i]
    for k in ("R", "L"):
        if k not in by:
            continue
        md += [f"## Job {k}: ping, nearest probes", "", "| Target | Answered | Nearest probes (RTT ms, country, lat, lon) |", "|---|---:|---|"]
        for m, res in by[k]:
            best = []
            for r in res:
                rt = [x["rtt"] for x in r.get("result", []) if isinstance(x, dict) and "rtt" in x]
                if rt:
                    best.append((min(rt), r["prb_id"]))
            best.sort()
            near = ", ".join("%.1f %s %.2f,%.2f" % ((rt,) + probe_geo(pid)[2:3] + probe_geo(pid)[:2]) for rt, pid in best[:3])
            md.append(f"| {m['target']} | {len(best)} of {len(res)} | {near} |")
        md.append("")
    allres = [(k, m, r) for k in ("H", "U") for m, res in by.get(k, []) for r in res]
    if allres:
        pm = {}
        for k, m, r in allres:
            g = probe_geo(r["prb_id"])
            pm[r["prb_id"]] = {"kind": "probe", "asn_v4": g[3], "asn_v6": g[3], "country": g[2]}
        tr = []
        for k, m, r in allres:
            t = T.normalize_atlas(r, pm, f"round2-{k}", None)
            t["job"] = k
            tr.append(t)
        mapper.prefetch_network_info(h["addr"] for t in tr for h in t["hops"] if h["addr"])
        for t in tr:
            T.annotate(t, mapper)
        for t in tr:
            T.redact(t)
        with open(os.path.join(a.out, "traces.jsonl"), "w") as f:
            for t in tr:
                f.write(json.dumps(t) + "\n")
        names = {t: n for j in (jobs["U"],) for t, n in j.get("target_names", {}).items()}
        md += ["## Job H: traceroutes to the unplaced handoff hops (last mapped hops before the target)", ""]
        for tgt in HOPS_V4 + HOPS_V6:
            g = [t for t in tr if t["job"] == "H" and t["target_ip"] == tgt or (t["job"] == "H" and t["target"] == tgt)]
            reached = [t for t in g if t["dest_reached"]]
            pen = collections.Counter()
            for t in reached:
                hs = [h for h in t["hops"] if h["addr"] and h["addr"] != tgt]
                if hs:
                    h = hs[-1]
                    rt = statistics.median(h["rtts"]) if h["rtts"] else None
                    pen[(h["addr"], h["label"], h["cc"])] += 1
            md.append(f"- {tgt}: {len(reached)} of {len(g)} traces reached it. Last hop before it (address, network, country, traces): " + ("; ".join(f"{k[0]} {k[1]} {k[2]} x{v}" for k, v in pen.most_common(4)) or "none"))
            ru_src = collections.Counter(t["src_country"] for t in reached)
        md += ["", "## Job U: US ordinary probes to national networks of Central Asia and the Caucasus", "",
               "| Target | Traces | Reached | Cross AS9002 | Russian-registered network on path | Median RTT (ms) |", "|---|---:|---:|---:|---:|---:|"]
        hand = collections.Counter()
        for tgt, nm in names.items():
            g = [t for t in tr if t["job"] == "U" and t["target"] == tgt]
            s = T.summarize(g)
            rtt = f"{s['median_rtt_ms']:.0f}" if s["median_rtt_ms"] is not None else "n/a"
            md.append(f"| {nm} ({tgt}) | {s['traces']} | {s['completed']} | {s['cross_9002']} | {s['russian_any']} | {rtt} |")
            for t in g:
                hs = t["hops"]
                i = next((i for i, h in enumerate(hs) if h.get("ru") and h.get("asn") != t.get("src_asn")), None)
                if i is None:
                    continue
                before = next((h["label"] for h in reversed(hs[:i]) if h.get("kind") in ("carrier", "asn") and h.get("asn") != hs[i]["asn"]), "none mapped")
                ix = next((h["label"] for h in hs[max(0, i - 3): i + 1] if h.get("kind") == "ix"), "no exchange LAN visible")
                hand[(nm, t["af"], before, hs[i]["label"], ix)] += 1
        md += ["", "First Russian-registered network on path (network before, Russian network, exchange LAN), by target:", "", "| Target | Network before | Russian-registered network | Exchange LAN | Traces |", "|---|---|---|---|---:|"]
        for (nm, af, b, ru, ix), n in sorted(hand.items(), key=lambda kv: (kv[0][0], -kv[1])):
            md.append(f"| {nm} | {b} | {ru} | {ix} | {n} |")
    open(os.path.join(a.out, "summary.md"), "w", encoding="utf-8").write("\n".join(md) + "\n")
    print("\n".join(md))


if __name__ == "__main__":
    main()
