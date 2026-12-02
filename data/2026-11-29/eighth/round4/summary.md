# Round 4: users in RETN-served countries reaching US networks

Share of traceroutes that cross AS9002, by country and target group. Customers = eight US-registered AS9002 customers (CAIDA); controls = 1.1.1.1, 8.8.8.8, Amazon S3.

| Country | Probes | Group | Traces | Reached | Cross AS9002 | Most common network after AS9002 | Median RTT crossing (ms) | Median RTT not crossing (ms) |
|---|---:|---|---:|---:|---:|---|---:|---:|
| UA | 10 | customers | 80 | 30 | 17 (21%) | no mapped hop after AS9002 12, GTT 3 | 265 | 203 |
| UA | 10 | controls | 30 | 30 | 3 (10%) | Amazon 3 | 113 | 21 |
| KZ | 8 | customers | 48 | 18 | 11 (23%) | no mapped hop after AS9002 6, AS54113 Fastly, Inc. 3 | 70 | 237 |
| KZ | 8 | controls | 18 | 18 | 2 (11%) | Amazon 2 | 176 | 80 |
| UZ | 3 | customers | 24 | 9 | 9 (38%) | AS54113 Fastly, Inc. 3, GTT 3 | 92 | 252 |
| UZ | 3 | controls | 9 | 9 | 8 (89%) | Cloudflare 3, Google 3 | 79 | 173 |
| AM | 4 | customers | 32 | 12 | 4 (12%) | no mapped hop after AS9002 4 | n/a | 263 |
| AM | 4 | controls | 12 | 12 | 0 (0%) | none | n/a | 47 |
| GE | 6 | customers | 48 | 18 | 8 (17%) | no mapped hop after AS9002 6, AS54113 Fastly, Inc. 2 | 65 | 224 |
| GE | 6 | controls | 18 | 18 | 0 (0%) | none | n/a | 39 |
| MD | 5 | customers | 40 | 15 | 5 (12%) | no mapped hop after AS9002 5 | n/a | 220 |
| MD | 5 | controls | 15 | 15 | 2 (13%) | AS25462 RETN Limited 1, Amazon 1 | 72 | 16 |
| AZ | 3 | customers | 24 | 9 | 3 (12%) | no mapped hop after AS9002 3 | n/a | 197 |
| AZ | 3 | controls | 9 | 9 | 0 (0%) | none | n/a | 38 |
| KG | 1 | customers | 8 | 3 | 8 (100%) | GTT 3, no mapped hop after AS9002 2 | 231 | n/a |
| KG | 1 | controls | 3 | 3 | 2 (67%) | Cloudflare 1, Amazon 1 | 118 | 87 |

## By target (all countries)

| Target | Traces | Cross AS9002 | Countries crossing | Median RTT crossing | Median RTT not crossing |
|---|---:|---:|---|---:|---:|
| Google LLC (AS9002 customer) (34.112.0.1) | 38 | 4 (11%) | KZ 2, UA 1, KG 1 | n/a | n/a |
| Akamai (customer) (23.10.128.1) | 38 | 2 (5%) | UA 1, KG 1 | n/a | n/a |
| Fastly (customer) (151.101.0.1) | 38 | 9 (24%) | UZ 3, KZ 3, GE 2, KG 1 | 85 | 35 |
| Riot Games (customer) (104.160.128.1) | 38 | 3 (8%) | UA 2, KG 1 | n/a | n/a |
| Valve (customer) (192.69.96.1) | 38 | 5 (13%) | UZ 3, UA 1, KG 1 | n/a | n/a |
| SpaceX (customer) (206.214.224.1) | 38 | 2 (5%) | UA 1, KG 1 | 199 | 220 |
| Incapsula (customer) (103.225.240.1) | 38 | 2 (5%) | UA 1, KG 1 | 391 | 400 |
| RETN US LLC (209.46.48.1) | 38 | 38 (100%) | UA 10, KZ 6, GE 6, MD 5, AM 4 | n/a | n/a |
| Cloudflare DNS (control) (1.1.1.1) | 38 | 4 (11%) | UZ 3, KG 1 | 71 | 4 |
| Google DNS (control) (8.8.8.8) | 38 | 4 (11%) | UZ 3, MD 1 | 76 | 38 |
| Amazon S3 us-east-1 (control) (s3.us-east-1.amazonaws.com) | 38 | 9 (24%) | UA 3, KZ 2, UZ 2, MD 1, KG 1 | 165 | 147 |

## Same country and target: paths through RETN against paths that avoid it

| Country | Target | Through RETN (n, median ms) | Avoiding RETN (n, median ms) | Difference (ms) |
|---|---|---|---|---:|
| UA | Amazon S3 us-east-1 (control) | 3, 113 | 7, 130 | +17 |
| KZ | Fastly (customer) | 3, 70 | 3, 96 | +27 |
| KZ | Amazon S3 us-east-1 (control) | 2, 176 | 4, 175 | -2 |
| GE | Fastly (customer) | 2, 65 | 4, 41 | -23 |

Across 4 country-target cells with at least two paths of each kind, the median difference (avoiding minus through RETN) is +8 ms.
