#!/usr/bin/env python3
"""Globalping traceroute and mtr runs (free API; GLOBALPING_TOKEN is used if set).

Limits (https://api.globalping.io/v1/spec.yaml, read 2026-11-29): unauthenticated 250 tests/hour and 50 probes per
measurement; authenticated 500 tests/hour and 500 probes. A "test" is one probe's run. This script reads /v1/limits
before each measurement and WAITS for the reset when the remaining allowance is too small. It never retries around a
429 or 403: a 403 or a persistent 429 stops the run (state is saved; re-run to resume).

Sets (all IPv4):
  ua-us-anchors     traceroute from Ukrainian probes to 3 US RIPE Atlas anchors
  ua-content        traceroute from Ukrainian probes to s3.us-east-1.amazonaws.com and four content hostnames,
                    resolved on the probe (resolvedAddress shows what the probe's resolver returned)
  ua-mtr            mtr from a subset of those Ukrainian probes to the same 8 targets
  us-majority-retn  traceroute from US probes to one address in each of the 14 majority-RETN Ukrainian networks
  us-central-asia   traceroute from US probes to Kazakhtelecom, Uztelecom and RETN's Kazakh prefixes

Usage: python3 -I globalping_run.py --out ../data/2026-11-29 [--sets ...] [--dry-run]
"""
import argparse, copy, gzip, ipaddress, json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import CARRIERS, Blocked, get_json, http, log, save_json
from hopmap import HopMapper, RIPESTAT
import traces as T

GP = "https://api.globalping.io/v1"
ATLAS = "https://atlas.ripe.net/api/v2"
HOSTNAMES = ["s3.us-east-1.amazonaws.com", "www.google.com", "www.facebook.com", "www.netflix.com", "www.microsoft.com"]
ANCHOR_CITIES = ["Ashburn", "New York", "Seattle", "Los Angeles", "Chicago", "Miami", "Dallas"]
US_STATES = ["US-NY", "US-VA", "US-WA", "US-CA", "US-TX", "US-IL", "US-FL", "US-GA"]
HEADERS = {}


def auth():
    tok = os.environ.get("GLOBALPING_TOKEN")
    if tok:
        HEADERS["Authorization"] = f"Bearer {tok}"
    return bool(tok)


def limits():
    j = get_json(f"{GP}/limits", headers=HEADERS)
    c = j["rateLimit"]["measurements"]["create"]
    return c


def wait_for(tests):
    """Sleep until at least `tests` tests are available this hour."""
    while True:
        c = limits()
        if c["remaining"] >= tests:
            return c
        wait = max(int(c.get("reset", 60)), 30) + 5
        log(f"allowance {c['remaining']}/{c['limit']}, need {tests}; waiting {wait}s for reset")
        time.sleep(wait)


def create(body, need):
    wait_for(need)
    st, hd, raw = http(f"{GP}/measurements", headers=HEADERS, data=body, method="POST")
    if st == 429:
        raise Blocked(f"429 creating measurement: {raw[:200]!r}")
    if st not in (200, 202):
        raise RuntimeError(f"{st} creating measurement: {raw[:300]!r}")
    j = json.loads(raw)
    return j["id"], j.get("probesCount"), {k: v for k, v in hd.items() if k.lower().startswith("x-")}


def fetch(mid):
    while True:
        j = get_json(f"{GP}/measurements/{mid}", headers=HEADERS)
        if j["status"] != "in-progress":
            return j
        time.sleep(0.8)


def us_anchor_targets():
    """Three live US Atlas anchors in different cities, chosen deterministically (lowest anchor id per city)."""
    out, seen = [], set()
    url = f"{ATLAS}/anchors/?country=US&page_size=100"
    anchors = []
    while url:
        j = get_json(url, min_gap=0.3)
        anchors += j["results"]; url = j["next"]
    live = [a for a in anchors if not a["is_disabled"] and not a["date_decommissioned"] and a["ip_v4"] and a["as_v4"] not in T.INDIVIDUAL]
    for city in ANCHOR_CITIES:
        c = sorted([a for a in live if (a["city"] or "").lower().startswith(city.lower())], key=lambda a: a["id"])
        if c and len(out) < 3:
            a = c[0]
            out.append({"name": a["fqdn"], "target": a["ip_v4"], "asn": a["as_v4"], "city": a["city"]})
    return out


