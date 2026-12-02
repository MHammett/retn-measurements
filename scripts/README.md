# Measurement baseline scripts

Python 3 standard library only. Run with `python3 -I`. Public data only; no looking-glass queries.

| Script | What it does | Needs |
|---|---|---|
| `atlas_mesh.py` | The November 29 method: Ukrainian anchors to US anchors from RIPE Atlas's public anchoring-mesh traceroutes, mapped to networks. Free. This is the post-cutoff re-run. | nothing |
| `globalping_run.py` | Globalping traceroute and mtr from Ukrainian probes to US anchors and content hostnames; from US probes to the 14 majority-RETN Ukrainian networks and Central Asian targets. Waits for the hourly allowance to reset. Resumable. | `GLOBALPING_TOKEN` optional (raises the allowance from 250 to 500 tests an hour) |
| `atlas_custom.py` | `plan`: pick probes, write `plan.json`, print the credit estimate. `create`: spend credits, only with `ATLAS_API_KEY` and `--confirm-credits <approved total>` (most scripts also accept `RIPE_ATLAS_KEY`; never print the key). `collect`: download results, redact, annotate and write `atlas-custom/traces.jsonl`. Pass `--out ../data/<date>`, not the `atlas-custom` folder (the script appends it). Probe lists move, so `create` can refuse when the total differs from the approved one. | key for `create` only |
| `analyze.py` | Offline tables from the saved traces. | nothing |
| `common.py`, `hopmap.py`, `traces.py`, `carriers.json` | Shared HTTP (backs off on 429, stops on 403), longest-prefix hop mapping, trace normalization and metrics, the carrier list. | |

## Re-run after the cutoff
```
python3 -I atlas_mesh.py --out ../data/2027-01-02          # free
python3 -I globalping_run.py --out ../data/2027-01-02      # free, about two hours unauthenticated
python3 -I analyze.py --data ../data/2027-01-02
```
Compare with `../data/2026-11-29/`. `atlas_mesh.py` also saves the carrier prefixes, exchange prefixes and network-info lookups it used (`reference/`), so a change in the mapping can be told apart from a change in the paths.

## Definitions
- **Crosses AS9002**: any hop address maps to AS9002.
- **First carrier**: the first mapped hop whose network is not the source network, not a Ukrainian-registered network (for Ukrainian sources) and not the destination network. Exchange LAN hops are not carriers.
- **Next network after AS9002**: the next mapped hop after the last AS9002 hop; "no mapped hop after AS9002" if none.
- **Russian carriers**: hop networks flagged `ru` in `carriers.json` or registered in RU in CAIDA as-org2info (registrant country, not where the network operates), excluding the source and destination networks.
- **Completed**: the destination address answered.
- **Median RTT**: median over completed traces of each trace's median RTT at the destination hop.

## Redaction
Off by default since November 30, 2026 (Mike: stop anonymizing; the data is public). Networks registered to individuals, their addresses and the probe source addresses are kept as the public records show them. Set `RETN_REDACT=1` (names and addresses of the four networks registered to individuals, listed in `carriers.json`) and `RETN_SCRUB=1` (probe addresses in saved Atlas results) to turn redaction back on. `restore_public_data.py` re-downloads the mesh and Globalping data without redaction.
