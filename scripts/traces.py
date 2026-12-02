"""Normalize traceroutes from RIPE Atlas and Globalping, annotate hops with networks, and summarize.

A normalized trace:
  {"src": "atlas"|"globalping", "set": str, "msm_id": str, "probe_id": str, "probe_kind": "anchor"|"probe",
   "src_asn": int|None, "src_country": str, "af": 4|6, "target": str, "target_ip": str|None, "target_asn": int|None,
   "timestamp": int|None, "hops": [{"ttl": n, "addr": str|None, "rtts": [..]}], "dest_reached": bool}
Annotation adds hop["asn"], hop["kind"], hop["label"] and trace["chain"] and the per-trace metrics.
"""
import collections, os, re, statistics
from common import CARRIERS

SKIP_UA = set(CARRIERS["ua_domestic_skip"]["asns"])
INDIVIDUAL = set(CARRIERS["individual_asns"]["asns"]) if os.environ.get("RETN_REDACT") == "1" else set()   # networks registered to individuals: kept in the data unless RETN_REDACT=1


def _med(xs):
    xs = [x for x in xs if x is not None]
    return statistics.median(xs) if xs else None


def normalize_atlas(r, probe_meta, set_name, target_asn=None):
    hops = []
    for h in r.get("result", []):
        addrs, rtts = collections.Counter(), []
        for p in h.get("result", []):
            if "from" in p:
                addrs[p["from"]] += 1
                if "rtt" in p:
                    rtts.append(p["rtt"])
        hops.append({"ttl": h.get("hop"), "addr": addrs.most_common(1)[0][0] if addrs else None, "rtts": rtts})
    dst = r.get("dst_addr")
    reached = any(h["addr"] == dst for h in hops if h["addr"])
    pm = probe_meta.get(r["prb_id"], {})
    return {"src": "atlas", "set": set_name, "msm_id": str(r["msm_id"]), "probe_id": str(r["prb_id"]),
            "probe_kind": pm.get("kind", "probe"), "src_asn": pm.get("asn_v4") if r.get("af") == 4 else pm.get("asn_v6"),
            "src_country": pm.get("country"), "af": r.get("af"), "target": r.get("dst_name"), "target_ip": dst,
            "target_asn": target_asn, "timestamp": r.get("timestamp"), "hops": hops, "dest_reached": reached}


def normalize_globalping(item, meas, set_name, target_asn=None, kind_by_tag=True):
    pr, res = item["probe"], item["result"]
    hops = []
    for i, h in enumerate(res.get("hops", []), 1):
        rtts = [t["rtt"] for t in h.get("timings", []) if t.get("rtt") is not None]
        if not rtts and h.get("stats") and h["stats"].get("avg") is not None:
            rtts = [h["stats"]["avg"]]
        hops.append({"ttl": i, "addr": h.get("resolvedAddress"), "rtts": rtts})
    tip = res.get("resolvedAddress")
    # Globalping repeats the destination address when it is reached; unanswered hops carry no address.
    reached = bool(tip) and any(h["addr"] == tip for h in hops if h["addr"])
    af = 6 if tip and ":" in tip else 4
    tags = pr.get("tags") or []
    return {"src": "globalping", "set": set_name, "msm_id": meas["id"], "probe_id": f"{pr.get('asn')}/{pr.get('city')}",
            "probe_kind": "eyeball" if "eyeball-network" in tags else "datacenter" if "datacenter-network" in tags else "probe",
            "src_asn": pr.get("asn"), "src_country": pr.get("country"), "af": af, "target": meas["target"], "target_ip": tip,
            "target_asn": target_asn, "timestamp": None, "hops": hops, "dest_reached": reached,
            "gp_type": meas["type"], "gp_status": res.get("status")}


