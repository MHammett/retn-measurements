#!/usr/bin/env python3
"""Eighth pass: noise check. Repeat a fixed subset of the November 29 custom measurements at other times, to learn how much
the headline numbers move between runs of the same probes and targets (so a change after January 1 can be judged).

Subset: set a, 15 Ukrainian probes (8 that crossed AS9002 at least once on November 29, 7 that did not) to the 8 IPv4 targets
(3 US anchors, 5 hostnames resolved on the probe); set b, 6 US probes (3 anchors, 3 ordinary) to the 13 IPv4 targets whose
addresses are not redacted. Cost per round: (15*8 + 6*13) * 60 = 11,880 credits.
Usage: python3 -I eighth_noise.py plan|create|collect|compare --out DIR [--round NAME] [--start-time UNIX] [--confirm-credits N]
"""
import argparse, collections, json, os, sys, time, urllib.request, urllib.error
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import traces as T
from eighth_scrub_probe_ips import clean
from hopmap import HopMapper

API = "https://atlas.ripe.net/api/v2"
UA = "research-baseline/1.0"
BASE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "2026-11-29", "atlas-custom")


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
            sys.exit(f"STOP: HTTP {e.code} from {url}")
        sys.exit(f"HTTP {e.code} from {url}: {e.read()[:300]!r}")


