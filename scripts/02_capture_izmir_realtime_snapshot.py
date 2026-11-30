"""Capture a live real-time snapshot of active ESHOT buses and major hub arrivals via İzmir OpenAPI."""

from __future__ import annotations

import argparse
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import geopandas as gpd
import pandas as pd
import requests
from shapely.geometry import Point

IZMIR_DIR = Path(__file__).resolve().parent.parent
RAW_ESHOT = IZMIR_DIR / "data" / "raw" / "eshot"
RAW_RT = IZMIR_DIR / "data" / "raw" / "realtime"
PROC_DIR = IZMIR_DIR / "data" / "processed"

LINE_POS_URL = "https://openapi.izmir.bel.tr/api/iztek/hatotobuskonumlari/{hat_no}"
STOP_ARR_URL = "https://openapi.izmir.bel.tr/api/iztek/duragayaklasanotobusler/{durak_kodu}"

HUB_KEYWORDS = [
    "Konak",
    "Halkapınar",
    "Fahrettin Altay",
    "Bornova Metro",
    "Şirinyer",
    "Evka 3",
    "Üçkuyular",
    "Otogar",
    "Bostanlı İskele",
    "Egekent",
]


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
    if lat is None or lon is None:
        return False
    return 37.8 <= lat <= 39.4 and 26.2 <= lon <= 28.6


def fetch_line_positions(hat_no: str, delay: float = 0.7) -> tuple[str, list[dict[str, Any]], str | None]:
    url = LINE_POS_URL.format(hat_no=hat_no)
    headers = {"User-Agent": "IzmirPuTResearch/1.0"}
    last_err: str | None = None
    for attempt in range(4):
        try:
            if delay > 0:
                time.sleep(delay)
            resp = requests.get(url, headers=headers, timeout=(5, 12))
            if resp.status_code == 429:
                wait = min(30.0, 2.0 ** (attempt + 1))
                last_err = f"429 Too Many Requests"
                time.sleep(wait)
                continue
            resp.raise_for_status()
            data = resp.json()
            buses = data.get("HatOtobusKonumlari") or []
            return hat_no, buses, None
        except Exception as exc:  # noqa: BLE001
            last_err = str(exc)
            if attempt < 3:
                time.sleep(1.5 * (attempt + 1))
    return hat_no, [], last_err


