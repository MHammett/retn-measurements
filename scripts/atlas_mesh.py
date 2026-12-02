#!/usr/bin/env python3
"""The November 29 method: Ukraine's RIPE Atlas anchors -> US anchors, from the public anchoring mesh.

No credits and no API key are needed. Steps:
  1. List live anchors in --src-country (default UA) and --dst-country (default US).
  2. For each destination anchor and address family, find its anchoring-mesh traceroute measurement by
     target (tags anchoring+mesh, type traceroute, status Ongoing).
  3. Pull the latest results from the source anchors' probes for the last --window-minutes, keep the latest
     result per (probe, measurement), and drop exact duplicates.
  4. Map hops to networks (exchange LANs from PeeringDB, carrier prefixes from RIPEstat, then RIPEstat
     network-info for the rest; CAIDA as-org2info for names and registrant country).
  5. Write raw results, normalized annotated traces and a markdown summary.

Usage: python3 -I atlas_mesh.py --out ../data/2026-11-29 [--window-minutes 60] [--cache DIR]
Re-run after the January 1, 2027 cutoff with a new --out and compare with the 2026-11-29 summary.
"""
import argparse, collections, copy, datetime, json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import CARRIERS, Blocked, get_json, log, save_json
from hopmap import HopMapper
import traces as T

API = "https://atlas.ripe.net/api/v2"
# Approximate boxes (lat_min, lat_max, lon_min, lon_max) used only to FLAG anchors/probes in occupied territory.
# They are rough and overlap government-controlled land; every flagged anchor is also listed with its coordinates.
OCCUPIED_BOXES = {"Crimea": (44.3, 46.3, 32.4, 36.7), "Donetsk": (47.0, 48.6, 37.4, 39.0), "Luhansk": (48.0, 50.0, 38.2, 40.3)}


def occupied_region(lat, lon):
    for name, (a, b, c, d) in OCCUPIED_BOXES.items():
        if a <= lat <= b and c <= lon <= d:
            return name
    return None


def list_anchors(country):
    out, url = [], f"{API}/anchors/?country={country}&page_size=100"
    while url:
        j = get_json(url, min_gap=0.3)
        out += j["results"]; url = j["next"]
    return out


def slim(a, mapper):
    lat, lon = a["geometry"]["coordinates"][1], a["geometry"]["coordinates"][0]
    ip4, ip6 = a["ip_v4"], a["ip_v6"]
    if a["as_v4"] in T.INDIVIDUAL or a["as_v6"] in T.INDIVIDUAL:
        ip4 = ip6 = f"redacted-AS{a['as_v4'] or a['as_v6']}"
    return {"anchor_id": a["id"], "probe_id": a["probe"], "fqdn": a["fqdn"], "ip_v4": ip4, "ip_v6": ip6, "asn_v4": a["as_v4"],
            "asn_v6": a["as_v6"], "city": a["city"], "country": a["country"], "lat": round(lat, 2), "lon": round(lon, 2),
            "occupied_region": occupied_region(lat, lon), "date_live": a["date_live"]}


