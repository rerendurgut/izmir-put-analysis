"""Generate İzmir multimodal OD matrix report at izmir/reports/izmir_od_report.md."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

IZMIR_DIR = Path(__file__).resolve().parent.parent
PROC_DIR = IZMIR_DIR / "data" / "processed"
REPORT_PATH = IZMIR_DIR / "reports" / "izmir_od_report.md"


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


def main() -> int:
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with (PROC_DIR / "od_calibration_summary.json").open("r", encoding="utf-8") as f:
        cal = json.load(f)

    zone_df = pd.read_csv(PROC_DIR / "od_zone_summary.csv")
    dp_df = pd.read_csv(PROC_DIR / "od_district_pairs.csv")
    nb_top = pd.read_csv(PROC_DIR / "od_neighborhood_top500.csv")

    mode_rows = []
    for m in ("bus", "metro", "izban", "tram", "ferry"):
        obs = round(100.0 * cal["observed_mode_shares"][m], 2)
        mod = round(100.0 * cal["modeled_mode_shares"][m], 2)
        mode_rows.append(
            {
                "mode": m,
                "observed_2023_share_pct": obs,
                "modeled_share_pct": mod,
                "diff_pct_pts": round(mod - obs, 2),
            }
        )
    mode_fit_df = pd.DataFrame(mode_rows)

    dist_summary = (
        zone_df.groupby("district", as_index=False)
        .agg(
            tazs=("taz_id", "count"),
            pop_2023=("pop_2023", "sum"),
            diger_yapi=("diger_yapi", "sum"),
            bus_departures_weekday=("bus_departures_weekday", "sum"),
            origins_weekday=("origins_weekday", "sum"),
            destinations_weekday=("destinations_weekday", "sum"),
            net_inflow=("net_inflow", "sum"),
            mean_out_time_min=("mean_out_time_min", "mean"),
        )
        .sort_values("destinations_weekday", ascending=False)
    )
    for c in ("pop_2023", "diger_yapi", "bus_departures_weekday", "origins_weekday", "destinations_weekday", "net_inflow"):
        dist_summary[c] = dist_summary[c].round(0).astype(int)
    dist_summary["mean_out_time_min"] = dist_summary["mean_out_time_min"].round(1)

    top_importers = dist_summary.sort_values("net_inflow", ascending=False).head(8)[
        ["district", "pop_2023", "origins_weekday", "destinations_weekday", "net_inflow"]
    ].copy()
    top_exporters = dist_summary.sort_values("net_inflow", ascending=True).head(8)[
        ["district", "pop_2023", "origins_weekday", "destinations_weekday", "net_inflow"]
    ].copy()
    for df_fmt in (top_importers, top_exporters):
        for c in ("pop_2023", "origins_weekday", "destinations_weekday", "net_inflow"):
            df_fmt[c] = df_fmt[c].map(lambda x: f"{int(x):,}")

    inter_dist = dp_df[~dp_df["is_intrazonal"]].head(20).copy()
    inter_dist["trips_weekday"] = inter_dist["trips_weekday"].map(lambda x: f"{int(round(x)):,}")
    inter_dist = inter_dist[
        ["origin_district", "dest_district", "trips_weekday", "mean_gen_time_min", "distance_km", "dominant_mode_chain"]
    ]

    intra_dist = dp_df[dp_df["is_intrazonal"]].head(10).copy()
    intra_dist["trips_weekday"] = intra_dist["trips_weekday"].map(lambda x: f"{int(round(x)):,}")
    intra_dist = intra_dist[
        ["origin_district", "trips_weekday", "mean_gen_time_min", "distance_km"]
    ]

    top_nb_flows = nb_top.head(25).copy()
    top_nb_flows["trips_weekday"] = top_nb_flows["trips_weekday"].map(lambda x: f"{int(round(x)):,}")
    top_nb_flows = top_nb_flows[
        [
            "origin_district",
            "origin_mahalle",
            "dest_district",
            "dest_mahalle",
            "trips_weekday",
            "gen_time_min",
            "distance_km",
            "mode_chain",
        ]
    ]

    top_dest_taz = zone_df.sort_values("destinations_weekday", ascending=False).head(20)[
        [
            "district",
            "mahalle",
            "pop_2023",
            "diger_yapi",
            "bus_departures_weekday",
            "rail_ferry_lines",
            "origins_weekday",
            "destinations_weekday",
            "net_inflow",
        ]
    ].copy()
    for c in ("pop_2023", "diger_yapi", "bus_departures_weekday", "origins_weekday", "destinations_weekday", "net_inflow"):
        top_dest_taz[c] = top_dest_taz[c].map(lambda x: f"{int(round(x)):,}")

    md = f"""# İzmir Multimodal Public Transport (PuT) OD Matrix Report

