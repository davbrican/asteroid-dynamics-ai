"""Compare Newtonian propagation with validated heliocentric Horizons states."""
import argparse
import csv
import json
import math
from decimal import Decimal
from pathlib import Path
from time import perf_counter

from .ingest import digest
from .propagation import propagate

# JPL DE440 GM, km^3/s^2: https://ssd.jpl.nasa.gov/astro_par.html
SUN_GM = 132712440041.279419
PLANET_GM = {
    "1": 22031.868551, "2": 324858.592000,
    "3": 398600.435507 + 4902.800118, "4": 42828.375816,
    "5": 126712764.100000, "6": 37940584.841800,
    "7": 5794556.400000, "8": 6836527.100580,
}


def load_reference(directory, kind):
    directory = Path(directory)
    manifest = json.loads((directory / "manifest.json").read_text())
    expected = {"center": "Sun (10)", "frame": "ICRF", "time_scale": "TDB",
                "correction": "geometric", "position_unit": "km",
                "velocity_unit": "km/s", "step_days": 1}
    if any(manifest.get(k) != v for k, v in expected.items()):
        raise ValueError("Incompatible reference metadata")
    if manifest.get("target_kind", "asteroid") != kind:
        raise ValueError("Incompatible target kind")
    path = directory / "states.csv"
    if digest(path) != manifest["csv_sha256"]:
        raise ValueError("Reference CSV checksum mismatch")
    groups = {}
    with path.open(newline="") as stream:
        for row in csv.DictReader(stream):
            epoch = Decimal(row["jd_tdb"])
            p = tuple(float(row[k]) for k in ("x_km", "y_km", "z_km"))
            v = tuple(float(row[k]) for k in ("vx_km_s", "vy_km_s", "vz_km_s"))
            if not epoch.is_finite() or not all(map(math.isfinite, p + v)):
                raise ValueError("Nonfinite reference state")
            groups.setdefault(row["target_number"], []).append((epoch, p, v))
    if sum(map(len, groups.values())) != manifest["row_count"]:
        raise ValueError("Reference row count mismatch")
    if not groups or set(groups) != set(manifest["targets"]):
        raise ValueError("Reference target mismatch")
    for rows in groups.values():
        rows.sort(key=lambda row: row[0])
        if len(rows) < 2 or any(b[0] - a[0] != 1 for a, b in zip(rows, rows[1:])):
            raise ValueError("Expected consecutive daily epochs")
    epochs = tuple(row[0] for row in next(iter(groups.values())))
    if any(tuple(row[0] for row in rows) != epochs for rows in groups.values()):
        raise ValueError("Mismatched target epochs")
    return manifest, groups, epochs


def relative_state(positions, velocities, target=-1, center=0):
    """Subtract the propagated center state, not just its initial position."""
    return (tuple(a-b for a,b in zip(positions[target], positions[center])),
            tuple(a-b for a,b in zip(velocities[target], velocities[center])))


def benchmark(directory, steps_per_day=96, planetary_directory=None):
    if type(steps_per_day) is not int or steps_per_day <= 0:
        raise ValueError("Expected positive steps per day")
    manifest, groups, epochs = load_reference(directory, "asteroid")
    planet_p, planet_v, planet_mu = (), (), ()
    planetary_hash = None
    if planetary_directory is not None:
        pm, planets, planet_epochs = load_reference(planetary_directory, "planetary_barycenter")
        if set(planets) != set(PLANET_GM) or epochs != planet_epochs:
            raise ValueError("Expected all eight planetary barycenters at matching epochs")
        # Only the initial planetary state is used for integration.
        planet_p = tuple(planets[k][0][1] for k in PLANET_GM)
        planet_v = tuple(planets[k][0][2] for k in PLANET_GM)
        planet_mu = tuple(PLANET_GM.values())
        planetary_hash = pm["csv_sha256"]

    results = []
    for target, rows in sorted(groups.items()):
        for method in ("rk4", "verlet"):
            _, initial_p, initial_v = rows[0]
            # Inertial frame translated and boosted to the initial Sun state.
            # The Sun subsequently moves; subtract its propagated state to
            # recover geometric heliocentric coordinates at each epoch.
            p = ((0,0,0),) + planet_p + (initial_p,)
            v = ((0,0,0),) + planet_v + (initial_v,)
            mu = (SUN_GM,) + planet_mu + (0,)
            elapsed = 0.0
            for epoch, reference_p, reference_v in rows[1:]:
                start = perf_counter()
                p, v = propagate(p, v, mu, 86400/steps_per_day,
                                 steps_per_day, method)
                elapsed += perf_counter() - start
                rp, rv = relative_state(p, v)
                results.append({"target": target, "method": method,
                                "jd_tdb": str(epoch),
                                "position_error_km": math.dist(rp, reference_p),
                                "velocity_error_km_s": math.dist(rv, reference_v),
                                "cumulative_runtime_s": elapsed})
    return {"reference_csv_sha256": manifest["csv_sha256"],
            "planetary_csv_sha256": planetary_hash,
            "sun_gm_km3_s2": SUN_GM,
            "planetary_gm_km3_s2": PLANET_GM if planetary_hash else {},
            "step_seconds": 86400/steps_per_day,
            "model": ("Newtonian Sun + eight planetary system barycenters"
                      if planetary_hash else "Newtonian Sun-only massless asteroid"),
            "results": results}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--steps-per-day", type=int, default=96)
    parser.add_argument("--planetary-directory", type=Path)
    args = parser.parse_args()
    print(json.dumps(benchmark(args.directory, args.steps_per_day,
                               args.planetary_directory), indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
