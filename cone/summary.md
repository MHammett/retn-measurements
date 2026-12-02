# RETN (AS9002) customer cone by country

Prepared Nov 28, 2026 for mikehammett.net `retn-commerce-ban`. Research only.

## Datasets (each figure below names one of these)

| Tag | Dataset | Date |
|---|---|---|
| REL | CAIDA AS Relationships, serial-2 (`as-rel2`): p2c/p2p inferences | 2026-11-01 monthly snapshot |
| PPDC | CAIDA AS Relationships, serial-1 `ppdc-ases`: provider/peer-observed customer cones (the data behind CAIDA ASRank) | 2026-11-01 |
| ORG | CAIDA `as-org2info`: ASN to organisation and registrant country | 2026-11-01 |
| PFX | Routeviews `rv2` prefix2as, IPv4 only (MOAS prefixes split evenly; nested prefixes counted once per ASN) | 2026-11-27 12:00 UTC |
| RS | RIPEstat `announced-prefixes` for AS9002 (default peer threshold; window 2026-11-14 to 2026-11-28), and `whois` for AS9002 | queried 2026-11-28 |
| DEL | RIPE NCC `delegated-ripencc-latest` (header serial date 2026-11-27) | 2026-11-27 |

**Read these first.** (1) CAIDA relationships are *inferences* from public BGP data, not contracts: a "customer" here is a network CAIDA's algorithm infers buys transit from AS9002. (2) ORG country is the *registrant's* country, not where a network operates. A "GB" network can run in Russia; an "RU" network can run abroad. (3) REL and PPDC are monthly snapshots from Nov 1, four weeks older than the Nov 28 ASRank and bgp.tools figures. (4) Group definitions: other CIS = AM, AZ, KG, MD, TJ, TM, UZ (GE and UA are shown separately); EU = the 27 member states (not GB, not CH/NO/RS). (5) IPv4 "originated" is what a network announces in BGP, which includes space it re-announces for its own customers; it is a size proxy, not a traffic measure.

## 1. Parsing and sanity check

All three live files parsed (the script needed no fix to parse them): REL 171,391 p2c edges (plus 508,787 p2p); ORG 123,113 ASNs; PFX 80,696 originating ASNs; PPDC 81,620 ASNs.

| Measure | This run | Reference (from the brief, not independently checked) |
|---|---:|---|
| Cone, PPDC (ppdc-ases, 2026-11-01) | **12,144 ASNs** (12,145 entries on the AS9002 line, including AS9002 itself) | CAIDA ASRank 12,133 (Nov 28, 2026) |
| Direct customers, REL (2026-11-01) | **1,166** (1,150 excluding 16 RETN-group ASNs) | bgp.tools 1,022 downstreams |
| Cone, naive transitive closure of REL p2c edges | 60,661 ASNs | bgp.tools 14,395 |

- **PPDC matches ASRank** to within 12 ASNs (0.1%), the residual being the Nov 1 vs Nov 28 snapshot. All 1,166 direct customers sit inside the PPDC cone. Every cone figure in this summary uses PPDC.
- **The first-pass script's cone (60,661) was about 5x too big, and that was a method gap, not a parse error.** `retn_cone.py` follows every inferred p2c edge recursively. CAIDA's cone only counts a network if a BGP path through AS9002 actually descends p2c links to it. In REL, several direct customers are large multi-provider carriers whose recursive cones each reach 58,000+ ASNs (AS58453 China Mobile Intl 58,824; AS8966 Etisalat 58,735; AS4826 Vocus 58,633; AS7473 Singtel 57,603; AS7713 Telkom Indonesia 57,557), i.e. nearly every non-Tier-1 network, via chains such as AS8966 > AS15802 > AS15412 and AS4826 > AS2764 > AS8220 (COLT). One mis-inferred or non-transit p2c edge inside such a chain pulls in a whole region. The script's number is kept in `cone/summary_auto.md` as an upper bound only and should not be quoted.
- **The remaining gap to bgp.tools (14,395 vs 12,144, +19%)** is not explained by anything I could test: bgp.tools runs its own relationship inference and its own date. bgp.tools and ASRank themselves could not be reached from this environment, so both reference numbers are copied from the brief. Direct customers: REL's 1,166 vs 1,022 is a 14% gap, plausibly CAIDA counting RETN's own sibling ASNs (16) and more inferred edges; unverified.

## 2a. Top 25 direct customers by originated IPv4 (REL 2026-11-01, PFX 2026-11-27, ORG 2026-11-01)

