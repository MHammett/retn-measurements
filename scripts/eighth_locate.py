#!/usr/bin/env python3
"""Eighth pass: locate the Russian handoff hops by round-trip time from probes in many countries.

plan:    choose connected public probes per country (anchors first), write plan.json, print the credit total.
create:  needs RIPE_ATLAS_KEY (or ATLAS_API_KEY) and --confirm-credits equal to the plan total; one ping measurement per
         target address, one-off, public, tag retn-locate. Ping one-off costs 6 credits a result (3 packets, 48 bytes).
collect: download results, write summary (minimum RTT per target per probe country) and the raw JSON.
Usage: python3 -I eighth_locate.py plan|create|collect --out ../data/2026-11-29/eighth/locate [--confirm-credits N]
"""
import argparse, collections, json, os, sys, time, urllib.request, urllib.error

import sys as _s, os as _o
_s.path.insert(0, _o.path.dirname(_o.path.abspath(__file__)))
from eighth_scrub_probe_ips import clean
API = "https://atlas.ripe.net/api/v2"
UA = "research-baseline/1.0"
WANT = {"RU": 8, "FI": 3, "LV": 3, "EE": 2, "LT": 2, "SE": 2, "DE": 4, "PL": 3, "UA": 3, "KZ": 4, "UZ": 2, "GE": 2, "AM": 2, "TR": 2,
        "HK": 2, "JP": 2, "NL": 2, "GB": 2, "US": 6, "CN": 2}
PER_RESULT = 6   # one-off ping, default 3 packets of 48 bytes: 3 credits x 2


def http(url, key=None, data=None):
    h = {"User-Agent": UA, "Accept": "application/json"}
    if key:
        h["Authorization"] = f"Key {key}"
    if data is not None:
        h["Content-Type"] = "application/json"
        data = json.dumps(data).encode()
    req = urllib.request.Request(url, data=data, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        if e.code in (403, 429):
            sys.exit(f"STOP: HTTP {e.code} from {url}; not retrying")
        raise


def targets(data_dir):
    t = json.load(open(os.path.join(data_dir, "eighth", "handoff_hops.json")))
    return [x["addr"] for x in t]


def pick(cc, n, v6=False):
    q = f"{API}/probes/?country_code={cc}&status=1&is_public=true&page_size=100" + ("&tags=system-ipv6-works" if v6 else "")
    r = http(q)["results"]
    r.sort(key=lambda p: (not p.get("is_anchor"), p["id"]))
    return [p["id"] for p in r[:n]]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["plan", "create", "collect"])
    ap.add_argument("--out", required=True)
    ap.add_argument("--data", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "2026-11-29"))
    ap.add_argument("--confirm-credits", type=int, default=0)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    pf = os.path.join(a.out, "plan.json")
    if a.mode == "plan":
        v4, v6 = {}, {}
        for cc, n in WANT.items():
            v4[cc] = pick(cc, n); v6[cc] = pick(cc, n, True)
            time.sleep(0.5)
        tg = targets(a.data)
        n4 = sum(len(x) for x in v4.values()); n6 = sum(len(x) for x in v6.values())
        total = sum((n6 if ":" in t else n4) * PER_RESULT for t in tg)
        json.dump({"targets": tg, "probes_v4": v4, "probes_v6": v6, "total_credits": total, "per_result": PER_RESULT}, open(pf, "w"), indent=1)
        print(f"targets {len(tg)} (v4 {sum(':' not in t for t in tg)}, v6 {sum(':' in t for t in tg)}); probes v4 {n4}, v6 {n6}; total credits {total}")
        return
    plan = json.load(open(pf))
    if a.mode == "create":
        key = os.environ.get("RIPE_ATLAS_KEY") or os.environ.get("ATLAS_API_KEY")
        if not key:
            sys.exit("no key in RIPE_ATLAS_KEY or ATLAS_API_KEY; nothing created")
        if a.confirm_credits != plan["total_credits"]:
            sys.exit(f"Refusing: --confirm-credits must equal {plan['total_credits']}")
        bal = http(f"{API}/credits/", key)["current_balance"]
        print("balance", bal)
        if bal < plan["total_credits"]:
            sys.exit("balance below the estimate; nothing created")
        made = []
        for t in plan["targets"]:
            v6 = ":" in t
            ids = [i for x in (plan["probes_v6"] if v6 else plan["probes_v4"]).values() for i in x]
            body = {"definitions": [{"type": "ping", "af": 6 if v6 else 4, "target": t, "description": f"retn-locate {t}", "tags": ["retn-locate"],
                                     "packets": 3, "size": 48}],
                    "probes": [{"requested": len(ids), "type": "probes", "value": ",".join(map(str, ids))}], "is_oneoff": True}
            r = http(f"{API}/measurements/", key, body)
            made.append({"target": t, "msm_ids": r["measurements"], "probes": len(ids)})
            json.dump(made, open(os.path.join(a.out, "measurements.json"), "w"), indent=1)
            time.sleep(1)
        print(len(made), "measurements created")
        return
    made = json.load(open(os.path.join(a.out, "measurements.json")))
    os.makedirs(os.path.join(a.out, "raw"), exist_ok=True)
    pcc = {}
    for ver in ("probes_v4", "probes_v6"):
        for cc, ids in plan[ver].items():
            for i in ids:
                pcc[i] = cc
    rows = []
    for m in made:
        for mid in m["msm_ids"]:
            res = http(f"{API}/measurements/{mid}/results/?format=json")
            json.dump(clean(res), open(os.path.join(a.out, "raw", f"{mid}.json"), "w"))
            best = collections.defaultdict(lambda: None)
            for r in res:
                rt = [x["rtt"] for x in r.get("result", []) if isinstance(x, dict) and "rtt" in x]
                if rt:
                    cc = pcc.get(r["prb_id"], "?")
                    best[cc] = min(rt) if best[cc] is None else min(best[cc], min(rt))
            rows.append((m["target"], len(res), dict(best)))
            time.sleep(0.4)
    out = ["| Target | Results | Minimum RTT (ms) by probe country, lowest first |", "|---|---:|---|"]
    for t, n, b in rows:
        out.append(f"| {t} | {n} | " + ", ".join(f"{k} {v:.0f}" for k, v in sorted(b.items(), key=lambda kv: kv[1])[:8]) + " |")
    open(os.path.join(a.out, "summary.md"), "w").write("\n".join(out) + "\n")
    print("\n".join(out))


if __name__ == "__main__":
    main()
