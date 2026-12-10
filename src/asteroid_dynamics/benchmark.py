"""Compare Newtonian two-body propagation against validated Horizons snapshots."""
import argparse
import csv
import json
import math
from decimal import Decimal
from pathlib import Path
from time import perf_counter

from .ingest import digest
from .propagation import propagate

SUN_GM = 132712440041.279419


def benchmark(directory, steps_per_day=96):
    if type(steps_per_day) is not int or steps_per_day <= 0:
        raise ValueError("Expected positive steps per day")
    directory = Path(directory)
    manifest = json.loads((directory / "manifest.json").read_text())
    expected = {"center": "Sun (10)", "frame": "ICRF", "time_scale": "TDB",
                "correction": "geometric", "position_unit": "km",
                "velocity_unit": "km/s", "step_days": 1}
    if any(manifest.get(k) != v for k, v in expected.items()):
        raise ValueError("Incompatible reference metadata")
    path = directory / "states.csv"
    if digest(path) != manifest["csv_sha256"]:
        raise ValueError("Reference CSV checksum mismatch")
    groups = {}
    with path.open(newline="") as stream:
        for row in csv.DictReader(stream):
            groups.setdefault(row["target_number"], []).append(row)
    if sum(map(len, groups.values())) != manifest["row_count"]:
        raise ValueError("Reference row count mismatch")
    if set(groups) != set(manifest["targets"]):
        raise ValueError("Reference target mismatch")

    def state(row):
        return (tuple(float(row[k]) for k in ("x_km", "y_km", "z_km")),
                tuple(float(row[k]) for k in ("vx_km_s", "vy_km_s", "vz_km_s")))

    results = []
    for target, rows in sorted(groups.items()):
        rows.sort(key=lambda row: Decimal(row["jd_tdb"]))
        if len(rows) < 2:
            raise ValueError("At least two epochs required")
        for method in ("rk4", "verlet"):
            initial_p, initial_v = state(rows[0])
            p, v = ((0,0,0), initial_p), ((0,0,0), initial_v)
            elapsed = 0.0
            for previous, current in zip(rows, rows[1:]):
                if Decimal(current["jd_tdb"]) - Decimal(previous["jd_tdb"]) != 1:
                    raise ValueError("Expected consecutive daily epochs")
                reference_p, reference_v = state(current)
                if not all(map(math.isfinite, reference_p + reference_v)):
                    raise ValueError("Nonfinite reference state")
                start = perf_counter()
                p, v = propagate(p, v, [SUN_GM, 0], 86400/steps_per_day,
                                 steps_per_day, method)
                elapsed += perf_counter() - start
                results.append({"target": target, "method": method,
                                "jd_tdb": current["jd_tdb"],
                                "position_error_km": math.dist(p[1], reference_p),
                                "velocity_error_km_s": math.dist(v[1], reference_v),
                                "cumulative_runtime_s": elapsed})
    return {"reference_csv_sha256": manifest["csv_sha256"],
            "sun_gm_km3_s2": SUN_GM, "step_seconds": 86400/steps_per_day,
            "model": "Newtonian Sun-only massless asteroid",
            "results": results}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--steps-per-day", type=int, default=96)
    args = parser.parse_args()
    print(json.dumps(benchmark(args.directory, args.steps_per_day), indent=2,
                     allow_nan=False))


if __name__ == "__main__":
    main()