"Other providers" is the number of additional providers CAIDA infers for that customer (REL). Many of these are large networks that buy from dozens of upstreams, so RETN is a minor supplier to them. The list is therefore a list of *large networks CAIDA infers a link with*, not of RETN's biggest revenue accounts.

| # | ASN | Organisation (as2org) | Country | IPv4 originated | Other providers |
|---:|---:|---|---|---:|---:|
| 1 | AS20940 | Akamai International B.V. | NL | 13,880,768 | 103 |
| 2 | AS5607 | Sky UK Limited | GB | 6,614,016 | 6 |
| 3 | AS45102 | Alibaba (US) Technology Co., Ltd. | US | 5,828,224 | 46 |
| 4 | AS16276 | OVH SAS | FR | 4,692,480 | 20 |
| 5 | AS16625 | Akamai Technologies, Inc. | US | 4,439,552 | 3 |
| 6 | AS7713 | Telekomunikasi Indonesia (PT) | ID | 4,276,224 | 11 |
| 7 | AS132203 | Shenzhen Tencent Computer Systems Company Limited | CN | 2,212,480 | 32 |
| 8 | AS9924 | Taiwan Fixed Network, Telco and Network Service Provider. | TW | 1,892,096 | 10 |
| 9 | AS9304 | HGC Global Communications Limited | HK | 1,808,256 | 16 |
| 10 | AS4780 | Digital United Inc. | TW | 1,714,944 | 6 |
| 11 | AS5483 | Magyar Telekom Plc. | HU | 1,652,736 | 3 |
| 12 | AS1680 | Cellcom Fixed Line Communication L.P | IL | 1,574,912 | 8 |
| 13 | AS9198 | JSC Kazakhtelecom | KZ | 1,483,264 | 12 |
| 14 | AS47583 | Hostinger International Limited | CY | 1,427,456 | 25 |
| 15 | AS6619 | SamsungSDS Inc. | KR | 1,294,592 | 14 |
| 16 | AS5391 | Hrvatski Telekom d.d. | HR | 1,126,656 | 6 |
| 17 | AS6697 | Republican Unitary Telecommunication Enterprise Beltelecom | BY | 1,068,800 | 9 |
| 18 | AS8866 | Vivacom Bulgaria EAD | BG | 1,042,688 | 7 |
| 19 | AS14593 | Space Exploration Technologies Corporation | US | 1,006,080 | 53 |
| 20 | AS8717 | A1 Bulgaria EAD | BG | 975,872 | 6 |
| 21 | AS15895 | "Kyivstar" PJSC | UA | 941,568 | 3 |
| 22 | AS21334 | 2Connect Telecommunications Infrastructure & Network Services Ltd. | HU | 886,528 | 1 |
| 23 | AS8400 | TELEKOM SRBIJA a.d. | RS | 823,808 | 4 |
| 24 | AS5603 | Telekom Slovenije, d.d. | SI | 785,152 | 5 |
| 25 | AS4657 | Starhub Ltd. | SG | 715,264 | 8 |

Full list: `direct_customers.csv`. Cone list: `cone_ppdc.csv`.

## 2b. Share by country group

**Direct customers**: 1,166 ASNs, 92,412,001 IPv4 originated (REL, PFX, ORG). Includes 16 RETN-group ASNs (see 2c); excluding them the shares move by under 0.2 points (RU 26.7%, US 3.1%).

| Group | ASNs | % of ASNs | IPv4 originated | % of IPv4 |
|---|---:|---:|---:|---:|
| RU | 310 | 26.6% | 5,374,122 | 5.8% |
| BY | 4 | 0.3% | 1,071,616 | 1.2% |
| KZ | 6 | 0.5% | 1,591,296 | 1.7% |
| Other CIS | 24 | 2.1% | 1,018,880 | 1.1% |
| (GE, shown apart) | 7 | 0.6% | 18,432 | 0.0% |
| UA | 126 | 10.8% | 4,270,208 | 4.6% |
| EU-27 | 444 | 38.1% | 35,405,690 | 38.3% |
| CN/HK | 22 | 1.9% | 5,237,760 | 5.7% |
| US | 37 | 3.2% | 13,494,868 | 14.6% |
| Rest of world | 186 | 16.0% | 24,929,129 | 27.0% |

**Whole cone** (PPDC cone, 12,144 ASNs, 235,077,065 IPv4 originated; PFX, ORG):