def find_mesh(fqdn, af):
    j = get_json(f"{API}/measurements/?tags=anchoring,mesh&type=traceroute&status=2&af={af}&target={fqdn}"
                 f"&fields=id,af,target,target_ip,participant_count,interval", min_gap=0.3)
    return j["results"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--cache", default=os.path.expanduser("~/.cache/retn-baseline"))
    ap.add_argument("--src-country", default="UA")
    ap.add_argument("--dst-country", default="US")
    ap.add_argument("--window-minutes", type=int, default=60)
    ap.add_argument("--max-dst", type=int, default=0, help="limit destination anchors (testing)")
    ap.add_argument("--no-network-info", action="store_true")
    args = ap.parse_args()
    out = args.out
    os.makedirs(out + "/atlas-mesh/raw", exist_ok=True)

    mapper = HopMapper(args.cache, workers=4, skip_network_info=args.no_network_info)
    log("loading reference data")
    carrier_snap = mapper.load_carrier_prefixes()
    ix_snap = mapper.load_ix_prefixes()
    mapper.load_as2org()

    log("listing anchors")
    src_all, dst_all = list_anchors(args.src_country), list_anchors(args.dst_country)
    src = [slim(a, mapper) for a in src_all if not a["is_disabled"] and not a["date_decommissioned"]]
    dst = [a for a in dst_all if not a["is_disabled"] and not a["date_decommissioned"]]
    log(f"{len(src)} live {args.src_country} anchors, {len(dst)} live {args.dst_country} anchors")
    probe_meta = {s["probe_id"]: {"kind": "anchor", "asn_v4": s["asn_v4"], "asn_v6": s["asn_v6"], "country": s["country"]} for s in src}

    # 2. mesh measurement per destination anchor and family
    mesh, missing = [], []
    for i, a in enumerate(dst[: args.max_dst or None]):
        for af, key in ((4, "ip_v4"), (6, "ip_v6")):
            if not a[key]:
                continue
            ms = find_mesh(a["fqdn"], af)
            if not ms:
                missing.append({"fqdn": a["fqdn"], "af": af}); continue
            m = ms[0]
            mesh.append({"msm_id": m["id"], "af": af, "target": a["fqdn"], "target_ip": m["target_ip"] if a["as_v4"] not in T.INDIVIDUAL else "redacted",
                         "target_asn": a["as_v4"] if af == 4 else a["as_v6"], "participants": m["participant_count"]})
        if (i + 1) % 25 == 0:
            log(f"  mesh lookup {i+1}/{len(dst)}")
    log(f"{len(mesh)} mesh measurements found, {len(missing)} destination/af pairs without one")

    # 3. results
    t1 = int(time.time()); t0 = t1 - args.window_minutes * 60
    ids = ",".join(str(s["probe_id"]) for s in src)
    latest, seen_dups, raw_n = {}, 0, 0
    asn_by_prb = {s["probe_id"]: s for s in src}
    for k, m in enumerate(mesh):
        res = get_json(f"{API}/measurements/{m['msm_id']}/results/?start={t0}&stop={t1}&probe_ids={ids}&format=json", min_gap=0.3)
        # save a redacted copy (addresses inside networks registered to individuals); keep the original in memory for mapping
        red = copy.deepcopy(res)
        for r in red:
            for key in ("src_addr", "dst_addr", "dst_name", "from"):
                if key in r:
                    r[key] = mapper.redact_addr(r[key])
            for h in r.get("result", []):
                for p in h.get("result", []):
                    if "from" in p:
                        p["from"] = mapper.redact_addr(p["from"])
        save_json(f"{out}/atlas-mesh/raw/{m['msm_id']}.json", red, gz=True)
        raw_n += len(res)
        for r in res:
            key = (r["prb_id"], r["msm_id"])
            if key in latest:
                seen_dups += 1
                if r["timestamp"] <= latest[key]["timestamp"]:
                    continue
            latest[key] = r
        if (k + 1) % 25 == 0:
            log(f"  results {k+1}/{len(mesh)} ({raw_n} raw)")
    log(f"{raw_n} raw results, {len(latest)} after keeping the latest per probe and measurement ({seen_dups} duplicates dropped)")

    # 4. normalize, map, annotate
    meshinfo = {m["msm_id"]: m for m in mesh}
    traces = []
    for (prb, msm), r in latest.items():
        traces.append(T.normalize_atlas(r, probe_meta, "atlas-mesh", meshinfo[msm]["target_asn"]))
    mapper.prefetch_network_info(h["addr"] for t in traces for h in t["hops"] if h["addr"])
    for t in traces:
        T.annotate(t, mapper)
        # keep these for the unmapped-hop count, then redact
    unmapped = sum(1 for t in traces for h in t["hops"] if h["addr"] and h["kind"] == "unmapped" and not str(h["addr"]).startswith("redacted"))
    for t in traces:
        T.redact(t)
        t["occupied_region"] = (asn_by_prb[int(t["probe_id"])]["occupied_region"] if t["probe_id"].isdigit() and int(t["probe_id"]) in asn_by_prb else None)
        t["probe_city"] = asn_by_prb[int(t["probe_id"])]["city"] if t["probe_id"].isdigit() and int(t["probe_id"]) in asn_by_prb else None
    with open(f"{out}/atlas-mesh/traces.jsonl", "w") as f:
        for t in traces:
            f.write(json.dumps(t) + "\n")
    save_json(f"{out}/atlas-mesh/anchors_src.json", src, indent=1)
    save_json(f"{out}/atlas-mesh/mesh_measurements.json", {"found": mesh, "missing": missing}, indent=1)

    # reference snapshots so a later re-run can be compared like for like
    ref = f"{out}/reference"
    save_json(f"{ref}/carrier_prefixes.json", carrier_snap, gz=True)
    save_json(f"{ref}/ix_prefixes.json", ix_snap, gz=True)
    save_json(f"{ref}/netinfo_lookups.json", {a: v for a, v in mapper.ni.items() if v.get("asn") not in T.INDIVIDUAL}, gz=True)
    save_json(f"{ref}/source_notes.json", mapper.source_notes, indent=1)

    # 5. summary
    gov = [t for t in traces if not t["occupied_region"]]
    occ = [t for t in traces if t["occupied_region"]]
    when = datetime.datetime.fromtimestamp(t1, datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    stamps = [t["timestamp"] for t in traces if t["timestamp"]]
    md = [f"# RIPE Atlas anchoring-mesh run, {when}", "",
          f"Window: last {args.window_minutes} minutes ({datetime.datetime.fromtimestamp(min(stamps), datetime.timezone.utc):%H:%M} to "
          f"{datetime.datetime.fromtimestamp(max(stamps), datetime.timezone.utc):%H:%M} UTC results). "
          f"{len(src)} live {args.src_country} anchors listed; sources that returned results: "
          f"{len({t['probe_id'] for t in traces})}. {len(mesh)} mesh measurements to {len({m['target'] for m in mesh})} {args.dst_country} anchors; "
          f"{len(missing)} anchor/family pairs had no ongoing mesh measurement. {raw_n} raw results, {len(traces)} after de-duplication "
          f"({seen_dups} duplicates dropped). Hops with a public address that could not be mapped to any network: {unmapped}.", "",
          f"Mapping: {mapper.source_notes['carrier_prefixes']['asns']} carrier ASNs ({mapper.source_notes['carrier_prefixes']['prefixes']} prefixes), "
          f"{mapper.source_notes['ix_prefixes']['prefixes']} exchange LAN prefixes, as-org2info {mapper.as2org_file}.", ""]
    for title, sel in (("Government-controlled Ukraine sources", gov), ("Occupied-territory sources (by coordinates)", occ)):
        if sel:
            body, _ = T.summary_md(title, sel)
            md.append(body)
    open(f"{out}/atlas-mesh/summary.md", "w").write("\n".join(md))
    sums = {"gov": T.summarize(gov), "occupied": T.summarize(occ) if occ else None}
    save_json(f"{out}/atlas-mesh/summary.json", sums, indent=1)
    print("\n".join(md))


if __name__ == "__main__":
    try:
        main()
    except Blocked as e:
        log("STOPPED:", e)
        sys.exit(2)
