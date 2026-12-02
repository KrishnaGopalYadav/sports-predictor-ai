"""Backfill every Cricsheet match format with auditable per-format manifests."""
from __future__ import annotations
import argparse, json, shutil, urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from app.ingestion.cricsheet import ingest_archive

ARCHIVES = {
    "test": "https://cricsheet.org/downloads/tests_json.zip",
    "odi": "https://cricsheet.org/downloads/odis_json.zip",
    "t20": "https://cricsheet.org/downloads/t20s_json.zip",
}

def download_archive(name: str, url: str, destination: Path) -> Path:
    destination.parent.mkdir(parents=True, exist_ok=True)
    request = urllib.request.Request(url, headers={"User-Agent": "SportsPredictorAI/0.2 historical-research-ingestion"})
    temporary = destination.with_suffix(destination.suffix + ".part")
    try:
        with urllib.request.urlopen(request, timeout=180) as response, temporary.open("wb") as target:
            shutil.copyfileobj(response, target)
        if temporary.stat().st_size < 100:
            raise ValueError(f"{name}: downloaded archive is unexpectedly small")
        temporary.replace(destination)
    finally:
        temporary.unlink(missing_ok=True)
    return destination

def backfill_all(output: Path, load_db: bool = False) -> dict[str, Any]:
    raw_dir, processed_dir = output / "raw", output / "processed"
    manifests = {}
    for name, url in ARCHIVES.items():
        archive = download_archive(name, url, raw_dir / f"{name}_json.zip")
        manifests[name] = ingest_archive(archive, processed_dir / name, load_db=load_db)
    keys = ("files_seen", "matches_normalized", "matches_loaded", "duplicates_skipped", "invalid_matches", "deliveries")
    totals = {key: sum(int(item["counts"].get(key, 0)) for item in manifests.values()) for key in keys}
    report = {
        "provider": "Cricsheet", "generated_at": datetime.now(timezone.utc).isoformat(),
        "formats": manifests, "totals": totals, "database_loaded": load_db,
        "coverage_note": ("This is the complete set of archives published by Cricsheet at ingestion time, "
                          "not a claim of complete world cricket coverage. Cricsheet documents withheld "
                          "and otherwise unavailable matches; archive contents can change between runs.")
    }
    output.mkdir(parents=True, exist_ok=True)
    (output / "backfill_manifest.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report

def main() -> None:
    parser = argparse.ArgumentParser(description="Backfill Cricsheet Test, ODI and T20 archives")
    parser.add_argument("--output", type=Path, default=Path("/app/data/cricsheet"))
    parser.add_argument("--load-db", action="store_true")
    args = parser.parse_args()
    print(json.dumps(backfill_all(args.output, args.load_db), indent=2))

if __name__ == "__main__":
    main()