| Group | ASNs | % of ASNs | IPv4 originated | % of IPv4 |
|---|---:|---:|---:|---:|
| RU | 2,468 | 20.3% | 16,546,895 | 7.0% |
| BY | 107 | 0.9% | 1,781,760 | 0.8% |
| KZ | 167 | 1.4% | 3,547,392 | 1.5% |
| Other CIS | 433 | 3.6% | 2,587,904 | 1.1% |
| (GE, shown apart) | 20 | 0.2% | 72,576 | 0.0% |
| UA | 1,106 | 9.1% | 6,617,088 | 2.8% |
| EU-27 | 3,104 | 25.6% | 49,095,407 | 20.9% |
| CN/HK | 141 | 1.2% | 24,397,098 | 10.4% |
| US | 325 | 2.7% | 53,741,614 | 22.9% |
| Rest of world | 4,273 | 35.2% | 76,689,331 | 32.6% |

Reading it: by head-count RU is the largest single country in the cone (about one ASN in five), but by address space the cone is EU, US and rest-of-world heavy. US-registered networks are 2.7% of cone ASNs but 22.9% of cone addresses (large content and cloud networks). The 15 cone ASNs with no as2org country are counted in "Rest of world". Address shares can overcount slightly where a customer announces more-specifics of a different cone member's space.

## 2c. RU-registered ASNs in the cone and JSC RETNNet

**RETNNet has its own ASNs; the Russian network does not run under AS9002.** RIPEstat `whois` (RS, 2026-11-28) shows AS9002 (`RETN-AS`) with `org: ORG-RL19-RIPE`; ORG labels that organisation "RETN Limited", registrant country **GB**. A name search of ORG (names containing RETN or РЕТН, in the organisation name or the AS name) finds JSC "RetnNet" as a separate organisation, `ORG-CA1293-RIPE`, country **RU**, holding four ASNs:

| ASN | AS name | Direct customer of AS9002 (REL)? | CAIDA providers (REL) | PPDC cone size | IPv4 originated (PFX) |
|---:|---|---|---|---:|---:|
| AS57304 | RETNRU-AS | yes | AS6797, AS9002 | 2,714 | 14,592 |
| AS29470 | RETNRU-MSK-AS | yes | AS9002, AS57304, AS197535 | 2 | 15,360 |
| AS198947 | RETNRU-SPB-AS | yes | AS9002, AS57304 | 1 | 3,072 |
| AS199966 | PROGNOZ-AS | no (customer of AS57304 and AS9049) | AS9049, AS57304 | 1 | 1,024 |

All four are in AS9002's PPDC cone. So 4 of the cone's 2,468 RU-registered ASNs are RETN's own Russian subsidiary. They are not arm's-length customers: AS9002's own group is counted as its customer.

**The RU part of the cone is overwhelmingly reached through RETNNet's AS57304.** 2,406 of the 2,468 RU-registered cone ASNs (97.5%, holding 16.39M of the 16.55M RU IPv4, 99.1%) also sit inside the PPDC cones of the four RETNNet ASNs; only 62 do not. Of the 307 other RU direct customers, 294 have AS57304 as another inferred provider and 299 are in AS57304's cone. So CAIDA's picture is that AS9002 is linked to Russian networks mostly *through* RETNNet, and the 310 "RU direct customers" overlap heavily with RETNNet's own customers. Whether that is real dual-sourcing or the inference attaching AS9002 to customers it only reaches via AS57304 cannot be told from these files; unverified.

**Does AS9002 itself originate RU-registered prefixes? Yes, a little.** Prefixes originated by AS9002 (union of RS announced-prefixes and PFX; country per DEL):

| Delegated country | IPv4 addresses | Prefixes |
|---|---:|---|
| GB | 23,808 | 87.245.208.0/21, 87.245.224.0/19, 89.19.36.0/22, 94.158.240.0/22, 139.45.192.0/19, 185.13.152.0/22, 185.82.8.0/22, 193.109.100.0/22, 213.108.245.0/24 |
| RU | **1,280** | 81.19.134.0/24 (RS and PFX), 31.128.32.0/22 (PFX only) |
| FI | 256 | 85.136.179.0/24 |
| no RIPE NCC record | 1,536 | 104.121.64.0/23, 104.121.66.0/23, 104.121.68.0/23 (PFX only; not in DEL, so likely non-RIPE space; registry **not checked**) |