def main() -> int:
    parser = argparse.ArgumentParser(description="Capture live İzmir bus GPS & hub arrival ETAs.")
    parser.add_argument("--max-workers", type=int, default=1, help="Concurrent workers (default: 1 to avoid 429).")
    parser.add_argument("--delay", type=float, default=0.7, help="Per-request delay in seconds (default: 0.7).")
    parser.add_argument("--top-n", type=int, default=0, help="Poll only top-N lines from eshot_line_supply.csv (0 = all).")
    parser.add_argument("--parquet-out", type=Path, default=None, help="Optional extra Parquet output path for fleet snapshot.")
    parser.add_argument("--hub-out", type=Path, default=None, help="Optional extra JSON output path for hub arrivals.")
    parser.add_argument("--skip-hubs", action="store_true", help="Skip querying hub approaching-bus ETAs.")
    parser.add_argument("--hub-count", type=int, default=10, help="Number of hub stops to query for ETAs (default: 10).")
    args = parser.parse_args()

    RAW_RT.mkdir(parents=True, exist_ok=True)
    PROC_DIR.mkdir(parents=True, exist_ok=True)

    hatlar_path = RAW_ESHOT / "hatlar.json"
    duraklar_path = RAW_ESHOT / "duraklar.json"
    supply_path = PROC_DIR / "eshot_line_supply.csv"

    if args.top_n > 0 and supply_path.exists():
        sup = pd.read_csv(supply_path)
        hat_nos = sup["HatNo"].astype(str).str.strip().head(args.top_n).tolist()
    elif hatlar_path.exists():
        with hatlar_path.open("r", encoding="utf-8-sig") as f:
            hatlar = json.load(f)["Data"]
        hat_nos = sorted({str(h["HatNo"]).strip() for h in hatlar if h.get("HatNo") is not None})
        if args.top_n > 0:
            hat_nos = hat_nos[: args.top_n]
    elif supply_path.exists():
        sup = pd.read_csv(supply_path)
        hat_nos = sup["HatNo"].astype(str).str.strip().tolist()
    else:
        print("[ERROR] Missing hatlar.json and eshot_line_supply.csv; run 01_fetch_izmir_static_and_ridership.py first.", file=sys.stderr)
        return 1
    print(f"[LIVE FLEET] Querying {len(hat_nos)} ESHOT lines via openapi.izmir.bel.tr (workers={args.max_workers}, delay={args.delay}s)...")

    captured_utc = datetime.now(timezone.utc).isoformat()
    captured_local = datetime.now().astimezone().isoformat()

    raw_by_line: dict[str, list[dict[str, Any]]] = {}
    errors: list[dict[str, str]] = []
    flat_rows: list[dict[str, Any]] = []
    total_records = 0

    with ThreadPoolExecutor(max_workers=max(1, args.max_workers)) as pool:
        futures = [pool.submit(fetch_line_positions, h, args.delay) for h in hat_nos]
        for fut in as_completed(futures):
            hat_no, buses, err = fut.result()
            if err:
                errors.append({"hat_no": hat_no, "error": err})
                continue
            if buses:
                raw_by_line[hat_no] = buses
            for b in buses:
                total_records += 1
                lat = parse_tr_float(b.get("KoorX"))
                lon = parse_tr_float(b.get("KoorY"))
                if not valid_izmir_coord(lat, lon):
                    continue
                flat_rows.append(
                    {
                        "hat_no": hat_no,
                        "otobus_id": b.get("OtobusId"),
                        "yon": b.get("Yon"),
                        "lat": lat,
                        "lon": lon,
                        "captured_at": captured_local,
                    }
                )

    raw_snapshot = {
        "captured_utc": captured_utc,
        "captured_local": captured_local,
        "lines_queried": len(hat_nos),
        "lines_with_buses": len(raw_by_line),
        "total_raw_records": total_records,
        "valid_gps_records": len(flat_rows),
        "errors_count": len(errors),
        "errors": errors[:20],
        "data": raw_by_line,
    }
    raw_out = RAW_RT / "fleet_snapshot_latest.json"
    with raw_out.open("w", encoding="utf-8") as f:
        json.dump(raw_snapshot, f, ensure_ascii=False)

    df = pd.DataFrame(flat_rows)
    if df.empty:
        print("[ERROR] No valid live buses captured!", file=sys.stderr)
        return 1

    # Deduplicate same (hat_no, otobus_id, yon) if API emits duplicate pings
    df = df.drop_duplicates(subset=["hat_no", "otobus_id", "yon"]).reset_index(drop=True)
    csv_out = PROC_DIR / "live_fleet_snapshot.csv"
    geojson_out = PROC_DIR / "live_fleet_snapshot.geojson"
    df.to_csv(csv_out, index=False)
    if args.parquet_out is not None:
        args.parquet_out.parent.mkdir(parents=True, exist_ok=True)
        df.to_parquet(args.parquet_out, index=False)
        print(f"[OK] Saved Parquet snapshot to {args.parquet_out}")
    gdf = gpd.GeoDataFrame(
        df,
        geometry=[Point(xy) for xy in zip(df["lon"], df["lat"])],
        crs="EPSG:4326",
    )
    gdf.to_file(geojson_out, driver="GeoJSON")
    print(
        f"[OK] Live fleet snapshot: {len(df):,} valid buses across {df['hat_no'].nunique()} active lines "
        f"(raw records={total_records:,}, errors={len(errors)})"
    )

    if args.skip_hubs:
        return 0

    if not duraklar_path.exists():
        print("[WARN] duraklar.json not found; skipping hub ETA queries.")
        return 0

    # Query live approaching buses for major hub stops
    with duraklar_path.open("r", encoding="utf-8-sig") as f:
        duraklar = json.load(f)["Data"]

    selected_stops: list[dict[str, Any]] = []
    used_codes: set[int] = set()
    for kw in HUB_KEYWORDS[: max(0, args.hub_count)]:
        kw_low = kw.lower()
        match = next(
            (
                d
                for d in duraklar
                if d.get("DurakAdi")
                and kw_low in d["DurakAdi"].lower()
                and d.get("DurakKodu") is not None
                and int(float(d["DurakKodu"])) not in used_codes
            ),
            None,
        )
        if match:
            code = int(float(match["DurakKodu"]))
            used_codes.add(code)
            selected_stops.append(
                {
                    "keyword": kw,
                    "durak_kodu": code,
                    "durak_adi": match["DurakAdi"],
                    "ilce": match.get("IlceAdi", ""),
                }
            )

    hub_arrivals: list[dict[str, Any]] = []
    for st in selected_stops:
        url = STOP_ARR_URL.format(durak_kodu=st["durak_kodu"])
        try:
            resp = requests.get(url, headers={"User-Agent": "IzmirPuTResearch/1.0"}, timeout=(5, 12))
            resp.raise_for_status()
            arr = resp.json()
            arr_list = arr if isinstance(arr, list) else []
            hub_arrivals.append({**st, "approaching_count": len(arr_list), "approaching": arr_list})
            print(f"  Hub stop {st['durak_kodu']} ({st['durak_adi']}): {len(arr_list)} approaching buses")
        except Exception as exc:  # noqa: BLE001
            hub_arrivals.append({**st, "approaching_count": 0, "error": str(exc), "approaching": []})
            print(f"  Hub stop {st['durak_kodu']} ({st['durak_adi']}): error {exc}")
        time.sleep(0.1)

    arr_out = args.hub_out if args.hub_out is not None else (RAW_RT / "sample_hub_arrivals.json")
    arr_out.parent.mkdir(parents=True, exist_ok=True)
    with arr_out.open("w", encoding="utf-8") as f:
        json.dump(
            {"captured_local": captured_local, "stops": hub_arrivals},
            f,
            ensure_ascii=False,
            indent=2,
        )
    print(f"[OK] Saved {arr_out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
