"""Download and ingest Cricsheet's consolidated, licensed all-match JSON archive."""
from __future__ import annotations

import argparse
import json
import shutil
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.ingestion.cricsheet import ingest_archive

ALL_MATCH_ARCHIVE_URL = "https://cricsheet.org/downloads/all_json.zip"


def download_archive(name: str, url: str, destination: Path) -> Path:
    destination.parent.mkdir(parents=True, exist_ok=True)
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "SportsPredictorAI/0.3 historical-research-ingestion"},
    )
    temporary = destination.with_suffix(destination.suffix + ".part")
    try:
        with urllib.request.urlopen(request, timeout=300) as response, temporary.open("wb") as target:
            shutil.copyfileobj(response, target)
        if temporary.stat().st_size < 100:
            raise ValueError(f"{name}: downloaded archive is unexpectedly small")
        temporary.replace(destination)
    finally:
        temporary.unlink(missing_ok=True)
    return destination


def backfill_all(output: Path, load_db: bool = False) -> dict[str, Any]:
    raw_dir, processed_dir = output / "raw", output / "processed"
    archive = download_archive("all", ALL_MATCH_ARCHIVE_URL, raw_dir / "all_json.zip")
    manifest = ingest_archive(archive, processed_dir / "all", load_db=load_db)
    report = {
        "provider": "Cricsheet",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "archive": archive.name,
        "source_url": ALL_MATCH_ARCHIVE_URL,
        "licence": "Open Data Commons Attribution (ODC-BY) 1.0",
        "totals": manifest["counts"],
        "coverage": manifest.get("coverage", {}),
        "validation_issues": manifest.get("validation_issues", {}),
        "database_loaded": load_db,
        "coverage_note": (
            "This is the complete all-match archive published by Cricsheet at ingestion time, "
            "not complete world cricket coverage. The publisher documents withheld and otherwise "
            "unavailable matches; archive contents change between runs. Review the archive's "
            "ODC-BY attribution requirements before redistributing derived datasets."
        ),
    }
    output.mkdir(parents=True, exist_ok=True)
    (output / "backfill_manifest.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Backfill Cricsheet's consolidated all-match JSON archive")
    parser.add_argument("--output", type=Path, default=Path("/app/data/cricsheet"))
    parser.add_argument("--load-db", action="store_true")
    args = parser.parse_args()
    print(json.dumps(backfill_all(args.output, args.load_db), indent=2))


if __name__ == "__main__":
    main()
