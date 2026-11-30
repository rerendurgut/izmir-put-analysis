"""Analyze İzmir multimodal PuT supply, 150m transfer hubs, İzmirim Kart ridership/transfers, and traffic/demographics."""

from __future__ import annotations

import json
import math
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

import geopandas as gpd
import pandas as pd
from shapely.geometry import LineString, Point

IZMIR_DIR = Path(__file__).resolve().parent.parent
RAW_DIR = IZMIR_DIR / "data" / "raw"
PROC_DIR = IZMIR_DIR / "data" / "processed"

CORE_PUT_PREFIXES = (
    "ESHOT",
    "IZBAN",
    "IZMIR METRO",
    "TRAMVAY",
    "NOSTALJIK TRAMVAY",
    "IZDENIZ",
    "IZULAS",
    "IZTASIT",
    "SEFERIHISAR",
    "TELEFERIK",
)


def tr_ascii_upper(s: str) -> str:
    return (
        s.replace("İ", "I")
        .replace("ı", "I")
        .replace("i", "I")
        .replace("Ş", "S")
        .replace("ş", "S")
        .replace("Ğ", "G")
        .replace("ğ", "G")
        .replace("Ü", "U")
        .replace("ü", "U")
        .replace("Ö", "O")
        .replace("ö", "O")
        .replace("Ç", "C")
        .replace("ç", "C")
        .upper()
    )


def parse_tr_float(val: Any) -> float | None:
    if val is None:
        return None
    s = str(val).strip().replace(",", ".")
    if not s:
        return None
    try:
        return float(s)
    except ValueError:
        return None


def valid_izmir_coord(lat: float | None, lon: float | None) -> bool:
    return lat is not None and lon is not None and 37.8 <= lat <= 39.4 and 26.2 <= lon <= 28.6


def haversine_m(lon1: float, lat1: float, lon2: float, lat2: float) -> float:
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def normalize_operator(name: Any) -> str:
    if pd.isna(name):
        return ""
    s = " ".join(str(name).strip().split())
    mapping = {
        "Eshot": "ESHOT",
        "İzban": "İZBAN",
        "Izban": "İZBAN",
        "Izdeniz": "İZDENİZ",
        "İzdeniz": "İZDENİZ",
        "Izdeniz-Araba": "İZDENİZ (Araba Vapur)",
        "İzdeniz Maskematik": "İZDENİZ Maskematik",
        "Izulas": "İZULAŞ",
        "Izfas": "İZFAŞ",
        "Metro": "İzmir Metro",
        "Metro Maskematik": "Metro Maskematik",
        "Teleferik": "Teleferik",
        "Tramvay Konak": "Tramvay Konak",
        "Tramvay Karşıyaka": "Tramvay Karşıyaka",
        "Tramvay Çiğli": "Tramvay Çiğli",
        "NOSTALJİK TRAMVAY": "Nostaljik Tramvay",
        "Seferihisar Mot. Taş. Kooperat": "Seferihisar Kooperatifi",
        "Grand Plaza A.Ş": "Grand Plaza A.Ş.",
    }
    if s in mapping:
        return mapping[s]
    if s.startswith("IZTASIT "):
        return "İZTAŞIT " + s[len("IZTASIT ") :]
    return s


def is_core_put(op: str) -> bool:
    up = tr_ascii_upper(op)
    if "MASKEMATIK" in up or "ARABA VAPUR" in up:
        return False
    return any(up.startswith(p) for p in CORE_PUT_PREFIXES)


def gtfs_time_to_min(t_str: Any) -> int | None:
    if pd.isna(t_str):
        return None
    parts = str(t_str).strip().split(":")
    if len(parts) < 2:
        return None
    try:
        return int(parts[0]) * 60 + int(parts[1])
    except ValueError:
        return None


