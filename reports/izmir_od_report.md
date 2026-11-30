# İzmir Multimodal Public Transport (PuT) OD Matrix Report

Generated automatically by `izmir/scripts/06_generate_od_report.py`.

---

## 1. Methodology & Calibration Summary

* **Spatial Zoning:** **891** transit-served neighborhood TAZs across **30** districts (preserving 100% of İzmir's **4,479,249** residents from `mahalle_nufus_2023.csv` and building stocks from `bina_sayilari_mahalle.csv`).
* **Network Skim:** 5-mode directed graph (**ESHOT Bus + İzmir Metro + İZBAN + Tram İzmir + İZDENİZ Ferry + 500 m walk transfers**), yielding **100.0%** graph reachability across all 793,881 OD pairs.
* **Observed 2023 Weekday Demand Control Totals (İzmirim Kart, 260 weekdays):**
  * Average weekday boardings: **1,768,277.0**
  * Average weekday transfers: **528,966.2** (observed transfer ratio = **0.2991**)
  * Target linked weekday PuT trips: **1,239,310.8**
* **Calibrated Doubly-Constrained Gravity Model (Furness IPF):**
  * Selected impedance decay: **$\beta^* = 0.025$** (Furness max marginal error = `2.86e-03`)
  * Modeled mean generalized trip time: **66.93 min** (mean straight-line distance: **15.82 km**)
  * Modeled transfer ratio: **0.3237** (on top 85.0% traced flows)

### Observed vs. Modeled Mode Share Fit
| mode | observed_2023_share_pct | modeled_share_pct | diff_pct_pts |
| --- | --- | --- | --- |
| bus | 62.47 | 68.17 | 5.7 |
| metro | 15.7 | 11.7 | -4.0 |
| izban | 14.11 | 19.32 | 5.21 |
| tram | 5.38 | 0.03 | -5.35 |
| ferry | 2.34 | 0.77 | -1.57 |

---

## 2. Top 20 Inter-District OD Corridors (Weekday Linked Trips)

| origin_district | dest_district | trips_weekday | mean_gen_time_min | distance_km | dominant_mode_chain |
| --- | --- | --- | --- | --- | --- |
| BUCA | KONAK | 22,116 | 44.49 | 5.34 | izban |
| KARABAĞLAR | KONAK | 20,918 | 37.62 | 4.66 | bus |
| BORNOVA | KONAK | 19,130 | 47.65 | 8.22 | metro |
| BUCA | KARABAĞLAR | 15,365 | 47.58 | 5.25 | bus |
| KARABAĞLAR | BUCA | 15,348 | 46.36 | 5.31 | bus |
| BUCA | BORNOVA | 13,743 | 66.71 | 9.36 | izban->metro |
| BAYRAKLI | BORNOVA | 12,210 | 45.54 | 6.04 | bus |
| KARABAĞLAR | BORNOVA | 12,150 | 62.26 | 12.38 | metro |
| KARŞIYAKA | KONAK | 11,641 | 51.44 | 7.31 | ferry->bus |
| BAYRAKLI | KONAK | 11,444 | 45.36 | 6.98 | bus |
| BORNOVA | BAYRAKLI | 11,253 | 44.83 | 5.85 | bus |
| BORNOVA | KARŞIYAKA | 11,043 | 57.49 | 10.42 | bus |
| BAYRAKLI | KARŞIYAKA | 10,972 | 34.62 | 5.02 | bus |
| BORNOVA | BUCA | 10,806 | 67.34 | 9.31 | bus |
| KARŞIYAKA | BORNOVA | 10,326 | 59.23 | 10.78 | izban->bus |
| KARŞIYAKA | ÇİĞLİ | 10,309 | 37.66 | 5.51 | bus |
| KONAK | BUCA | 10,210 | 43.01 | 4.97 | bus |
| KONAK | BORNOVA | 9,950 | 50.45 | 8.64 | metro |
| BORNOVA | KARABAĞLAR | 9,900 | 62.67 | 12.41 | metro |
| KARŞIYAKA | BAYRAKLI | 9,503 | 35.35 | 5.1 | izban |

### District Net Importers (Job / Activity Attractors) vs. Net Exporters (Residential Producers)

**Top 8 Net Importers (`destinations - origins > 0`)**
| district | pop_2023 | origins_weekday | destinations_weekday | net_inflow |
| --- | --- | --- | --- | --- |
| KONAK | 327,124 | 88,268 | 143,326 | 55,058 |
| MENDERES | 109,348 | 29,781 | 44,625 | 14,844 |
| SEFERİHİSAR | 58,570 | 16,536 | 25,309 | 8,773 |
| GÜZELBAHÇE | 38,044 | 11,063 | 18,680 | 7,617 |
| URLA | 77,599 | 19,995 | 26,704 | 6,709 |
| MENEMEN | 207,748 | 58,941 | 64,260 | 5,319 |
| FOÇA | 36,000 | 9,621 | 14,598 | 4,977 |
| GAZİEMİR | 137,768 | 39,220 | 44,019 | 4,799 |

**Top 8 Net Exporters (`destinations - origins < 0`)**
| district | pop_2023 | origins_weekday | destinations_weekday | net_inflow |
| --- | --- | --- | --- | --- |
| BUCA | 523,482 | 148,988 | 109,671 | -39,317 |
| KARABAĞLAR | 476,500 | 130,459 | 94,941 | -35,518 |
| BAYRAKLI | 300,949 | 88,056 | 73,285 | -14,771 |
| BORNOVA | 447,553 | 134,460 | 120,233 | -14,227 |
| KARŞIYAKA | 341,857 | 100,335 | 93,666 | -6,669 |
| ÖDEMİŞ | 132,650 | 34,366 | 29,838 | -4,529 |
| ALİAĞA | 106,168 | 26,829 | 23,100 | -3,729 |
| KEMALPAŞA | 117,926 | 29,216 | 26,023 | -3,193 |

### Top 10 Intrazonal District Flows
| origin_district | trips_weekday | mean_gen_time_min | distance_km |
| --- | --- | --- | --- |
| BUCA | 28,799 | 30.66 | 2.73 |
| BORNOVA | 28,216 | 35.0 | 3.7 |
| ÖDEMİŞ | 23,369 | 27.39 | 4.42 |
| KARABAĞLAR | 19,912 | 28.65 | 2.29 |
| TORBALI | 17,151 | 36.87 | 5.98 |
| KARŞIYAKA | 16,585 | 24.63 | 2.08 |
| BERGAMA | 15,962 | 36.58 | 6.26 |
| KONAK | 15,650 | 29.23 | 2.99 |
| MENEMEN | 12,008 | 34.35 | 5.36 |
| TİRE | 10,557 | 31.49 | 4.38 |

---

## 3. Top 25 Inter-Neighborhood OD Flows

| origin_district | origin_mahalle | dest_district | dest_mahalle | trips_weekday | gen_time_min | distance_km | mode_chain |
| --- | --- | --- | --- | --- | --- | --- | --- |
| ÖDEMİŞ | ZAFER | ÖDEMİŞ | ATATÜRK | 628 | 12.77 | 0.64 | bus |
| DİKİLİ | İSMETPAŞA | DİKİLİ | CUMHURİYET | 620 | 12.26 | 0.52 | bus |
| ÖDEMİŞ | ATATÜRK | ÖDEMİŞ | ZAFER | 610 | 12.77 | 0.64 | bus |
| KİRAZ | İSTİKLAL | KİRAZ | CUMHURİYET | 603 | 10.0 | 0.02 | bus |
| KİRAZ | YENİ | KİRAZ | İSTİKLAL | 499 | 19.89 | 1.21 | bus |
| ÖDEMİŞ | ZAFER | ÖDEMİŞ | HÜRRİYET | 499 | 15.61 | 0.87 | bus |
| KİRAZ | CUMHURİYET | KİRAZ | İSTİKLAL | 497 | 10.0 | 0.02 | bus |
| KİRAZ | İSTİKLAL | KİRAZ | YENİ | 492 | 25.54 | 1.21 | bus |
| ÖDEMİŞ | HÜRRİYET | ÖDEMİŞ | ZAFER | 458 | 15.61 | 0.87 | bus |
| ÇEŞME | REİSDERE | ÇEŞME | ALAÇATI | 387 | 38.12 | 3.93 | bus |
| DİKİLİ | SALİMBEY | DİKİLİ | İSMETPAŞA | 381 | 21.92 | 1.25 | bus |
| BERGAMA | FATİH | BERGAMA | MALTEPE | 374 | 20.09 | 2.18 | bus |
| DİKİLİ | GAZİPAŞA | DİKİLİ | İSMETPAŞA | 370 | 20.28 | 1.46 | bus |
| KİRAZ | YENİ | KİRAZ | CUMHURİYET | 365 | 19.89 | 1.19 | bus |
| ÇEŞME | İSMET İNÖNÜ | ÇEŞME | ALAÇATI | 360 | 39.9 | 6.94 | bus |
| ÖDEMİŞ | ATATÜRK | ÖDEMİŞ | HÜRRİYET | 354 | 19.48 | 1.0 | bus |
| DİKİLİ | İSMETPAŞA | DİKİLİ | GAZİPAŞA | 349 | 20.59 | 1.46 | bus |
| DİKİLİ | İSMETPAŞA | DİKİLİ | SALİMBEY | 336 | 21.92 | 1.25 | bus |
| ÖDEMİŞ | HÜRRİYET | ÖDEMİŞ | ATATÜRK | 334 | 19.48 | 1.0 | bus |
| ÇEŞME | MUSALLA | ÇEŞME | ALAÇATI | 332 | 43.06 | 7.15 | bus |
| ÖDEMİŞ | ZAFER | ÖDEMİŞ | KAYMAKÇI | 331 | 50.97 | 13.42 | bus |
| ÖDEMİŞ | ZAFER | ÖDEMİŞ | TÜRKMEN | 321 | 22.29 | 2.55 | bus |
| DİKİLİ | GAZİPAŞA | DİKİLİ | CUMHURİYET | 307 | 21.01 | 1.96 | bus |
| ÖDEMİŞ | ZAFER | ÖDEMİŞ | CUMHURİYET | 306 | 19.37 | 1.18 | bus |
| DİKİLİ | SALİMBEY | DİKİLİ | CUMHURİYET | 301 | 24.56 | 1.77 | bus |

---

## 4. Top 20 Trip-Attracting Neighborhoods (TAZs)

| district | mahalle | pop_2023 | diger_yapi | bus_departures_weekday | rail_ferry_lines | origins_weekday | destinations_weekday | net_inflow |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| ÇİĞLİ | ATAŞEHİR | 30,583 | 87 | 6,410 | 20 | 10,037 | 13,909 | 3,872 |
| ÇİĞLİ | KÜÇÜK ÇİĞLİ | 22,929 | 44 | 5,647 | 18 | 7,464 | 12,290 | 4,826 |
| BORNOVA | ERGENE | 11,117 | 7 | 14,405 | 1 | 3,711 | 9,520 | 5,808 |
| KARŞIYAKA | BOSTANLI | 29,995 | 20 | 6,301 | 7 | 9,607 | 9,448 | -159 |
| BAYRAKLI | ADALET | 18,860 | 14 | 7,868 | 6 | 6,105 | 8,718 | 2,613 |
| KONAK | MEHMET ALİ AKMAN | 7,010 | 22 | 7,278 | 9 | 2,272 | 8,337 | 6,065 |
| KARŞIYAKA | YALI | 36,866 | 20 | 1,695 | 8 | 11,159 | 7,935 | -3,224 |
| BUCA | KURUÇEŞME | 18,231 | 24 | 11,059 | 0 | 5,970 | 7,667 | 1,697 |
| MENEMEN | 30 AĞUSTOS | 19,643 | 49 | 6,743 | 5 | 6,288 | 7,578 | 1,289 |
| BORNOVA | KAZIMDİRİK | 35,227 | 76 | 5,333 | 1 | 10,991 | 7,380 | -3,612 |
| KONAK | YENİDOĞAN | 1,985 | 15 | 2,080 | 13 | 617 | 6,847 | 6,230 |
| BORNOVA | ERZENE | 33,789 | 45 | 4,590 | 1 | 10,434 | 6,807 | -3,627 |
| ÇİĞLİ | BALATÇIK | 19,385 | 47 | 3,638 | 7 | 6,033 | 6,617 | 584 |
| KARŞIYAKA | ŞEMİKLER | 29,319 | 12 | 2,007 | 6 | 8,840 | 6,615 | -2,224 |
| KONAK | ALSANCAK | 5,844 | 38 | 751 | 12 | 1,771 | 6,544 | 4,773 |
| BUCA | GÖKSU | 29,564 | 34 | 1,099 | 6 | 8,713 | 6,523 | -2,190 |
| KONAK | MERSİNLİ | 2,320 | 48 | 3,586 | 8 | 724 | 6,459 | 5,735 |
| BAYRAKLI | BAYRAKLI | 6,386 | 8 | 6,032 | 6 | 2,036 | 6,370 | 4,334 |
| GAZİEMİR | BEYAZEVLER | 6,574 | 25 | 5,574 | 6 | 2,086 | 6,357 | 4,271 |
| KONAK | KONAK | 118 | 16 | 6,001 | 4 | 38 | 6,169 | 6,131 |

---

## 5. Output Files & Practical Usage

* `data/processed/od_district_30x30.csv` — Ready-to-open **30 × 30** square district OD matrix (Excel / Python / R).
* `data/processed/od_district_pairs.csv` — All 900 district OD pairs with travel times, distances, and dominant mode chains.
* `data/processed/od_district_desire_lines.geojson` — **302** inter-district desire lines (`>= 500` trips/weekday) for QGIS styling by `trips_weekday`.
* `data/processed/od_neighborhood_891.parquet` — **189,204** neighborhood OD pairs (`>= 1` trip/weekday) in compact Parquet format.
* `data/processed/od_neighborhood_top500.csv` & `od_neighborhood_top500_desire_lines.geojson` — Top 500 inter-neighborhood corridors ready for GIS mapping.
* `data/processed/od_zone_summary.csv` — Zone-level productions, attractions, net inflow, demographics, and PuT supply for all 891 TAZs.
