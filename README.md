# İzmir Public Transport (PuT) Analysis

Open-data pipeline and multimodal analysis of **İzmir's public transport (PuT)** system—covering **ESHOT** buses, **İzmir Metro**, **Tram İzmir**, **İZBAN** commuter rail, **İZDENİZ** ferries, actual **İzmirim Kart** boardings and inter-modal transfers, arterial road speeds, and 2023 neighborhood demographics.

## Data Sources
All datasets are retrieved from official, unauthenticated public endpoints (CC BY 4.0 / open municipal portals):
* **Live Real-Time APIs (`openapi.izmir.bel.tr`):** Live ESHOT bus GPS (`iztek/hatotobuskonumlari/{hatNo}`), stop arrival ETAs (`iztek/duragayaklasanotobusler/{durakKodu}`), and İZDENİZ ferry piers/schedules (`izdeniz/{iskeleler,gunler,iskelesefersaatleri}`).
* **ESHOT Static Open APIs (`acikveriwapi.izmir.bel.tr` & `openfiles.izmir.bel.tr`):** 448 bus lines, 12,012 stops, 63,512 scheduled departures, and 572,112 route polyline vertices.
* **Official GTFS Feeds:** İzmir Metro, Tram İzmir, and İZBAN GTFS archives.
* **Bizİzmir Open Data Portal (`acikveri.bizizmir.com`):** İzmirim Kart daily ridership by mode/fare type, mode-to-mode transfer boardings, arterial corridor speed/duration measurements, and 2023 neighborhood populations.

## Repository Structure
* `scripts/01_fetch_izmir_static_and_ridership.py` — Downloads all static ESHOT, GTFS, İZDENİZ, ridership, traffic, and demographic files into `data/raw/` (ignored by Git).
* `scripts/02_capture_izmir_realtime_snapshot.py` — Captures live bus GPS (`--max-workers 1 --delay 0.7` rate-limit safe defaults, optional `--top-n`) and hub arrival ETAs.
* `scripts/03_analyze_izmir_put.py` — Processes supply, 150 m multimodal hub clustering, İzmirim Kart ridership/transfers, arterial speeds, and demographics into `data/processed/`.
* `scripts/04_generate_izmir_report.py` — Builds [reports/izmir_put_overview.md](reports/izmir_put_overview.md).
* `data/processed/` — Processed CSV & GeoJSON datasets (~16 MB) ready for GIS/QGIS and OD modeling.
* `reports/izmir_put_overview.md` — Full summary report of system ridership, transfers, top lines, and top multimodal hubs.

## Quickstart
```bash
uv sync --python 3.12
uv run python scripts/01_fetch_izmir_static_and_ridership.py
uv run python scripts/02_capture_izmir_realtime_snapshot.py --top-n 60
uv run python scripts/03_analyze_izmir_put.py
uv run python scripts/04_generate_izmir_report.py
```