def analyze_eshot_and_stops() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, dict[int, set[str]]]:
    print("[1/5] Analyzing ESHOT bus routes, schedules, and spatial stop-to-line linkage...")
    with (RAW_DIR / "eshot" / "hatlar.json").open("r", encoding="utf-8-sig") as f:
        hatlar_df = pd.DataFrame(json.load(f)["Data"])
    hatlar_df["HatNo"] = hatlar_df["HatNo"].astype(str).str.strip()

    with (RAW_DIR / "eshot" / "hareket_saatleri.json").open("r", encoding="utf-8-sig") as f:
        sched_df = pd.DataFrame(json.load(f)["Data"])
    sched_df["HatNo"] = sched_df["HatNo"].astype(str).str.strip()

    # Trips per HatNo by ProgramAdi
    prog_counts = (
        sched_df.groupby(["HatNo", "ProgramAdi"])
        .size()
        .unstack(fill_value=0)
        .reset_index()
    )
    rename_prog = {}
    for c in prog_counts.columns:
        if c == "Haftaiçi":
            rename_prog[c] = "weekday_trips"
        elif c == "Cumartesi":
            rename_prog[c] = "saturday_trips"
        elif c == "Pazar":
            rename_prog[c] = "sunday_trips"
    prog_counts = prog_counts.rename(columns=rename_prog)
    for col in ("weekday_trips", "saturday_trips", "sunday_trips"):
        if col not in prog_counts.columns:
            prog_counts[col] = 0

    service_stats = (
        sched_df.groupby("HatNo")
        .agg(
            median_runtime_min=("ServisSuresi", "median"),
            directions_scheduled=("Yon", "nunique"),
        )
        .reset_index()
    )

    # Route geometries from hat_guzergahlari.csv
    shapes_df = pd.read_csv(
        RAW_DIR / "eshot" / "hat_guzergahlari.csv", sep=";", encoding="utf-8-sig", low_memory=False
    )
    shapes_df["HAT_NO"] = shapes_df["HAT_NO"].astype(str).str.strip()
    route_rows: list[dict[str, Any]] = []
    for (hat_no, yon), grp in shapes_df.groupby(["HAT_NO", "YON"], sort=False):
        pts = [
            (float(lon), float(lat))
            for lon, lat in zip(grp["BOYLAM"], grp["ENLEM"])
            if pd.notna(lon) and pd.notna(lat)
        ]
        if len(pts) >= 2:
            route_rows.append({"HAT_NO": hat_no, "YON": yon, "geometry": LineString(pts)})

    routes_gdf = gpd.GeoDataFrame(route_rows, crs="EPSG:4326")
    routes_utm = routes_gdf.to_crs("EPSG:32635")
    routes_gdf["length_km"] = (routes_utm.length / 1000.0).round(2)
    routes_gdf.to_file(PROC_DIR / "eshot_routes.geojson", driver="GeoJSON")

    line_len = (
        routes_gdf.groupby("HAT_NO")
        .agg(mean_route_km=("length_km", "mean"), mapped_directions=("YON", "nunique"))
        .reset_index()
        .rename(columns={"HAT_NO": "HatNo"})
    )
    line_len["mean_route_km"] = line_len["mean_route_km"].round(2)

    # ESHOT stops
    with (RAW_DIR / "eshot" / "duraklar.json").open("r", encoding="utf-8-sig") as f:
        duraklar_raw = json.load(f)["Data"]
    stop_rows: list[dict[str, Any]] = []
    for d in duraklar_raw:
        lat = parse_tr_float(d.get("X_Koordinati"))
        lon = parse_tr_float(d.get("y_koordinati"))
        code = d.get("DurakKodu")
        if not valid_izmir_coord(lat, lon) or code is None:
            continue
        stop_rows.append(
            {
                "mode": "bus",
                "stop_id": str(int(float(code))),
                "durak_kodu": int(float(code)),
                "stop_name": str(d.get("DurakAdi") or "").strip(),
                "ilce": str(d.get("IlceAdi") or "").strip(),
                "mahalle": str(d.get("MahalleAdi") or "").strip(),
                "lat": lat,
                "lon": lon,
            }
        )
    bus_stops_df = pd.DataFrame(stop_rows).drop_duplicates(subset=["durak_kodu"]).reset_index(drop=True)
    bus_stops_gdf = gpd.GeoDataFrame(
        bus_stops_df,
        geometry=[Point(xy) for xy in zip(bus_stops_df["lon"], bus_stops_df["lat"])],
        crs="EPSG:4326",
    )

    # Spatial join stops within 35m of route polylines
    stops_utm = bus_stops_gdf[["durak_kodu", "geometry"]].to_crs("EPSG:32635")
    routes_buf = gpd.GeoDataFrame(
        {"HAT_NO": routes_utm["HAT_NO"].values},
        geometry=routes_utm.geometry.buffer(35.0),
        crs="EPSG:32635",
    )
    joined = gpd.sjoin(stops_utm, routes_buf, how="inner", predicate="within")
    pairs = joined[["durak_kodu", "HAT_NO"]].drop_duplicates()

    stop_to_lines: dict[int, set[str]] = defaultdict(set)
    for r in pairs.itertuples(index=False):
        stop_to_lines[int(r.durak_kodu)].add(str(r.HAT_NO))

    line_stop_counts = (
        pairs.groupby("HAT_NO")["durak_kodu"]
        .nunique()
        .reset_index(name="mapped_stop_count")
        .rename(columns={"HAT_NO": "HatNo"})
    )

    # Live fleet counts (optional if running before live capture)
    live_path = PROC_DIR / "live_fleet_snapshot.csv"
    if live_path.exists():
        live_df = pd.read_csv(live_path)
        live_df["hat_no"] = live_df["hat_no"].astype(str).str.strip()
        live_counts = (
            live_df.groupby("hat_no")["otobus_id"]
            .nunique()
            .reset_index(name="live_active_buses")
            .rename(columns={"hat_no": "HatNo"})
        )
    else:
        live_counts = pd.DataFrame(columns=["HatNo", "live_active_buses"])

    supply_df = (
        hatlar_df[
            [
                "HatNo",
                "HatAdi",
                "HatBaslangic",
                "HatBitis",
                "Baykus",
                "RingHatti",
                "UcretIadeli",
                "HizmetBirimi",
            ]
        ]
        .drop_duplicates("HatNo")
        .merge(prog_counts[["HatNo", "weekday_trips", "saturday_trips", "sunday_trips"]], on="HatNo", how="left")
        .merge(service_stats, on="HatNo", how="left")
        .merge(line_len, on="HatNo", how="left")
        .merge(line_stop_counts, on="HatNo", how="left")
        .merge(live_counts, on="HatNo", how="left")
    )
    for col in ("weekday_trips", "saturday_trips", "sunday_trips", "mapped_stop_count", "live_active_buses"):
        supply_df[col] = supply_df[col].fillna(0).astype(int)
    supply_df = supply_df.sort_values(["weekday_trips", "live_active_buses"], ascending=False).reset_index(drop=True)
    supply_df.to_csv(PROC_DIR / "eshot_line_supply.csv", index=False)
    print(f"  Saved eshot_line_supply.csv ({len(supply_df)} lines) & eshot_routes.geojson ({len(routes_gdf)} polylines)")
    return supply_df, bus_stops_df, pairs, stop_to_lines


