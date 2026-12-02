#!/usr/bin/env python3
"""RIPE Atlas custom (credit-spending) one-off traceroutes: plan, estimate, and only then create.

Modes
  plan      (default; no key needed) choose probes and targets, write plan.json, print the credit estimate.
  create    needs ATLAS_API_KEY and --confirm-credits N, where N equals the plan's estimated total; checks the credit
            balance first and refuses if it is lower. Mike must approve the total before this is ever run.
  collect   (no key needed, measurements are public) download results of created measurements.

Cost model (RIPE Atlas docs, "Credits", read 2026-11-29): traceroute unit cost = 10 * N * (int(S/1500) + 1), default
N=3 packets and S=40 bytes, so 30 credits per result; one-off results cost twice a periodic result's, so 60 per result.
Credits are charged per delivered result in batches every 4 to 6 hours, so the final bill follows results delivered, not requested.

Probe sets
  a  every connected non-anchor probe in Ukraine (IPv6 only from probes with a working IPv6 tag)
  b  US sample: 50 non-anchor probes (evenly spaced by longitude among connected, v4-working probes) + 10 anchors
  c  probes in occupied Crimea, Donetsk and Luhansk, chosen by coordinates (rough boxes) OR by the occupied-network ASNs in carriers.json
Probes are stored by id so a later run can reuse the same list.
"""
import argparse, json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import CARRIERS, Blocked, get_json, http, log, save_json
from hopmap import HopMapper, RIPESTAT
from atlas_mesh import OCCUPIED_BOXES, occupied_region
import globalping_run as G
import traces as T

API = "https://atlas.ripe.net/api/v2"
COST_ONEOFF_TRACEROUTE = 60
COST_PERIODIC_TRACEROUTE = 30


def probes(country):
    out, url = [], f"{API}/probes/?country_code={country}&status=1&page_size=500&fields=id,asn_v4,asn_v6,is_anchor,geometry,tags"
    while url:
        j = get_json(url, min_gap=0.4)
        out += j["results"]; url = j["next"]
    res = []
    for p in out:
        g = p["geometry"]["coordinates"] if p["geometry"] else None
        res.append({"id": p["id"], "asn_v4": p["asn_v4"], "asn_v6": p["asn_v6"], "anchor": p["is_anchor"],
                    "lat": round(g[1], 1) if g else None, "lon": round(g[0], 1) if g else None,
                    "v6": any(t["slug"] == "system-ipv6-works" for t in p["tags"]),
                    "v4": any(t["slug"] == "system-ipv4-works" for t in p["tags"])})
    return res


def evenly(lst, n):
    if len(lst) <= n:
        return list(lst)
    step = len(lst) / n
    return [lst[int(i * step)] for i in range(n)]


def v6_target(asn, mapper):
    url = f"{RIPESTAT}/announced-prefixes/data.json?resource=AS{asn}&min_peers_seeing=5"
    j = mapper.cache.get(url, lambda: get_json(url, min_gap=0.3), max_age=6 * 3600)
    v6 = [p["prefix"] for p in j["data"]["prefixes"] if ":" in p["prefix"]]
    if not v6:
        return None
    import ipaddress
    return str(ipaddress.ip_network(sorted(v6)[0]).network_address + 1)


def build(mapper):
    ua = probes("UA"); us = probes("US")
    a = [p for p in ua if not p["anchor"]]
    us_non = sorted([p for p in us if not p["anchor"] and p["v4"] and p["lon"] is not None], key=lambda p: (p["lon"], p["id"]))
    us_anc = sorted([p for p in us if p["anchor"] and p["lon"] is not None], key=lambda p: (p["lon"], p["id"]))
    b = evenly(us_non, 50) + evenly(us_anc, 10)
    c = []
    occ = set(CARRIERS["occupied_asns"]["asns"])
    for p in ua:
        if p["lat"] is None:
            continue
        reg = occupied_region(p["lat"], p["lon"])
        by_asn = p["asn_v4"] in occ or p["asn_v6"] in occ
        if reg or by_asn:
            c.append({**p, "region_by_box": reg, "occupied_asn": by_asn})
    anchors = G.us_anchor_targets()
    t_ua = []
    full = {x["name"]: x for x in [a_ for a_ in []]}
    # content/anchor targets (set a and c)
    for a_ in anchors:
        t_ua.append({"label": a_["name"], "target": a_["target"], "resolve": False, "af": [4]})
    for h in G.HOSTNAMES:
        t_ua.append({"label": h, "target": h, "resolve": True, "af": [4, 6]})
    t_us = []
    for asn in CARRIERS["majority_retn_ua"]["asns"]:
        ip = G.first_prefix_addr(asn, mapper)
        if ip:
            v6 = v6_target(asn, mapper)
            t_us.append({"label": f"AS{asn}", "asn": asn, "target": ip, "resolve": False, "af": [4] + ([6] if v6 else []), "target6": v6})
    for asn, label in ((9198, "Kazakhtelecom AS9198"), (8193, "Uztelecom AS8193"), (44877, "RETN Kazakhstan AS44877")):
        ip = G.first_prefix_addr(asn, mapper)
        if ip:
            v6 = v6_target(asn, mapper)
            t_us.append({"label": label, "asn": asn, "target": ip, "resolve": False, "af": [4] + ([6] if v6 else []), "target6": v6})
    return {"a": a, "b": b, "c": c}, {"a": t_ua, "b": t_us, "c": t_ua}


