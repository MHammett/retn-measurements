# AS9002 customer cone by country

Data: 20261101.as-rel2.txt.bz2, 20261101.as-org2info.jsonl.gz, routeviews-rv2-20261127-1200.pfx2as.gz.
Country is the CAIDA as2org organization country (where the registrant is, not where the network operates).
Relationships are CAIDA's inferences from public BGP data, not contracts.

## Direct customers

1166 ASNs, 92,412,001 originated IPv4 addresses.

| Country | ASNs | Share of ASNs | IPv4 addresses | Share of addresses |
|---|---|---|---|---|
| RU | 310 | 26.6% | 5,374,122 | 5.8% |
| UA | 126 | 10.8% | 4,270,208 | 4.6% |
| IT | 69 | 5.9% | 1,822,592 | 2.0% |
| DE | 54 | 4.6% | 1,176,832 | 1.3% |
| PL | 54 | 4.6% | 1,154,560 | 1.2% |
| GB | 54 | 4.6% | 7,054,208 | 7.6% |
| US | 37 | 3.2% | 13,494,868 | 14.6% |
| BG | 36 | 3.1% | 2,717,696 | 2.9% |
| LV | 36 | 3.1% | 372,224 | 0.4% |
| EE | 31 | 2.7% | 269,440 | 0.3% |
| NL | 30 | 2.6% | 14,296,272 | 15.5% |
| LT | 26 | 2.2% | 719,360 | 0.8% |
| CH | 19 | 1.6% | 327,040 | 0.4% |
| HK | 19 | 1.6% | 3,019,904 | 3.3% |
| RO | 18 | 1.5% | 214,016 | 0.2% |
| SG | 18 | 1.5% | 1,684,582 | 1.8% |
| TR | 17 | 1.5% | 347,264 | 0.4% |
| HU | 16 | 1.4% | 3,705,344 | 4.0% |
| CY | 13 | 1.1% | 1,455,104 | 1.6% |
| ES | 11 | 0.9% | 74,112 | 0.1% |
| TW | 11 | 0.9% | 3,847,936 | 4.2% |
| AT | 10 | 0.9% | 233,216 | 0.3% |
| AM | 9 | 0.8% | 28,416 | 0.0% |
| ID | 9 | 0.8% | 4,672,768 | 5.1% |
| FR | 9 | 0.8% | 4,784,042 | 5.2% |

## Direct customers with RETN as their only provider

46 ASNs, 145,920 originated IPv4 addresses.

| Country | ASNs | Share of ASNs | IPv4 addresses | Share of addresses |
|---|---|---|---|---|
| LV | 7 | 15.2% | 14,592 | 10.0% |
| GB | 5 | 10.9% | 5,376 | 3.7% |
| HU | 5 | 10.9% | 27,904 | 19.1% |
| DE | 3 | 6.5% | 2,560 | 1.8% |
| IT | 3 | 6.5% | 2,816 | 1.9% |
| TW | 3 | 6.5% | 33,536 | 23.0% |
| UA | 2 | 4.3% | 8,704 | 6.0% |
| US | 2 | 4.3% | 4,864 | 3.3% |
| SC | 2 | 4.3% | 2,304 | 1.6% |
| SG | 2 | 4.3% | 384 | 0.3% |
| JP | 1 | 2.2% | 256 | 0.2% |
| JO | 1 | 2.2% | 11,264 | 7.7% |
| RO | 1 | 2.2% | 2,304 | 1.6% |
| EE | 1 | 2.2% | 14,080 | 9.6% |
| AM | 1 | 2.2% | 9,216 | 6.3% |
| KZ | 1 | 2.2% | 256 | 0.2% |
| PA | 1 | 2.2% | 512 | 0.4% |
| VG | 1 | 2.2% | 768 | 0.5% |
| GE | 1 | 2.2% | 768 | 0.5% |
| ES | 1 | 2.2% | 512 | 0.4% |
| HK | 1 | 2.2% | 2,048 | 1.4% |
| RU | 1 | 2.2% | 896 | 0.6% |

