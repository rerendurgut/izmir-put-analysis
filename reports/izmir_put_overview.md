# İzmir Public Transport (PuT) Open Data & Live API Overview

Generated automatically by `izmir/scripts/04_generate_izmir_report.py`.

---

## 1. Dataset & Live API Inventory

* **Live APIs verified (`200 OK`, zero-auth):**
  * `https://openapi.izmir.bel.tr/api/iztek/hatotobuskonumlari/{hatNo}` (live bus GPS)
  * `https://openapi.izmir.bel.tr/api/iztek/duragayaklasanotobusler/{durakKodu}` (live stop arrival ETAs)
  * `https://openapi.izmir.bel.tr/api/izdeniz/{iskeleler, gunler, iskelesefersaatleri}` (ferry piers & schedules)
  * `https://acikveriwapi.izmir.bel.tr/AcikVeriEshot/...` (448 routes, 12,012 stops, 63,512 departure records)
* **Live snapshot capture (`2026-11-30T18:39:50.432666+01:00`):**
  * Captured **264** unique active buses with valid GPS across **91** active ESHOT lines (`513` raw records).
  * *Rate-limit note:* `openapi.izmir.bel.tr` enforces an IP rate limit (~HTTP 429 on bursts: `318` of `448` lines returned `429` at `max_workers=12`). `02_capture_izmir_realtime_snapshot.py` has been updated to default to polite single-worker pacing (`--delay 0.7`) with `--top-n` filtering and 429 backoff.
* **GTFS note:** `metro`, `tramizmir`, and `izban` official GTFS feeds downloaded cleanly. `ship-izdeniz-gtfs.zip` on `izdeniz.com.tr` now redirects to an HTML SPA, so İZDENİZ piers and schedules were pulled directly from `openapi.izmir.bel.tr/api/izdeniz/*`.

