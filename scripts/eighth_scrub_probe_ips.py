#!/usr/bin/env python3
"""Remove the probe's own addresses from saved RIPE Atlas result files.

Atlas results carry the probe's public address in the top-level fields "from" and "src_addr". For home and hobbyist probes that is
a household address. This replaces both with "probe-<id>" in every saved results file under the given roots. Router hops, targets
(dst_addr) and per-hop "from" fields are left alone. Works on .json and .json.gz, in place. Safe to rerun.
Usage: python3 -I eighth_scrub_probe_ips.py ROOT [ROOT ...]
"""
import gzip, json, os, sys


def scrub(res):
    n = 0
    if isinstance(res, list):
        for r in res:
            if isinstance(r, dict) and "prb_id" in r:
                for k in ("from", "src_addr"):
                    if k in r and not str(r[k]).startswith("probe-"):
                        r[k] = f"probe-{r['prb_id']}"; n += 1
    return n


def clean(res):
    """Scrub in place and return res (for use just before saving)."""
    if os.environ.get("RETN_SCRUB") == "1":
        scrub(res)
    return res


def main():
    total = files = 0
    for root in sys.argv[1:]:
        for dp, _, fns in os.walk(root):
            for fn in fns:
                p = os.path.join(dp, fn)
                if fn.endswith(".json.gz"):
                    op = lambda m: gzip.open(p, m + "t", encoding="utf-8")
                elif fn.endswith(".json") and ("raw" in dp or fn.startswith("raw_")):
                    op = lambda m: open(p, m, encoding="utf-8")
                else:
                    continue
                try:
                    with op("r") as f:
                        data = json.load(f)
                except Exception:
                    continue
                n = scrub(data)
                if n:
                    with op("w") as f:
                        json.dump(data, f)
                    total += n; files += 1
    print(f"scrubbed {total} addresses in {files} files")


if __name__ == "__main__":
    main()
