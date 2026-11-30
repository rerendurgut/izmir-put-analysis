"""Generate comprehensive İzmir PuT overview report at izmir/reports/izmir_put_overview.md."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import geopandas as gpd
import pandas as pd

IZMIR_DIR = Path(__file__).resolve().parent.parent
RAW_DIR = IZMIR_DIR / "data" / "raw"
PROC_DIR = IZMIR_DIR / "data" / "processed"
REPORT_PATH = IZMIR_DIR / "reports" / "izmir_put_overview.md"


def df_to_md(df: pd.DataFrame) -> str:
    cols = list(df.columns)
    lines = [
        "| " + " | ".join(str(c) for c in cols) + " |",
        "| " + " | ".join("---" for _ in cols) + " |",
    ]
    for row in df.itertuples(index=False):
        vals = [str(v).replace("|", "\\|") for v in row]
        lines.append("| " + " | ".join(vals) + " |")
    return "\n".join(lines)


def inspect_inventory() -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    checks: list[tuple[Path, str]] = [
        (RAW_DIR / "eshot" / "hatlar.json", "acikveriwapi.izmir.bel.tr"),
        (RAW_DIR / "eshot" / "baykus_hatlar.json", "acikveriwapi.izmir.bel.tr"),
        (RAW_DIR / "eshot" / "duraklar.json", "acikveriwapi.izmir.bel.tr"),
        (RAW_DIR / "eshot" / "hareket_saatleri.json", "acikveriwapi.izmir.bel.tr"),
        (RAW_DIR / "eshot" / "hat_guzergahlari.csv", "openfiles.izmir.bel.tr"),
        (RAW_DIR / "eshot" / "baglantili_hatlar.csv", "openfiles.izmir.bel.tr"),
        (RAW_DIR / "izdeniz" / "iskeleler.json", "openapi.izmir.bel.tr"),
        (RAW_DIR / "izdeniz" / "schedules.json", "openapi.izmir.bel.tr"),
        (RAW_DIR / "realtime" / "fleet_snapshot_latest.json", "openapi.izmir.bel.tr (Live)"),
        (RAW_DIR / "realtime" / "sample_hub_arrivals.json", "openapi.izmir.bel.tr (Live)"),
        (RAW_DIR / "ridership" / "izmirim_kart_ulasim_istatistikleri.csv", "acikveri.bizizmir.com"),
        (RAW_DIR / "ridership" / "izmirim_kart_aktarmali_binis.csv", "acikveri.bizizmir.com"),
        (RAW_DIR / "ridership" / "ana_arterler_hiz_sure.xlsx", "acikveri.bizizmir.com"),
        (RAW_DIR / "demographics" / "mahalle_nufus_2023.csv", "acikveri.bizizmir.com"),
        (PROC_DIR / "eshot_line_supply.csv", "Processed ESHOT"),
        (PROC_DIR / "eshot_routes.geojson", "Processed ESHOT"),
        (PROC_DIR / "rail_ferry_summary.csv", "Processed GTFS + İZDENİZ"),
        (PROC_DIR / "izmir_all_stops.geojson", "Processed Multimodal"),
        (PROC_DIR / "izmir_top_hubs.csv", "Processed Multimodal"),
        (PROC_DIR / "live_fleet_snapshot.csv", "Processed Live GPS"),
        (PROC_DIR / "ridership_by_mode.csv", "Processed İzmirim Kart"),
        (PROC_DIR / "mode_transfer_matrix.csv", "Processed İzmirim Kart"),
        (PROC_DIR / "demographics_summary.csv", "Processed Demographics"),
    ]
    for path, src in checks:
        if not path.exists():
            continue
        rel = str(path.relative_to(IZMIR_DIR))
        size_kb = round(path.stat().st_size / 1024, 1)
        fmt = path.suffix.lstrip(".").upper()
        count: int | str = "?"
        if path.suffix == ".csv":
            with path.open("r", encoding="utf-8-sig", errors="replace") as f:
                first = f.readline()
            sep = ";" if first.count(";") >= first.count(",") else ","
            enc = "cp1254" if "aktarmali" in path.name else "utf-8-sig"
            count = f"{len(pd.read_csv(path, sep=sep, encoding=enc, low_memory=False)):,}"
        elif path.suffix == ".geojson":
            count = f"{len(gpd.read_file(path)):,}"
        elif path.suffix == ".json":
            with path.open("r", encoding="utf-8-sig") as f:
                obj = json.load(f)
            if isinstance(obj, dict) and isinstance(obj.get("Data"), list):
                count = f"{len(obj['Data']):,}"
            elif isinstance(obj, list):
                count = f"{len(obj):,}"
            elif isinstance(obj, dict) and "valid_gps_records" in obj:
                count = f"{obj['valid_gps_records']:,} valid GPS ({obj['lines_with_buses']} lines)"
            elif isinstance(obj, dict) and "stops" in obj:
                count = f"{len(obj['stops']):,} hub stops"
        elif path.suffix == ".xlsx":
            count = f"{len(pd.read_excel(path, sheet_name='HızDakika')):,}"
        rows.append({"path": rel, "source": src, "format": fmt, "size_kb": size_kb, "records": count})

    for feed in ("metro", "tramizmir", "izban"):
        gdir = RAW_DIR / "gtfs" / feed
        if gdir.exists():
            routes_n = len(pd.read_csv(gdir / "routes.txt"))
            stops_n = len(pd.read_csv(gdir / "stops.txt"))
            trips_n = len(pd.read_csv(gdir / "trips.txt"))
            rows.append(
                {
                    "path": f"data/raw/gtfs/{feed}/*.txt",
                    "source": "Official GTFS",
                    "format": "GTFS",
                    "size_kb": round(sum(p.stat().st_size for p in gdir.glob("*.txt")) / 1024, 1),
                    "records": f"{routes_n} routes, {stops_n} stops, {trips_n:,} trips",
                }
            )
    return pd.DataFrame(rows)


def main() -> int:
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)

    inv_df = inspect_inventory()
    eshot_df = pd.read_csv(PROC_DIR / "eshot_line_supply.csv")
    rf_df = pd.read_csv(PROC_DIR / "rail_ferry_summary.csv")
    hubs_df = pd.read_csv(PROC_DIR / "izmir_top_hubs.csv")
    rider_df = pd.read_csv(PROC_DIR / "ridership_by_mode.csv")
    tr_df = pd.read_csv(PROC_DIR / "mode_transfer_matrix.csv")
    demo_df = pd.read_csv(PROC_DIR / "demographics_summary.csv")
    live_df = pd.read_csv(PROC_DIR / "live_fleet_snapshot.csv")

    with (PROC_DIR / "ridership_metadata.json").open("r", encoding="utf-8") as f:
        rmeta = json.load(f)
    with (PROC_DIR / "arterial_traffic_summary.json").open("r", encoding="utf-8") as f:
        tmeta = json.load(f)
    with (RAW_DIR / "realtime" / "fleet_snapshot_latest.json").open("r", encoding="utf-8") as f:
        rt_meta = json.load(f)
    with (RAW_DIR / "realtime" / "sample_hub_arrivals.json").open("r", encoding="utf-8") as f:
        arr_meta = json.load(f)

    yr = rmeta["latest_full_year"]
    core_rider = rider_df[rider_df["is_core_put"]].copy()
    core_rider_fmt = core_rider[
        [
            "operator",
            f"boardings_{yr}",
            f"core_mode_share_pct_{yr}",
            f"avg_weekday_daily_{yr}",
            f"avg_weekend_daily_{yr}",
            "full_fare_pct",
            "student_pct",
            "free_pct",
        ]
    ].copy()
    core_rider_fmt[f"boardings_{yr}"] = core_rider_fmt[f"boardings_{yr}"].map(lambda x: f"{int(x):,}")
    core_rider_fmt[f"avg_weekday_daily_{yr}"] = core_rider_fmt[f"avg_weekday_daily_{yr}"].map(lambda x: f"{int(x):,}")
    core_rider_fmt[f"avg_weekend_daily_{yr}"] = core_rider_fmt[f"avg_weekend_daily_{yr}"].map(lambda x: f"{int(x):,}")

    top_tr = tr_df.head(15).copy()
    top_tr[f"transfers_{yr}"] = top_tr[f"transfers_{yr}"].map(lambda x: f"{int(x):,}")
    top_tr[f"avg_daily_transfers_{yr}"] = top_tr[f"avg_daily_transfers_{yr}"].map(lambda x: f"{int(x):,}")
    top_tr = top_tr[["boarding_mode", "transfer_mode", f"transfers_{yr}", f"avg_daily_transfers_{yr}", "share_of_all_transfers_pct"]]

    top_eshot = eshot_df.head(20)[
        [
            "HatNo",
            "HatAdi",
            "weekday_trips",
            "saturday_trips",
            "sunday_trips",
            "median_runtime_min",
            "mean_route_km",
            "mapped_stop_count",
            "live_active_buses",
        ]
    ].copy()

    top_hubs = hubs_df.head(20)[
        [
            "hub_name",
            "ilce",
            "modes",
            "distinct_bus_lines",
            "rail_ferry_lines_count",
            "total_distinct_lines",
            "est_weekday_bus_departures",
            "lat",
            "lon",
        ]
    ].copy()

    arr_rows = [
        {
            "durak_kodu": s["durak_kodu"],
            "durak_adi": s["durak_adi"],
            "ilce": s["ilce"],
            "approaching_buses": s["approaching_count"],
        }
        for s in arr_meta.get("stops", [])
    ]
    arr_df = pd.DataFrame(arr_rows)

    total_pop_2023 = int(demo_df["total_pop_2023"].sum())
    total_mahalle = int(demo_df["neighborhoods"].sum())
    top_demo = demo_df.head(10).copy()
    top_demo["total_pop_2023"] = top_demo["total_pop_2023"].map(lambda x: f"{int(x):,}")

    slow_df = pd.DataFrame(tmeta["slowest_corridors"])
    slow_df["median_speed_kmh"] = slow_df["median_speed_kmh"].round(1)

    md = f"""# İzmir Public Transport (PuT) Open Data & Live API Overview