| path | source | format | size_kb | records |
| --- | --- | --- | --- | --- |
| data/raw/eshot/hatlar.json | acikveriwapi.izmir.bel.tr | JSON | 248.6 | 448 |
| data/raw/eshot/baykus_hatlar.json | acikveriwapi.izmir.bel.tr | JSON | 2.5 | 5 |
| data/raw/eshot/duraklar.json | acikveriwapi.izmir.bel.tr | JSON | 5263.0 | 12,012 |
| data/raw/eshot/hareket_saatleri.json | acikveriwapi.izmir.bel.tr | JSON | 20918.4 | 63,512 |
| data/raw/eshot/hat_guzergahlari.csv | openfiles.izmir.bel.tr | CSV | 12674.1 | 572,112 |
| data/raw/eshot/baglantili_hatlar.csv | openfiles.izmir.bel.tr | CSV | 92.6 | 577 |
| data/raw/izdeniz/iskeleler.json | openapi.izmir.bel.tr | JSON | 1.7 | 14 |
| data/raw/izdeniz/schedules.json | openapi.izmir.bel.tr | JSON | 209.7 | 33 |
| data/raw/realtime/fleet_snapshot_latest.json | openapi.izmir.bel.tr (Live) | JSON | 41.8 | 491 valid GPS (91 lines) |
| data/raw/realtime/sample_hub_arrivals.json | openapi.izmir.bel.tr (Live) | JSON | 21.4 | 10 hub stops |
| data/raw/ridership/izmirim_kart_ulasim_istatistikleri.csv | acikveri.bizizmir.com | CSV | 1093.7 | 19,103 |
| data/raw/ridership/izmirim_kart_aktarmali_binis.csv | acikveri.bizizmir.com | CSV | 7347.0 | 137,585 |
| data/raw/ridership/ana_arterler_hiz_sure.xlsx | acikveri.bizizmir.com | XLSX | 707.4 | 19,027 |
| data/raw/demographics/mahalle_nufus_2023.csv | acikveri.bizizmir.com | CSV | 35.8 | 1,297 |
| data/processed/eshot_line_supply.csv | Processed ESHOT | CSV | 51.6 | 448 |
| data/processed/eshot_routes.geojson | Processed ESHOT | GEOJSON | 12294.2 | 896 |
| data/processed/rail_ferry_summary.csv | Processed GTFS + İZDENİZ | CSV | 0.3 | 4 |
| data/processed/izmir_all_stops.geojson | Processed Multimodal | GEOJSON | 3604.5 | 12,141 |
| data/processed/izmir_top_hubs.csv | Processed Multimodal | CSV | 444.0 | 5,765 |
| data/processed/live_fleet_snapshot.csv | Processed Live GPS | CSV | 17.3 | 264 |
| data/processed/ridership_by_mode.csv | Processed İzmirim Kart | CSV | 2.0 | 26 |
| data/processed/mode_transfer_matrix.csv | Processed İzmirim Kart | CSV | 10.7 | 244 |
| data/processed/demographics_summary.csv | Processed Demographics | CSV | 1.0 | 30 |
| data/raw/gtfs/metro/*.txt | Official GTFS | GTFS | 785.2 | 2 routes, 24 stops, 844 trips |
| data/raw/gtfs/tramizmir/*.txt | Official GTFS | GTFS | 1092.9 | 5 routes, 53 stops, 2,021 trips |
| data/raw/gtfs/izban/*.txt | Official GTFS | GTFS | 219.1 | 8 routes, 41 stops, 239 trips |

---

## 2. Actual System Ridership & Mode Split (İzmirim Kart)

* **Date span:** `2021-01-01` to `2024-03-22`
* **Latest full calendar year:** **2023** — **584,308,289** core PuT boardings (~**1.6M/day** average)

| operator | boardings_2023 | core_mode_share_pct_2023 | avg_weekday_daily_2023 | avg_weekend_daily_2023 | full_fare_pct | student_pct | free_pct |
| --- | --- | --- | --- | --- | --- | --- | --- |
| ESHOT | 273,146,049 | 46.75 | 838,072 | 526,164 | 43.1 | 31.7 | 18.9 |
| İzmir Metro | 90,646,397 | 15.51 | 278,711 | 175,813 | 48.1 | 33.6 | 11.7 |
| İZBAN | 84,388,891 | 14.44 | 249,522 | 185,841 | 53.5 | 28.7 | 12.7 |
| İZULAŞ | 63,366,051 | 10.84 | 187,057 | 140,298 | 43.8 | 30.8 | 19.6 |
| Tramvay Konak | 23,085,888 | 3.95 | 68,896 | 49,265 | 46.9 | 32.1 | 13.8 |
| İZTAŞIT MENEMEN | 18,678,444 | 3.2 | 57,316 | 35,965 | 44.7 | 35.0 | 15.6 |
| İZDENİZ | 14,076,619 | 2.41 | 40,508 | 33,757 | 56.7 | 23.2 | 11.2 |
| Tramvay Karşıyaka | 9,183,242 | 1.57 | 26,323 | 22,530 | 44.6 | 30.2 | 18.9 |
| Seferihisar Kooperatifi | 4,500,919 | 0.77 | 13,068 | 10,508 | 45.0 | 25.0 | 24.5 |
| İZTAŞIT FOCA | 1,872,752 | 0.32 | 7,432 | 6,453 | 46.3 | 23.2 | 24.5 |
| İZTAŞIT KİRAZ | 924,800 | 0.16 | 2,832 | 1,795 | 57.7 | 19.1 | 19.0 |
| İZTAŞIT KAYMAKCI | 294,825 | 0.05 | 1,801 | 1,203 | 47.2 | 26.5 | 21.7 |
| Teleferik | 110,037 | 0.02 | 267 | 762 | 44.2 | 19.1 | 0.0 |
| Nostaljik Tramvay | 33,365 | 0.01 | 61 | 170 | 56.3 | 34.3 | 1.3 |
| İZTAŞIT BERGAMA | 10 | 0.0 | 10 | 0 | 35.5 | 25.7 | 22.3 |
| Tramvay Çiğli | 0 | 0.0 | 0 | 0 | 38.5 | 28.6 | 24.2 |

---

## 3. Inter-Modal Transfer Matrix (Top 15 `BOARDING → TRANSFER` Pairs)

Total recorded core/card transfers in **2023**: **173,001,940** (~**473,978/day**).

| boarding_mode | transfer_mode | transfers_2023 | avg_daily_transfers_2023 | share_of_all_transfers_pct |
| --- | --- | --- | --- | --- |
| ESHOT | ESHOT | 45,846,478 | 125,607 | 26.48 |
| İzmir Metro | ESHOT | 15,241,898 | 41,759 | 8.83 |
| ESHOT | İzmir Metro | 14,285,600 | 39,139 | 8.36 |
| ESHOT | İZBAN | 10,564,747 | 28,945 | 6.39 |
| İzmir Metro | İZULAŞ | 7,309,872 | 20,027 | 4.36 |
| İzmir Metro | İZBAN | 7,104,528 | 19,464 | 4.23 |
| ESHOT | İZULAŞ | 6,861,653 | 18,799 | 3.98 |
| İZULAŞ | ESHOT | 6,672,086 | 18,280 | 3.88 |
| İZULAŞ | İzmir Metro | 6,543,185 | 17,927 | 3.92 |
| İZULAŞ | İZULAŞ | 6,188,930 | 16,956 | 3.53 |
| İzmir Metro | İzmir Metro | 5,708,763 | 15,640 | 3.26 |
| ESHOT | Tramvay Konak | 4,090,618 | 11,207 | 2.38 |
| Tramvay Konak | ESHOT | 3,601,742 | 9,868 | 2.08 |
| İZBAN | ESHOT | 3,058,235 | 8,379 | 1.79 |
| İZDENİZ | ESHOT | 2,262,345 | 6,198 | 1.27 |

---

## 4. Rail & Ferry Supply Summary (GTFS + İZDENİZ OpenAPI)

| mode | system | routes_or_od_pairs | stops_or_piers | weekday_trips | saturday_trips | sunday_trips | median_am_peak_headway_min |
| --- | --- | --- | --- | --- | --- | --- | --- |
| metro | İzmir Metro | 2 | 24 | 328 | 296 | 220 | 5.0 |
| tram | Tram İzmir | 5 | 53 | 705 | 689 | 627 | 17.0 |
| izban | İZBAN | 8 | 41 | 239 | 220 | 220 | 24.0 |
| ferry | İZDENİZ | 36 | 11 | 498 | 364 | 361 | nan |

*(Note: İZBAN's `median_am_peak_headway_min` of 24.0 min reflects the median across all 8 distinct branch/short-turn `route_id`s including Selçuk–Tepeköy; the shared urban core trunk receives combined multi-route frequencies.)*

---

## 5. Top 20 ESHOT Bus Lines (by Weekday Scheduled Departures)

Total ESHOT catalog: **448** lines (`0` Baykuş night lines), **25,169** weekday scheduled trips across all lines, **21,146** Saturday trips, **17,197** Sunday trips.

| HatNo | HatAdi | weekday_trips | saturday_trips | sunday_trips | median_runtime_min | mean_route_km | mapped_stop_count | live_active_buses |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 268 | DOĞANLAR - BORNOVA METRO | 284 | 233 | 224 | 23.0 | 6.44 | 58 | 0 |
| 800 | MENEMEN AKTARMA - BORNOVA METRO | 252 | 220 | 186 | 72.0 | 33.6 | 133 | 0 |
| 565 | EVKA 4 - BORNOVA METRO | 245 | 235 | 206 | 29.0 | 6.64 | 60 | 0 |
| 680 | BOZYAKA - LOZAN MEYDANI | 223 | 190 | 186 | 45.0 | 9.51 | 62 | 0 |
| 838 | ŞİRİNYER AKTARMA MERKEZİ - KONAK | 202 | 156 | 124 | 48.0 | 10.92 | 88 | 0 |
| 879 | FAHRETTİN ALTAY - GAZİEMİR SEMT GARAJI | 185 | 146 | 99 | 65.0 | 15.54 | 97 | 0 |
| 30 | KAYNAK - KONAK | 176 | 138 | 114 | 16.0 | 3.98 | 38 | 0 |
| 502 | CENGİZHAN - HALKAPINAR METRO | 172 | 164 | 152 | 41.0 | 10.35 | 84 | 0 |
| 510 | GAZİEMİR - BALÇOVA | 166 | 130 | 108 | 67.0 | 22.6 | 74 | 0 |
| 35 | BALLIKUYU - KONAK | 163 | 131 | 136 | 30.0 | 7.36 | 50 | 0 |
| 969 | BALÇOVA - FAHRETTİN ALTAY AKTARMA MERKEZİ | 161 | 148 | 104 | 25.0 | 5.68 | 62 | 0 |
| 599 | MUHİTTİN ERENER - HALKAPINAR METRO | 158 | 169 | 164 | 44.0 | 9.98 | 84 | 0 |
| 42 | ÇINARTEPE - GÜMRÜK | 157 | 152 | 146 | 40.0 | 7.87 | 63 | 0 |
| 168 | EVKA 4 - HALKAPINAR METRO | 155 | 134 | 104 | 42.0 | 13.36 | 83 | 4 |
| 304 | TINAZTEPE - KONAK | 153 | 156 | 138 | 53.0 | 11.74 | 71 | 0 |
| 564 | AYAKKABICILAR SİTESİ - HALKAPINAR METRO | 152 | 156 | 114 | 33.0 | 8.4 | 62 | 0 |
| 912 | EGEKENT AKTARMA MERKEZİ - ALSANCAK GAR | 151 | 162 | 139 | 45.0 | 18.52 | 56 | 0 |
| 585 | EVKA 4 - BORNOVA METRO | 147 | 167 | 122 | 39.0 | 11.0 | 92 | 0 |
| 671 | ŞİRİNYER AKTARMA MERKEZİ - FAHRETTİN ALTAY AKTARMA MERKEZİ | 144 | 124 | 88 | 67.0 | 18.16 | 116 | 7 |
| 253 | HALKAPINAR METRO 2 - KONAK | 142 | 150 | 100 | 34.0 | 8.28 | 46 | 4 |

---

## 6. Top 20 Multimodal Transfer Hubs (150 m Spatial Clusters)

Total stops combined across Bus (12,012), Tramvay (53), İZBAN (41), Metro (24), and İZDENİZ (11): **12,141 stops** grouped into **5,765** 150 m clusters.

| hub_name | ilce | modes | distinct_bus_lines | rail_ferry_lines_count | total_distinct_lines | est_weekday_bus_departures | lat | lon |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Konak | KONAK | bus | 50 | 0 | 50 | 3688 | 38.4156 | 27.127168 |
| Fahrettin Altay | KONAK | bus,tram | 43 | 1 | 44 | 2787 | 38.397408 | 27.069609 |
| Etnografya Müzesi | KONAK | bus | 40 | 0 | 40 | 2762 | 38.41479 | 27.12799 |
| Konak | KONAK | bus,metro | 39 | 1 | 40 | 2625 | 38.417066 | 27.127643 |
| Çankaya | KONAK | bus,metro | 38 | 1 | 39 | 2835 | 38.422913 | 27.137029 |
| Hisarönü | KONAK | bus | 38 | 0 | 38 | 2515 | 38.423143 | 27.132286 |
| Şirinyer | BUCA | bus,izban | 32 | 6 | 38 | 2226 | 38.393153 | 27.147841 |
| Beyaz | BALÇOVA | bus | 37 | 0 | 37 | 2354 | 38.396206 | 27.062257 |
| Atatürk Kültür Merkezi | KONAK | bus | 32 | 0 | 32 | 2680 | 38.415484 | 27.126676 |
| Bayraklı Üst Geçit | BAYRAKLI | bus | 32 | 0 | 32 | 2120 | 38.464267 | 27.163033 |
| Kemer | KONAK | bus,izban | 26 | 6 | 32 | 2080 | 38.4218 | 27.156508 |
| Karşıyaka İskele | KARŞIYAKA | bus,ferry,tram | 24 | 8 | 32 | 1293 | 38.455195 | 27.120743 |
| Kız Yurdu | KONAK | bus | 31 | 0 | 31 | 2322 | 38.413074 | 27.127246 |
| Bayraklı Çamlık | BAYRAKLI | bus | 31 | 0 | 31 | 2085 | 38.467134 | 27.160467 |
| Turan | BAYRAKLI | bus,izban | 25 | 6 | 31 | 1770 | 38.467332 | 27.149803 |
| Şirinyer Bankalar | BUCA | bus | 30 | 0 | 30 | 2084 | 38.3937 | 27.1487 |
| Şirinyer Pazar Yeri | BUCA | bus | 30 | 0 | 30 | 2084 | 38.3926 | 27.1499 |
| İskele | KONAK | bus | 30 | 0 | 30 | 1688 | 38.4199 | 27.1279 |
| Belediye Sarayı | KONAK | bus | 30 | 0 | 30 | 1688 | 38.4214 | 27.1297 |
| Bostanlı İskele | KARŞIYAKA | bus,ferry | 25 | 5 | 30 | 1480 | 38.452731 | 27.097491 |

### Live Stop Arrival Verification (`sample_hub_arrivals.json`)
| durak_kodu | durak_adi | ilce | approaching_buses |
| --- | --- | --- | --- |
| 12119 | Konak Ömer Lütfü Akad Ortaokulu | KONAK | 3 |
| 10492 | Halkapınar 2 | KONAK | 2 |
| 50007 | Fahrettin Altay Meydan 2 | BALÇOVA | 6 |
| 30012 | Bornova Metro | BORNOVA | 1 |
| 40141 |  Şirinyer Ertuğrul Gazi Anadolu Lisesi | BUCA | 6 |
| 31770 | Evka 3 Aktarma Merkezi | BORNOVA | 2 |
| 50130 | Üçkuyular iskele Son Durak | BALÇOVA | 2 |
| 31556 | Otogar Benzinlik | BORNOVA | 35 |
| 20028 | Bostanlı İskele | KARŞIYAKA | 1 |
| 10800 | Egekent 4 Kavşak | TORBALI | 3 |

---

## 7. Arterial Traffic Speeds & 2023 Population Baseline

* **Arterial Traffic (`ana_arterler_hiz_sure.xlsx`):** **19,027** observations (`2020-06-25` to `2026-11-27`) across **8** directional corridors; overall median speed **31.5 km/h**.

| corridor | obs | median_speed_kmh | median_duration_min |
| --- | --- | --- | --- |
| Zafer Payzın -> Gaziemir Kavşağı | 1582 | 25.8 | 34.0 |
| Çiğli Kavşağı -> Zafer Payzın | 3173 | 28.6 | 22.0 |
| Zafer Payzın -> Çiğli Kavşağı | 1582 | 29.0 | 22.0 |
| Konak Pier -> Marina Kavşağı | 1582 | 30.0 | 13.0 |
| Gaziemir Kavşağı -> Zafer Payzın | 3174 | 32.0 | 27.0 |

* **Demographics (`mahalle_nufus_2023.csv`):** **4,479,249** residents across **30** districts and **1,297** neighborhoods.

| ILCE_ADI | neighborhoods | total_pop_2023 | male_pop | female_pop |
| --- | --- | --- | --- | --- |
| BUCA | 47 | 523,482 | 259992 | 263490 |
| KARABAĞLAR | 58 | 476,500 | 234944 | 241556 |
| BORNOVA | 45 | 447,553 | 220585 | 226968 |
| KARŞIYAKA | 27 | 341,857 | 159384 | 182473 |
| KONAK | 112 | 327,124 | 159461 | 167663 |
| BAYRAKLI | 24 | 300,949 | 148072 | 152877 |
| ÇİĞLİ | 26 | 215,160 | 106959 | 108201 |
| TORBALI | 60 | 214,059 | 107711 | 106348 |
| MENEMEN | 65 | 207,748 | 105902 | 101846 |
| GAZİEMİR | 16 | 137,768 | 68956 | 68812 |

---

## 8. Blueprint for Building an İzmir OD Matrix

With the datasets now saved locally under `izmir/data/`, you have every building block needed for an empirical + gravity-calibrated multimodal OD matrix:
1. **Supply Network & Travel-Time Skims:** ESHOT `eshot_routes.geojson` + `hareket_saatleri.json` (bus routes, scheduled runtimes & headways) + Metro/Tramvay/İZBAN GTFS (`stop_times.txt`) + İZDENİZ ferry schedules + `izmir_top_hubs.csv` (150 m transfer links).
2. **Observed Control Totals & Transfer Structure:** `ridership_by_mode.csv` gives exact daily/annual boardings per mode (`ESHOT`, `İzmir Metro`, `İZBAN`, `Tramvay`, `İZULAŞ`, `İZTAŞIT`, `İZDENİZ`), and `mode_transfer_matrix.csv` gives exact `mode_i → mode_j` transfer volumes to constrain multimodal path-choice / transfer penalties.
3. **Zone Generation & Attraction Weights:** `mahalle_nufus_2023.csv` (1,297 neighborhoods) + OSM/municipal POIs + hub connectivity (`est_weekday_bus_departures` & rail/ferry connections).
4. **Live Speed & Reliability Calibration:** `ana_arterler_hiz_sure.xlsx` supplies road congestion speeds by corridor/hour, while `02_capture_izmir_realtime_snapshot.py` can be scheduled (with `--top-n 60 --delay 0.7`) to measure real-world bus runtimes and bunching.
