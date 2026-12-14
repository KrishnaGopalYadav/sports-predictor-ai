import json
import shutil
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from app.ingestion.cricsheet_backfill import ALL_MATCH_ARCHIVE_URL, backfill_all


class CricsheetAllArchiveBackfillTests(unittest.TestCase):
    def test_backfill_uses_consolidated_archive_and_reports_format_gender_coverage(self):
        payload = {
            "info": {
                "match_type": "MDM", "gender": "female", "team_type": "club",
                "balls_per_over": 6, "dates": ["2024-08-01"], "teams": ["Alpha", "Beta"],
                "event": {"name": "Women's Multi-day Cup", "season": "2024"},
                "outcome": {"winner": "Alpha"},
                "players": {"Alpha": ["A Batter"], "Beta": ["B Bowler"]},
            },
            "innings": [{
                "team": "Alpha",
                "overs": [{"over": 0, "deliveries": [
                    {"batter": "A Batter", "bowler": "B Bowler", "runs": {"total": 1, "batter": 1}},
                ]}],
            }],
        }
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source.zip"
            no_play = {
                "info": {
                    "match_type": "ODI", "gender": "male", "team_type": "international",
                    "dates": ["2024-08-02"], "teams": ["Gamma", "Delta"],
                    "event": {"name": "No Result ODI"},
                    "outcome": {"result": "no result"},
                },
                "innings": [],
            }
            with zipfile.ZipFile(source, "w") as archive:
                archive.writestr("match-001.json", json.dumps(payload))
                archive.writestr("match-002.json", json.dumps(no_play))

            def fake_download(name, url, destination):
                self.assertEqual(url, ALL_MATCH_ARCHIVE_URL)
                self.assertEqual(destination.name, "all_json.zip")
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source, destination)
                return destination

            with patch("app.ingestion.cricsheet_backfill.download_archive", side_effect=fake_download):
                report = backfill_all(root / "output", load_db=False)

            self.assertEqual(report["archive"], "all_json.zip")
            self.assertEqual(report["source_url"], ALL_MATCH_ARCHIVE_URL)
            self.assertIn("ODC-BY", report["licence"])
            self.assertEqual(report["totals"]["matches_normalized"], 2)
            self.assertEqual(report["totals"]["matches_without_deliveries"], 1)
            self.assertEqual(report["coverage"]["match_format"], {"MDM": 1, "ODI": 1})
            self.assertEqual(report["coverage"]["gender"], {"female": 1, "male": 1})
            self.assertEqual(report["coverage"]["team_type"], {"club": 1, "international": 1})
            self.assertTrue((root / "output" / "backfill_manifest.json").exists())


if __name__ == "__main__":
    unittest.main()
