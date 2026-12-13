import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import main


class DataNormalizationTests(unittest.TestCase):
    def test_migrates_older_data_and_preserves_records(self):
        data = {
            "competitions": [{"name": "Old CTF"}],
            "challenges": [{
                "name": "Old challenge", "category": "Web", "points": "150",
                "flag": "flag{saved}", "writeup": "saved notes"
            }],
            "sessions": [{"date": "2026-12-13", "duration": "30"}]
        }
        normalized = main.normalize_data(data)
        challenge = normalized["challenges"][0]
        self.assertTrue(normalized["competitions"][0]["id"])
        self.assertTrue(challenge["id"])
        self.assertEqual(challenge["points"], 150)
        self.assertEqual(challenge["flag"], "flag{saved}")
        self.assertEqual(challenge["writeup"], "saved notes")
        self.assertEqual(challenge["dependencies"], [])
        self.assertEqual(normalized["categories"], ["Web"])
        self.assertEqual(normalized["sessions"][0]["duration"], 30)
        self.assertEqual(normalized["settings"]["theme"], "Light")

    def test_rejects_invalid_top_level_data(self):
        for invalid in (None, [], "not a data file"):
            with self.subTest(invalid=invalid):
                with self.assertRaises(ValueError):
                    main.normalize_data(invalid)

    def test_rejects_invalid_record_lists(self):
        with self.assertRaises(ValueError):
            main.normalize_data({"challenges": ["not a challenge"]})

    def test_repairs_invalid_optional_fields(self):
        data = main.normalize_data({
            "challenges": [{
                "name": "Challenge", "points": "not-a-number",
                "tags": "wrong-type", "dependencies": None
            }],
            "goals": "wrong-type", "settings": []
        })
        challenge = data["challenges"][0]
        self.assertEqual(challenge["points"], 0)
        self.assertEqual(challenge["tags"], [])
        self.assertEqual(challenge["dependencies"], [])
        self.assertEqual(data["goals"]["weekly_hours"], 5)
        self.assertEqual(data["settings"]["theme"], "Light")


class PersistenceTests(unittest.TestCase):
    def test_save_and_load_round_trip(self):
        with tempfile.TemporaryDirectory() as folder:
            data_file = Path(folder) / "ctf_data.json"
            payload = main.normalize_data({
                "challenges": [{
                    "name": "Round trip", "category": "Forensics",
                    "points": 100, "flag": "flag{test}"
                }]
            })
            with patch.object(main, "DATA_FILE", data_file), patch.object(main, "APP_DIR", Path(folder)):
                main.save_data(payload)
                loaded = main.load_data()
            self.assertEqual(loaded["challenges"][0]["flag"], "flag{test}")
            self.assertTrue(data_file.exists())


if __name__ == "__main__":
    unittest.main()
