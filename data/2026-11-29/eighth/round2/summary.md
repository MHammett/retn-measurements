## Job R: ping, nearest probes

| Target | Answered | Nearest probes (RTT ms, country, lat, lon) |
|---|---:|---|
| 87.245.232.53 | 0 of 58 |  |
| 87.245.234.197 | 0 of 58 |  |
| 87.245.238.32 | 58 of 58 | 27.9 UZ 41.30,69.24, 28.7 EE 59.46,24.69, 29.9 FI 61.49,23.76 |
| 87.245.232.238 | 58 of 58 | 45.7 UZ 40.54,70.95, 47.4 LV 56.92,24.14, 48.2 LV 56.95,24.11 |
| 87.245.234.79 | 0 of 58 |  |
| 46.46.128.66 | 56 of 58 | 2.0 RU 55.76,37.62, 2.6 RU 55.80,37.48, 9.5 RU 59.91,30.41 |
| 46.46.128.113 | 56 of 58 | 1.6 RU 55.76,37.62, 1.7 RU 55.80,37.48, 9.3 RU 59.91,30.41 |
| 185.22.182.25 | 58 of 58 | 1.1 RU 59.89,30.33, 1.1 RU 59.91,30.41, 8.6 FI 61.49,23.76 |
| 87.245.228.242 | 0 of 58 |  |
| 87.245.244.16 | 0 of 58 |  |

## Job H: traceroutes to the unplaced handoff hops (last mapped hops before the target)

- 178.210.33.195: 33 of 35 traces reached it. Last hop before it (address, network, country, traces): 5.187.73.94 None None x16; 5.187.73.124 None None x5; 216.66.80.70 Hurricane Electric US x3; 5.187.73.128 None None x3
- 178.210.33.239: 33 of 35 traces reached it. Last hop before it (address, network, country, traces): 5.187.73.94 None None x16; 5.187.73.124 None None x5; 216.66.80.70 Hurricane Electric US x3; 5.187.73.128 None None x3
- 195.16.47.147: 33 of 35 traces reached it. Last hop before it (address, network, country, traces): 79.104.225.213 None None x12; 79.104.225.215 None None x11; 80.81.192.243 IX DE-CIX Frankfurt None x2; 85.29.131.244 AS21299 Kar-Tel LLC KZ x2
- 2a01:620:1:2291::2: 32 of 35 traces reached it. Last hop before it (address, network, country, traces): 2001:7f8:20:101::208:238 IX MSK-IX Moscow None x21; 2001:7f8::3065:0:1 IX DE-CIX Frankfurt None x2; 2a01:620:1:20bd::1 Rostelecom RU x2; 2a00:800::37 AS1257 Tele2 Sverige AB SE x1
- 2a01:620:1:9035::2: 4 of 35 traces reached it. Last hop before it (address, network, country, traces): 2a00:12f8:500:5::1 Kazakhtelecom KZ x1; 2a00:12f8:900:4::1 Kazakhtelecom KZ x1; 2a00:12f8:1100:3::1 Kazakhtelecom KZ x1; 2a00:12f8:2100::1 Kazakhtelecom KZ x1

## Job U: US ordinary probes to national networks of Central Asia and the Caucasus

| Target | Traces | Reached | Cross AS9002 | Russian-registered network on path | Median RTT (ms) |
|---|---:|---:|---:|---:|---:|
| AS9198 Kazakhtelecom KZ (178.88.0.1) | 139 | 139 | 2 | 42 | 209 |
| AS41798 Transtelecom KZ (91.185.0.1) | 139 | 139 | 91 | 0 | 185 |
| AS28910 Uzbektelekom UZ (195.69.188.1) | 139 | 0 | 2 | 41 | n/a |
| AS8449 ElCat KG (212.42.96.1) | 139 | 139 | 3 | 47 | 197 |
| AS51346 Tojiktelecom TJ (185.177.0.1) | 139 | 138 | 1 | 14 | 206 |
| AS12297 Telecom Armenia AM (46.71.0.1) | 139 | 0 | 0 | 0 | n/a |
| AS35805 Silknet GE (178.134.0.1) | 139 | 139 | 0 | 0 | 187 |
| AS29049 Delta Telecom AZ (31.170.224.1) | 139 | 139 | 2 | 1 | 186 |

First Russian-registered network on path (network before, Russian network, exchange LAN), by target:

| Target | Network before | Russian-registered network | Exchange LAN | Traces |
|---|---|---|---|---:|
| AS28910 Uzbektelekom UZ | Hurricane Electric | Rostelecom | no exchange LAN visible | 37 |
| AS28910 Uzbektelekom UZ | GTT | RASCOM | no exchange LAN visible | 3 |
| AS28910 Uzbektelekom UZ | PCCW | RASCOM | no exchange LAN visible | 1 |
| AS29049 Delta Telecom AZ | PCCW | RASCOM | no exchange LAN visible | 1 |
| AS51346 Tojiktelecom TJ | Lumen | VimpelCom | no exchange LAN visible | 9 |
| AS51346 Tojiktelecom TJ | GTT | VimpelCom | no exchange LAN visible | 5 |
| AS8449 ElCat KG | Lumen | VimpelCom | no exchange LAN visible | 19 |
| AS8449 ElCat KG | Arelion | TTK | no exchange LAN visible | 13 |
| AS8449 ElCat KG | GTT | VimpelCom | no exchange LAN visible | 6 |
| AS8449 ElCat KG | Zayo | TTK | IX DE-CIX Frankfurt | 4 |
| AS8449 ElCat KG | AS137409 GSL Networks Pty LTD | TTK | IX NL-ix | 1 |
| AS8449 ElCat KG | AS50629 LWLcom GmbH | VimpelCom | no exchange LAN visible | 1 |
| AS8449 ElCat KG | Zayo | TTK | no exchange LAN visible | 1 |
| AS8449 ElCat KG | AS21699 IO INC | VimpelCom | no exchange LAN visible | 1 |
| AS8449 ElCat KG | PCCW | TTK | no exchange LAN visible | 1 |
| AS9198 Kazakhtelecom KZ | Hurricane Electric | AS43727 JSC KVANT-TELEKOM | no exchange LAN visible | 41 |
| AS9198 Kazakhtelecom KZ | Cogent | Rostelecom | IX DE-CIX Frankfurt | 1 |
