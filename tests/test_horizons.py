import csv
import json
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import Mock

from asteroid_dynamics.horizons import collect, parameters, parse_response
from asteroid_dynamics.ingest import digest

START = date(2025, 1, 1)
END = date(2025, 1, 2)


def fixture(target="433"):
    return {"signature": {"version": "1.3", "source": "NASA/JPL Horizons API"},
            "result": f"""Target body name: {target} Test (A1234 AB) {{source: JPL#1}}
Center body name: Sun (10) {{source: DE441}}
Center-site name: BODY CENTER
Output units : KM-S
Output type : GEOMETRIC cartesian states
Reference frame : ICRF
JDTDB, Calendar Date (TDB), X, Y, Z, VX, VY, VZ,
$$SOE
2460676.500000000, A.D. 2025-Jan-01 00:00:00.0000, 1.5E8, 2E7, -3E6, 1, 25, -2,
2460677.500000000, A.D. 2025-Jan-02 00:00:00.0000, 1.51E8, 2.2E7, -3.2E6, 1.1, 24.9, -2,
$$EOE
"""}


class HorizonsTests(unittest.TestCase):
    def test_explicit_query(self):
        params = parameters("433", START, END)
        for key, value in {"COMMAND": "'433;'", "CENTER": "'500@10'",
                           "EPHEM_TYPE": "'VECTORS'", "REF_PLANE": "'FRAME'",
                           "REF_SYSTEM": "'ICRF'", "TIME_TYPE": "'TDB'",
                           "OUT_UNITS": "'KM-S'", "VEC_CORR": "'NONE'",
                           "VEC_TABLE": "'2'", "CSV_FORMAT": "'YES'"}.items():
            self.assertEqual(params[key], value)

    def test_parse(self):
        rows = parse_response(fixture(), "433", START, END)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["jd_tdb"], "2460676.5")
        self.assertEqual(rows[0]["x_km"], 150000000.0)
        self.assertEqual(rows[1]["vy_km_s"], 24.9)

    def test_wrong_metadata(self):
        for old, new in [("433 Test", "434 Test"), ("Sun (10)", "Earth (399)"),
                         ("BODY CENTER", "SURFACE SITE"), ("KM-S", "AU-D"),
                         ("GEOMETRIC cartesian states", "ASTROMETRIC cartesian states"),
                         ("ICRF", "Ecliptic of J2000.0"), ("JDTDB", "JDUT"),
                         ("VX, VY, VZ", "VX, VZ, VY")]:
            with self.subTest(old=old):
                p = fixture()
                p["result"] = p["result"].replace(old, new)
                with self.assertRaises(ValueError):
                    parse_response(p, "433", START, END)

    def test_bad_rows(self):
        for old, new in [("1.5E8", "NaN"), ("2460677.500000000", "2460676.500000000"),
                         ("2460677.500000000", "2460678.500000000"), ("1.5E8,", ""),
                         ("$$EOE", ""), ("2025-Jan-02", "2025-Jan-03")]:
            with self.subTest(old=old):
                p = fixture()
                p["result"] = p["result"].replace(old, new)
                with self.assertRaises(ValueError):
                    parse_response(p, "433", START, END)

    def test_api_error_and_version(self):
        for p in ({"error": "No matches found"}, {**fixture(), "signature": {"version": "2.0"}}):
            with self.assertRaises(ValueError):
                parse_response(p, "433", START, END)

    def test_bad_inputs_before_network(self):
        fetch = Mock()
        with tempfile.TemporaryDirectory() as tmp:
            for targets, start, end in [([], START, END), (["433", "433"], START, END),
                                        (["433;"], START, END), (["0433"], START, END),
                                        (["433"], END, START), (["433"], START, date(2025, 2, 1))]:
                with self.subTest(targets=targets, start=start, end=end):
                    with self.assertRaises(ValueError):
                        collect(targets, start, end, Path(tmp) / "data", fetch=fetch)
        fetch.assert_not_called()

    def test_dataset(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "data"
            manifest = collect(["99942", "433"], START, END, root,
                               fetch=lambda params: fixture(params["COMMAND"].strip("'").rstrip(";")))
            self.assertEqual(manifest["row_count"], 4)
            self.assertEqual(manifest["frame"], "ICRF")
            self.assertEqual(manifest["time_scale"], "TDB")
            self.assertEqual(manifest["csv_sha256"], digest(root / "states.csv"))
            for item in manifest["snapshots"]:
                self.assertEqual(item["sha256"], digest(root / item["path"]))
            with (root / "states.csv").open(newline="") as stream:
                self.assertEqual([r["target_number"] for r in csv.DictReader(stream)], ["433", "433", "99942", "99942"])
            self.assertEqual(json.loads((root / "manifest.json").read_text()), manifest)
            with self.assertRaises(ValueError):
                collect(["433"], START, END, root, fetch=Mock())

    def test_partial_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "data"
            fetch = Mock(side_effect=[fixture(), {"error": "Unavailable"}])
            with self.assertRaises(ValueError):
                collect(["433", "99942"], START, END, root, fetch=fetch)
            self.assertFalse((root / "manifest.json").exists())
            self.assertFalse((root / "states.csv").exists())
