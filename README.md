# İzmir Public Transport (PuT) Analysis & OD Matrices

Open-data pipeline, multimodal supply/ridership analysis, and calibrated Origin-Destination (OD) matrices for **İzmir's public transport (PuT)** system—covering **ESHOT** buses, **İzmir Metro**, **Tram İzmir**, **İZBAN** commuter rail, **İZDENİZ** ferries, actual **İzmirim Kart** boardings and inter-modal transfers, arterial road speeds, and 2023 neighborhood demographics & building counts.

## Data Sources
All datasets are retrieved from official, unauthenticated public endpoints (CC BY 4.0 / open municipal portals):
* **Live Real-Time APIs (`openapi.izmir.bel.tr`):** Live ESHOT bus GPS (`iztek/hatotobuskonumlari/{hatNo}`), stop arrival ETAs (`iztek/duragayaklasanotobusler/{durakKodu}`), and İZDENİZ ferry piers/schedules (`izdeniz/{iskeleler,gunler,iskelesefersaatleri}`).
* **ESHOT Static Open APIs (`acikveriwapi.izmir.bel.tr` & `openfiles.izmir.bel.tr`):** 448 bus lines, 12,012 stops, 63,512 scheduled departures, and 572,112 route polyline vertices.
* **Official GTFS Feeds:** İzmir Metro, Tram İzmir, and İZBAN GTFS archives.
* **Bizİzmir Open Data Portal (`acikveri.bizizmir.com`):** İzmirim Kart daily ridership by mode/fare type, mode-to-mode transfer boardings, arterial corridor speed/duration measurements, 2023 neighborhood populations, district polygons (`ilceler.geojson`), and neighborhood building counts (`bina-sayilari-mahalle-bazli.csv`).

## Key Outputs
* [reports/izmir_put_overview.md](reports/izmir_put_overview.md) — System supply, 2023 İzmirim Kart ridership & mode split, transfer matrix, top bus lines, and 150 m multimodal hub rankings.
* [reports/izmir_od_report.md](reports/izmir_od_report.md) — Calibrated 5-mode gravity OD model summary, top inter-district & inter-neighborhood corridors, and net importer/exporter districts.
* `data/processed/`:
  * `od_district_30x30.csv`, `od_district_pairs.csv`, `od_district_desire_lines.geojson` (30 × 30 district OD matrix & GIS desire lines)
  * `od_neighborhood_891.parquet`, `od_neighborhood_top500.csv`, `od_neighborhood_top500_desire_lines.geojson`, `od_zone_summary.csv` (891-TAZ neighborhood OD matrix & zone summaries)
  * `eshot_line_supply.csv`, `eshot_routes.geojson`, `izmir_all_stops.geojson`, `izmir_top_hubs.csv`, `rail_ferry_summary.csv`, `ridership_by_mode.csv`, `mode_transfer_matrix.csv`

## GitHub Actions Automation
* **`.github/workflows/collect_realtime_fleet.yml`** — Runs hourly (`04:00–19:00 UTC` / `07:00–22:00 TRT`) and on manual dispatch; captures rate-limit-safe live bus GPS + hub ETAs and commits compact Parquet/JSON snapshots to the orphan `realtime-data` branch (`snapshots/YYYY-MM-DD/`).
* **`.github/workflows/build_izmir_od.yml`** — Runs weekly and on manual dispatch; fetches fresh static/GTFS/ridership data, rebuilds the 5-mode transit skims & calibrated OD matrices, and uploads `izmir-od-matrices` as a 90-day workflow artifact.

## Quickstart
```bash
uv sync --python 3.12
uv run python scripts/01_fetch_izmir_static_and_ridership.py
uv run python scripts/02_capture_izmir_realtime_snapshot.py --top-n 60
uv run python scripts/03_analyze_izmir_put.py
uv run python scripts/04_generate_izmir_report.py
uv run python scripts/05_build_izmir_od_matrix.py
uv run python scripts/06_generate_od_report.py
```
