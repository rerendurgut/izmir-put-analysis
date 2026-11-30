"""Construct 5-mode transit skims and doubly-constrained calibrated OD matrices for İzmir."""

from __future__ import annotations

import json
import math
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import geopandas as gpd
import numpy as np
import pandas as pd
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra
from scipy.spatial import cKDTree
from shapely.geometry import LineString, Point

IZMIR_DIR = Path(__file__).resolve().parent.parent
RAW_DIR = IZMIR_DIR / "data" / "raw"
PROC_DIR = IZMIR_DIR / "data" / "processed"

MODES = ("bus", "metro", "izban", "tram", "ferry")
BOARDING_WAIT_MIN = {
    "metro": 2.5,
    "tram": 4.0,
    "izban": 5.5,
    "ferry": 9.0,
}
TRANSFER_PENALTY_MIN = 2.5
BUS_IVT_FACTOR = 1.45
RAIL_IVT_FACTOR = 0.85
FERRY_IVT_FACTOR = 0.80
WALK_SPEED_KMH = 4.5
BETA_GRID = [0.025, 0.035, 0.045, 0.055, 0.065, 0.075, 0.085, 0.10]


def tr_ascii_upper(s: Any) -> str:
    if s is None or (isinstance(s, float) and math.isnan(s)):
        return ""
    return " ".join(
        str(s)
        .strip()
        .replace("İ", "I")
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
        .split()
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


def haversine_km_matrix(lats: np.ndarray, lons: np.ndarray) -> np.ndarray:
    r = 6371.0
    lat_r = np.radians(lats)
    lon_r = np.radians(lons)
    dlat = lat_r[:, None] - lat_r[None, :]
    dlon = lon_r[:, None] - lon_r[None, :]
    a = np.sin(dlat / 2.0) ** 2 + np.cos(lat_r[:, None]) * np.cos(lat_r[None, :]) * np.sin(dlon / 2.0) ** 2
    return 2.0 * r * np.arctan2(np.sqrt(a), np.sqrt(np.maximum(0.0, 1.0 - a)))


def gtfs_time_to_min(t_str: Any) -> float | None:
    if pd.isna(t_str):
        return None
    parts = str(t_str).strip().split(":")
    if len(parts) < 2:
        return None
    try:
        sec = int(parts[2]) if len(parts) >= 3 else 0
        return int(parts[0]) * 60 + int(parts[1]) + sec / 60.0
    except ValueError:
        return None


def map_operator_to_mode(op: Any) -> str | None:
    u = tr_ascii_upper(op)
    if not u or "MASKEMATIK" in u or "ARABA VAPUR" in u:
        return None
    if u.startswith(("ESHOT", "IZULAS", "IZTASIT", "SEFERIHISAR")):
        return "bus"
    if u in {"METRO", "IZMIR METRO"} or u.startswith("IZMIR METRO"):
        return "metro"
    if u.startswith("IZBAN"):
        return "izban"
    if "TRAMVAY" in u:
        return "tram"
    if u.startswith("IZDENIZ"):
        return "ferry"
    return None


def compute_observed_2023_weekday_targets() -> dict[str, Any]:
    ik = pd.read_csv(
        RAW_DIR / "ridership" / "izmirim_kart_ulasim_istatistikleri.csv",
        sep=";",
        encoding="utf-8-sig",
    )
    ik["DATE_DT"] = pd.to_datetime(ik["DATE"], dayfirst=True, errors="coerce")
    ik["mode"] = ik["INSTITUTION"].map(map_operator_to_mode)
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
    ik["boardings"] = ik[fare_cols].sum(axis=1)
    ik_wk = ik[(ik["DATE_DT"].dt.year == 2023) & (ik["DATE_DT"].dt.day_of_week < 5) & ik["mode"].notna()].copy()

    n_wk_days = max(int(ik_wk["DATE_DT"].nunique()), 1)
    by_mode_total = ik_wk.groupby("mode")["boardings"].sum().to_dict()
    b_obs_daily = sum(by_mode_total.values()) / n_wk_days
    obs_shares = {m: by_mode_total.get(m, 0.0) / max(sum(by_mode_total.values()), 1.0) for m in MODES}

    ak = pd.read_csv(
        RAW_DIR / "ridership" / "izmirim_kart_aktarmali_binis.csv",
        sep=";",
        encoding="cp1254",
    )
    ak["DATE_DT"] = pd.to_datetime(ak["DATE"], dayfirst=True, errors="coerce")
    ak["b_mode"] = ak["BOARDING"].map(map_operator_to_mode)
    ak["t_mode"] = ak["TRANSFER"].map(map_operator_to_mode)
    ak_fare = [c for c in fare_cols if c in ak.columns]
    for c in ak_fare:
        ak[c] = pd.to_numeric(ak[c], errors="coerce").fillna(0)
    ak["transfers"] = ak[ak_fare].sum(axis=1)
    ak_wk = ak[
        (ak["DATE_DT"].dt.year == 2023)
        & (ak["DATE_DT"].dt.day_of_week < 5)
        & ak["b_mode"].notna()
        & ak["t_mode"].notna()
    ]
    n_ak_days = max(int(ak_wk["DATE_DT"].nunique()), 1)
    x_obs_daily = float(ak_wk["transfers"].sum()) / n_ak_days
    r_obs = x_obs_daily / max(b_obs_daily, 1.0)
    t_total = b_obs_daily - x_obs_daily

    return {
        "weekday_days_2023": n_wk_days,
        "observed_weekday_boardings": round(b_obs_daily, 1),
        "observed_weekday_transfers": round(x_obs_daily, 1),
        "observed_transfer_ratio": round(r_obs, 4),
        "target_linked_weekday_trips": round(t_total, 1),
        "observed_mode_shares": {m: round(obs_shares[m], 4) for m in MODES},
    }


def build_taz_table() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, dict[int, int]]:
    pop = pd.read_csv(RAW_DIR / "demographics" / "mahalle_nufus_2023.csv", sep=";", encoding="utf-8-sig")
    for c in ("NUFUS_ERKEK_TOPLAM", "NUFUS_KADIN_TOPLAM"):
        pop[c] = pd.to_numeric(pop[c].astype(str).str.strip(), errors="coerce").fillna(0).astype(int)
    pop["pop_raw"] = pop["NUFUS_ERKEK_TOPLAM"] + pop["NUFUS_KADIN_TOPLAM"]
    pop["dist_key"] = pop["ILCE_ADI"].map(tr_ascii_upper)
    pop["mah_key"] = pop["MAHALLE_ADI"].map(tr_ascii_upper)
    pop["key"] = pop["dist_key"] + "|" + pop["mah_key"]
    pop = pop.groupby("key", as_index=False).agg(
        district=("ILCE_ADI", "first"),
        mahalle=("MAHALLE_ADI", "first"),
        dist_key=("dist_key", "first"),
        pop_raw=("pop_raw", "sum"),
    )

    bld = pd.read_csv(RAW_DIR / "demographics" / "bina_sayilari_mahalle.csv", sep=";", encoding="utf-8-sig")
    for c in ("YAPI", "DIGER_YAPI"):
        bld[c] = pd.to_numeric(bld[c].astype(str).str.strip(), errors="coerce").fillna(0).astype(int)
    bld["key"] = bld["ILCE"].map(tr_ascii_upper) + "|" + bld["MAHALLE"].map(tr_ascii_upper)
    bld = bld.groupby("key", as_index=False).agg(yapi_raw=("YAPI", "sum"), diger_yapi_raw=("DIGER_YAPI", "sum"))

    zones = pop.merge(bld, on="key", how="left")
    zones["yapi_raw"] = zones["yapi_raw"].fillna(0.0)
    zones["diger_yapi_raw"] = zones["diger_yapi_raw"].fillna(0.0)

    with (RAW_DIR / "eshot" / "duraklar.json").open("r", encoding="utf-8-sig") as f:
        dur_raw = json.load(f)["Data"]
    stop_rows = []
    for d in dur_raw:
        lat = parse_tr_float(d.get("X_Koordinati"))
        lon = parse_tr_float(d.get("y_koordinati"))
        code = d.get("DurakKodu")
        if not valid_izmir_coord(lat, lon) or code is None:
            continue
        stop_rows.append(
            {
                "durak_kodu": int(float(code)),
                "key": tr_ascii_upper(d.get("IlceAdi")) + "|" + tr_ascii_upper(d.get("MahalleAdi")),
                "lat": lat,
                "lon": lon,
            }
        )
    stops_df = pd.DataFrame(stop_rows).drop_duplicates("durak_kodu")
    cent = stops_df.groupby("key", as_index=False).agg(lat=("lat", "mean"), lon=("lon", "mean"), stop_count=("durak_kodu", "count"))

    taz = zones.merge(cent, on="key", how="inner").copy()
    unmatched = zones[~zones["key"].isin(set(taz["key"]))].copy()

    # Allocate unmatched rural neighborhood pop & buildings proportionally within the same district
    dist_matched_pop = taz.groupby("dist_key")["pop_raw"].transform("sum").clip(lower=1.0)
    unmatched_dist = unmatched.groupby("dist_key", as_index=False)[["pop_raw", "yapi_raw", "diger_yapi_raw"]].sum()
    taz = taz.merge(unmatched_dist.rename(columns={"pop_raw": "u_pop", "yapi_raw": "u_yapi", "diger_yapi_raw": "u_diger"}), on="dist_key", how="left")
    for c in ("u_pop", "u_yapi", "u_diger"):
        taz[c] = taz[c].fillna(0.0)
    share = taz["pop_raw"] / dist_matched_pop
    taz["pop_2023"] = taz["pop_raw"] + taz["u_pop"] * share
    taz["yapi"] = taz["yapi_raw"] + taz["u_yapi"] * share
    taz["diger_yapi"] = taz["diger_yapi_raw"] + taz["u_diger"] * share

    taz = taz.sort_values(["dist_key", "key"]).reset_index(drop=True)
    taz["taz_id"] = np.arange(len(taz))

    # Project TAZ centroids and hubs to EPSG:32635 and assign each hub to nearest TAZ
    hubs_df = pd.read_csv(PROC_DIR / "izmir_top_hubs.csv")
    taz_utm = gpd.GeoSeries([Point(xy) for xy in zip(taz["lon"], taz["lat"])], crs="EPSG:4326").to_crs("EPSG:32635")
    hub_utm = gpd.GeoSeries([Point(xy) for xy in zip(hubs_df["lon"], hubs_df["lat"])], crs="EPSG:4326").to_crs("EPSG:32635")
    taz["utm_x"] = taz_utm.x.values
    taz["utm_y"] = taz_utm.y.values
    hubs_df["utm_x"] = hub_utm.x.values
    hubs_df["utm_y"] = hub_utm.y.values

    taz_tree = cKDTree(taz[["utm_x", "utm_y"]].values)
    _, nearest_taz = taz_tree.query(hubs_df[["utm_x", "utm_y"]].values, k=1)
    hubs_df["taz_id"] = nearest_taz
    hub_to_taz = dict(zip(hubs_df["cluster_id"].astype(int), hubs_df["taz_id"].astype(int)))

    # Aggregate hub transit supply into TAZ features
    hubs_df["has_metro"] = hubs_df["modes"].str.contains("metro", na=False).astype(int)
    hubs_df["has_izban"] = hubs_df["modes"].str.contains("izban", na=False).astype(int)
    hubs_df["has_tram"] = hubs_df["modes"].str.contains("tram", na=False).astype(int)
    hubs_df["has_ferry"] = hubs_df["modes"].str.contains("ferry", na=False).astype(int)

    taz_sup = hubs_df.groupby("taz_id", as_index=False).agg(
        hub_count=("cluster_id", "count"),
        bus_departures_weekday=("est_weekday_bus_departures", "sum"),
        distinct_bus_lines=("distinct_bus_lines", "max"),
        rail_ferry_lines=("rail_ferry_lines_count", "sum"),
        has_metro=("has_metro", "max"),
        has_izban=("has_izban", "max"),
        has_tram=("has_tram", "max"),
        has_ferry=("has_ferry", "max"),
    )
    taz = taz.merge(taz_sup, on="taz_id", how="left")
    for c in ("hub_count", "bus_departures_weekday", "distinct_bus_lines", "rail_ferry_lines", "has_metro", "has_izban", "has_tram", "has_ferry"):
        taz[c] = taz[c].fillna(0).astype(int)

    return taz, hubs_df, stops_df, hub_to_taz


