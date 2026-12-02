# RETN (AS9002) route measurements, November 2026

Scripts to reproduce the route measurements in two mikehammett.net articles by Mike Hammett, with the plans, measurement IDs, raw results, mapping tables and summaries from the November 2026 runs:

- "Commerce Cut Off an Allied Carrier and Hasn't Said Why" (November 30, 2026): https://www.mikehammett.net/retn-commerce-ban/
- "How I Measured What Cutting Off RETN Does to Traffic," the methods companion (forthcoming)

## Data sources and the scripts that use them

All of them are public.

| Source | What it gave | Scripts |
|---|---|---|
| RIPE Atlas | The anchoring mesh, the custom one-offs, the all-probes test, the wave, the 140 US probes, the locate pings, the noise rounds, and the free built-in measurements 5051 and 5001 | `atlas_mesh.py`, `atlas_custom.py`, `eighth_jobs.py`, `eighth_locate.py`, `eighth_round3.py`, `eighth_round4.py`, `eighth_round4b.py`, `eighth_v6.py`, `eighth_noise.py`, `eighth_allprobes.py`, `eighth_wave.py`, `eighth_builtin.py` |
| Globalping | Traceroute and mtr from Ukrainian and US probes | `globalping_run.py` |
| RIPEstat | Announced prefixes and network-info for hop mapping; asn-neighbours, its history, routing-status and looking-glass paths for the AS9002 snapshots and upstream shares | `hopmap.py`, `eighth_snapshot.py`, `eighth_countries.py`, `eighth_counterfactual.py`, `eighth_eyeballs.py`, `eighth_displacement.py`, `eighth_v6.py` |
| PeeringDB | Exchange LAN prefixes for hop mapping; exchange ports | `hopmap.py`, `eighth_ix.py` |
| SIX Seattle and NYIIX | Their own participant and route-server tables | `eighth_ix.py` |
| CAIDA | AS Relationships (serial-2), customer cones (ppdc-ases) and AS Organizations, November 1, 2026: registrant country, single-homed customers, national networks | `hopmap.py`, `eighth_countries.py`, `eighth_counterfactual.py`, `eighth_eyeballs.py`, `cone/retn_cone.py`, `cone/retn_analysis.py` |
| APNIC Labs | AS population estimates for the user-weighted shares | `eighth_eyeballs.py` |
| RDAP | Holders of hop addresses no prefix mapped | `eighth_rdap.py` |
| IODA | Outage signals for the countries RETN serves | `eighth_ioda.py` |
| RETN's RTT map | Its backbone nodes and links | `eighth_countries.py` |
| OFAC | SDN and consolidated lists, for the sanctions check | `eighth_countries.py` |

`analyze.py`, `eighth_recut.py` and `eighth_audit.py` work offline on collected traces. `common.py`, `hopmap.py`, `traces.py` and `carriers.json` are shared by the rest.

## Layout

| Path | What it holds |
|---|---|
| `scripts/` | Python 3, standard library only, run with `python3 -I`. `scripts/README.md` gives the definitions ("crosses AS9002", "first carrier", "Russian carriers"); each script has its usage in its header. |
| `cone/` | The CAIDA customer-cone analysis of AS9002 and its outputs, including the count of networks whose only inferred provider is AS9002. `cone/summary.md` explains it. |
| `data/2026-11-29/` | For each run of November 29 and 30, 2026: `plan.json` (probes and targets), `measurements.json` (the IDs), the raw results as downloaded (`raw/`), and the summary. `reference/` holds the prefix and lookup tables the hop mapping used, so a change in mapping can be told apart from a change in paths. Globalping deletes its results after about six months, so `globalping/raw/` is the lasting copy. |
| `data/2027-01-02/`, `data/2027-01-15/` | Plans and IDs of the runs scheduled for January 2 and 15, 2027. |
| `data/snapshots/` | Daily AS9002 neighbour snapshots, depeering and displacement logs, through November 30, 2026. |

The raw RIPE Atlas results here are the ones the figures were computed from. The same results are public at `https://atlas.ripe.net/api/v2/measurements/<ID>/results/`, using the IDs in each `measurements.json` (the anchoring mesh's are in `atlas-mesh/mesh_measurements.json`). The trace files built from them (`traces.jsonl`) are not stored: the scripts rebuild them, and the summaries, from the raw results.

## Rerunning

The free parts need no account:

```
cd scripts
python3 -I atlas_mesh.py --out ../data/2027-01-02
python3 -I globalping_run.py --out ../data/2027-01-02      # about two hours without a token
python3 -I analyze.py --data ../data/2027-01-02
```

New Atlas measurements need a RIPE Atlas key with permission to schedule measurements, in `ATLAS_API_KEY`. Every `create` step prints the credit estimate first and refuses to spend unless `--confirm-credits` matches it. The November work cost about 1,226,000 Atlas credits in all.

CAIDA's files, Routeviews' prefix-to-AS file, RIPE NCC's delegated file and OFAC's `sdn.csv` and `cons_prim.csv` are downloaded by hand and passed by path (`--work` for the eighth-pass scripts, named flags for the cone scripts). RIPEstat answers are cached under `~/.cache/retn-baseline/`.

## Limits

Atlas and Globalping probes are volunteers' devices, most of these runs are IPv4 from one day, and a traceroute shows one direction toward one address. The companion article sets out the limits and the audit of this work.

## License

The scripts (`scripts/`, `cone/*.py`) are under the MIT License (`LICENSE`). Everything else written or compiled for this work (the plans, measurement ID lists, summaries, mapping tables, snapshots and these READMEs) is under Creative Commons Attribution 4.0 International (CC BY 4.0, https://creativecommons.org/licenses/by/4.0/): reuse it freely, with credit to Mike Hammett.

Data from other sources stays under its own terms, which these licenses do not change: RIPE Atlas, RIPEstat, Globalping, PeeringDB, CAIDA (whose datasets carry their own acceptable use agreement), APNIC Labs, IODA and OFAC.