def analyze_rail_and_ferry() -> tuple[pd.DataFrame, list[dict[str, Any]]]:
    print("[2/5] Analyzing Metro, Tramvay, İZBAN GTFS feeds & İZDENİZ ferry schedules...")
    summary_rows: list[dict[str, Any]] = []
    extra_stops: list[dict[str, Any]] = []

    for mode, folder, label in [
        ("metro", "metro", "İzmir Metro"),
        ("tram", "tramizmir", "Tram İzmir"),
        ("izban", "izban", "İZBAN"),
    ]:
        gdir = RAW_DIR / "gtfs" / folder
        routes = pd.read_csv(gdir / "routes.txt")
        stops = pd.read_csv(gdir / "stops.txt")
        trips = pd.read_csv(gdir / "trips.txt")
        stop_times = pd.read_csv(gdir / "stop_times.txt", usecols=["trip_id", "departure_time", "stop_id", "stop_sequence"])
        cal = pd.read_csv(gdir / "calendar.txt")

        # Day type service_ids
        weekday_sids = set(cal[cal["monday"] == 1]["service_id"].astype(str))
        sat_sids = set(cal[cal["saturday"] == 1]["service_id"].astype(str))
        sun_sids = set(cal[cal["sunday"] == 1]["service_id"].astype(str))

        trips["service_id_str"] = trips["service_id"].astype(str)
        wk_trips = trips[trips["service_id_str"].isin(weekday_sids)]
        sat_trips = trips[trips["service_id_str"].isin(sat_sids)]
        sun_trips = trips[trips["service_id_str"].isin(sun_sids)]

        # AM peak headway (07:00-09:00) at origin stop of weekday trips per route_id
        first_stops = stop_times.sort_values("stop_sequence").drop_duplicates("trip_id")
        wk_origins = wk_trips[["trip_id", "route_id"]].merge(first_stops, on="trip_id", how="inner")
        wk_origins["dep_min"] = wk_origins["departure_time"].map(gtfs_time_to_min)
        am_headways: list[float] = []
        for _, grp in wk_origins.groupby("route_id"):
            mins = sorted(m for m in grp["dep_min"].dropna() if 7 * 60 <= m < 9 * 60)
            diffs = [b - a for a, b in zip(mins, mins[1:]) if b > a]
            if diffs:
                am_headways.append(sum(diffs) / len(diffs))
        median_am_hw = round(float(pd.Series(am_headways).median()), 1) if am_headways else None

        summary_rows.append(
            {
                "mode": mode,
                "system": label,
                "routes_or_od_pairs": len(routes),
                "stops_or_piers": len(stops),
                "weekday_trips": len(wk_trips),
                "saturday_trips": len(sat_trips),
                "sunday_trips": len(sun_trips),
                "median_am_peak_headway_min": median_am_hw,
            }
        )

        # Map stop_id -> distinct route labels
        route_label_col = "route_short_name" if routes["route_short_name"].notna().any() else "route_long_name"
        route_map = routes.set_index("route_id")[route_label_col].fillna(routes.set_index("route_id")["route_long_name"]).to_dict()
        st_routes = stop_times[["trip_id", "stop_id"]].drop_duplicates().merge(trips[["trip_id", "route_id"]], on="trip_id")
        stop_lines_map: dict[str, set[str]] = defaultdict(set)
        for r in st_routes.itertuples(index=False):
            rname = str(route_map.get(r.route_id, r.route_id))
            stop_lines_map[str(r.stop_id)].add(f"{mode}:{rname}")

        for s in stops.itertuples(index=False):
            lat, lon = float(s.stop_lat), float(s.stop_lon)
            if not valid_izmir_coord(lat, lon):
                continue
            sid = str(s.stop_id)
            extra_stops.append(
                {
                    "mode": mode,
                    "stop_id": sid,
                    "durak_kodu": None,
                    "stop_name": str(s.stop_name).strip(),
                    "ilce": "",
                    "mahalle": "",
                    "lat": lat,
                    "lon": lon,
                    "gtfs_lines": stop_lines_map.get(sid, {f"{mode}:line"}),
                }
            )

    # İZDENİZ from OpenAPI JSONs
    with (RAW_DIR / "izdeniz" / "iskeleler.json").open("r", encoding="utf-8-sig") as f:
        piers = [p for p in json.load(f) if p.get("AktifMi")]
    with (RAW_DIR / "izdeniz" / "schedules.json").open("r", encoding="utf-8-sig") as f:
        iz_sched = json.load(f)

    day_sailings: dict[int, int] = defaultdict(int)
    od_pairs: set[tuple[str, str]] = set()
    pier_dests: dict[int, set[str]] = defaultdict(set)
    for rec in iz_sched:
        gid = int(rec["gun_id"])
        orig = str(rec["iskele_adi"]).strip()
        pid = int(rec["iskele_id"])
        for s in rec.get("seferler", []):
            if s.get("IptalMi"):
                continue
            day_sailings[gid] += 1
            for v in s.get("VarisYerleri", []):
                dest = str(v.get("iskeleAdi", "")).strip()
                if dest:
                    od_pairs.add((orig, dest))
                    pier_dests[pid].add(f"ferry:{orig}->{dest}")

    summary_rows.append(
        {
            "mode": "ferry",
            "system": "İZDENİZ",
            "routes_or_od_pairs": len(od_pairs),
            "stops_or_piers": len(piers),
            "weekday_trips": day_sailings.get(1, 0),
            "saturday_trips": day_sailings.get(6, 0),
            "sunday_trips": day_sailings.get(7, 0),
            "median_am_peak_headway_min": None,
        }
    )

    for p in piers:
        lat = parse_tr_float(p.get("Enlem"))
        lon = parse_tr_float(p.get("Boylam"))
        if not valid_izmir_coord(lat, lon):
            continue
        pid = int(p["IskeleId"])
        extra_stops.append(
            {
                "mode": "ferry",
                "stop_id": str(pid),
                "durak_kodu": None,
                "stop_name": f"{str(p['Adi']).strip()} İskele",
                "ilce": "",
                "mahalle": "",
                "lat": lat,
                "lon": lon,
                "gtfs_lines": pier_dests.get(pid, {"ferry:iskele"}),
            }
        )

    rf_df = pd.DataFrame(summary_rows)
    rf_df.to_csv(PROC_DIR / "rail_ferry_summary.csv", index=False)
    print("  Saved rail_ferry_summary.csv")
    return rf_df, extra_stops