def annotate(t, mapper):
    """Fill hop networks and the per-trace metrics used by the summary.
    First carrier = first mapped hop whose network is not the source network, not a Ukrainian domestic network (for UA
    sources) and not the destination network. Hop labels, country and Russian flag are stored so metrics can be
    recomputed from traces.jsonl without network access."""
    for h in t["hops"]:
        m = mapper.lookup(h["addr"])
        h["asn"], h["kind"], h["label"] = m["asn"], m["kind"], m["label"]
        h["cc"] = mapper.asn_country(m["asn"]) if m["asn"] else None
        h["ru"] = bool(m["asn"] and mapper.is_russian(m["asn"]))
    # chain of consecutive distinct networks (unmapped and silent hops skipped)
    chain = []
    for h in t["hops"]:
        if h["kind"] in ("carrier", "asn", "ix") and (not chain or chain[-1][0] != h["label"]):
            chain.append((h["label"], h["asn"], h["kind"]))
    t["chain"] = chain
    asns = [h["asn"] for h in t["hops"] if h["asn"]]
    t["crosses_9002"] = 9002 in asns
    src = t.get("src_asn")
    domestic = SKIP_UA if t.get("src_country") == "UA" else set()
    first = None
    for h in t["hops"]:
        if h["kind"] in ("carrier", "asn") and h["asn"] != src and h["asn"] not in domestic and h["asn"] != t.get("target_asn"):
            if t.get("src_country") == "UA" and h["cc"] == "UA":
                continue
            first = h["label"]; break
    t["first_carrier"] = first or "none matched"
    # network after the last hop in AS9002
    nxt = None
    if t["crosses_9002"]:
        idx = max(i for i, h in enumerate(t["hops"]) if h["asn"] == 9002)
        nxt = "no mapped hop after AS9002"
        for h in t["hops"][idx + 1:]:
            if h["kind"] in ("carrier", "asn", "ix") and h["asn"] != 9002:
                nxt = h["label"]; break
    t["next_after_9002"] = nxt
    ru = []
    for h in t["hops"]:
        a = h["asn"]
        if a and a != src and a != t.get("target_asn") and h["ru"]:
            if h["label"] not in ru:
                ru.append(h["label"])
    t["russian_carriers"] = ru
    t["final_rtt"] = None
    if t["dest_reached"]:
        last = [h for h in t["hops"] if h["addr"] == t["target_ip"]]
        t["final_rtt"] = _med(last[0]["rtts"]) if last else None
    return t


_SOLE = re.compile(r"\b(FOP|SPD|PE|private entrepreneur|privately owned|trading as|sole proprietor)\b", re.I)
_ORG = re.compile(r"\b(LLC|L\.L\.C|Ltd|Limited|Inc|Corp|Corporation|GmbH|S\.A|SAS|SARL|B\.V|JSC|PJSC|PrJSC|TOV|Telecom|Telecommunications|"
                  r"Network|Networks|University|Institute|Foundation|Company|Association|Hosting|Communications|Internet|Fiber|"
                  r"Systems|Services|Group|Holdings|EOOD|UAB|Pty|AG|Cooperative|Laboratory|Exchange|Technologies|Solutions|"
                  r"Corporation|Department|College|Consortium|Electric|System|Power|Cable|Broadband|S\.R\.L|SRL|PP|AB|A/S|AS|OY|OYJ|OJSC|CJSC|SIA|NV|SA|SL|OU|EAD|AD|DOO|SPA|S\.p\.A|KG|PLC|CO|SE|Telekom|Operator|Net|Online|Digital|Cloud|Data|Media|TV|IX)\b", re.I)


REDACT = os.environ.get("RETN_REDACT") == "1"   # default off: Mike, November 29: keep every public record whole


def looks_personal(label):
    """True when a registry name has no organization word, or has a sole-proprietor marker. Always False unless RETN_REDACT=1."""
    if not REDACT:
        return False
    name = re.sub(r"^AS\d+\s*", "", label)
    return bool(_SOLE.search(name)) or not _ORG.search(name)