def first_prefix_addr(asn, mapper):
    url = f"{RIPESTAT}/announced-prefixes/data.json?resource=AS{asn}&min_peers_seeing=5"
    j = mapper.cache.get(url, lambda: get_json(url, min_gap=0.3), max_age=6 * 3600)
    v4 = sorted((ipaddress.ip_network(p["prefix"]) for p in j["data"]["prefixes"] if ":" not in p["prefix"]),
                key=lambda n: (n.prefixlen < 22, n.prefixlen, int(n.network_address)))
    # prefer the first reasonably small, more-specific prefix; target network address + 1
    return str(v4[0].network_address + 1) if v4 else None


def build_plan(mapper):
    plan = []
    anchors = us_anchor_targets()
    ua_all = {"locations": [{"country": "UA", "limit": 50}]}
    for a in anchors:
        plan.append({"set": "ua-us-anchors", "type": "traceroute", "target": a["target"], "label": a["name"], "asn": a["asn"], "probes": "ua12"})
    for h in HOSTNAMES:
        plan.append({"set": "ua-content", "type": "traceroute", "target": h, "label": h, "asn": None, "probes": "ua_all"})
    # US probes -> 14 majority-RETN Ukrainian networks
    for asn in CARRIERS["majority_retn_ua"]["asns"]:
        ip = first_prefix_addr(asn, mapper)
        if ip:
            plan.append({"set": "us-majority-retn", "type": "traceroute", "target": ip, "label": f"AS{asn}", "asn": asn, "probes": "us8"})
    # US probes -> Central Asia
    for asn, label in ((9198, "Kazakhtelecom AS9198"), (8193, "Uztelecom AS8193"), (44877, "RETN Kazakhstan AS44877")):
        ip = first_prefix_addr(asn, mapper)
        if ip:
            plan.append({"set": "us-central-asia", "type": "traceroute", "target": ip, "label": label, "asn": asn, "probes": "us8"})
    # mtr from a subset of the Ukrainian probes to the same 8 targets
    for item in [p for p in plan if p["set"] in ("ua-us-anchors", "ua-content")]:
        plan.append({**item, "set": "ua-mtr", "type": "mtr", "probes": "ua12"})
    return plan, anchors


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--cache", default=os.path.expanduser("~/.cache/retn-baseline"))
    ap.add_argument("--sets", nargs="*")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--max-measurements", type=int, default=0, help="stop after creating this many (testing)")
    ap.add_argument("--ua12", type=int, default=12, help="probes used for UA anchor targets and mtr")
    args = ap.parse_args()
    out = args.out + "/globalping"
    os.makedirs(out + "/raw", exist_ok=True)
    authed = auth()
    mapper = HopMapper(args.cache, workers=4)
    plan, anchors = build_plan(mapper)
    if args.sets:
        plan = [p for p in plan if p["set"] in args.sets]
    est = {"ua_all": 27, "ua12": args.ua12, "us8": 8}
    total = sum(est[p["probes"]] for p in plan)
    log(f"{len(plan)} measurements, about {total} tests; hourly allowance {'500 (token)' if authed else '250 (unauthenticated)'}")
    if args.dry_run:
        for p in plan:
            print(p["set"], p["type"], p["label"], p["target"] if not p["asn"] in T.INDIVIDUAL else "redacted", p["probes"])
        return

    state_path = out + "/state.json"
    state = json.load(open(state_path)) if os.path.exists(state_path) else {"done": {}, "anchors": anchors, "probe_sets": {}}
    mapper.load_carrier_prefixes(); mapper.load_ix_prefixes(); mapper.load_as2org()

    def first_locations(kind):
        if kind == "ua_all":
            return [{"country": "UA", "limit": 50}]
        if kind == "ua12":
            return [{"country": "UA", "limit": args.ua12}]
        return [{"magic": s, "limit": 1} for s in US_STATES]

    created = 0
    try:
        for p in plan:
            key = f"{p['set']}|{p['type']}|{p['label']}"
            if key in state["done"]:
                continue
            kind = p["probes"]
            # the first measurement of each probe set fixes the probes for the rest of that set (same probes, comparable)
            body = {"type": p["type"], "target": p["target"], "locations": state["probe_sets"].get(kind) or first_locations(kind)}
            opts = {}
            if p["type"] == "mtr":
                opts["packets"] = 3
            is_host = not p["target"].replace(".", "").replace(":", "").isdigit()
            if is_host:
                opts["ipVersion"] = 4
            if opts:
                body["measurementOptions"] = opts
            if args.max_measurements and created >= args.max_measurements:
                break
            created += 1
            need = est[kind]
            mid, n, hdrs = create(body, need)
            log(f"{key}: measurement {mid}, {n} probes, headers {hdrs}")
            res = fetch(mid)
            if kind not in state["probe_sets"]:
                state["probe_sets"][kind] = mid
            raw = copy.deepcopy(res)
            if p["asn"] in T.INDIVIDUAL:
                raw["target"] = f"redacted-AS{p['asn']}"
                for r in raw["results"]:
                    h = r["result"]
                    for hop in h.get("hops", []):
                        if hop.get("resolvedAddress") and mapper.redact_addr(hop["resolvedAddress"]) != hop["resolvedAddress"]:
                            hop["resolvedAddress"] = f"redacted-AS{p['asn']}"; hop["resolvedHostname"] = None
                    h["resolvedAddress"] = f"redacted-AS{p['asn']}" if h.get("resolvedAddress") else None
                    h["resolvedHostname"] = None
                    h["rawOutput"] = "redacted (network registered to an individual)"
            save_json(f"{out}/raw/{mid}.json", raw, gz=True)
            state["done"][key] = {"id": mid, "probes": n, "status": res["status"], "set": p["set"], "type": p["type"], "label": p["label"],
                                  "target_asn": p["asn"], "target": p["target"] if p["asn"] not in T.INDIVIDUAL else "redacted"}
            save_json(state_path, state, indent=1)
    except Blocked as e:
        log("STOPPED:", e)
        save_json(state_path, state, indent=1)
        sys.exit(2)
    finalize(out, state, mapper)


