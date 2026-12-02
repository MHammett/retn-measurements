#!/usr/bin/env python3
"""Eighth pass: test from EVERY connected public probe in the small RETN-served countries (not one per network).

Countries: UZ, KG, TJ, AM, GE, AZ, MD (131 probes on November 30, 2026). IPv4 traceroute, 23 US targets (content, government and media,
carriers, DNS, root server, three AS9002 customers), hostnames resolved on the probe. Cost 60 credits a result.
plan:    list every probe (id, ASN, anchor flag) and the targets, print the credit total.
create:  needs RIPE_ATLAS_KEY and --confirm-credits equal to the plan total.
collect: download, scrub probe addresses, annotate, and write per-country, per-network and per-probe tables.
Usage: python3 -I eighth_allprobes.py plan|create|collect --out DIR [--confirm-credits N] [--countries UZ,KG,...]
"""
import argparse, collections, json, os, statistics, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import eighth_jobs as J
import traces as T
from eighth_scrub_probe_ips import clean
from hopmap import HopMapper

API = J.API
TARGETS = {"1.1.1.1": "dns", "8.8.8.8": "dns", "198.41.0.4": "dns", "s3.us-east-1.amazonaws.com": "content", "www.google.com": "content", "www.facebook.com": "content",
           "www.netflix.com": "content", "www.microsoft.com": "content", "www.amazon.com": "content", "www.apple.com": "content", "github.com": "content",
           "www.cloudflare.com": "content", "x.com": "content", "www.state.gov": "government and media", "www.voanews.com": "government and media",
           "www.rferl.org": "government and media", "www.lumen.com": "carriers", "www.cogentco.com": "carriers", "he.net": "carriers", "www.att.com": "carriers",
           "151.101.0.1": "AS9002 customer (Fastly)", "34.112.0.1": "AS9002 customer (Google)", "23.10.128.1": "AS9002 customer (Akamai)"}


