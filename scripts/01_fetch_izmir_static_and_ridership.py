"""Fetch static ESHOT open APIs, official rail/ferry GTFS feeds, ridership CSVs, traffic XLSX, and demographics."""

from __future__ import annotations

import argparse
import json
import sys
import time
import zipfile
from pathlib import Path
from typing import Any

import geopandas as gpd
import pandas as pd
import requests

IZMIR_DIR = Path(__file__).resolve().parent.parent
RAW_DIR = IZMIR_DIR / "data" / "raw"

ESHOT_FILES: list[tuple[str, str, int]] = [
    ("hatlar.json", "https://acikveriwapi.izmir.bel.tr/AcikVeriEshot/Hatlar/HatlariGetir", 60),
    ("baykus_hatlar.json", "https://acikveriwapi.izmir.bel.tr/AcikVeriEshot/Hatlar/BaykusHatlariniGetir", 60),
    ("duraklar.json", "https://acikveriwapi.izmir.bel.tr/AcikVeriEshot/Duraklar/DuraklariGetir", 120),
    ("hareket_saatleri.json", "https://acikveriwapi.izmir.bel.tr/AcikVeriEshot/Seferler/HareketSaatleriniGetir", 180),
    ("hat_guzergahlari.csv", "https://openfiles.izmir.bel.tr/211488/docs/eshot-otobus-hat-guzergahlari.csv", 120),
    ("baglantili_hatlar.csv", "https://openfiles.izmir.bel.tr/211488/docs/eshot-otobus-baglantili-hatlar.csv", 60),
]

GTFS_FEEDS: list[tuple[str, str, str]] = [
    ("metro", "rail-metro-gtfs.zip", "https://www.izmirmetro.com.tr/gtfs/rail-metro-gtfs.zip"),
    ("tramizmir", "rail-tramizmir-gtfs.zip", "https://www.tramizmir.com/gtfs/rail-tramizmir-gtfs.zip"),
    ("izban", "rail-izban-gtfs.zip", "https://www.izban.com.tr/gtfs/rail-izban-gtfs.zip"),
]

IZDENIZ_BASE = "https://openapi.izmir.bel.tr/api/izdeniz"
IZDENIZ_DAY_IDS = [1, 6, 7]  # Pazartesi, Cumartesi, Pazar

OTHER_FILES: list[tuple[str, str, str]] = [
    (
        "ridership",
        "izmirim_kart_ulasim_istatistikleri.csv",
        "https://acikveri.bizizmir.com/dataset/e47fc1d2-4aa0-4bae-a69e-7a8de1cd9430/resource/fb89e667-e5a3-4be2-8ab2-cce4abfbdbe5/download/izmirim-kart-ulasim-istatistikleri.csv",
    ),
    (
        "ridership",
        "izmirim_kart_aktarmali_binis.csv",
        "https://acikveri.bizizmir.com/dataset/47191df8-df07-4d05-b13c-47f3ee83927c/resource/825141af-975f-499b-9540-f1cfb38346f2/download/izmirim-kart-aktarmal-binis-bilgileri.csv",
    ),
    (
        "ridership",
        "ana_arterler_hiz_sure.xlsx",
        "https://acikveri.bizizmir.com/dataset/d1d8be3e-d83c-4f79-9fd1-46652a5b418c/resource/a3bd880f-dfc6-4f65-bbfd-5fcc998268c3/download/izbb-hiz-sure-verileri.xlsx",
    ),
    (
        "demographics",
        "mahalle_nufus_2023.csv",
        "https://acikveri.bizizmir.com/dataset/133f2cf5-4202-4da7-97cc-7fbfd6365abe/resource/5b0761ce-e97d-4f0d-bcbe-99ff6b8afc91/download/cinsiyete-gore-mahalle-nufuslari.csv",
    ),
    (
        "demographics",
        "ilceler.geojson",
        "https://acikveri.bizizmir.com/dataset/9292e9ab-3832-45a7-99e6-b1c5c6e35264/resource/c4b1da96-c547-4cca-a9a7-4053d0fee54f/download/ilceler.geojson",
    ),
    (
        "demographics",
        "bina_sayilari_mahalle.csv",
        "https://acikveri.bizizmir.com/dataset/0b01d2a8-47de-40bf-8a48-17d33adbe2a6/resource/54af6862-2d36-48d0-838f-a42133e8b943/download/bina-sayilari-mahalle-bazli.csv",
    ),
]