def finalize(out, state, mapper):
    traces = []
    for key, d in state["done"].items():
        res = json.load(gzip.open(f"{out}/raw/{d['id']}.json.gz", "rt"))
        meas = {"id": d["id"], "target": res["target"], "type": res["type"]}
        for item in res["results"]:
            if item["result"].get("status") != "finished":
                continue
            t = T.normalize_globalping(item, meas, d["set"], d["target_asn"])
            t["target_ip"] = item["result"].get("resolvedAddress")
            t["probe_city"] = item["probe"].get("city")
            traces.append(t)
    mapper.prefetch_network_info(h["addr"] for t in traces for h in t["hops"] if h["addr"] and not str(h["addr"]).startswith("redacted"))
    for t in traces:
        T.annotate(t, mapper)
        if t["target_asn"]:
            t["entered_target_asn"] = any(h["asn"] == t["target_asn"] for h in t["hops"])
        T.redact(t)
    with open(f"{out}/traces.jsonl", "w") as f:
        for t in traces:
            f.write(json.dumps(t) + "\n")
    md = []
    for s in ("ua-us-anchors", "ua-content", "ua-mtr", "us-majority-retn", "us-central-asia"):
        sel = [t for t in traces if t["set"] == s]
        if sel:
            body, _ = T.summary_md(f"Globalping set: {s}", sel, splits=("probe_kind", "target"))
            md.append(body)
    open(f"{out}/summary.md", "w").write("\n".join(md))
    save_json(f"{out}/reference_notes.json", mapper.source_notes, indent=1)
    print("\n".join(md))


if __name__ == "__main__":
    main()