def build_transit_graph(
    taz: pd.DataFrame,
    hubs_df: pd.DataFrame,
    stops_df: pd.DataFrame,
) -> tuple[csr_matrix, dict[int, tuple[int, str]], np.ndarray]:
    """Build directed 5-mode transit graph with node IDs and return (CSR, node_meta, taz_indices)."""
    n_taz = len(taz)
    hub_ids = hubs_df["cluster_id"].astype(int).tolist()
    hub_idx_by_cid = {cid: i for i, cid in enumerate(hub_ids)}
    hub_modes_map = {
        int(r.cluster_id): set(str(r.modes).split(",")) for r in hubs_df.itertuples(index=False)
    }
    hub_bus_deps = {
        int(r.cluster_id): int(r.est_weekday_bus_departures) for r in hubs_df.itertuples(index=False)
    }

    node_id: dict[tuple[str, int, str], int] = {}
    node_meta: dict[int, tuple[int, str]] = {}

    for t in range(n_taz):
        nid = len(node_id)
        node_id[("taz", t, "taz")] = nid
        node_meta[nid] = (t, "taz")

    for cid in hub_ids:
        nid = len(node_id)
        node_id[("hub", cid, "walk")] = nid
        node_meta[nid] = (cid, "walk")
        for m in sorted(hub_modes_map[cid]):
            if m in MODES:
                nid_m = len(node_id)
                node_id[("hub", cid, m)] = nid_m
                node_meta[nid_m] = (cid, m)

    edges: dict[tuple[int, int], float] = {}

    def add_edge(u: int, v: int, w: float) -> None:
        if u == v or not math.isfinite(w) or w <= 0:
            return
        prev = edges.get((u, v))
        if prev is None or w < prev:
            edges[(u, v)] = w

    hub_xy = hubs_df[["utm_x", "utm_y"]].values
    hub_tree = cKDTree(hub_xy)
    taz_xy = taz[["utm_x", "utm_y"]].values

    # 1. TAZ <-> walk hub access/egress (<= 5 nearest within 2km, fallback nearest 1)
    dists, idxs = hub_tree.query(taz_xy, k=min(5, len(hub_ids)))
    for t in range(n_taz):
        t_node = node_id[("taz", t, "taz")]
        connected = 0
        for rank in range(dists.shape[1]):
            d_m = float(dists[t, rank])
            if d_m > 2000.0 and connected > 0:
                break
            cid = hub_ids[int(idxs[t, rank])]
            w_node = node_id[("hub", cid, "walk")]
            cost = max(3.0, (d_m / 1000.0) / WALK_SPEED_KMH * 60.0) + 2.0
            add_edge(t_node, w_node, cost)
            add_edge(w_node, t_node, cost)
            connected += 1

    # 2. Walk transfers between hubs within 500m
    for i, j in hub_tree.query_pairs(500.0):
        d_m = float(math.hypot(hub_xy[i, 0] - hub_xy[j, 0], hub_xy[i, 1] - hub_xy[j, 1]))
        cost = max(0.5, (d_m / 1000.0) / WALK_SPEED_KMH * 60.0)
        u = node_id[("hub", hub_ids[i], "walk")]
        v = node_id[("hub", hub_ids[j], "walk")]
        add_edge(u, v, cost)
        add_edge(v, u, cost)

    # 3. Boarding & alighting/transfer edges
    for cid in hub_ids:
        w_node = node_id[("hub", cid, "walk")]
        for m in hub_modes_map[cid]:
            if m not in MODES:
                continue
            m_node = node_id[("hub", cid, m)]
            if m == "bus":
                deps = max(hub_bus_deps[cid], 1)
                wait = min(15.0, max(2.5, 480.0 / deps * 0.5))
            else:
                wait = BOARDING_WAIT_MIN[m]
            add_edge(w_node, m_node, wait)
            add_edge(m_node, w_node, TRANSFER_PENALTY_MIN)

    # 4. In-vehicle GTFS edges (metro, tram, izban)
    for mode, folder in (("metro", "metro"), ("tram", "tramizmir"), ("izban", "izban")):
        gdir = RAW_DIR / "gtfs" / folder
        gtfs_stops = pd.read_csv(gdir / "stops.txt")
        stop_times = pd.read_csv(gdir / "stop_times.txt", usecols=["trip_id", "arrival_time", "departure_time", "stop_id", "stop_sequence"])

        mode_hubs = hubs_df[hubs_df["modes"].str.contains(mode, na=False)].copy()
        if mode_hubs.empty:
            continue
        mh_tree = cKDTree(mode_hubs[["utm_x", "utm_y"]].values)
        gs_utm = gpd.GeoSeries([Point(xy) for xy in zip(gtfs_stops["stop_lon"], gtfs_stops["stop_lat"])], crs="EPSG:4326").to_crs("EPSG:32635")
        _, mh_idx = mh_tree.query(np.column_stack([gs_utm.x.values, gs_utm.y.values]), k=1)
        gtfs_stop_to_cid = dict(zip(gtfs_stops["stop_id"].astype(str), mode_hubs["cluster_id"].astype(int).iloc[mh_idx].values))

        stop_times["stop_id"] = stop_times["stop_id"].astype(str)
        stop_times["cid"] = stop_times["stop_id"].map(gtfs_stop_to_cid)
        stop_times["t_min"] = stop_times["departure_time"].map(gtfs_time_to_min).fillna(stop_times["arrival_time"].map(gtfs_time_to_min))
        stop_times = stop_times.dropna(subset=["cid", "t_min"]).sort_values(["trip_id", "stop_sequence"])

        pair_dts: dict[tuple[int, int], list[float]] = defaultdict(list)
        prev_tid = None
        prev_cid = -1
        prev_t = 0.0
        for row in stop_times.itertuples(index=False):
            if row.trip_id == prev_tid and row.cid != prev_cid:
                dt = float(row.t_min - prev_t)
                if 0.5 <= dt <= 30.0:
                    pair_dts[(int(prev_cid), int(row.cid))].append(dt)
            prev_tid = row.trip_id
            prev_cid = int(row.cid)
            prev_t = float(row.t_min)

        for (c1, c2), dts in pair_dts.items():
            med_dt = max(0.8, float(np.median(dts)) * RAIL_IVT_FACTOR)
            add_edge(node_id[("hub", c1, mode)], node_id[("hub", c2, mode)], med_dt)

    # 5. In-vehicle İZDENİZ ferry edges
    ferry_hubs = hubs_df[hubs_df["modes"].str.contains("ferry", na=False)].copy()
    if not ferry_hubs.empty:
        with (RAW_DIR / "izdeniz" / "iskeleler.json").open("r", encoding="utf-8-sig") as f:
            piers = [p for p in json.load(f) if p.get("AktifMi")]
        with (RAW_DIR / "izdeniz" / "schedules.json").open("r", encoding="utf-8-sig") as f:
            iz_sched = json.load(f)
        fh_tree = cKDTree(ferry_hubs[["utm_x", "utm_y"]].values)
        pier_info: dict[str, tuple[int, float, float]] = {}
        for p in piers:
            lat = parse_tr_float(p.get("Enlem"))
            lon = parse_tr_float(p.get("Boylam"))
            if not valid_izmir_coord(lat, lon):
                continue
            pt_utm = gpd.GeoSeries([Point(lon, lat)], crs="EPSG:4326").to_crs("EPSG:32635").iloc[0]
            _, fidx = fh_tree.query([[pt_utm.x, pt_utm.y]], k=1)
            cid = int(ferry_hubs["cluster_id"].iloc[int(fidx[0])])
            pier_info[tr_ascii_upper(p["Adi"])] = (cid, lat, lon)

        for rec in iz_sched:
            orig_k = tr_ascii_upper(rec["iskele_adi"])
            if orig_k not in pier_info:
                continue
            c1, lat1, lon1 = pier_info[orig_k]
            for s in rec.get("seferler", []):
                if s.get("IptalMi"):
                    continue
                for v in s.get("VarisYerleri", []):
                    dest_k = tr_ascii_upper(v.get("iskeleAdi", ""))
                    if dest_k in pier_info and dest_k != orig_k:
                        c2, lat2, lon2 = pier_info[dest_k]
                        dist_km = float(haversine_km_matrix(np.array([lat1, lat2]), np.array([lon1, lon2]))[0, 1])
                        cost = max(6.0, (dist_km / 22.0 * 60.0 + 3.0) * FERRY_IVT_FACTOR)
                        add_edge(node_id[("hub", c1, "ferry")], node_id[("hub", c2, "ferry")], cost)

    # 6. In-vehicle ESHOT bus edges along eshot_routes.geojson
    bus_hubs = hubs_df[hubs_df["modes"].str.contains("bus", na=False)].copy()
    bh_tree = cKDTree(bus_hubs[["utm_x", "utm_y"]].values)
    stops_utm = gpd.GeoDataFrame(
        stops_df[["durak_kodu"]].copy(),
        geometry=gpd.GeoSeries([Point(xy) for xy in zip(stops_df["lon"], stops_df["lat"])], crs="EPSG:4326").to_crs("EPSG:32635"),
        crs="EPSG:32635",
    )
    _, bh_idx = bh_tree.query(np.column_stack([stops_utm.geometry.x.values, stops_utm.geometry.y.values]), k=1)
    stop_to_bus_cid = dict(zip(stops_utm["durak_kodu"].astype(int), bus_hubs["cluster_id"].astype(int).iloc[bh_idx].values))

    eshot_routes = gpd.read_file(PROC_DIR / "eshot_routes.geojson").to_crs("EPSG:32635")
    eshot_routes["HAT_NO"] = eshot_routes["HAT_NO"].astype(str).str.strip()
    supply_df = pd.read_csv(PROC_DIR / "eshot_line_supply.csv")
    supply_df["HatNo"] = supply_df["HatNo"].astype(str).str.strip()
    runtime_map = supply_df.set_index("HatNo")["median_runtime_min"].to_dict()

    routes_buf = gpd.GeoDataFrame(
        {"route_idx": np.arange(len(eshot_routes))},
        geometry=eshot_routes.geometry.buffer(35.0),
        crs="EPSG:32635",
    )
    cand_join = gpd.sjoin(stops_utm, routes_buf, how="inner", predicate="within")
    stops_by_route: dict[int, list[tuple[int, Point]]] = defaultdict(list)
    geom_by_code = dict(zip(stops_utm["durak_kodu"].astype(int), stops_utm.geometry.values))
    for r in cand_join.itertuples(index=False):
        stops_by_route[int(r.route_idx)].append((int(r.durak_kodu), geom_by_code[int(r.durak_kodu)]))

    for ridx, rrow in enumerate(eshot_routes.itertuples(index=False)):
        pts = stops_by_route.get(ridx)
        if not pts or len(pts) < 2:
            continue
        line: LineString = rrow.geometry
        proj_list = sorted((float(line.project(pt)), stop_to_bus_cid[dk]) for dk, pt in pts)
        # Collapse consecutive duplicate hubs
        seq: list[tuple[float, int]] = []
        for s_pos, cid in proj_list:
            if not seq or seq[-1][1] != cid:
                seq.append((s_pos, cid))
        if len(seq) < 2:
            continue
        span_m = max(seq[-1][0] - seq[0][0], float(line.length), 100.0)
        sched_rt = runtime_map.get(str(rrow.HAT_NO))
        total_rt = float(sched_rt) if pd.notna(sched_rt) and float(sched_rt) > 1.0 else (span_m / 1000.0 / 20.0 * 60.0)
        for (s1, c1), (s2, c2) in zip(seq, seq[1:]):
            ds = max(s2 - s1, 10.0)
            dt = max(0.6, (ds / span_m) * total_rt * BUS_IVT_FACTOR)
            add_edge(node_id[("hub", c1, "bus")], node_id[("hub", c2, "bus")], dt)

    n_nodes = len(node_id)
    src = np.fromiter((u for u, _ in edges.keys()), dtype=np.int32, count=len(edges))
    dst = np.fromiter((v for _, v in edges.keys()), dtype=np.int32, count=len(edges))
    wts = np.fromiter(edges.values(), dtype=np.float64, count=len(edges))
    csr = csr_matrix((wts, (src, dst)), shape=(n_nodes, n_nodes))
    taz_indices = np.arange(n_taz, dtype=np.int32)
    return csr, node_meta, taz_indices