def download_stream(url: str, dest: Path, read_timeout: int = 120, retries: int = 3) -> None:
    headers = {"User-Agent": "IzmirPuTResearch/1.0"}
    last_err: Exception | None = None
    tmp = dest.with_suffix(dest.suffix + ".tmp")
    for attempt in range(1, retries + 1):
        try:
            with requests.get(url, headers=headers, stream=True, timeout=(15, read_timeout)) as resp:
                resp.raise_for_status()
                with tmp.open("wb") as f:
                    for chunk in resp.iter_content(chunk_size=1024 * 64):
                        if chunk:
                            f.write(chunk)
            tmp.replace(dest)
            return
        except Exception as exc:  # noqa: BLE001
            last_err = exc
            if tmp.exists():
                tmp.unlink()
            if attempt < retries:
                wait = 2**attempt
                print(f"    Retry {attempt}/{retries - 1} after error ({exc}); waiting {wait}s...")
                time.sleep(wait)
    raise RuntimeError(f"Failed to download {url}: {last_err}")


def is_valid_json(path: Path) -> bool:
    if not path.exists() or path.stat().st_size == 0:
        return False
    try:
        with path.open("r", encoding="utf-8-sig") as f:
            json.load(f)
        return True
    except Exception:  # noqa: BLE001
        return False


def is_valid_zip(path: Path) -> bool:
    if not path.exists() or path.stat().st_size == 0:
        return False
    return zipfile.is_zipfile(path)


def summarize_json(path: Path) -> None:
    with path.open("r", encoding="utf-8-sig") as f:
        obj: Any = json.load(f)
    if isinstance(obj, dict) and "Data" in obj and isinstance(obj["Data"], list):
        data = obj["Data"]
        cols = list(data[0].keys()) if data and isinstance(data[0], dict) else []
        print(f"    JSON Data records={len(data):,}, cols={cols}")
    elif isinstance(obj, list):
        cols = list(obj[0].keys()) if obj and isinstance(obj[0], dict) else []
        print(f"    JSON list records={len(obj):,}, cols={cols}")
    elif isinstance(obj, dict):
        print(f"    JSON dict keys={list(obj.keys())[:10]}")