That is 1,280 of 26,880 IPv4 addresses (4.8%) in the Routeviews view, or 256 of 24,320 (1.1%) in the narrower RIPEstat view. AS9002 also announces `2a02:2d8::/32` (IPv6; country not checked). RS and PFX disagree on four prefixes (RS lists 12 prefixes over a two-week window; PFX shows 15 on Nov 27): the extra ones may be recent announcements or low-visibility ones; unverified. DEL country is the registrant's recorded country, not proof the prefix is used in Russia.

Not checked: whether PeeringDB's "33 Russian facilities" for AS9002 (notes.md) are operated by AS9002 or by AS57304; PeeringDB was not reachable from this environment. The RIPE database object for `ORG-RL19-RIPE` itself was also not fetched (RIPEstat `whois` does not serve org objects); the link AS9002 > ORG-RL19-RIPE is confirmed from the aut-num record, and the org's name and country come from ORG.

RETN also holds other AS numbers (RETN-US AS14947, RETN-UA AS25462, RETN-LV AS28886, RETN-KZ AS44877, RETN-AM AS51327, RETN-GE AS60392, and APAC/AE/IT/TR/UZ entities). 16 of them are direct customers of AS9002 in REL (AS214845 RETN-UZ has no inferred relationships). `retn_asns.md` lists all.

## 2d. US-registered direct customers (REL, ORG; 2026-11-01)

37 ASNs, 13,494,868 IPv4 originated. One of them is **AS14947 RETN US LLC**, the named entity in the order, which CAIDA shows with AS9002 as its only provider. Of the other 36, **one has no other provider inferred**: AS50979 ROUTE 95 LLC (3,840 IPv4). Table, largest first (full detail in `us_direct.md`):