def build():
    plan = json.load(open(os.path.join(BASE, "plan.json")))
    tr = [json.loads(l) for l in open(os.path.join(BASE, "traces.jsonl"), encoding="utf-8")]
    setc = {str(p["id"]) for p in plan["probe_sets"]["c"]}
    cross = collections.Counter(); seen = set()
    for t in tr:
        if t["set"].endswith("-a") and t["probe_id"] not in setc and t["af"] == 4:
            seen.add(t["probe_id"]); cross[t["probe_id"]] += int(t["crosses_9002"])
    prone = sorted((p for p in seen if cross[p] and p.isdigit()), key=int)[:8]
    quiet = sorted((p for p in seen if not cross[p] and p.isdigit()), key=int)
    quiet = quiet[:: max(1, len(quiet) // 7)][:7]
    a_probes = [int(p) for p in prone + quiet]
    a_targets = [t for t in plan["target_sets"]["a"] if 4 in t["af"]]
    pb = plan["probe_sets"]["b"]
    anchors = [p["id"] for p in pb if p["anchor"] and p["v4"]][:3]
    ordinary = [p["id"] for p in pb if not p["anchor"] and p["v4"]]
    ordinary = ordinary[:: max(1, len(ordinary) // 3)][:3]
    b_probes = anchors + ordinary
    b_targets = [t for t in plan["target_sets"]["b"] if 4 in t["af"] and not str(t["target"]).startswith("redacted")]
    return {"a": {"probes": a_probes, "targets": a_targets, "prone": [int(x) for x in prone]},
            "b": {"probes": b_probes, "targets": b_targets},
            "credits": (len(a_probes) * len(a_targets) + len(b_probes) * len(b_targets)) * 60}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["plan", "create", "collect", "compare"])
    ap.add_argument("--out", required=True)
    ap.add_argument("--round", default="n1")
    ap.add_argument("--start-time", type=int, default=0)
    ap.add_argument("--confirm-credits", type=int, default=0)
    ap.add_argument("--cache", default=os.path.expanduser("~/.cache/retn-baseline"))
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    pf = os.path.join(a.out, "plan.json")
    if a.mode == "plan":
        p = build(); json.dump(p, open(pf, "w"), indent=1, default=str)
        print("a probes", len(p["a"]["probes"]), "targets", len(p["a"]["targets"]), "| b probes", len(p["b"]["probes"]), "targets", len(p["b"]["targets"]), "| credits per round", p["credits"])
        return
    p = json.load(open(pf))
    mp = os.path.join(a.out, f"measurements_{a.round}.json")
    if a.mode == "create":
        key = os.environ.get("RIPE_ATLAS_KEY") or os.environ.get("ATLAS_API_KEY")
        if not key:
            sys.exit("no key; nothing created")
        if a.confirm_credits != p["credits"]:
            sys.exit(f"Refusing: --confirm-credits must equal {p['credits']}")
        made = []
        for k in "ab":
            ids = p[k]["probes"]
            for t in p[k]["targets"]:
                d = {"type": "traceroute", "af": 4, "target": t["target"], "protocol": "ICMP", "resolve_on_probe": bool(t.get("resolve")),
                     "description": f"retn-noise {a.round} {k} {t['label']}", "tags": ["retn-noise", f"noise-{a.round}", f"set-{k}"]}
                body = {"definitions": [d], "probes": [{"requested": len(ids), "type": "probes", "value": ",".join(map(str, ids))}], "is_oneoff": True}
                if a.start_time:
                    body["start_time"] = a.start_time
                r = http(f"{API}/measurements/", key, body)
                made.append({"set": k, "label": t["label"], "target": t["target"], "msm_ids": r["measurements"]})
                json.dump(made, open(mp, "w"), indent=1); time.sleep(1)
        print(len(made), "measurements recorded for", a.round)
        return
    if a.mode == "collect":
        made = json.load(open(mp))
        mapper = HopMapper(a.cache, workers=1)
        mapper.load_carrier_prefixes(); mapper.load_ix_prefixes(); mapper.load_as2org()
        base = {}
        for l in open(os.path.join(BASE, "traces.jsonl"), encoding="utf-8"):
            t = json.loads(l)
            base[(t["set"][-1], t["probe_id"], t["label"] if "label" in t else t["target"])] = t
        tr = []
        pm = {}
        srcinfo = {}
        for t in base.values():
            srcinfo[(t["set"][-1], int(t["probe_id"]) if str(t["probe_id"]).isdigit() else t["probe_id"])] = (t["src_asn"], t["src_country"], t["probe_kind"])
        for k in "ab":
            for i in p[k]["probes"]:
                asn, cc_, kind = srcinfo.get((k, i), (None, "UA" if k == "a" else "US", "probe"))
                pm[i] = {"kind": kind, "asn_v4": asn, "asn_v6": asn, "country": cc_}
        for m in made:
            for mid in m["msm_ids"]:
                res = http(f"{API}/measurements/{mid}/results/?format=json")
                json.dump(clean(res), open(os.path.join(a.out, f"raw_{a.round}_{mid}.json"), "w"))
                for r in res:
                    t = T.normalize_atlas(r, pm, f"noise-{a.round}-{m['set']}", None)
                    t["label"] = m["label"]; tr.append(t)
        mapper.prefetch_network_info(h["addr"] for t in tr for h in t["hops"] if h["addr"])
        for t in tr:
            T.annotate(t, mapper)
        for t in tr:
            T.redact(t)
        with open(os.path.join(a.out, f"traces_{a.round}.jsonl"), "w") as f:
            for t in tr:
                f.write(json.dumps(t) + "\n")
        print(len(tr), "traces for", a.round)
        return
    # compare: November 29 against each collected round, same probe and same target
    base = {}
    for l in open(os.path.join(BASE, "traces.jsonl"), encoding="utf-8"):
        t = json.loads(l)
        if t["af"] == 4:
            base[(t["set"][-1], t["probe_id"], t.get("label"))] = t
    rounds = {}
    for fn in sorted(os.listdir(a.out)):
        if fn.startswith("traces_") and fn.endswith(".jsonl"):
            rounds[fn[7:-6]] = [json.loads(l) for l in open(os.path.join(a.out, fn), encoding="utf-8")]
    md = ["# Noise check: the same probes and targets at other times", "",
          "Baseline = the November 29, 2026 custom run (20:30 UTC). For each repeat, the traces are matched by probe and target.", "",
          "| Round | Set | Matched pairs | Crossing AS9002: baseline / repeat | Pairs where crossing differs | First carrier differs | Reached differs | Median RTT change (ms) |", "|---|---|---:|---|---:|---:|---:|---:|"]
    for name, tr in rounds.items():
        for k in "ab":
            pairs = []
            for t in tr:
                if t["set"][-1] != k:
                    continue
                b = base.get((k, t["probe_id"], t["label"]))
                if b:
                    pairs.append((b, t))
            if not pairs:
                continue
            cb = sum(b["crosses_9002"] for b, t in pairs); cr = sum(t["crosses_9002"] for b, t in pairs)
            dc = sum(b["crosses_9002"] != t["crosses_9002"] for b, t in pairs)
            df = sum(b["first_carrier"] != t["first_carrier"] for b, t in pairs)
            dr = sum(b["dest_reached"] != t["dest_reached"] for b, t in pairs)
            dd = [t["final_rtt"] - b["final_rtt"] for b, t in pairs if t["final_rtt"] is not None and b["final_rtt"] is not None]
            import statistics
            md.append(f"| {name} | {k} | {len(pairs)} | {cb} ({100.0*cb/len(pairs):.0f}%) / {cr} ({100.0*cr/len(pairs):.0f}%) | {dc} ({100.0*dc/len(pairs):.0f}%) | {df} ({100.0*df/len(pairs):.0f}%) | {dr} | {statistics.median(dd):+.1f} |" if dd else f"| {name} | {k} | {len(pairs)} | {cb} / {cr} | {dc} | {df} | {dr} | n/a |")
    open(os.path.join(a.out, "noise_summary.md"), "w", encoding="utf-8").write("\n".join(md) + "\n")
    print("\n".join(md))


if __name__ == "__main__":
    main()
