"""Map hop addresses to networks.

Order of lookup for an address:
  1. exchange LAN (PeeringDB ixpfx, longest prefix)   -> kind "ix"
  2. announced prefixes of the carrier list (RIPEstat, min_peers_seeing=10), longest prefix -> kind "carrier"
  3. RIPEstat network-info (cached)                   -> kind "asn"
  4. nothing                                          -> kind "unmapped"
Country comes from CAIDA as-org2info (registrant country, not where a network operates).
"""
import bz2, collections, gzip, io, ipaddress, json, os, re, threading
from concurrent.futures import ThreadPoolExecutor
from common import CARRIERS, Cache, get_json, http, log, is_public_ip, Blocked

RIPESTAT = "https://stat.ripe.net/data"
PDB = "https://www.peeringdb.com/api"
CAIDA_ORG = "https://publicdata.caida.org/datasets/as-organizations/"


class LPM:
    """Longest-prefix match over IPv4 and IPv6 prefixes."""
    def __init__(self):
        self.t = {4: collections.defaultdict(dict), 6: collections.defaultdict(dict)}

    def add(self, prefix, value):
        n = ipaddress.ip_network(prefix, strict=False)
        self.t[n.version][n.prefixlen][int(n.network_address)] = value

    def lookup(self, addr):
        ip = ipaddress.ip_address(addr)
        bits = 32 if ip.version == 4 else 128
        v = int(ip)
        tbl = self.t[ip.version]
        for plen in sorted(tbl, reverse=True):
            key = (v >> (bits - plen)) << (bits - plen)
            hit = tbl[plen].get(key)
            if hit is not None:
                return hit
        return None