Generated automatically by `izmir/scripts/04_generate_izmir_report.py`.

---

## 1. Dataset & Live API Inventory

* **Live APIs verified (`200 OK`, zero-auth):**
  * `https://openapi.izmir.bel.tr/api/iztek/hatotobuskonumlari/{{hatNo}}` (live bus GPS)
  * `https://openapi.izmir.bel.tr/api/iztek/duragayaklasanotobusler/{{durakKodu}}` (live stop arrival ETAs)
  * `https://openapi.izmir.bel.tr/api/izdeniz/{{iskeleler, gunler, iskelesefersaatleri}}` (ferry piers & schedules)
  * `https://acikveriwapi.izmir.bel.tr/AcikVeriEshot/...` (448 routes, 12,012 stops, 63,512 departure records)
* **Live snapshot capture (`{rt_meta['captured_local']}`):**
  * Captured **{len(live_df):,}** unique active buses with valid GPS across **{live_df['hat_no'].nunique()}** active ESHOT lines (`{rt_meta['total_raw_records']:,}` raw records).
  * *Rate-limit note:* `openapi.izmir.bel.tr` enforces an IP rate limit (~HTTP 429 on bursts: `{rt_meta['errors_count']}` of `{rt_meta['lines_queried']}` lines returned `429` at `max_workers=12`). `02_capture_izmir_realtime_snapshot.py` has been updated to default to polite single-worker pacing (`--delay 0.7`) with `--top-n` filtering and 429 backoff.