def furness_doubly_constrained(
    O: np.ndarray, D: np.ndarray, C: np.ndarray, beta: float, max_iter: int = 600, tol: float = 1e-6
) -> tuple[np.ndarray, float]:
    K = np.exp(-beta * C)
    np.maximum(K, 1e-30, out=K)
    a = np.ones_like(O)
    b = np.ones_like(D)
    for _ in range(max_iter):
        b_new = D / np.maximum(a @ K, 1e-30)
        a_new = O / np.maximum(K @ b_new, 1e-30)
        err_o = float(np.max(np.abs(a_new * (K @ b_new) - O) / np.maximum(O, 1.0)))
        err_d = float(np.max(np.abs(b_new * (a_new @ K) - D) / np.maximum(D, 1.0)))
        a, b = a_new, b_new
        if max(err_o, err_d) < tol:
            break
    T = (a[:, None] * K) * b[None, :]
    max_err = max(
        float(np.max(np.abs(T.sum(axis=1) - O))),
        float(np.max(np.abs(T.sum(axis=0) - D))),
    )
    return T, max_err


def trace_mode_chain(
    i: int, j: int, predecessors: np.ndarray, node_meta: dict[int, tuple[int, str]]
) -> tuple[str, ...]:
    if i == j:
        return ("intrazonal",)
    cur = int(j)
    layers: list[str] = []
    steps = 0
    while cur != i and cur >= 0 and steps < 250:
        _, layer = node_meta[cur]
        if layer in MODES and (not layers or layers[-1] != layer):
            layers.append(layer)
        cur = int(predecessors[i, cur])
        steps += 1
    if cur != i or not layers:
        return ("bus",)
    layers.reverse()
    return tuple(layers)