def read_csv_sample(path: Path) -> None:
    for enc in ("utf-8-sig", "cp1254", "latin1"):
        try:
            with path.open("r", encoding=enc) as f:
                first_line = f.readline()
            sep = ";" if first_line.count(";") >= first_line.count(",") else ","
            df = pd.read_csv(path, sep=sep, encoding=enc, low_memory=False)
            print(f"    CSV rows={len(df):,}, sep='{sep}', enc={enc}, cols={list(df.columns)}")
            return
        except UnicodeDecodeError:
            continue
    raise RuntimeError(f"Could not decode CSV {path}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Fetch İzmir static transit, GTFS, and ridership datasets.")
    parser.add_argument("--force", action="store_true", help="Re-download existing files.")
    args = parser.parse_args()

    failures: list[str] = []

    # 1. ESHOT APIs & shape CSV
    eshot_dir = RAW_DIR / "eshot"
    eshot_dir.mkdir(parents=True, exist_ok=True)
    for fname, url, timeout_s in ESHOT_FILES:
        dest = eshot_dir / fname
        valid = is_valid_json(dest) if fname.endswith(".json") else (dest.exists() and dest.stat().st_size > 0)
        if not args.force and valid:
            print(f"[SKIP] eshot/{fname} ({dest.stat().st_size / 1024:.1f} KB)")
        else:
            print(f"[FETCH] eshot/{fname} <- {url}")
            try:
                download_stream(url, dest, read_timeout=timeout_s)
                print(f"[OK] eshot/{fname} ({dest.stat().st_size / 1024:.1f} KB)")
            except Exception as exc:  # noqa: BLE001
                print(f"[ERROR] eshot/{fname}: {exc}")
                failures.append(f"eshot/{fname}")
                continue
        if fname.endswith(".json"):
            summarize_json(dest)
        else:
            read_csv_sample(dest)

    # 2. GTFS feeds
    gtfs_dir = RAW_DIR / "gtfs"
    gtfs_dir.mkdir(parents=True, exist_ok=True)
    for subdir, zname, url in GTFS_FEEDS:
        zpath = gtfs_dir / zname
        extract_dir = gtfs_dir / subdir
        if not args.force and is_valid_zip(zpath) and extract_dir.exists() and any(extract_dir.glob("*.txt")):
            print(f"[SKIP] gtfs/{zname} ({zpath.stat().st_size / 1024:.1f} KB)")
        else:
            print(f"[FETCH] gtfs/{zname} <- {url}")
            try:
                download_stream(url, zpath, read_timeout=90)
                if not is_valid_zip(zpath):
                    raise RuntimeError("Downloaded file is not a valid ZIP archive")
                extract_dir.mkdir(parents=True, exist_ok=True)
                with zipfile.ZipFile(zpath, "r") as zf:
                    zf.extractall(extract_dir)
                print(f"[OK] gtfs/{zname} ({zpath.stat().st_size / 1024:.1f} KB)")
            except Exception as exc:  # noqa: BLE001
                print(f"[ERROR] gtfs/{zname}: {exc}")
                failures.append(f"gtfs/{zname}")
                continue
        txts = sorted(p.name for p in extract_dir.glob("*.txt"))
        stops_n = len(pd.read_csv(extract_dir / "stops.txt")) if (extract_dir / "stops.txt").exists() else 0
        routes_n = len(pd.read_csv(extract_dir / "routes.txt")) if (extract_dir / "routes.txt").exists() else 0
        print(f"    GTFS {subdir}: files={txts}, routes={routes_n}, stops={stops_n}")

    # 2b. Remove invalid legacy ship-izdeniz-gtfs.zip if present and fetch İZDENİZ via OpenAPI
    bad_izdeniz_zip = gtfs_dir / "ship-izdeniz-gtfs.zip"
    if bad_izdeniz_zip.exists() and not is_valid_zip(bad_izdeniz_zip):
        bad_izdeniz_zip.unlink()
        print("[CLEANUP] Removed invalid gtfs/ship-izdeniz-gtfs.zip (HTML SPA response)")

    izdeniz_dir = RAW_DIR / "izdeniz"
    izdeniz_dir.mkdir(parents=True, exist_ok=True)
    iskele_path = izdeniz_dir / "iskeleler.json"
    gunler_path = izdeniz_dir / "gunler.json"
    sched_path = izdeniz_dir / "schedules.json"

    if not args.force and is_valid_json(iskele_path) and is_valid_json(gunler_path) and is_valid_json(sched_path):
        print(f"[SKIP] izdeniz/*.json (already valid)")
    else:
        print(f"[FETCH] izdeniz piers, days & schedules <- {IZDENIZ_BASE}")
        try:
            download_stream(f"{IZDENIZ_BASE}/iskeleler", iskele_path, read_timeout=30)
            download_stream(f"{IZDENIZ_BASE}/gunler", gunler_path, read_timeout=30)
            with iskele_path.open("r", encoding="utf-8-sig") as f:
                iskeleler = json.load(f)
            active_piers = [p for p in iskeleler if p.get("AktifMi")]
            schedules: list[dict[str, Any]] = []
            for pier in active_piers:
                pid = pier["IskeleId"]
                pname = pier["Adi"]
                for gid in IZDENIZ_DAY_IDS:
                    url = f"{IZDENIZ_BASE}/iskelesefersaatleri/{pid}/{gid}"
                    resp = requests.get(url, headers={"User-Agent": "IzmirPuTResearch/1.0"}, timeout=(10, 30))
                    resp.raise_for_status()
                    payload = resp.json()
                    schedules.append(
                        {
                            "iskele_id": pid,
                            "iskele_adi": pname,
                            "gun_id": gid,
                            "seferler": payload.get("seferler", []) if isinstance(payload, dict) else [],
                        }
                    )
                    time.sleep(0.05)
            with sched_path.open("w", encoding="utf-8") as f:
                json.dump(schedules, f, ensure_ascii=False)
            print(f"[OK] izdeniz: {len(active_piers)} active piers, {len(schedules)} pier-day schedules")
        except Exception as exc:  # noqa: BLE001
            print(f"[ERROR] izdeniz OpenAPI: {exc}")
            failures.append("izdeniz")

    # 3. Ridership, arterial speed, demographics
    for folder, fname, url in OTHER_FILES:
        dest_dir = RAW_DIR / folder
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest = dest_dir / fname
        if not args.force and dest.exists() and dest.stat().st_size > 0:
            print(f"[SKIP] {folder}/{fname} ({dest.stat().st_size / 1024:.1f} KB)")
        else:
            print(f"[FETCH] {folder}/{fname} <- {url}")
            try:
                download_stream(url, dest, read_timeout=120)
                print(f"[OK] {folder}/{fname} ({dest.stat().st_size / 1024:.1f} KB)")
            except Exception as exc:  # noqa: BLE001
                print(f"[ERROR] {folder}/{fname}: {exc}")
                failures.append(f"{folder}/{fname}")
                continue
        if fname.endswith(".csv"):
            read_csv_sample(dest)
        elif fname.endswith(".xlsx"):
            xl = pd.ExcelFile(dest)
            print(f"    XLSX sheets={xl.sheet_names}")
        elif fname.endswith(".geojson"):
            gdf = gpd.read_file(dest)
            cols = [c for c in gdf.columns if c != "geometry"]
            print(f"    GeoJSON features={len(gdf):,}, crs={gdf.crs}, cols={cols}")

    if failures:
        print(f"\nCompleted with {len(failures)} failure(s): {failures}", file=sys.stderr)
        return 1
    print("\nAll İzmir static, GTFS, ridership, and demographic datasets fetched and verified.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
