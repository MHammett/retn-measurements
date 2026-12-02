#!/usr/bin/env python3
"""Eighth pass, round 4b: a wide cross-section of US interests reached from RETN-served countries.

Same probes as round 4 (a subset: UA 6, KZ 5, UZ 2, AM 3, GE 4, MD 3, AZ 2 = 25), IPv4 traceroute, hostnames resolved on the probe.
36 targets in four groups: major US content and services, US government and media, major US carriers, core infrastructure.
Cost: 36 * 25 * 60 = 54,000 credits.
Usage: python3 -I eighth_round4b.py plan|create|collect --out DIR [--confirm-credits N]
"""
import argparse, collections, json, os, statistics, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import eighth_jobs as J
import traces as T
from eighth_scrub_probe_ips import clean
from hopmap import HopMapper

API = J.API
KEEP = {"UA": 6, "KZ": 5, "UZ": 2, "AM": 3, "GE": 4, "MD": 3, "AZ": 2}
TARGETS = {
    "content": ["www.youtube.com", "www.facebook.com", "www.instagram.com", "www.netflix.com", "www.amazon.com", "www.microsoft.com",
                "outlook.office.com", "www.apple.com", "www.cloudflare.com", "zoom.us", "www.dropbox.com", "github.com", "en.wikipedia.org",
                "x.com", "www.reddit.com", "www.linkedin.com", "discord.com", "chatgpt.com", "claude.ai", "www.nytimes.com"],
    "government and media": ["www.voanews.com", "www.rferl.org", "www.state.gov", "www.nasa.gov", "www.mit.edu"],
    "carriers": ["www.lumen.com", "www.cogentco.com", "www.gtt.net", "he.net", "www.zayo.com", "www.att.com", "www.verizon.com", "www.comcast.com"],
    "infrastructure": ["9.9.9.9", "208.67.222.222", "198.41.0.4"],
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["plan", "create", "collect"])
    ap.add_argument("--out", required=True)
    ap.add_argument("--confirm-credits", type=int, default=0)
    ap.add_argument("--cache", default=os.path.expanduser("~/.cache/retn-baseline"))
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    pf = os.path.join(a.out, "plan.json")
    base = json.load(open(os.path.join(J.EIGHTH, "round4", "plan.json")))
    if a.mode == "plan":
        pr = {cc: base["probes"][cc][:n] for cc, n in KEEP.items()}
        tg = {t: g for g, L in TARGETS.items() for t in L}
        n = sum(len(v) for v in pr.values())
        p = {"probes": pr, "targets": tg, "n_probes": n, "credits": n * len(tg) * 60}
        json.dump(p, open(pf, "w"), indent=1)
        print({k: len(v) for k, v in pr.items()}, "targets", len(tg), "probes", n, "credits", p["credits"])
        return
    p = json.load(open(pf))
    mp = os.path.join(a.out, "measurements.json")
    if a.mode == "create":
        key = os.environ.get("RIPE_ATLAS_KEY") or os.environ.get("ATLAS_API_KEY")
        if not key:
            sys.exit("no key; nothing created")
        if a.confirm_credits != p["credits"]:
            sys.exit(f"Refusing: --confirm-credits must equal {p['credits']}")
        ids = [i for v in p["probes"].values() for i in v]
        made = []
        for t in p["targets"]:
            d = {"type": "traceroute", "af": 4, "target": t, "protocol": "ICMP", "resolve_on_probe": not t[0].isdigit(),
                 "description": f"retn-round4b {t}", "tags": ["retn-round4b"]}
            body = {"definitions": [d], "probes": [{"requested": len(ids), "type": "probes", "value": ",".join(map(str, ids))}], "is_oneoff": True}
            r = J.http(f"{API}/measurements/", __import__("os").environ.get("RIPE_ATLAS_KEY") or key, body)
            made.append({"target": t, "msm_ids": r["measurements"]})
            json.dump(made, open(mp, "w"), indent=1); time.sleep(1)
        print(len(made), "measurements recorded")
        return
    made = json.load(open(mp))
    os.makedirs(os.path.join(a.out, "raw"), exist_ok=True)
    mapper = HopMapper(a.cache, workers=1)
    mapper.load_carrier_prefixes(); mapper.load_ix_prefixes(); mapper.load_as2org()
    pcc = {i: cc for cc, ids in p["probes"].items() for i in ids}
    src = {}
    for l in open(os.path.join(J.EIGHTH, "round4", "traces.jsonl"), encoding="utf-8") if os.path.exists(os.path.join(J.EIGHTH, "round4", "traces.jsonl")) else []:
        t = json.loads(l); src[int(t["probe_id"]) if str(t["probe_id"]).isdigit() else t["probe_id"]] = t["src_asn"]
    tr = []
    for m in made:
        for mid in m["msm_ids"]:
            res = J.http(f"{API}/measurements/{mid}/results/?format=json")
            json.dump(clean(res), open(os.path.join(a.out, "raw", f"{mid}.json"), "w"))
            for r in res:
                i = r["prb_id"]
                if i not in src:
                    src[i] = J.http(f"{API}/probes/{i}/").get("asn_v4"); time.sleep(0.2)
                pm = {i: {"kind": "probe", "asn_v4": src[i], "asn_v6": src[i], "country": pcc.get(i)}}
                t = T.normalize_atlas(r, pm, "round4b", None); t["cc"] = pcc.get(i); t["group"] = p["targets"].get(m["target"]); t["tname"] = m["target"]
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
    med = lambda L: f"{statistics.median([t['final_rtt'] for t in L if t['final_rtt'] is not None]):.0f}" if any(t["final_rtt"] is not None for t in L) else "n/a"
    md = ["# Round 4b: a wide cross-section of US interests, reached from RETN-served countries", "",
          "25 probes (UA 6, KZ 5, UZ 2, AM 3, GE 4, MD 3, AZ 2), IPv4 traceroute, hostnames resolved on the probe. Crossing = a hop in AS9002 address space or mapped to AS9002.", "",
          "## By group", "", "| Group | Traces | Reached | Cross AS9002 | Russian-registered network on path |", "|---|---:|---:|---:|---:|"]
    for g in TARGETS:
        s = [t for t in tr if t["group"] == g]
        md.append(f"| {g} | {len(s)} | {sum(t['dest_reached'] for t in s)} | {sum(t['crosses_9002'] for t in s)} ({100.0*sum(t['crosses_9002'] for t in s)/max(1,len(s)):.0f}%) | {sum(bool(t['russian_carriers']) for t in s)} |")
    md += ["", "## By country", "", "| Country | Probes | Traces | Cross AS9002 | Most common first carrier | Most common network after AS9002 |", "|---|---:|---:|---:|---|---|"]
    for cc in KEEP:
        s = [t for t in tr if t["cc"] == cc]
        cr = [t for t in s if t["crosses_9002"]]
        fc = collections.Counter(t["first_carrier"] for t in s).most_common(2)
        nx = collections.Counter(t["next_after_9002"] for t in cr).most_common(2)
        md.append(f"| {cc} | {len(p['probes'][cc])} | {len(s)} | {len(cr)} ({100.0*len(cr)/max(1,len(s)):.0f}%) | {', '.join(f'{k} {v}' for k, v in fc)} | {', '.join(f'{k} {v}' for k, v in nx) or 'none'} |")
    md += ["", "## By target (sorted by share crossing AS9002)", "", "| Group | Target | Traces | Cross AS9002 | Countries crossing | Median RTT crossing (ms) | not crossing (ms) |", "|---|---|---:|---:|---|---:|---:|"]
    rows = []
    for t0 in p["targets"]:
        s = [t for t in tr if t["tname"] == t0]
        cr = [t for t in s if t["crosses_9002"]]; nc = [t for t in s if not t["crosses_9002"]]
        rows.append((len(cr) / max(1, len(s)), t0, s, cr, nc))
    for share, t0, s, cr, nc in sorted(rows, key=lambda r: -r[0]):
        cc_ = collections.Counter(t["cc"] for t in cr)
        md.append(f"| {p['targets'][t0]} | {t0} | {len(s)} | {len(cr)} ({100*share:.0f}%) | {', '.join(f'{k} {v}' for k, v in cc_.most_common(4))} | {med(cr)} | {med(nc)} |")
    open(os.path.join(a.out, "summary.md"), "w", encoding="utf-8").write("\n".join(md) + "\n")
    print("\n".join(md))


if __name__ == "__main__":
    main()