class HopMapper:
    def __init__(self, cache_dir, snapshot_dir=None, workers=4, skip_network_info=False):
        self.cache = Cache(cache_dir)
        self.snapshot_dir = snapshot_dir
        self.workers = workers
        self.skip_ni = skip_network_info
        self.carrier_by_asn = {}
        for c in CARRIERS["carriers"]:
            for a in c["asns"]:
                self.carrier_by_asn[a] = c
        self.carrier_lpm = LPM()
        self.individual_lpm = LPM()   # prefixes of networks registered to individuals (addresses are redacted from saved data)
        self.ix_lpm = LPM()
        self.ni = {}                 # addr -> {"asn": int|None, "prefix": str|None}
        self.lock = threading.Lock()
        self.as2org = {}
        self.as2org_file = None
        self.source_notes = {}

    # ---------- reference data ----------
    def load_carrier_prefixes(self):
        snap = {}
        for asn in sorted(self.carrier_by_asn):
            url = f"{RIPESTAT}/announced-prefixes/data.json?resource=AS{asn}&min_peers_seeing=10"
            j = self.cache.get(url, lambda u=url: get_json(u, min_gap=0.3), max_age=6 * 3600)
            pf = [p["prefix"] for p in j["data"]["prefixes"] if p["prefix"] not in ("0.0.0.0/0", "::/0")]
            snap[asn] = {"prefixes": pf, "query_start": j["data"].get("query_starttime"), "query_end": j["data"].get("query_endtime")}
            for p in pf:
                self.carrier_lpm.add(p, asn)
        for asn in CARRIERS["individual_asns"]["asns"]:
            url = f"{RIPESTAT}/announced-prefixes/data.json?resource=AS{asn}&min_peers_seeing=1"
            j = self.cache.get(url, lambda u=url: get_json(u, min_gap=0.3), max_age=6 * 3600)
            for p in j["data"]["prefixes"]:
                if p["prefix"] not in ("0.0.0.0/0", "::/0"):
                    self.individual_lpm.add(p["prefix"], asn)
        self.source_notes["carrier_prefixes"] = {"source": "RIPEstat announced-prefixes, min_peers_seeing=10", "asns": len(snap),
                                                  "prefixes": sum(len(v["prefixes"]) for v in snap.values())}
        return snap

    def load_ix_prefixes(self):
        ixpfx = self.cache.get(f"{PDB}/ixpfx", lambda: get_json(f"{PDB}/ixpfx?limit=0", min_gap=1.0)["data"], max_age=24 * 3600)
        ixlan = self.cache.get(f"{PDB}/ixlan", lambda: get_json(f"{PDB}/ixlan?limit=0", min_gap=1.0)["data"], max_age=24 * 3600)
        ix = self.cache.get(f"{PDB}/ix", lambda: get_json(f"{PDB}/ix?limit=0", min_gap=1.0)["data"], max_age=24 * 3600)
        lan2ix = {l["id"]: l["ix_id"] for l in ixlan}
        ixinfo = {i["id"]: (i["name"], i.get("city"), i.get("country")) for i in ix}
        n = 0
        snap = []
        for p in ixpfx:
            ixid = lan2ix.get(p["ixlan_id"])
            name, city, cc = ixinfo.get(ixid, ("ix?", None, None))
            self.ix_lpm.add(p["prefix"], {"ix": name, "city": city, "country": cc, "ix_id": ixid})
            snap.append([p["prefix"], name, city, cc]); n += 1
        self.source_notes["ix_prefixes"] = {"source": "PeeringDB ixpfx + ixlan + ix", "prefixes": n}
        return snap

    def load_as2org(self, path=None):
        """CAIDA as-org2info: ASN -> (org name, registrant country)."""
        if path is None:
            listing = http(CAIDA_ORG, min_gap=0.5)[2].decode("utf-8", "replace")
            names = sorted(set(re.findall(r"\d{8}\.as-org2info\.jsonl\.gz", listing)))
            fn = names[-1]
            path = os.path.join(self.cache.root, fn)
            if not os.path.exists(path):
                log("downloading", fn)
                open(path, "wb").write(http(CAIDA_ORG + fn, timeout=300, headers={"Accept": "*/*"})[2])
        self.as2org_file = os.path.basename(path)
        orgs, asns = {}, {}
        for line in io.TextIOWrapper(gzip.open(path), encoding="utf-8", errors="replace"):
            try:
                r = json.loads(line)
            except ValueError:
                continue
            if r.get("type") == "Organization":
                orgs[r["organizationId"]] = (r.get("name", ""), r.get("country", ""))
            elif r.get("type") == "ASN":
                asns[int(r["asn"])] = (r.get("organizationId"), r.get("name", ""))
        for a, (oid, asname) in asns.items():
            nm, cc = orgs.get(oid, ("", ""))
            self.as2org[a] = (nm or asname, cc or "??")
        self.source_notes["as2org"] = {"source": "CAIDA as-org2info", "file": self.as2org_file, "asns": len(self.as2org)}

    # ---------- lookups ----------
    def _netinfo(self, addr):
        url = f"{RIPESTAT}/network-info/data.json?resource={addr}"
        j = self.cache.get(url, lambda: get_json(url, min_gap=0.2), max_age=None)
        d = j.get("data", {})
        asns = d.get("asns") or []
        return {"asn": int(asns[0]) if asns else None, "prefix": d.get("prefix")}

    def prefetch_network_info(self, addrs):
        """Look up unmatched public addresses in RIPEstat network-info (cached), a few at a time."""
        todo = []
        for a in sorted(set(addrs)):
            if not is_public_ip(a) or self.ix_lpm.lookup(a) or self.carrier_lpm.lookup(a):
                continue
            if a not in self.ni:
                todo.append(a)
        log(f"network-info lookups needed: {len(todo)}")
        if self.skip_ni:
            return

        def work(a):
            try:
                r = self._netinfo(a)
            except Blocked:
                raise
            except Exception as e:
                r = {"asn": None, "prefix": None, "error": str(e)[:100]}
            with self.lock:
                self.ni[a] = r
        with ThreadPoolExecutor(self.workers) as ex:
            list(ex.map(work, todo))

    def redact_addr(self, addr):
        """Return a placeholder if addr is inside a network registered to an individual, else addr."""
        if not addr or os.environ.get("RETN_REDACT") != "1":
            return addr
        try:
            a = self.individual_lpm.lookup(addr)
        except ValueError:
            return addr
        return f"redacted-AS{a}" if a else addr

    def asn_name(self, asn):
        c = self.carrier_by_asn.get(asn)
        if c:
            return c["name"]
        nm, cc = self.as2org.get(asn, ("", "??"))
        return f"AS{asn} {nm}".strip()

    def asn_country(self, asn):
        return self.as2org.get(asn, ("", "??"))[1]

    def is_russian(self, asn):
        c = self.carrier_by_asn.get(asn)
        if c and c.get("ru"):
            return True
        return self.asn_country(asn) == "RU"

    def lookup(self, addr):
        """Return dict(kind, asn, label, ix) for a hop address."""
        if not addr or not is_public_ip(addr):
            return {"kind": "unmapped", "asn": None, "label": None, "ix": None, "why": "private-or-missing"}
        ix = self.ix_lpm.lookup(addr)
        if ix:
            return {"kind": "ix", "asn": None, "label": f"IX {ix['ix']}", "ix": ix["ix"]}
        asn = self.carrier_lpm.lookup(addr)
        if asn:
            return {"kind": "carrier", "asn": asn, "label": self.asn_name(asn), "ix": None}
        r = self.ni.get(addr)
        if r and r.get("asn"):
            return {"kind": "asn", "asn": r["asn"], "label": self.asn_name(r["asn"]), "ix": None}
        return {"kind": "unmapped", "asn": None, "label": None, "ix": None, "why": "no-origin"}