| ASN | Organisation | IPv4 | Other CAIDA providers |
|---:|---|---:|---|
| AS45102 | Alibaba (US) Technology Co., Ltd. | 5,828,224 | 46 (incl. AS174, 701, 1299, 2914, 3356) |
| AS16625 | Akamai Technologies, Inc. | 4,439,552 | 3: AS9498, AS20940, AS55836 |
| AS14593 | Space Exploration Technologies Corporation | 1,006,080 | 53 (incl. AS1299, 2914, 3257, 3356) |
| AS19527 | Google LLC | 612,778 | 17 (incl. AS174, 1299, 3356, 6453) |
| AS54113 | Fastly, Inc. | 383,232 | 63 |
| AS19551 | Incapsula Inc | 237,184 | 38 |
| AS9294 | GNET INC. | 221,440 | 6: AS2914, 3491, 18013, 22427, 23764, 58453 |
| AS24429 | Alibaba (US) Technology Co., Ltd. | 182,912 | 90 |
| AS63199 | CDS Global Cloud Co., Ltd | 148,010 | 24 |
| AS46562 | Performive LLC | 114,176 | 3: AS174, AS3257, AS15830 |
| AS932 | XNNET LLC | 84,736 | 9 |
| AS204957 | ROUTE 95 LLC | 43,520 | 10 |
| AS6507 | Riot Games, Inc | 22,016 | 19 |
| AS398704 | STACKS INC | 19,712 | 12 |
| AS25393 | Internet Invest, Ltd. | 18,048 | 1: AS12741 |
| AS14576 | Hosting Solution Ltd. | 15,872 | 3: AS6939, AS49127, AS57304 (RETNNet) |
| AS21100 | ROUTE 95 LLC | 14,848 | 6 |
| AS28907 | Internet Invest, Ltd. | 14,208 | 4 |
| AS30081 | CacheFly | 13,824 | 16 |
| AS32590 | Valve Corporation | 13,568 | 26 |
| AS212336 | ByteVirt LLC | 12,544 | 5 |
| AS917 | Misaka Network, Inc. | 9,216 | 9 |
| AS59729 | ROUTE 95 LLC | 7,424 | 3 |
| AS401443 | WAP.AC LLC | 4,864 | 4 |
| AS396998 | Path Network, Inc. | 3,840 | 1: AS3257 |
| **AS50979** | **ROUTE 95 LLC** | 3,840 | **none inferred** |
| AS41625 | Express Teleservice Corp | 3,584 | 8 |
| AS8254 | GREEN FLOID LLC | 3,328 | 3 |
| AS202756 | RFE/RL, INC. | 2,816 | 13 |
| AS206980 | AntiDDoS Solutions LLC | 2,048 | 8 (incl. AS57304 RETNNet) |
| AS57578 | Misaka Network, Inc. | 1,536 | 4 (incl. AS57304 RETNNet) |
| AS36182 | Accretive Networks | 1,536 | 6 |
| AS12198 | JSMSR Network | 1,280 | 3 |
| **AS14947** | **RETN US LLC** | 1,024 | **none (RETN's own US entity)** |
| AS983 | Akari Networks LLC | 768 | 10 |
| AS60527 | Xsolla (USA), Inc | 768 | 2: AS13335, AS15830 |
| AS112 | DNS-OARC | 512 | 36 |

Caveats: "other provider" means CAIDA infers another p2c link in REL; it does not show the customer has live capacity on it, and a thin list (e.g. AS25393, AS396998, AS46562, AS16625 with 1-3) means little redundancy is *visible*. Three US customers (AS14576, AS206980, AS57578) list AS57304 (RETNNet) as an alternative provider, so their "second provider" is another RETN-group network. Registrant country "US" says nothing about where the traffic sits: Alibaba (US), Akamai, Google, SpaceX, Fastly and Valve are global networks that RETN reaches via many carriers.

## 2e. Single-homed customers (RETN the only inferred provider; REL 2026-11-01, ORG, PFX)

46 direct customers have AS9002 as their only inferred provider (145,920 IPv4 originated). **10 of the 46 are RETN's own ASNs** (AS14947 US, AS25462, AS209447, AS214455, AS44877 KZ, AS60392 GE, AS133405 JP, AS134518 HK, AS139903 TW, AS150003 SG). **That leaves 36 third-party single-homed networks, 136,192 IPv4 (0.15% of the 92.4M originated by direct customers).**

| Group | Third-party single-homed ASNs | IPv4 originated |
|---|---:|---:|
| RU | 1 | 896 |
| BY | 0 | 0 |
| KZ | 0 | 0 |
| Other CIS | 1 (AM) | 9,216 |
| GE | 0 | 0 |
| UA | 2 | 8,704 |
| EU-27 | 21 | 64,768 |
| CN/HK | 0 | 0 |
| **US** | **1 (AS50979 ROUTE 95 LLC)** | **3,840** |
| Rest of world | 10 | 48,768 |

By country (third-party only): LV 7, HU 5, DE 3, IT 3, GB 2, TW 2, UA 2, SC 2, SG 1, JO 1, RO 1, EE 1, AM 1, PA 1, VG 1, ES 1, RU 1, US 1. Largest: AS38845 Fu Jen Catholic University (TW, 32,768), AS41627 Pick-Up Ltd (HU, 19,456), AS218809 Yadda OU (EE, 14,080), AS44702 Jordanian European Internet Services (JO, 11,264), AS197189 Terminal Pahest LLC (AM, 9,216), AS13053 LLC Priocom (UA, 8,192). Full table: `single_by_country.md`, `single_top15.md`.

What this means for US traffic after Jan 1, 2027: the single-homed set is **small and low-volume by address count** (about 0.15% of direct-customer address space) and almost none of it is in the countries of the article's focus (one RU ASN of 896 addresses, no BY, no KZ, no CN/HK). The largest single-homed concentration is EU (21 of 36). Single-homing here means *CAIDA infers one provider*; a network can still have an invisible backup, or can be a customer-of-customer whose only path is through a multi-homed direct customer (those downstream ASNs are not in this count). The widely multi-homed bulk of the cone (the other ~1,100 direct customers and the PPDC cone behind them) has other paths. These figures do not measure traffic volume, and CAIDA's inference of "only provider" for small networks is the least reliable part of the dataset.

## 3. Flagged as unverified

- ASRank (12,133) and bgp.tools (14,395 cone, 1,022 downstreams) are the brief's figures; their sites were not reachable here.
- REL and PPDC are the Nov 1 snapshot, not Nov 28.
- Whether the 9002-to-RU-ASN edges (294 of 307 with AS57304 also upstream) are real transit or inference artifacts.
- The three 104.121.64.0/21-area prefixes' registry and the IPv6 prefix's country.
- PeeringDB facility counts (notes.md) and the live RIPE DB org object.
- Registrant country is as2org's (mostly RIR WHOIS); 15 cone ASNs and 0 direct customers have none.

## Files in this folder

`direct_customers.csv`, `cone_ppdc.csv`, `top25.md`, `share_*.md`, `retn_asns.md`, `as9002_prefixes.md`, `us_direct.md`, `single_by_country.md`, `single_top15.md`, `numbers.json`, `ripestat_announced_prefixes_AS9002.json`, `summary_auto.md` (first-pass script output; its "whole cone" section is the naive 60,661 upper bound). Reproduce with `retn_cone.py` then `retn_analysis.py` (same folder).
