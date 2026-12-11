import csv
import json
import math
import tempfile
import unittest
from pathlib import Path

from asteroid_dynamics.benchmark import benchmark, SUN_GM
from asteroid_dynamics.ingest import digest
from asteroid_dynamics.horizons import FIELDS


class BenchmarkTests(unittest.TestCase):
    def test_analytic_orbit_and_integrity(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            path = directory / "states.csv"
            radius = 150e6
            omega = math.sqrt(SUN_GM / radius**3)
            with path.open("w", newline="") as stream:
                writer = csv.writer(stream)
                writer.writerow(FIELDS)
                for day in range(3):
                    angle = omega * day * 86400
                    writer.writerow(["433", 2460676.5+day,
                                     radius*math.cos(angle), radius*math.sin(angle), 0,
                                     -radius*omega*math.sin(angle),
                                     radius*omega*math.cos(angle), 0])
            manifest = {"center": "Sun (10)", "frame": "ICRF",
                        "time_scale": "TDB", "correction": "geometric",
                        "position_unit": "km", "velocity_unit": "km/s",
                        "step_days": 1, "csv_sha256": digest(path),
                        "row_count": 3, "targets": ["433"]}
            (directory / "manifest.json").write_text(json.dumps(manifest))
            report = benchmark(directory)
            self.assertEqual(len(report["results"]), 4)
            for row in report["results"]:
                self.assertLess(row["position_error_km"], 1)
                self.assertLess(row["velocity_error_km_s"], 1e-5)
            with path.open("a") as stream:
                stream.write("corrupted")
            with self.assertRaisesRegex(ValueError, "checksum"):
                benchmark(directory)