def build_multimodal_hubs(
    bus_stops_df: pd.DataFrame,
    extra_stops: list[dict[str, Any]],
    stop_to_lines: dict[int, set[str]],
    supply_df: pd.DataFrame,
) -> pd.DataFrame:
    print("[3/5] Clustering multimodal stops (150m) and ranking transfer hubs...")
    weekday_map = supply_df.set_index("HatNo")["weekday_trips"].to_dict()

    all_rows: list[dict[str, Any]] = []
    for r in bus_stops_df.itertuples(index=False):
        lines = stop_to_lines.get(int(r.durak_kodu), set())
        all_rows.append(
            {
                "mode": "bus",
                "stop_id": r.stop_id,
                "stop_name": r.stop_name,
                "ilce": r.ilce,
                "mahalle": r.mahalle,
                "lat": r.lat,
                "lon": r.lon,
                "bus_lines": lines,
                "rail_ferry_lines": set(),
            }
        )
    for e in extra_stops:
        all_rows.append(
            {
                "mode": e["mode"],
                "stop_id": e["stop_id"],
                "stop_name": e["stop_name"],
                "ilce": e["ilce"],
                "mahalle": e["mahalle"],
                "lat": e["lat"],
                "lon": e["lon"],
                "bus_lines": set(),
                "rail_ferry_lines": set(e["gtfs_lines"]),
            }
        )

    all_df = pd.DataFrame(all_rows)
    all_gdf = gpd.GeoDataFrame(
        all_df.drop(columns=["bus_lines", "rail_ferry_lines"]).assign(
            serving_lines_count=all_df["bus_lines"].map(len) + all_df["rail_ferry_lines"].map(len)
        ),
        geometry=[Point(xy) for xy in zip(all_df["lon"], all_df["lat"])],
        crs="EPSG:4326",
    )
    all_gdf.to_file(PROC_DIR / "izmir_all_stops.geojson", driver="GeoJSON")

    # Sort rail/ferry stops first, then highest-line bus stops so hub centroids anchor cleanly on stations
    all_df["priority"] = all_df.apply(
        lambda r: (0 if r["mode"] != "bus" else 1, -len(r["bus_lines"]), -len(r["rail_ferry_lines"])),
        axis=1,
    )
    all_df = all_df.sort_values("priority").reset_index(drop=True)

    # Greedy 150m spatial hash clustering (~0.0015 deg grid cell)
    grid: dict[tuple[int, int], list[int]] = defaultdict(list)
    cluster_reps: list[tuple[float, float]] = []
    cluster_members: dict[int, list[int]] = defaultdict(list)

    for idx, row in enumerate(all_df.itertuples(index=False)):
        gx, gy = int(row.lon / 0.0015), int(row.lat / 0.0015)
        assigned = -1
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for cid in grid[(gx + dx, gy + dy)]:
                    clon, clat = cluster_reps[cid]
                    if haversine_m(row.lon, row.lat, clon, clat) <= 150.0:
                        assigned = cid
                        break
                if assigned != -1:
                    break
            if assigned != -1:
                break
        if assigned == -1:
            assigned = len(cluster_reps)
            cluster_reps.append((row.lon, row.lat))
            grid[(gx, gy)].append(assigned)
        cluster_members[assigned].append(idx)

    hub_rows: list[dict[str, Any]] = []
    for cid, idxs in cluster_members.items():
        sub = all_df.iloc[idxs]
        bus_lines: set[str] = set()
        rf_lines: set[str] = set()
        for bl in sub["bus_lines"]:
            bus_lines.update(bl)
        for rl in sub["rail_ferry_lines"]:
            rf_lines.update(rl)

        modes = sorted(set(sub["mode"]))
        rf_modes = [m for m in modes if m != "bus"]
        non_bus_names = [n for m, n in zip(sub["mode"], sub["stop_name"]) if m != "bus" and n]
        hub_name = non_bus_names[0] if non_bus_names else sub["stop_name"].iloc[0]
        ilces = [x for x in sub["ilce"] if x]
        ilce = ilces[0] if ilces else ""
        est_wk_bus_deps = sum(int(weekday_map.get(ln, 0)) for ln in bus_lines)

        hub_rows.append(
            {
                "cluster_id": cid,
                "hub_name": hub_name,
                "ilce": ilce,
                "lat": round(float(sub["lat"].mean()), 6),
                "lon": round(float(sub["lon"].mean()), 6),
                "stops_in_cluster": len(sub),
                "modes": ",".join(modes),
                "distinct_bus_lines": len(bus_lines),
                "rail_ferry_modes_count": len(rf_modes),
                "rail_ferry_lines_count": len(rf_lines),
                "total_distinct_lines": len(bus_lines) + len(rf_lines),
                "est_weekday_bus_departures": est_wk_bus_deps,
                "sample_bus_lines": ",".join(sorted(bus_lines)[:15]),
            }
        )

    hubs_df = (
        pd.DataFrame(hub_rows)
        .sort_values(["total_distinct_lines", "est_weekday_bus_departures"], ascending=False)
        .reset_index(drop=True)
    )
    hubs_df.to_csv(PROC_DIR / "izmir_top_hubs.csv", index=False)
    print(f"  Saved izmir_all_stops.geojson ({len(all_gdf):,} stops) & izmir_top_hubs.csv ({len(hubs_df):,} hubs)")
    return hubs_df