def redact(t, redact_asns=INDIVIDUAL):
    """Remove addresses that belong to networks registered to individuals (referred to by ASN only).
    Also replaces the registered name in every label (hop, chain, first carrier, next network, Russian list)."""
    if not REDACT:
        return t
    names = {h["label"]: f"AS{h['asn']} (registered to an individual)" for h in t["hops"]
             if h.get("asn") in redact_asns and h.get("label")}
    for h in t["hops"]:
        # Registry names of non-carrier networks that do not look like organizations may be people (sole proprietors,
        # private persons): keep the ASN only. Conservative: some organizations lose their name too.
        if h.get("kind") == "asn" and h.get("label") and h["label"] not in names and h.get("asn") and looks_personal(h["label"]):
            names[h["label"]] = f"AS{h['asn']}"
    if names:
        for h in t["hops"]:
            if h.get("label") in names:
                h["label"] = names[h["label"]]
        t["chain"] = [[names.get(c[0], c[0])] + list(c[1:]) for c in t.get("chain", [])]
        for k in ("first_carrier", "next_after_9002"):
            t[k] = names.get(t.get(k), t.get(k))
        t["russian_carriers"] = [names.get(x, x) for x in t.get("russian_carriers", [])]
    for h in t["hops"]:
        if h.get("asn") in redact_asns:
            h["addr"] = f"redacted-AS{h['asn']}"
    if t.get("src_asn") in redact_asns:
        t["probe_id"] = f"AS{t['src_asn']}-anchor" if t["probe_kind"] == "anchor" else f"AS{t['src_asn']}"
    if t.get("target_asn") in redact_asns:
        t["target_ip"] = f"redacted-AS{t['target_asn']}"
        if t["target"] and t["target"][0].isdigit():
            t["target"] = f"redacted-AS{t['target_asn']}"
    return t


def _table(counter, n, top=12):
    return [(k, v, 100.0 * v / n) for k, v in counter.most_common(top)] if n else []


def summarize(traces):
    n = len(traces)
    done = [t for t in traces if t["dest_reached"]]
    x9 = [t for t in traces if t["crosses_9002"]]
    first = collections.Counter(t["first_carrier"] for t in traces)
    nxt = collections.Counter(t["next_after_9002"] for t in x9)
    ru = collections.Counter(c for t in traces for c in set(t["russian_carriers"]))
    ru_any = sum(1 for t in traces if t["russian_carriers"])
    rtts = [t["final_rtt"] for t in done if t["final_rtt"] is not None]
    return {"traces": n, "completed": len(done), "completion_pct": 100.0 * len(done) / n if n else None,
            "cross_9002": len(x9), "cross_9002_pct": 100.0 * len(x9) / n if n else None,
            "first_carrier": _table(first, n), "next_after_9002": _table(nxt, len(x9)),
            "russian_any": ru_any, "russian_any_pct": 100.0 * ru_any / n if n else None,
            "russian_carriers": _table(ru, n), "median_rtt_ms": _med(rtts), "rtt_n": len(rtts)}


def summary_md(title, traces, splits=("probe_kind", "af")):
    """Markdown for one set: overall, then split by probe kind and by address family."""
    out = [f"### {title}", ""]
    groups = [("all", traces)]
    for key in splits:
        for v in sorted({str(t[key]) for t in traces}):
            groups.append((f"{key}={v}", [t for t in traces if str(t[key]) == v]))
    out += ["| Slice | Traces | Completed | Cross AS9002 | Any Russian carrier | Median RTT (ms) |", "|---|---:|---:|---:|---:|---:|"]
    sums = {}
    for name, g in groups:
        s = summarize(g); sums[name] = s
        rtt = f"{s['median_rtt_ms']:.1f} (n={s['rtt_n']})" if s["median_rtt_ms"] is not None else "n/a"
        out.append(f"| {name} | {s['traces']} | {s['completed']} ({s['completion_pct']:.1f}%) | {s['cross_9002']} ({s['cross_9002_pct']:.1f}%) | "
                   f"{s['russian_any']} ({s['russian_any_pct']:.1f}%) | {rtt} |")
    s = sums["all"]
    out += ["", "First carrier after the source network (all traces):", "", "| Carrier | Traces | Share |", "|---|---:|---:|"]
    out += [f"| {k} | {v} | {p:.1f}% |" for k, v, p in s["first_carrier"]]
    if s["next_after_9002"]:
        out += ["", f"Next network after AS9002 ({s['cross_9002']} traces that crossed it):", "", "| Next network | Traces | Share |", "|---|---:|---:|"]
        out += [f"| {k} | {v} | {p:.1f}% |" for k, v, p in s["next_after_9002"]]
    if s["russian_carriers"]:
        out += ["", "Russian carriers seen on path (share of all traces):", "", "| Carrier | Traces | Share |", "|---|---:|---:|"]
        out += [f"| {k} | {v} | {p:.1f}% |" for k, v, p in s["russian_carriers"]]
    out.append("")
    return "\n".join(out), sums