## Whole customer cone, NAIVE transitive closure of inferred p2c edges (upper bound; see retn_analysis.py for the ppdc cone)

60661 ASNs, 2,085,599,609 originated IPv4 addresses.

| Country | ASNs | Share of ASNs | IPv4 addresses | Share of addresses |
|---|---|---|---|---|
| BR | 8124 | 13.4% | 54,297,216 | 2.6% |
| US | 8036 | 13.2% | 826,254,014 | 39.6% |
| RU | 4922 | 8.1% | 46,152,100 | 2.2% |
| ID | 2943 | 4.9% | 11,907,456 | 0.6% |
| IN | 2828 | 4.7% | 33,355,092 | 1.6% |
| AU | 1664 | 2.7% | 40,776,880 | 2.0% |
| BD | 1572 | 2.6% | 2,202,880 | 0.1% |
| DE | 1572 | 2.6% | 55,508,935 | 2.7% |
| UA | 1518 | 2.5% | 8,172,032 | 0.4% |
| GB | 1400 | 2.3% | 44,668,061 | 2.1% |
| PL | 1226 | 2.0% | 6,577,962 | 0.3% |
| KR | 918 | 1.5% | 112,659,269 | 5.4% |
| NL | 814 | 1.3% | 31,381,230 | 1.5% |
| IT | 804 | 1.3% | 12,707,840 | 0.6% |
| RO | 798 | 1.3% | 5,133,824 | 0.2% |
| FR | 790 | 1.3% | 13,660,746 | 0.7% |
| TR | 784 | 1.3% | 13,053,440 | 0.6% |
| AR | 744 | 1.2% | 2,662,144 | 0.1% |
| HK | 721 | 1.2% | 19,814,678 | 1.0% |
| ES | 697 | 1.1% | 5,807,744 | 0.3% |
| BG | 657 | 1.1% | 4,856,064 | 0.2% |
| CA | 653 | 1.1% | 15,072,088 | 0.7% |
| CN | 624 | 1.0% | 310,697,033 | 14.9% |
| CH | 586 | 1.0% | 11,185,680 | 0.5% |
| ZA | 562 | 0.9% | 19,684,454 | 0.9% |

## US-registered direct customers

37 ASNs: AS112 (DNS-OARC), AS917 (Misaka Network, Inc.), AS932 (XNNET LLC), AS983 (Akari Networks LLC), AS6507 (Riot Games, Inc), AS8254 (GREEN FLOID LLC), AS9294 (GNET INC.), AS12198 (JSMSR Network), AS14576 (Hosting Solution Ltd.), AS14593 (Space Exploration Technologies Corporation), AS14947 (RETN US LLC), AS16625 (Akamai Technologies, Inc.), AS19527 (Google LLC), AS19551 (Incapsula Inc), AS21100 (ROUTE 95 LLC), AS24429 (Alibaba (US) Technology Co., Ltd.), AS25393 (Internet Invest, Ltd.), AS28907 (Internet Invest, Ltd.), AS30081 (CacheFly), AS32590 (Valve Corporation), AS36182 (Accretive Networks), AS41625 (Express Teleservice Corp), AS45102 (Alibaba (US) Technology Co., Ltd.), AS46562 (Performive LLC), AS50979 (ROUTE 95 LLC), AS54113 (Fastly, Inc.), AS57578 (Misaka Network, Inc.), AS59729 (ROUTE 95 LLC), AS60527 (Xsolla (USA), Inc), AS63199 (CDS Global Cloud Co., Ltd), AS202756 (RFE/RL, INC.), AS204957 (ROUTE 95 LLC), AS206980 (AntiDDoS Solutions LLC), AS212336 (ByteVirt LLC), AS396998 (Path Network, Inc.), AS398704 (STACKS INC), AS401443 (WAP.AC LLC)
