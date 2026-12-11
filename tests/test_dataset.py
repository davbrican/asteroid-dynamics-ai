import csv
import json
import math
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import Mock

from asteroid_dynamics.dataset import (acquire, build, verify, validate_config,
                                       FEATURES, FIELDS, TEACHER, REFERENCE, batches, examples)
from asteroid_dynamics.benchmark import load_reference
from asteroid_dynamics.horizons import collect, julian_day, MONTHS
from asteroid_dynamics.ingest import digest


def configuration():
    return {"schema_version": 1, "steps_per_day": 2, "start_stride_days": 2,
            "splits": {
                "train": {"targets": ["433"], "start": "2023-01-01", "end": "2023-01-06", "horizons_days": [1]},
                "validation": {"targets": ["887"], "start": "2024-01-01", "end": "2024-01-06", "horizons_days": [2]},
                "test": {"targets": ["1036"], "start": "2025-01-01", "end": "2025-01-06", "horizons_days": [3]}}}


def fake_fetch(params):
    command = params["COMMAND"].strip("'")
    asteroid = command.endswith(";")
    target = int(command.rstrip(";"))
    start = date.fromisoformat(params["START_TIME"].strip("'"))
    end = date.fromisoformat(params["STOP_TIME"].strip("'"))
    name = f"{target} Test" if asteroid else f"Planet Barycenter ({target})"
    radius = 2e8 if asteroid else (target+1)*1e8
    phase = 0.25 if asteroid else target*0.3
    rows = []
    for i in range((end-start).days+1):
        day = start + timedelta(days=i)
        angle = phase + i*0.003
        pos = (radius*math.cos(angle), radius*math.sin(angle), 1e7 if asteroid else 0)
        vel = (-radius*0.003/86400*math.sin(angle), radius*0.003/86400*math.cos(angle), 0)
        calendar = f"A.D. {day.year:04d}-{MONTHS[day.month-1]}-{day.day:02d} 00:00:00.0000"
        rows.append(", ".join([str(julian_day(day)), calendar, *map(str,pos+vel)]) + ",")
    return {"signature": {"version": "1.3", "source": "NASA/JPL Horizons API"},
            "result": f"Target body name: {name} {{source: DE441}}\n"
                      "Center body name: Sun (10)\nCenter-site name: BODY CENTER\n"
                      "Output units : KM-S\nOutput type : GEOMETRIC cartesian states\n"
                      "Reference frame : ICRF\nJDTDB, Calendar Date (TDB), X, Y, Z, VX, VY, VZ,\n"
                      "$$SOE\n" + "\n".join(rows) + "\n$$EOE\n"}


def fake_collect(targets, start, end, output, **kwargs):
    return collect(targets, start, end, output, fetch=fake_fetch, **kwargs)


class DatasetTests(unittest.TestCase):
    def test_leakage_rejected_before_acquisition(self):
        for key, value in (("targets", ["433"]), ("start", "2023-01-06"),
                           ("horizons_days", [1]), ("horizons_days", [True])):
            config = configuration()
            config["splits"]["validation"][key] = value
            collector = Mock()
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                acquire(config, "unused", collector)
            collector.assert_not_called()

    def test_batching(self):
        self.assertEqual(list(map(len, batches([str(i) for i in range(11, 34)]))), [10,10,3])
        self.assertEqual(batches(["20","3","10"]), [["3","10","20"]])

    def test_build_replay_schema_and_labels(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config = configuration()
            acquire(config, root/"source", fake_collect)
            report = build(config, root/"source", root/"first")
            build(config, root/"source", root/"second")
            self.assertEqual(report, verify(root/"first"))
            self.assertEqual(len(FEATURES), 55)
            self.assertEqual(set(FEATURES).intersection(TEACHER+REFERENCE), set())
            for name, count in (("train",3),("validation",2),("test",2)):
                self.assertEqual(report["splits"][name]["row_count"], count)
                p = root/"first"/f"{name}.csv"
                self.assertEqual(p.read_bytes(), (root/"second"/p.name).read_bytes())
                with p.open(newline="") as stream:
                    row = next(csv.DictReader(stream))
                self.assertEqual(tuple(row), FIELDS)
                self.assertNotEqual(row["teacher_x_km"], row["reference_x_km"])
                self.assertEqual(float(row["asteroid_x_km"]), 2e8*math.cos(0.25))
                self.assertEqual(float(row["planet_1_x_km"]), 2e8*math.cos(0.3))
            self.assertEqual((root/"first"/"manifest.json").read_bytes(),
                             (root/"second"/"manifest.json").read_bytes())

    def test_corruption_and_atomic_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config = configuration()
            acquire(config, root/"source", fake_collect)
            build(config, root/"source", root/"data")
            path = root/"data"/"test.csv"
            with path.open("a") as stream:
                stream.write("corrupt")
            with self.assertRaisesRegex(ValueError, "checksum"):
                verify(root/"data")
            raw = root/"source"/"test"/"planets"/"raw"/"1.json"
            with raw.open("a") as stream:
                stream.write(" ")
            with self.assertRaisesRegex(ValueError, "checksum"):
                build(config, root/"source", root/"failed")
            self.assertFalse((root/"failed").exists())

    def test_duplicate_even_with_recomputed_hash(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config = configuration()
            acquire(config, root/"source", fake_collect)
            build(config, root/"source", root/"data")
            path = root/"data"/"train.csv"
            lines = path.read_text().splitlines()
            lines[2] = lines[1]
            path.write_text("\n".join(lines)+"\n")
            mp = root/"data"/"manifest.json"
            manifest = json.loads(mp.read_text())
            manifest["splits"]["train"]["csv_sha256"] = digest(path)
            mp.write_text(json.dumps(manifest))
            with self.assertRaisesRegex(ValueError, "duplicate"):
                verify(root/"data")

    def test_future_states_do_not_enter_features_or_teacher(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config = configuration()
            acquire(config, root/"source", fake_collect)
            _, groups, _ = load_reference(root/"source/train/asteroids-0000", "asteroid")
            _, planets, _ = load_reference(root/"source/train/planets", "planetary_barycenter")
            split = config["splits"]["train"]
            original = list(examples(groups, planets, split, 99, 2))
            epoch, _, _ = groups["433"][1]
            groups["433"][1] = (epoch, (7.,8.,9.), (1.,2.,3.))
            for rows in planets.values():
                for i in range(1, len(rows)):
                    rows[i] = (rows[i][0], (7.,8.,9.), (1.,2.,3.))
            changed = list(examples(groups, planets, split, 99, 2))
            self.assertEqual(len(original), 1)
            self.assertEqual(original[0][:-6], changed[0][:-6])
            self.assertNotEqual(original[0][-6:], changed[0][-6:])

    def test_normalized_csv_must_match_raw_even_after_rehash(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config = configuration()
            acquire(config, root/"source", fake_collect)
            batch = root/"source/train/asteroids-0000"
            path = batch/"states.csv"
            with path.open(newline="") as stream:
                rows = list(csv.reader(stream))
            rows[1][2] = "123456789"
            with path.open("w", newline="") as stream:
                csv.writer(stream).writerows(rows)
            mp = batch/"manifest.json"
            manifest = json.loads(mp.read_text())
            manifest["csv_sha256"] = digest(path)
            mp.write_text(json.dumps(manifest))
            with self.assertRaisesRegex(ValueError, "disagree"):
                build(config, root/"source", root/"failed")
            self.assertFalse((root/"failed").exists())