* **GTFS note:** `metro`, `tramizmir`, and `izban` official GTFS feeds downloaded cleanly. `ship-izdeniz-gtfs.zip` on `izdeniz.com.tr` now redirects to an HTML SPA, so İZDENİZ piers and schedules were pulled directly from `openapi.izmir.bel.tr/api/izdeniz/*`.

{df_to_md(inv_df)}

---

## 2. Actual System Ridership & Mode Split (İzmirim Kart)

* **Date span:** `{rmeta['ridership_min_date']}` to `{rmeta['ridership_max_date']}`
* **Latest full calendar year:** **{yr}** — **{rmeta['core_put_boardings_latest_full_year']:,}** core PuT boardings (~**{round(rmeta['core_put_boardings_latest_full_year'] / 365 / 1e6, 2)}M/day** average)

{df_to_md(core_rider_fmt)}

---

## 3. Inter-Modal Transfer Matrix (Top 15 `BOARDING → TRANSFER` Pairs)

Total recorded core/card transfers in **{yr}**: **{rmeta['total_transfers_latest_full_year']:,}** (~**{round(rmeta['total_transfers_latest_full_year'] / 365):,}/day**).

{df_to_md(top_tr)}

---

## 4. Rail & Ferry Supply Summary (GTFS + İZDENİZ OpenAPI)