def analyze_ridership_and_transfers() -> tuple[pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    print("[4/5] Analyzing İzmirim Kart ridership and transfer matrices...")
    ik = pd.read_csv(RAW_DIR / "ridership" / "izmirim_kart_ulasim_istatistikleri.csv", sep=";", encoding="utf-8-sig")
    ik["DATE_DT"] = pd.to_datetime(ik["DATE"], dayfirst=True, errors="coerce")
    ik["operator"] = ik["INSTITUTION"].map(normalize_operator)
    ik["is_core_put"] = ik["operator"].map(is_core_put)
    fare_cols = [
        "FULL_FARE",
        "STUDENT",
        "TEACHER",
        "SIXTY_YEARS_OLD",
        "TICKET",
        "CHILD",
        "PERSONNEL",
        "FREE",
        "BANK CARD",
    ]
    for c in fare_cols:
        ik[c] = pd.to_numeric(ik[c], errors="coerce").fillna(0)
    ik["total_boardings"] = ik[fare_cols].sum(axis=1)
    ik["year"] = ik["DATE_DT"].dt.year
    ik["is_weekend"] = ik["DATE_DT"].dt.day_of_week >= 5

    # Determine latest full calendar year (has >= 360 distinct dates)
    dates_per_year = ik.groupby("year")["DATE_DT"].nunique()
    full_years = [int(y) for y, cnt in dates_per_year.items() if cnt >= 360]
    latest_full_year = max(full_years) if full_years else int(ik["year"].max())

    ik_full = ik[ik["year"] == latest_full_year]
    core_total_full_year = ik_full[ik_full["is_core_put"]]["total_boardings"].sum()

    mode_rows: list[dict[str, Any]] = []
    for (op, core), grp in ik.groupby(["operator", "is_core_put"]):
        grp_yr = grp[grp["year"] == latest_full_year]
        yr_total = int(grp_yr["total_boardings"].sum())
        all_total = int(grp["total_boardings"].sum())
        wk_avg = grp_yr[~grp_yr["is_weekend"]].groupby("DATE_DT")["total_boardings"].sum().mean()
        we_avg = grp_yr[grp_yr["is_weekend"]].groupby("DATE_DT")["total_boardings"].sum().mean()
        mode_rows.append(
            {
                "operator": op,
                "is_core_put": core,
                "total_boardings_all_years": all_total,
                f"boardings_{latest_full_year}": yr_total,
                f"core_mode_share_pct_{latest_full_year}": (
                    round(100.0 * yr_total / core_total_full_year, 2) if core and core_total_full_year > 0 else 0.0
                ),
                f"avg_weekday_daily_{latest_full_year}": round(float(wk_avg), 0) if pd.notna(wk_avg) else 0,
                f"avg_weekend_daily_{latest_full_year}": round(float(we_avg), 0) if pd.notna(we_avg) else 0,
                "full_fare_pct": round(100.0 * grp["FULL_FARE"].sum() / max(all_total, 1), 1),
                "student_pct": round(100.0 * grp["STUDENT"].sum() / max(all_total, 1), 1),
                "free_pct": round(100.0 * grp["FREE"].sum() / max(all_total, 1), 1),
                "bank_card_pct": round(100.0 * grp["BANK CARD"].sum() / max(all_total, 1), 1),
            }
        )

    ridership_df = pd.DataFrame(mode_rows).sort_values(
        f"boardings_{latest_full_year}", ascending=False
    ).reset_index(drop=True)
    ridership_df.to_csv(PROC_DIR / "ridership_by_mode.csv", index=False)

    # Transfers
    ak = pd.read_csv(RAW_DIR / "ridership" / "izmirim_kart_aktarmali_binis.csv", sep=";", encoding="cp1254")
    ak["DATE_DT"] = pd.to_datetime(ak["DATE"], dayfirst=True, errors="coerce")
    ak["boarding_mode"] = ak["BOARDING"].map(normalize_operator)
    ak["transfer_mode"] = ak["TRANSFER"].map(normalize_operator)
    ak = ak[(ak["boarding_mode"] != "TEST") & (ak["transfer_mode"] != "TEST")].copy()
    ak_fare_cols = [c for c in fare_cols if c in ak.columns]
    for c in ak_fare_cols:
        ak[c] = pd.to_numeric(ak[c], errors="coerce").fillna(0)
    ak["total_transfers"] = ak[ak_fare_cols].sum(axis=1)
    ak["year"] = ak["DATE_DT"].dt.year

    ak_yr = ak[ak["year"] == latest_full_year]
    yr_days = max(int(ak_yr["DATE_DT"].nunique()), 1)
    total_all_transfers = ak["total_transfers"].sum()

    tr_df = (
        ak.groupby(["boarding_mode", "transfer_mode"])["total_transfers"]
        .sum()
        .reset_index(name="total_transfers_all_years")
        .merge(
            ak_yr.groupby(["boarding_mode", "transfer_mode"])["total_transfers"]
            .sum()
            .reset_index(name=f"transfers_{latest_full_year}"),
            on=["boarding_mode", "transfer_mode"],
            how="left",
        )
    )
    tr_df[f"transfers_{latest_full_year}"] = tr_df[f"transfers_{latest_full_year}"].fillna(0).astype(int)
    tr_df[f"avg_daily_transfers_{latest_full_year}"] = (tr_df[f"transfers_{latest_full_year}"] / yr_days).round(0).astype(int)
    tr_df["share_of_all_transfers_pct"] = (100.0 * tr_df["total_transfers_all_years"] / max(total_all_transfers, 1)).round(2)
    tr_df = tr_df.sort_values(f"transfers_{latest_full_year}", ascending=False).reset_index(drop=True)
    tr_df.to_csv(PROC_DIR / "mode_transfer_matrix.csv", index=False)

    meta = {
        "ridership_min_date": str(ik["DATE_DT"].min().date()),
        "ridership_max_date": str(ik["DATE_DT"].max().date()),
        "latest_full_year": latest_full_year,
        "core_put_boardings_latest_full_year": int(core_total_full_year),
        "total_transfers_latest_full_year": int(tr_df[f"transfers_{latest_full_year}"].sum()),
    }
    print(f"  Saved ridership_by_mode.csv & mode_transfer_matrix.csv (full year={latest_full_year})")
    return ridership_df, tr_df, meta


def analyze_traffic_and_demographics() -> tuple[dict[str, Any], pd.DataFrame]:
    print("[5/5] Analyzing arterial traffic speeds and 2023 neighborhood population...")
    xl = pd.read_excel(RAW_DIR / "ridership" / "ana_arterler_hiz_sure.xlsx", sheet_name="HızDakika")
    xl["TARIH_DT"] = pd.to_datetime(xl["TARIH"], errors="coerce")
    xl["corridor"] = xl["BASLAMA"].astype(str).str.strip() + " -> " + xl["BITIS"].astype(str).str.strip()
    xl["hour"] = xl["SAAT"].astype(str).str.slice(0, 2).astype(int)
    am_peak = xl[xl["hour"].isin([8, 9])]
    off_peak = xl[xl["hour"].isin([13, 14])]
    corridor_stats = (
        xl.groupby("corridor")
        .agg(obs=("HIZ", "count"), median_speed_kmh=("HIZ", "median"), median_duration_min=("SURE", "median"))
        .sort_values("median_speed_kmh")
        .reset_index()
    )
    traffic_summary = {
        "rows": int(len(xl)),
        "min_date": str(xl["TARIH_DT"].min().date()),
        "max_date": str(xl["TARIH_DT"].max().date()),
        "distinct_corridors": int(xl["corridor"].nunique()),
        "overall_median_speed_kmh": round(float(xl["HIZ"].median()), 1),
        "am_peak_median_speed_kmh": round(float(am_peak["HIZ"].median()), 1) if not am_peak.empty else None,
        "midday_median_speed_kmh": round(float(off_peak["HIZ"].median()), 1) if not off_peak.empty else None,
        "slowest_corridors": corridor_stats.head(5).to_dict("records"),
        "fastest_corridors": corridor_stats.tail(5).iloc[::-1].to_dict("records"),
    }
    with (PROC_DIR / "arterial_traffic_summary.json").open("w", encoding="utf-8") as f:
        json.dump(traffic_summary, f, ensure_ascii=False, indent=2)

    pop = pd.read_csv(RAW_DIR / "demographics" / "mahalle_nufus_2023.csv", sep=";", encoding="utf-8-sig")
    for col in ("NUFUS_ERKEK_TOPLAM", "NUFUS_KADIN_TOPLAM"):
        pop[col] = pd.to_numeric(pop[col].astype(str).str.strip(), errors="coerce").fillna(0).astype(int)
    pop["TOTAL_POP"] = pop["NUFUS_ERKEK_TOPLAM"] + pop["NUFUS_KADIN_TOPLAM"]
    dist_pop = (
        pop.groupby("ILCE_ADI")
        .agg(
            neighborhoods=("MAHALLE_ADI", "count"),
            total_pop_2023=("TOTAL_POP", "sum"),
            male_pop=("NUFUS_ERKEK_TOPLAM", "sum"),
            female_pop=("NUFUS_KADIN_TOPLAM", "sum"),
        )
        .reset_index()
        .sort_values("total_pop_2023", ascending=False)
        .reset_index(drop=True)
    )
    dist_pop.to_csv(PROC_DIR / "demographics_summary.csv", index=False)
    print(f"  Saved arterial_traffic_summary.json ({len(xl):,} obs) & demographics_summary.csv ({len(dist_pop)} districts)")
    return traffic_summary, dist_pop


def main() -> int:
    PROC_DIR.mkdir(parents=True, exist_ok=True)
    supply_df, bus_stops_df, _, stop_to_lines = analyze_eshot_and_stops()
    _, extra_stops = analyze_rail_and_ferry()
    build_multimodal_hubs(bus_stops_df, extra_stops, stop_to_lines, supply_df)
    _, _, meta = analyze_ridership_and_transfers()
    with (PROC_DIR / "ridership_metadata.json").open("w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)
    analyze_traffic_and_demographics()
    print("\nAll İzmir analytical datasets generated in izmir/data/processed/.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