def main() -> int:
    t0 = time.time()
    PROC_DIR.mkdir(parents=True, exist_ok=True)

    print("[1/5] Loading 2023 İzmirim Kart weekday targets...")
    targets = compute_observed_2023_weekday_targets()
    print(f"  Targets: {targets}")

    print("[2/5] Building 891 transit-served TAZs + 30 districts...")
    taz, hubs_df, stops_df, _ = build_taz_table()
    n_taz = len(taz)
    print(f"  Active TAZs={n_taz}, total pop={taz['pop_2023'].sum():,.0f}, yapi={taz['yapi'].sum():,.0f}, diger_yapi={taz['diger_yapi'].sum():,.0f}")

    # Trip generation & attraction
    rf_score = (
        250.0 * taz["rail_ferry_lines"].values
        + 400.0 * (taz["has_metro"].values + taz["has_izban"].values + taz["has_ferry"].values)
        + 200.0 * taz["has_tram"].values
    )
    log_sup = np.log1p(taz["bus_departures_weekday"].values + 250.0 * taz["rail_ferry_lines"].values)
    max_log_sup = max(float(log_sup.max()), 1.0)
    O_raw = taz["pop_2023"].values * (0.35 + 0.65 * (log_sup / max_log_sup))
    O_raw = np.maximum(O_raw, 1e-3)

    pop_n = taz["pop_2023"].values / max(float(taz["pop_2023"].max()), 1.0)
    yapi_n = taz["yapi"].values / max(float(taz["yapi"].max()), 1.0)
    bus_n = taz["bus_departures_weekday"].values / max(float(taz["bus_departures_weekday"].max()), 1.0)
    rf_n = rf_score / max(float(rf_score.max()), 1.0)
    D_raw = 0.35 * bus_n + 0.35 * rf_n + 0.15 * yapi_n + 0.15 * pop_n
    D_raw = np.maximum(D_raw, 1e-3)

    t_total = targets["target_linked_weekday_trips"]
    O = O_raw * (t_total / O_raw.sum())
    D = D_raw * (t_total / D_raw.sum())

    print("[3/5] Building 5-mode transit graph & running Dijkstra skims...")
    csr, node_meta, taz_indices = build_transit_graph(taz, hubs_df, stops_df)
    print(f"  Graph nodes={csr.shape[0]:,}, directed edges={csr.nnz:,}")
    dist_mat, predecessors = dijkstra(csr, directed=True, indices=taz_indices, return_predecessors=True)
    C_raw = dist_mat[:, :n_taz]
    reachable_mask = np.isfinite(C_raw)
    reachable_pct = 100.0 * float(reachable_mask.sum()) / float(n_taz * n_taz)
    print(f"  Reachable OD pairs: {reachable_pct:.2f}% ({reachable_mask.sum():,}/{n_taz*n_taz:,})")

    dist_km_mat = haversine_km_matrix(taz["lat"].values, taz["lon"].values)
    C = C_raw.copy()
    fallback = 15.0 + dist_km_mat / 18.0 * 60.0
    C[~reachable_mask] = fallback[~reachable_mask]
    # Set intrazonal generalized time
    C_no_diag = C.copy()
    np.fill_diagonal(C_no_diag, np.inf)
    min_inter = np.min(C_no_diag, axis=1)
    np.fill_diagonal(C, np.maximum(8.0, 0.5 * min_inter))

    print("[4/5] Calibrating doubly-constrained gravity beta against 2023 İzmirim Kart mode shares...")
    obs_shares = targets["observed_mode_shares"]
    obs_r = targets["observed_transfer_ratio"]
    chain_cache: dict[tuple[int, int], tuple[str, ...]] = {}

    def get_chain(i: int, j: int) -> tuple[str, ...]:
        k = (i, j)
        c = chain_cache.get(k)
        if c is None:
            c = ("fallback_feeder",) if not reachable_mask[i, j] else trace_mode_chain(i, j, predecessors, node_meta)
            chain_cache[k] = c
        return c

    best_beta = BETA_GRID[0]
    best_loss = float("inf")
    best_stats: dict[str, Any] = {}
    best_T: np.ndarray | None = None

    for beta in BETA_GRID:
        T_cand, ferr = furness_doubly_constrained(O, D, C, beta)
        # Trace top OD pairs covering >= 85% of linked trips (or >= 20 trips/day)
        flat_idx = np.argsort(T_cand.ravel())[::-1]
        cum_trips = 0.0
        mode_b = Counter()
        traced_trips = 0.0
        total_boardings_traced = 0.0
        for fidx in flat_idx:
            val = float(T_cand.ravel()[fidx])
            if cum_trips >= 0.85 * t_total and val < 20.0:
                break
            i, j = divmod(int(fidx), n_taz)
            ch = get_chain(i, j)
            if ch == ("intrazonal",):
                mode_b["bus"] += val
                total_boardings_traced += val
            elif ch == ("fallback_feeder",):
                mode_b["bus"] += val
                total_boardings_traced += val
            else:
                for m in ch:
                    mode_b[m] += val
                    total_boardings_traced += val
            traced_trips += val
            cum_trips += val

        mod_shares = {m: mode_b[m] / max(total_boardings_traced, 1.0) for m in MODES}
        mod_r = (total_boardings_traced - traced_trips) / max(total_boardings_traced, 1.0)
        mean_time = float(np.sum(T_cand * C) / np.sum(T_cand))
        mean_dist = float(np.sum(T_cand * dist_km_mat) / np.sum(T_cand))
        mode_l1 = sum(abs(mod_shares[m] - obs_shares[m]) for m in MODES)
        loss = mode_l1 + 1.5 * abs(mod_r - obs_r)
        if not (24.0 <= mean_time <= 48.0):
            loss += 0.15
        print(
            f"  beta={beta:.3f} | loss={loss:.4f} | mean_t={mean_time:.1f}m | mean_d={mean_dist:.1f}km "
            f"| r={mod_r:.3f} (obs {obs_r:.3f}) | shares={{bus:{mod_shares['bus']:.2f}, metro:{mod_shares['metro']:.2f}, izban:{mod_shares['izban']:.2f}, tram:{mod_shares['tram']:.2f}, ferry:{mod_shares['ferry']:.2f}}}"
        )
        if loss < best_loss:
            best_loss = loss
            best_beta = beta
            best_T = T_cand
            best_stats = {
                "beta": beta,
                "furness_max_err": ferr,
                "loss": round(loss, 4),
                "mean_gen_time_min": round(mean_time, 2),
                "mean_distance_km": round(mean_dist, 2),
                "modeled_transfer_ratio": round(mod_r, 4),
                "modeled_mode_shares": {m: round(mod_shares[m], 4) for m in MODES},
                "traced_coverage_pct": round(100.0 * traced_trips / t_total, 2),
            }

    assert best_T is not None
    T = best_T

    print("[5/5] Writing District & Neighborhood OD matrices, desire lines, and summaries...")
    # Zone summary
    taz["origins_weekday"] = np.round(T.sum(axis=1), 1)
    taz["destinations_weekday"] = np.round(T.sum(axis=0), 1)
    taz["net_inflow"] = np.round(taz["destinations_weekday"] - taz["origins_weekday"], 1)
    taz["mean_out_time_min"] = np.round((T * C).sum(axis=1) / np.maximum(T.sum(axis=1), 1.0), 2)
    zone_cols = [
        "taz_id",
        "district",
        "mahalle",
        "lat",
        "lon",
        "pop_2023",
        "yapi",
        "diger_yapi",
        "bus_departures_weekday",
        "distinct_bus_lines",
        "rail_ferry_lines",
        "has_metro",
        "has_izban",
        "has_tram",
        "has_ferry",
        "origins_weekday",
        "destinations_weekday",
        "net_inflow",
        "mean_out_time_min",
    ]
    taz[zone_cols].to_csv(PROC_DIR / "od_zone_summary.csv", index=False)

    # Neighborhood long-format Parquet (>= 1.0 trip/day)
    oi, dj = np.where(T >= 1.0)
    vals = T[oi, dj]
    order = np.argsort(vals)[::-1]
    oi, dj, vals = oi[order], dj[order], vals[order]

    # Trace mode chains for top 5,000 neighborhood pairs (and mark others lazily)
    mode_chains_long: list[str] = []
    for k in range(len(oi)):
        if k < 5000:
            mode_chains_long.append("->".join(get_chain(int(oi[k]), int(dj[k]))))
        else:
            mode_chains_long.append("")

    nb_df = pd.DataFrame(
        {
            "origin_taz": oi.astype(np.int32),
            "dest_taz": dj.astype(np.int32),
            "origin_district": taz["district"].values[oi],
            "origin_mahalle": taz["mahalle"].values[oi],
            "dest_district": taz["district"].values[dj],
            "dest_mahalle": taz["mahalle"].values[dj],
            "trips_weekday": np.round(vals, 2),
            "gen_time_min": np.round(C[oi, dj], 2),
            "distance_km": np.round(dist_km_mat[oi, dj], 2),
            "mode_chain": mode_chains_long,
        }
    )
    nb_df.to_parquet(PROC_DIR / "od_neighborhood_891.parquet", index=False)

    # Top 500 inter-neighborhood flows & desire lines
    inter_nb = nb_df[nb_df["origin_taz"] != nb_df["dest_taz"]].head(500).copy()
    inter_nb.to_csv(PROC_DIR / "od_neighborhood_top500.csv", index=False)
    o_lons = taz["lon"].values[inter_nb["origin_taz"].values]
    o_lats = taz["lat"].values[inter_nb["origin_taz"].values]
    d_lons = taz["lon"].values[inter_nb["dest_taz"].values]
    d_lats = taz["lat"].values[inter_nb["dest_taz"].values]
    nb_geoms = [LineString([(oln, olt), (dln, dlt)]) for oln, olt, dln, dlt in zip(o_lons, o_lats, d_lons, d_lats)]
    gpd.GeoDataFrame(inter_nb, geometry=nb_geoms, crs="EPSG:4326").to_file(
        PROC_DIR / "od_neighborhood_top500_desire_lines.geojson", driver="GeoJSON"
    )

    # District 30x30 OD aggregation
    dist_names = sorted(taz["district"].unique())
    dist_idx_of_taz = np.array([dist_names.index(d) for d in taz["district"].values])
    n_dist = len(dist_names)
    T_dist = np.zeros((n_dist, n_dist), dtype=np.float64)
    TC_dist = np.zeros((n_dist, n_dist), dtype=np.float64)
    TD_dist = np.zeros((n_dist, n_dist), dtype=np.float64)
    np.add.at(T_dist, (dist_idx_of_taz[:, None], dist_idx_of_taz[None, :]), T)
    np.add.at(TC_dist, (dist_idx_of_taz[:, None], dist_idx_of_taz[None, :]), T * C)
    np.add.at(TD_dist, (dist_idx_of_taz[:, None], dist_idx_of_taz[None, :]), T * dist_km_mat)

    sq_df = pd.DataFrame(np.round(T_dist).astype(int), index=dist_names, columns=dist_names)
    sq_df.index.name = "origin_district"
    sq_df.to_csv(PROC_DIR / "od_district_30x30.csv")

    # District pairs table + dominant mode chain per pair
    dp_rows: list[dict[str, Any]] = []
    # Find dominant neighborhood pair per district pair for mode chain label
    nb_top_per_dist = (
        nb_df.assign(
            pair_key=nb_df["origin_district"] + "|" + nb_df["dest_district"]
        )
        .drop_duplicates("pair_key")
        .set_index("pair_key")
    )
    for a_i, o_name in enumerate(dist_names):
        for b_j, d_name in enumerate(dist_names):
            trips = float(T_dist[a_i, b_j])
            pkey = f"{o_name}|{d_name}"
            dom_chain = ""
            if pkey in nb_top_per_dist.index:
                o_t = int(nb_top_per_dist.loc[pkey, "origin_taz"])
                d_t = int(nb_top_per_dist.loc[pkey, "dest_taz"])
                dom_chain = "->".join(get_chain(o_t, d_t))
            dp_rows.append(
                {
                    "origin_district": o_name,
                    "dest_district": d_name,
                    "trips_weekday": round(trips, 1),
                    "mean_gen_time_min": round(TC_dist[a_i, b_j] / max(trips, 1e-6), 2),
                    "distance_km": round(TD_dist[a_i, b_j] / max(trips, 1e-6), 2),
                    "dominant_mode_chain": dom_chain,
                    "is_intrazonal": o_name == d_name,
                }
            )
    dp_df = pd.DataFrame(dp_rows).sort_values("trips_weekday", ascending=False).reset_index(drop=True)
    dp_df.to_csv(PROC_DIR / "od_district_pairs.csv", index=False)

    # District centroids from ilceler.geojson (projected representative points)
    ilce_gdf = gpd.read_file(RAW_DIR / "demographics" / "ilceler.geojson").to_crs("EPSG:4326")
    ilce_utm = ilce_gdf.to_crs("EPSG:32635")
    ilce_cent_wgs = gpd.GeoSeries(ilce_utm.geometry.representative_point(), crs="EPSG:32635").to_crs("EPSG:4326")
    dist_centroids = {
        tr_ascii_upper(name): (float(pt.x), float(pt.y))
        for name, pt in zip(ilce_gdf["adi"], ilce_cent_wgs)
    }
    # Fallback to TAZ mean if any name differs
    for dname in dist_names:
        dk = tr_ascii_upper(dname)
        if dk not in dist_centroids:
            sub = taz[taz["district"] == dname]
            dist_centroids[dk] = (float(sub["lon"].mean()), float(sub["lat"].mean()))

    desire_dist = dp_df[(~dp_df["is_intrazonal"]) & (dp_df["trips_weekday"] >= 500)].copy()
    dl_geoms = [
        LineString([dist_centroids[tr_ascii_upper(r.origin_district)], dist_centroids[tr_ascii_upper(r.dest_district)]])
        for r in desire_dist.itertuples(index=False)
    ]
    gpd.GeoDataFrame(desire_dist, geometry=dl_geoms, crs="EPSG:4326").to_file(
        PROC_DIR / "od_district_desire_lines.geojson", driver="GeoJSON"
    )

    calib = {
        **targets,
        **best_stats,
        "active_tazs": n_taz,
        "districts": n_dist,
        "reachable_pairs_pct": round(reachable_pct, 2),
        "neighborhood_pairs_ge_1_trip": int(len(nb_df)),
        "district_desire_lines_ge_500": int(len(desire_dist)),
        "elapsed_sec": round(time.time() - t0, 1),
    }
    with (PROC_DIR / "od_calibration_summary.json").open("w", encoding="utf-8") as f:
        json.dump(calib, f, ensure_ascii=False, indent=2)

    print(f"[OK] OD build finished in {calib['elapsed_sec']}s. Saved to {PROC_DIR}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
