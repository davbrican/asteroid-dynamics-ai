import csv
import json
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import Mock
from urllib.error import HTTPError, URLError

from asteroid_dynamics.ingest import collect, digest, request_window, windows

START = date(2025, 1, 1)
END = date(2025, 1, 15)


def fixture(start, end, key):
    event = {
        "orbiting_body": "Earth",
        "close_approach_date": str(start),
        "epoch_date_close_approach": 1735689600000 + (start - START).days * 86400000,
        "relative_velocity": {"kilometers_per_second": "12.5"},
        "miss_distance": {"kilometers": "120000"},
    }
    obj = {"id": "123", "name": "Test asteroid",
           "is_potentially_hazardous_asteroid": False,
           "links": {"self": f"https://example.org/?api_key={key}"},
           "close_approach_data": [event, event.copy(),
                                   {**event, "orbiting_body": "Mars"},
                                   {**event, "close_approach_date": "2024-12-01"}]}
    return {"near_earth_objects": {str(start): [obj]}, "links": {"next": key}}


class IngestionTests(unittest.TestCase):
    def test_windows(self):
        self.assertEqual(list(windows(START, END)), [
            (START, date(2025, 1, 7)),
            (date(2025, 1, 8), date(2025, 1, 14)),
            (END, END),
        ])

    def test_reversed_dates_do_not_fetch(self):
        fetch = Mock()
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                collect(END, START, tmp, fetch=fetch)
        fetch.assert_not_called()

    def test_retry(self):
        fetch = Mock(side_effect=[URLError("secret"), HTTPError("secret", 429, "", {}, None), {}])
        sleep = Mock()
        self.assertEqual(request_window(START, START, "secret", fetch, sleep), {})
        self.assertEqual(fetch.call_count, 3)
        self.assertEqual([x.args[0] for x in sleep.call_args_list], [1, 2])

    def test_permanent_failure(self):
        fetch = Mock(side_effect=HTTPError("secret", 403, "", {}, None))
        with self.assertRaisesRegex(RuntimeError, "403"):
            request_window(START, START, "secret", fetch, Mock())
        fetch.assert_called_once()

    def test_dataset_and_resume(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fetch = Mock(side_effect=fixture)
            result = collect(START, END, root, "secret-key", fetch=fetch)
            self.assertEqual(result["row_count"], 3)
            self.assertEqual(fetch.call_count, 3)
            self.assertEqual(result["csv_sha256"], digest(root / "encounters.csv"))
            with (root / "encounters.csv").open(newline="") as stream:
                rows = list(csv.DictReader(stream))
            self.assertEqual(len(rows), 3)
            self.assertEqual(rows[0]["velocity_km_s"], "12.5")
            self.assertEqual(rows[0]["diameter_min_m"], "")
            for snapshot in result["snapshots"]:
                self.assertEqual(snapshot["sha256"], digest(root / snapshot["path"]))
            for path in root.rglob("*"):
                if path.is_file():
                    self.assertNotIn("secret-key", path.read_text())
            fetch.reset_mock()
            self.assertEqual(collect(START, END, root, resume=True, fetch=fetch), result)
            fetch.assert_not_called()
            with self.assertRaises(ValueError):
                collect(START, END, root, fetch=fetch)
            with self.assertRaises(ValueError):
                collect(START, START, root, resume=True, fetch=fetch)
            (root / result["snapshots"][0]["path"]).write_text("{}")
            with self.assertRaisesRegex(ValueError, "integrity"):
                collect(START, END, root, resume=True, fetch=fetch)
            self.assertFalse((root / "manifest.json").exists())

    def test_interrupted_download(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fetch = Mock(side_effect=[fixture(START, START, "x"), HTTPError("secret", 403, "", {}, None)])
            with self.assertRaises(RuntimeError):
                collect(START, END, root, fetch=fetch)
            self.assertFalse((root / "manifest.json").exists())
            fetch = Mock(side_effect=fixture)
            result = collect(START, END, root, resume=True, fetch=fetch)
            self.assertEqual(result["row_count"], 3)
            self.assertEqual(fetch.call_count, 2)

    def test_bad_payload_is_not_published(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            payload = fixture(START, START, "x")
            payload["near_earth_objects"][str(START)][0]["close_approach_data"][0]["relative_velocity"]["kilometers_per_second"] = "nan"
            with self.assertRaises(ValueError):
                collect(START, START, root, fetch=Mock(return_value=payload))
            self.assertFalse((root / "manifest.json").exists())
            self.assertEqual(list((root / "raw").glob("*.json")), [])
