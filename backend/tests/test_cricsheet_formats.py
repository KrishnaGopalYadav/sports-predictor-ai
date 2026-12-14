import unittest
from app.ingestion.cricsheet import validate_match

class CricsheetFormatCoverageTests(unittest.TestCase):
    def item(self, match_format):
        return {"teams": ["A", "B"], "winner": "A", "delivery_count": 240, "format": match_format}
    def test_test_odi_and_t20_are_accepted(self):
        for match_format in ("TEST", "ODI", "T20", "IT20", "ODM", "MDM"):
            with self.subTest(match_format=match_format):
                self.assertEqual(validate_match(self.item(match_format)), [])
    def test_unknown_format_is_rejected(self):
        self.assertEqual(validate_match(self.item("THE_HUNDRED")), ["unsupported_match_format"])

if __name__ == "__main__":
    unittest.main()