def all_probes(cc):
    out, url = [], f"{API}/probes/?country_code={cc}&status=1&is_public=true&page_size=500&fields=id,asn_v4,is_anchor"
    while url:
        j = J.http(url); out += j["results"]; url = j.get("next")
    return [{"id": p["id"], "asn": p.get("asn_v4"), "anchor": bool(p.get("is_anchor"))} for p in out]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["plan", "create", "collect"])
    ap.add_argument("--out", required=True)
    ap.add_argument("--countries", default="UZ,KG,TJ,AM,GE,AZ,MD")
    ap.add_argument("--confirm-credits", type=int, default=0)
    ap.add_argument("--cache", default=os.path.expanduser("~/.cache/retn-baseline"))
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    pf, mp = os.path.join(a.out, "plan.json"), os.path.join(a.out, "measurements.json")
    if a.mode == "plan":
        pr = {cc: all_probes(cc) for cc in a.countries.split(",")}
        n = sum(len(v) for v in pr.values())
        p = {"probes": pr, "targets": TARGETS, "n_probes": n, "credits": n * len(TARGETS) * 60}
        json.dump(p, open(pf, "w"), indent=1)
        print({k: len(v) for k, v in pr.items()}, "probes", n, "targets", len(TARGETS), "credits", p["credits"])
        return
    p = json.load(open(pf))
    if a.mode == "create":
        key = os.environ.get("RIPE_ATLAS_KEY") or os.environ.get("ATLAS_API_KEY")
        if not key:
            sys.exit("no key; nothing created")
        if a.confirm_credits != p["credits"]:
            sys.exit(f"Refusing: --confirm-credits must equal {p['credits']}")
        ids = [x["id"] for v in p["probes"].values() for x in v]
        made = []
        for t in p["targets"]:
            d = {"type": "traceroute", "af": 4, "target": t, "protocol": "ICMP", "resolve_on_probe": not t[0].isdigit(), "description": f"retn-allprobes {t}", "tags": ["retn-allprobes"]}
            body = {"definitions": [d], "probes": [{"requested": len(ids), "type": "probes", "value": ",".join(map(str, ids))}], "is_oneoff": True}
            r = J.http(f"{API}/measurements/", key, body)
            made.append({"target": t, "msm_ids": r["measurements"]}); json.dump(made, open(mp, "w"), indent=1); time.sleep(1)
        print(len(made), "measurements recorded")
        return
    made = json.load(open(mp))
    os.makedirs(os.path.join(a.out, "raw"), exist_ok=True)
    mapper = HopMapper(a.cache, workers=1)
    mapper.load_carrier_prefixes(); mapper.load_ix_prefixes(); mapper.load_as2org()
    info = {x["id"]: (cc, x["asn"], x["anchor"]) for cc, v in p["probes"].items() for x in v}
    tr = []
    for m in made:
        for mid in m["msm_ids"]:
            res = J.http(f"{API}/measurements/{mid}/results/?format=json")
            json.dump(clean(res), open(os.path.join(a.out, "raw", f"{mid}.json"), "w"))
            for r in res:
                cc, asn, anc = info.get(r["prb_id"], ("?", None, False))
                pm = {r["prb_id"]: {"kind": "anchor" if anc else "probe", "asn_v4": asn, "asn_v6": asn, "country": cc}}
                t = T.normalize_atlas(r, pm, "allprobes", None); t["cc"] = cc; t["group"] = p["targets"].get(m["target"]); t["tname"] = m["target"]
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
    name = lambda asn: (mapper.asn_name(asn) if asn else "unknown")
    nm = lambda asn: f"AS{asn}" if T.looks_personal(f"AS{asn} {name(asn)}") else name(asn)
    md = ["# Every connected probe in the small RETN-served countries (generated by eighth_allprobes.py)", "",
          f"{len({t['probe_id'] for t in tr})} probes answered of {p['n_probes']} listed; {len(tr)} traces; 23 US targets; IPv4. Crossing = a hop mapped to AS9002.", "",
          "## By country", "", "| Country | Probes (answered) | Networks | Traces | Cross AS9002 | Probes crossing at all | Probes crossing on 30% or more of their paths |", "|---|---:|---:|---:|---:|---:|---:|"]
    perp = collections.defaultdict(list)
    for t in tr:
        perp[t["probe_id"]].append(t)
    for cc in p["probes"]:
        s = [t for t in tr if t["cc"] == cc]
        pids = {t["probe_id"] for t in s}
        cross = sum(t["crosses_9002"] for t in s)
        any_ = sum(1 for q in pids if any(t["crosses_9002"] for t in perp[q]))
        heavy = sum(1 for q in pids if sum(t["crosses_9002"] for t in perp[q]) / len(perp[q]) >= 0.3)
        md.append(f"| {cc} | {len(pids)} of {len(p['probes'][cc])} | {len({t['src_asn'] for t in s})} | {len(s)} | {cross} ({100.0 * cross / max(1, len(s)):.1f}%) | {any_} | {heavy} |")
    md += ["", "## By source network (every network with at least one probe; sorted by share crossing)", "", "| Country | Network | Probes | Traces | Cross AS9002 | Most common first carrier | Network after AS9002 |", "|---|---|---:|---:|---:|---|---|"]
    byn = collections.defaultdict(list)
    for t in tr:
        byn[(t["cc"], t["src_asn"])].append(t)
    rows = []
    for (cc, asn), g in byn.items():
        cr = [t for t in g if t["crosses_9002"]]
        rows.append((len(cr) / len(g), cc, asn, g, cr))
    for share, cc, asn, g, cr in sorted(rows, key=lambda r: (-r[0], r[1])):
        fc = collections.Counter(t["first_carrier"] for t in g).most_common(1)[0][0]
        nx = collections.Counter(t["next_after_9002"] for t in cr).most_common(2)
        md.append(f"| {cc} | AS{asn} {nm(asn)[:36]} | {len({t['probe_id'] for t in g})} | {len(g)} | {len(cr)} ({100 * share:.0f}%) | {fc} | {', '.join(f'{k} {v}' for k, v in nx) or ''} |")
    md += ["", "## By target group", "", "| Group | Traces | Cross AS9002 |", "|---|---:|---:|"]
    for g in dict.fromkeys(TARGETS.values()):
        s = [t for t in tr if t["group"] == g]
        md.append(f"| {g} | {len(s)} | {sum(t['crosses_9002'] for t in s)} ({100.0 * sum(t['crosses_9002'] for t in s) / max(1, len(s)):.1f}%) |")
    md += ["", "## By target", "", "| Target | Traces | Cross AS9002 | Countries crossing |", "|---|---:|---:|---|"]
    for t0 in TARGETS:
        s = [t for t in tr if t["tname"] == t0]
        cr = [t for t in s if t["crosses_9002"]]
        md.append(f"| {t0} | {len(s)} | {len(cr)} ({100.0 * len(cr) / max(1, len(s)):.0f}%) | {', '.join(f'{k} {v}' for k, v in collections.Counter(t['cc'] for t in cr).most_common(4))} |")
    open(os.path.join(a.out, "summary.md"), "w", encoding="utf-8").write("\n".join(md) + "\n")
    print("\n".join(md[:60]))


if __name__ == "__main__":
    main()