def redact_targets(tsets):
    for ts in tsets.values():
        for t in ts:
            if t.get("asn") in T.INDIVIDUAL:
                t["target"] = f"redacted-AS{t['asn']}"; t["target6"] = f"redacted-AS{t['asn']}" if t.get("target6") else None


def estimate(psets, tsets):
    rows, total = [], 0
    for k in "abc":
        pr = psets[k]
        n4 = sum(1 for p in pr if p["v4"] or True)
        n6 = sum(1 for p in pr if p["v6"])
        r4 = sum(n4 for t in tsets[k] if 4 in t["af"])
        r6 = sum(n6 for t in tsets[k] if 6 in t["af"])
        rows.append({"set": k, "probes": len(pr), "probes_v6": n6, "targets": len(tsets[k]), "results_v4": r4, "results_v6": r6,
                     "credits_oneoff": (r4 + r6) * COST_ONEOFF_TRACEROUTE, "credits_if_periodic_rate": (r4 + r6) * COST_PERIODIC_TRACEROUTE})
        total += rows[-1]["credits_oneoff"]
    return rows, total


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", nargs="?", default="plan", choices=["plan", "create", "collect"])
    ap.add_argument("--out", required=True)
    ap.add_argument("--cache", default=os.path.expanduser("~/.cache/retn-baseline"))
    ap.add_argument("--confirm-credits", type=int, default=0)
    ap.add_argument("--sets", default="abc")
    ap.add_argument("--start-time", type=int, default=0, help="unix time for scheduled start (only with approval)")
    ap.add_argument("--tag", default="retn-baseline")
    args = ap.parse_args()
    out = args.out + "/atlas-custom"
    os.makedirs(out, exist_ok=True)
    mapper = HopMapper(args.cache, workers=2)
    plan_path = out + "/plan.json"
    if args.mode == "plan" or not os.path.exists(plan_path):
        psets, tsets = build(mapper)
        rows, total = estimate(psets, tsets)
        redact_targets(tsets)
        save_json(plan_path, {"probe_sets": psets, "target_sets": tsets, "estimate": rows, "total_credits_oneoff": total,
                              "cost_model": "traceroute 10*N*(int(S/1500)+1)=30 per result, x2 for one-offs = 60 (Atlas docs, 2026-11-29)"}, indent=1)
        print(json.dumps(rows, indent=1)); print("TOTAL one-off credits:", total)
        if args.mode == "plan":
            return
    plan = json.load(open(plan_path))
    if args.mode == "create":
        key = os.environ.get("ATLAS_API_KEY") or os.environ.get("RIPE_ATLAS_KEY")  # RIPE_ATLAS_KEY is the name the as-cartographer scripts use
        if not key:
            sys.exit("Neither ATLAS_API_KEY nor RIPE_ATLAS_KEY is set; nothing created.")
        total = sum(r["credits_oneoff"] for r in plan["estimate"] if r["set"] in args.sets)
        if args.confirm_credits != total:
            sys.exit(f"Refusing: --confirm-credits must equal the approved total for sets {args.sets} ({total}).")
        hdr = {"Authorization": f"Key {key}"}
        bal = get_json(f"{API}/credits/", headers=hdr)
        log("credit balance:", bal.get("current_balance"))
        if bal.get("current_balance") is None or bal["current_balance"] < total:
            sys.exit(f"Balance {bal.get('current_balance')} is below the estimate {total}; nothing created.")
        made = []
        for k in args.sets:
            ids = [p["id"] for p in plan["probe_sets"][k]]
            ids6 = [p["id"] for p in plan["probe_sets"][k] if p["v6"]]
            for t in plan["target_sets"][k]:
                for af in t["af"]:
                    plist = ids if af == 4 else ids6
                    tgt = t["target"] if af == 4 else (t.get("target6") or t["target"])
                    if str(tgt).startswith("redacted-AS"):  # re-derive the address; it is not stored in the repo
                        tgt = G.first_prefix_addr(t["asn"], mapper) if af == 4 else v6_target(t["asn"], mapper)
                    if not plist:
                        continue
                    body = {"definitions": [{"type": "traceroute", "af": af, "target": tgt, "protocol": "ICMP", "resolve_on_probe": t["resolve"],
                                             "description": f"{args.tag} set {k} {t['label']} v{af}", "tags": [args.tag, f"set-{k}"]}],
                            "probes": [{"requested": len(plist), "type": "probes", "value": ",".join(map(str, plist))}], "is_oneoff": True}
                    if args.start_time:
                        body["start_time"] = args.start_time
                    st, h, raw = http(f"{API}/measurements/", headers=hdr, data=body, method="POST")
                    if st not in (200, 201):
                        log("create failed", st, raw[:300]); break
                    ms = json.loads(raw)["measurements"]
                    made.append({"set": k, "label": t["label"], "af": af, "msm_ids": ms})
                    save_json(out + "/measurements.json", made, indent=1)
                    time.sleep(1)
        return
    if args.mode == "collect":
        import copy
        made = json.load(open(out + "/measurements.json"))
        os.makedirs(out + "/raw", exist_ok=True)
        carrier_snap = mapper.load_carrier_prefixes(); ix_snap = mapper.load_ix_prefixes(); mapper.load_as2org()
        asn_of = {}
        meta = {}
        for k, plist in plan["probe_sets"].items():
            for p in plist:
                meta[(k, p["id"])] = {"kind": "anchor" if p["anchor"] else "probe", "asn_v4": p["asn_v4"], "asn_v6": p["asn_v6"],
                                      "country": "US" if k == "b" else "UA", "occupied": bool(p.get("occupied_asn") or p.get("region_by_box"))}
        for k, tl in plan["target_sets"].items():
            for t in tl:
                asn_of[(k, t["label"])] = t.get("asn")
        traces = []
        for m in made:
            for i in m["msm_ids"]:
                res = get_json(f"{API}/measurements/{i}/results/?format=json", min_gap=0.4)
                red = copy.deepcopy(res)
                for r in red:
                    for key in ("src_addr", "dst_addr", "dst_name", "from"):
                        if key in r:
                            r[key] = mapper.redact_addr(r[key])
                    for key in (("src_addr", "from") if os.environ.get("RETN_SCRUB") == "1" else ()):
                        if key in r and "prb_id" in r:
                            r[key] = f"probe-{r['prb_id']}"   # the probe's own address (a household for home probes)
                    for h in r.get("result", []):
                        for q in h.get("result", []):
                            if "from" in q:
                                q["from"] = mapper.redact_addr(q["from"])
                save_json(f"{out}/raw/{i}.json", red, gz=True)
                pm = {r["prb_id"]: meta.get((m["set"], r["prb_id"]), {}) for r in res}
                for r in res:
                    t = T.normalize_atlas(r, pm, "atlas-custom-" + m["set"], asn_of.get((m["set"], m["label"])))
                    t["label"] = m["label"]
                    t["occupied_region"] = bool(pm[r["prb_id"]].get("occupied")) if m["set"] == "c" else False
                    traces.append(t)
        mapper.prefetch_network_info(h["addr"] for t in traces for h in t["hops"] if h["addr"])
        for t in traces:
            T.annotate(t, mapper)
        unmapped = sum(1 for t in traces for h in t["hops"] if h["addr"] and h["kind"] == "unmapped" and not str(h["addr"]).startswith("redacted"))
        for t in traces:
            t["entered_target_asn"] = bool(t.get("target_asn")) and any(h["asn"] == t["target_asn"] for h in t["hops"])
            T.redact(t)
        with open(out + "/traces.jsonl", "w") as f:
            for t in traces:
                f.write(json.dumps(t) + "\n")
        ref = out + "/reference"
        save_json(f"{ref}/carrier_prefixes.json", carrier_snap, gz=True)
        save_json(f"{ref}/ix_prefixes.json", ix_snap, gz=True)
        save_json(f"{ref}/netinfo_lookups.json", {a: v for a, v in mapper.ni.items() if v.get("asn") not in T.INDIVIDUAL}, gz=True)
        log(f"{len(traces)} traces, {unmapped} unmapped public hops")

if __name__ == "__main__":
    try:
        main()
    except Blocked as e:
        log("STOPPED:", e); sys.exit(2)