{df_to_md(rf_df)}

*(Note: İZBAN's `median_am_peak_headway_min` of 24.0 min reflects the median across all 8 distinct branch/short-turn `route_id`s including Selçuk–Tepeköy; the shared urban core trunk receives combined multi-route frequencies.)*

---

## 5. Top 20 ESHOT Bus Lines (by Weekday Scheduled Departures)

Total ESHOT catalog: **{len(eshot_df)}** lines (`{int(eshot_df['Baykus'].sum())}` Baykuş night lines), **{int(eshot_df['weekday_trips'].sum()):,}** weekday scheduled trips across all lines, **{int(eshot_df['saturday_trips'].sum()):,}** Saturday trips, **{int(eshot_df['sunday_trips'].sum()):,}** Sunday trips.

{df_to_md(top_eshot)}

---

## 6. Top 20 Multimodal Transfer Hubs (150 m Spatial Clusters)

Total stops combined across Bus (12,012), Tramvay (53), İZBAN (41), Metro (24), and İZDENİZ (11): **12,141 stops** grouped into **5,765** 150 m clusters.

{df_to_md(top_hubs)}

### Live Stop Arrival Verification (`sample_hub_arrivals.json`)
{df_to_md(arr_df)}

---

## 7. Arterial Traffic Speeds & 2023 Population Baseline

* **Arterial Traffic (`ana_arterler_hiz_sure.xlsx`):** **{tmeta['rows']:,}** observations (`{tmeta['min_date']}` to `{tmeta['max_date']}`) across **{tmeta['distinct_corridors']}** directional corridors; overall median speed **{tmeta['overall_median_speed_kmh']} km/h**.

{df_to_md(slow_df)}

* **Demographics (`mahalle_nufus_2023.csv`):** **{total_pop_2023:,}** residents across **{len(demo_df)}** districts and **{total_mahalle:,}** neighborhoods.

{df_to_md(top_demo)}

---

## 8. Blueprint for Building an İzmir OD Matrix

With the datasets now saved locally under `izmir/data/`, you have every building block needed for an empirical + gravity-calibrated multimodal OD matrix:
1. **Supply Network & Travel-Time Skims:** ESHOT `eshot_routes.geojson` + `hareket_saatleri.json` (bus routes, scheduled runtimes & headways) + Metro/Tramvay/İZBAN GTFS (`stop_times.txt`) + İZDENİZ ferry schedules + `izmir_top_hubs.csv` (150 m transfer links).
2. **Observed Control Totals & Transfer Structure:** `ridership_by_mode.csv` gives exact daily/annual boardings per mode (`ESHOT`, `İzmir Metro`, `İZBAN`, `Tramvay`, `İZULAŞ`, `İZTAŞIT`, `İZDENİZ`), and `mode_transfer_matrix.csv` gives exact `mode_i → mode_j` transfer volumes to constrain multimodal path-choice / transfer penalties.
3. **Zone Generation & Attraction Weights:** `mahalle_nufus_2023.csv` (1,297 neighborhoods) + OSM/municipal POIs + hub connectivity (`est_weekday_bus_departures` & rail/ferry connections).
4. **Live Speed & Reliability Calibration:** `ana_arterler_hiz_sure.xlsx` supplies road congestion speeds by corridor/hour, while `02_capture_izmir_realtime_snapshot.py` can be scheduled (with `--top-n 60 --delay 0.7`) to measure real-world bus runtimes and bunching.
"""

    REPORT_PATH.write_text(md, encoding="utf-8")
    print(f"[OK] Wrote {REPORT_PATH} ({REPORT_PATH.stat().st_size / 1024:.1f} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
