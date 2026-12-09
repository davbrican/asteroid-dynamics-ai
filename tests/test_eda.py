import csv
import tempfile
import unittest
from pathlib import Path

from asteroid_dynamics.eda import analyze, write_reports
from asteroid_dynamics.ingest import FIELDS, SOURCE, digest, json_write


def row(identifier="1", day="2025-01-01", epoch=1735689600000, speed=10):
    return dict(zip(FIELDS, [identifier, "Test", day, epoch, "Earth", speed,
                             1000, "", 20, 22, "False"]))


def dataset(root, rows):
    root.mkdir(exist_ok=True)
    (root / "raw").mkdir(exist_ok=True)
    raw = root / "raw/2025-01-01_2025-01-07.json"
    json_write(raw, {"near_earth_objects": {}})
    with (root / "encounters.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    json_write(root / "manifest.json", {
        "schema_version": 1, "source": SOURCE, "start": "2025-01-01",
        "end": "2025-01-07", "row_count": len(rows),
        "csv_sha256": digest(root / "encounters.csv"),
        "snapshots": [{"path": "raw/" + raw.name, "start": "2025-01-01",
                       "end": "2025-01-07", "sha256": digest(raw),
                       "retrieved_at": "2026-01-01T00:00:00+00:00"}],
    })


class EdaTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "dataset"

    def test_counts_quantiles_and_missing(self):
        dataset(self.root, [row(speed=0), row(day="2025-01-02", epoch=1735776000000, speed=10),
                            row("2", speed=20), row("3", speed=30)])
        report = analyze(self.root)
        self.assertEqual(report["status"], "valid")
        self.assertEqual(report["counts"]["encounters"], 4)
        self.assertEqual(report["counts"]["unique_asteroids"], 3)
        self.assertEqual(report["counts"]["repeated_encounters"], 1)
        self.assertEqual(report["missing"]["diameter_min_m"], 4)
        self.assertEqual(report["statistics"]["velocity_km_s"]["q1"], 7.5)
        self.assertEqual(report["statistics"]["velocity_km_s"]["median"], 15)
        self.assertEqual(report["statistics"]["velocity_km_s"]["q3"], 22.5)

    def test_csv_corruption(self):
        dataset(self.root, [row()])
        with (self.root / "encounters.csv").open("a") as stream:
            stream.write("corrupt")
        with self.assertRaisesRegex(ValueError, "checksum"):
            analyze(self.root)

    def test_snapshot_corruption(self):
        dataset(self.root, [row()])
        next((self.root / "raw").glob("*.json")).write_text("{}")
        with self.assertRaisesRegex(ValueError, "checksum"):
            analyze(self.root)

    def test_empty(self):
        dataset(self.root, [])
        report = analyze(self.root)
        self.assertEqual(report["status"], "empty")
        self.assertIsNone(report["statistics"]["velocity_km_s"]["median"])

    def test_duplicate_and_invalid(self):
        dataset(self.root, [row(), row(), {**row("2"), "velocity_km_s": "nan"},
                            {**row("3"), "diameter_min_m": 21}])
        report = analyze(self.root)
        self.assertEqual(report["status"], "invalid")
        self.assertEqual(report["counts"]["duplicate_keys"], 1)
        self.assertEqual(len(report["invalid_records"]), 2)
        self.assertIsNone(report["statistics"])

    def test_epoch_and_units(self):
        dataset(self.root, [{**row(), "epoch_ms": 0}, {**row("2"), "miss_distance_km": -1}])
        self.assertEqual(len(analyze(self.root)["invalid_records"]), 2)

    def test_exports(self):
        dataset(self.root, [row()])
        out = self.root.parent / "reports"
        report = analyze(self.root)
        write_reports(self.root, out, report)
        self.assertTrue((out / "report.json").is_file())
        self.assertIn("km/s", (out / "report.md").read_text())
        self.assertIn("encounter", (out / "report.md").read_text())
        self.assertTrue((out / "speed_histogram.svg").is_file())
        with self.assertRaises(ValueError):
            write_reports(self.root, self.root / "report", report)