Generated automatically by `izmir/scripts/06_generate_od_report.py`.

---

## 1. Methodology & Calibration Summary

* **Spatial Zoning:** **{cal['active_tazs']}** transit-served neighborhood TAZs across **{cal['districts']}** districts (preserving 100% of İzmir's **4,479,249** residents from `mahalle_nufus_2023.csv` and building stocks from `bina_sayilari_mahalle.csv`).
* **Network Skim:** 5-mode directed graph (**ESHOT Bus + İzmir Metro + İZBAN + Tram İzmir + İZDENİZ Ferry + 500 m walk transfers**), yielding **{cal['reachable_pairs_pct']}%** graph reachability across all {cal['active_tazs'] * cal['active_tazs']:,} OD pairs.
* **Observed 2023 Weekday Demand Control Totals (İzmirim Kart, 260 weekdays):**
  * Average weekday boardings: **{cal['observed_weekday_boardings']:,.1f}**
  * Average weekday transfers: **{cal['observed_weekday_transfers']:,.1f}** (observed transfer ratio = **{cal['observed_transfer_ratio']}**)
  * Target linked weekday PuT trips: **{cal['target_linked_weekday_trips']:,.1f}**
* **Calibrated Doubly-Constrained Gravity Model (Furness IPF):**
  * Selected impedance decay: **$\\beta^* = {cal['beta']}$** (Furness max marginal error = `{cal['furness_max_err']:.2e}`)
  * Modeled mean generalized trip time: **{cal['mean_gen_time_min']} min** (mean straight-line distance: **{cal['mean_distance_km']} km**)
  * Modeled transfer ratio: **{cal['modeled_transfer_ratio']}** (on top {cal['traced_coverage_pct']}% traced flows)

### Observed vs. Modeled Mode Share Fit
{df_to_md(mode_fit_df)}

---

## 2. Top 20 Inter-District OD Corridors (Weekday Linked Trips)

{df_to_md(inter_dist)}

### District Net Importers (Job / Activity Attractors) vs. Net Exporters (Residential Producers)

**Top 8 Net Importers (`destinations - origins > 0`)**
{df_to_md(top_importers)}

**Top 8 Net Exporters (`destinations - origins < 0`)**
{df_to_md(top_exporters)}

### Top 10 Intrazonal District Flows
{df_to_md(intra_dist)}

---

## 3. Top 25 Inter-Neighborhood OD Flows

{df_to_md(top_nb_flows)}

---

## 4. Top 20 Trip-Attracting Neighborhoods (TAZs)

{df_to_md(top_dest_taz)}

---

## 5. Output Files & Practical Usage

* `data/processed/od_district_30x30.csv` — Ready-to-open **30 × 30** square district OD matrix (Excel / Python / R).
* `data/processed/od_district_pairs.csv` — All 900 district OD pairs with travel times, distances, and dominant mode chains.
* `data/processed/od_district_desire_lines.geojson` — **{cal['district_desire_lines_ge_500']}** inter-district desire lines (`>= 500` trips/weekday) for QGIS styling by `trips_weekday`.
* `data/processed/od_neighborhood_891.parquet` — **{cal['neighborhood_pairs_ge_1_trip']:,}** neighborhood OD pairs (`>= 1` trip/weekday) in compact Parquet format.
* `data/processed/od_neighborhood_top500.csv` & `od_neighborhood_top500_desire_lines.geojson` — Top 500 inter-neighborhood corridors ready for GIS mapping.
* `data/processed/od_zone_summary.csv` — Zone-level productions, attractions, net inflow, demographics, and PuT supply for all 891 TAZs.
"""
    REPORT_PATH.write_text(md, encoding="utf-8")
    print(f"[OK] Wrote {REPORT_PATH} ({REPORT_PATH.stat().st_size / 1024:.1f} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
