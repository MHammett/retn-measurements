#!/usr/bin/env python3
"""Restore the November 29 mesh and Globalping data without redaction.

Mike, November 29, 2026: "Stop requesting anonymized data. This is all publicly available information." The first baseline run replaced
addresses and names for four networks registered to individuals with placeholders. RIPE Atlas and Globalping publish those results, so this
re-downloads them (same measurement IDs, same time windows), rebuilds the traces and keeps everything. Redaction is off by default in
traces.py, hopmap.py and the collectors (set RETN_REDACT=1 to turn it back on).
Usage: python3 -I restore_public_data.py --data ../data/2026-11-29 [--mesh] [--globalping]
"""
import argparse, collections, gzip, json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import traces as T
from common import get_json, log, save_json
from hopmap import HopMapper
import atlas_mesh as M
import globalping_run as G

API = "https://atlas.ripe.net/api/v2"


def restore_mesh(data, mapper):
    base = os.path.join(data, "atlas-mesh")
    mm = json.load(open(os.path.join(base, "mesh_measurements.json")))
    old_src = json.load(open(os.path.join(base, "anchors_src.json")))
    # source anchors with real addresses
    live = {a["id"]: a for a in M.list_anchors("UA")}
    src = []
    for s in old_src:
        a = live.get(s["anchor_id"])
        src.append(M.slim(a, mapper) if a else s)
    ids = ",".join(str(s["probe_id"]) for s in src)
    meta = {s["probe_id"]: {"kind": "anchor", "asn_v4": s["asn_v4"], "asn_v6": s["asn_v6"], "country": s["country"]} for s in src}
    by_prb = {s["probe_id"]: s for s in src}
    latest, n_raw = {}, 0
    info = {m["msm_id"]: m for m in mm["found"]}
    for k, m in enumerate(mm["found"]):
        p = os.path.join(base, "raw", f"{m['msm_id']}.json.gz")
        old = json.load(gzip.open(p, "rt")) if os.path.exists(p) else []
        if not old:
            continue
        ts = [r["timestamp"] for r in old]
        res = get_json(f"{API}/measurements/{m['msm_id']}/results/?start={min(ts)}&stop={max(ts) + 1}&probe_ids={ids}&format=json", min_gap=0.3)
        save_json(p[:-3], res, gz=True)   # save_json adds the .gz
        n_raw += len(res)
        for r in res:
            key = (r["prb_id"], r["msm_id"])
            if key in latest and r["timestamp"] <= latest[key]["timestamp"]:
                continue
            latest[key] = r
        if (k + 1) % 50 == 0:
            log(f"mesh {k + 1}/{len(mm['found'])}")
    log(f"mesh: {n_raw} raw results, {len(latest)} kept")
    tr = [T.normalize_atlas(r, meta, "atlas-mesh", info[msm]["target_asn"]) for (prb, msm), r in latest.items()]
    mapper.prefetch_network_info(h["addr"] for t in tr for h in t["hops"] if h["addr"])
    for t in tr:
        T.annotate(t, mapper)
        pid = int(t["probe_id"])
        t["occupied_region"] = by_prb[pid]["occupied_region"] if pid in by_prb else None
        t["probe_city"] = by_prb[pid]["city"] if pid in by_prb else None
    with open(os.path.join(base, "traces.jsonl"), "w") as f:
        for t in tr:
            f.write(json.dumps(t) + "\n")
    save_json(os.path.join(base, "anchors_src.json"), src, indent=1)
    log(f"mesh traces written: {len(tr)}")


def restore_globalping(data, mapper):
    base = os.path.join(data, "globalping")
    old = [json.loads(l) for l in open(os.path.join(base, "traces.jsonl"), encoding="utf-8")]
    meta = {}
    for t in old:
        meta.setdefault(t["msm_id"], {"set": t["set"], "target_asn": t.get("target_asn"), "type": t.get("gp_type")})
    state = {"done": {}}
    for mid, m in meta.items():
        res = get_json(f"https://api.globalping.io/v1/measurements/{mid}", min_gap=0.5)
        save_json(os.path.join(base, "raw", f"{mid}.json"), res, gz=True)   # save_json adds the .gz
        state["done"][f"{m['set']}|{m['type']}|{mid}"] = {"id": mid, "set": m["set"], "type": m["type"], "target_asn": m["target_asn"]}
    G.finalize(base, state, mapper)
    log(f"globalping: {len(meta)} measurements restored")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--mesh", action="store_true")
    ap.add_argument("--globalping", action="store_true")
    ap.add_argument("--cache", default=os.path.expanduser("~/.cache/retn-baseline"))
    a = ap.parse_args()
    mapper = HopMapper(a.cache, workers=2)
    mapper.load_carrier_prefixes(); mapper.load_ix_prefixes(); mapper.load_as2org()
    if a.mesh:
        restore_mesh(a.data, mapper)
    if a.globalping:
        restore_globalping(a.data, mapper)


if __name__ == "__main__":
    main()
