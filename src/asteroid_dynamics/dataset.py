"""Build deterministic, object/time/horizon-disjoint orbital learning datasets."""
import argparse
import csv
import json
import math
import shutil
import tempfile
from contextlib import contextmanager
from datetime import date
from decimal import Decimal
from pathlib import Path

from .benchmark import PLANET_GM, SUN_GM, load_reference, relative_state
from .horizons import SOURCE, collect, julian_day, parameters, parse_response, validate_inputs
from .ingest import digest, json_write
from .propagation import propagate

SPLITS = ("train", "validation", "test")
COMPONENTS = ("x_km", "y_km", "z_km", "vx_km_s", "vy_km_s", "vz_km_s")
METADATA = ("target_number", "initial_jd_tdb", "final_jd_tdb")
FEATURES = ("horizon_days",) + tuple("asteroid_" + k for k in COMPONENTS) + tuple(
    "planet_" + planet + "_" + k for planet in PLANET_GM for k in COMPONENTS)
TEACHER = tuple("teacher_" + k for k in COMPONENTS)
REFERENCE = tuple("reference_" + k for k in COMPONENTS)
FIELDS = METADATA + FEATURES + TEACHER + REFERENCE
ROLES = {"metadata": list(METADATA), "features": list(FEATURES),
         "teacher": list(TEACHER), "reference": list(REFERENCE)}
UNITS = {"position": "km", "velocity": "km/s", "horizon": "days",
         "epoch": "JD TDB", "center": "Sun (10)", "frame": "ICRF",
         "correction": "geometric"}


def validate_config(config):
    if set(config) != {"schema_version", "steps_per_day", "start_stride_days", "splits"}:
        raise ValueError("Unexpected configuration fields")
    if type(config["schema_version"]) is not int or config["schema_version"] != 1:
        raise ValueError("Unsupported configuration version")
    for key in ("steps_per_day", "start_stride_days"):
        if type(config[key]) is not int or config[key] < 1:
            raise ValueError("Expected positive integer " + key)
    if set(config["splits"]) != set(SPLITS):
        raise ValueError("Expected train, validation and test")
    seen_targets, seen_horizons, previous_end = set(), set(), None
    for name in SPLITS:
        split = config["splits"][name]
        if set(split) != {"targets", "start", "end", "horizons_days"}:
            raise ValueError("Unexpected split fields")
        start, end = date.fromisoformat(split["start"]), date.fromisoformat(split["end"])
        targets, horizons = split["targets"], split["horizons_days"]
        if not isinstance(targets, list) or not targets:
            raise ValueError("Expected nonempty target list")
        for i in range(0, len(targets), 10):
            validate_inputs(targets[i:i+10], start, end)
        if len(set(targets)) != len(targets) or seen_targets.intersection(targets):
            raise ValueError("Overlapping asteroid IDs")
        if previous_end is not None and start <= previous_end:
            raise ValueError("Overlapping or unordered time windows")
        if not isinstance(horizons, list) or not horizons or any(
                type(h) is not int or h < 1 or h > (end-start).days for h in horizons):
            raise ValueError("Invalid forecast horizons")
        if len(set(horizons)) != len(horizons) or seen_horizons.intersection(horizons):
            raise ValueError("Overlapping forecast horizons")
        seen_targets.update(targets)
        seen_horizons.update(horizons)
        previous_end = end
    return config


@contextmanager
def staged_directory(output):
    output = Path(output)
    if output.exists():
        raise ValueError("Output directory must not exist")
    output.parent.mkdir(parents=True, exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix="." + output.name + "-", dir=output.parent))
    try:
        yield stage
        if output.exists():
            raise ValueError("Output directory appeared during generation")
        stage.rename(output)
    finally:
        if stage.exists():
            shutil.rmtree(stage)


def batches(targets):
    targets = sorted(targets, key=int)
    return [targets[i:i+10] for i in range(0, len(targets), 10)]


def acquire(config, output, collector=collect):
    """Acquire each reference window sequentially and publish only on success."""
    validate_config(config)
    with staged_directory(output) as stage:
        for name in SPLITS:
            split = config["splits"][name]
            start, end = date.fromisoformat(split["start"]), date.fromisoformat(split["end"])
            for index, batch in enumerate(batches(split["targets"])):
                collector(batch, start, end, stage/name/f"asteroids-{index:04d}")
            collector(list(PLANET_GM), start, end, stage/name/"planets",
                      kind="planetary_barycenter")
        json_write(stage/"config.json", config)


def checked_reference(root, kind, expected_targets, start, end):
    """Check normalized rows against the actual immutable raw source snapshots."""
    manifest, groups, epochs = load_reference(root, kind)
    expected_epochs = tuple(julian_day(start) + i for i in range((end-start).days+1))
    if (epochs != expected_epochs or set(groups) != set(expected_targets)
            or manifest.get("source") != SOURCE
            or manifest.get("start_tdb") != str(start) or manifest.get("end_tdb") != str(end)):
        raise ValueError("Unexpected source window or targets")
    snapshots = manifest["snapshots"]
    if len(snapshots) != len(expected_targets) or {s["target_number"] for s in snapshots} != set(expected_targets):
        raise ValueError("Unexpected snapshot coverage")
    for snapshot in snapshots:
        target = snapshot["target_number"]
        path = root/"raw"/f"{target}.json"
        if snapshot["path"] != f"raw/{target}.json" or digest(path) != snapshot["sha256"]:
            raise ValueError("Raw snapshot checksum mismatch")
        if snapshot["query"] != parameters(target, start, end, kind):
            raise ValueError("Unexpected snapshot query")
        payload = json.loads(path.read_text())
        if snapshot["api_version"] != payload["signature"]["version"]:
            raise ValueError("Snapshot API version mismatch")
        records = parse_response(payload, target, start, end, kind)
        states = [(Decimal(row["jd_tdb"]), tuple(row[k] for k in COMPONENTS[:3]),
                   tuple(row[k] for k in COMPONENTS[3:])) for row in records]
        if states != groups[target]:
            raise ValueError("Normalized states disagree with raw snapshots")
    return groups, {"manifest_sha256": digest(root/"manifest.json"),
                    "csv_sha256": manifest["csv_sha256"],
                    "raw_sha256": {s["target_number"]: s["sha256"] for s in snapshots}}


def start_indices(window_days, stride, horizons):
    # All requested horizons must fit for every selected initial state.
    return range(0, window_days-max(horizons)+1, stride)


def expected_keys(split, stride):
    start, end = date.fromisoformat(split["start"]), date.fromisoformat(split["end"])
    first = julian_day(start)
    return {(target, first+i, first+i+h, h)
            for target in split["targets"]
            for i in start_indices((end-start).days, stride, split["horizons_days"])
            for h in split["horizons_days"]}


def examples(groups, planets, split, stride, steps_per_day):
    """Yield rows in canonical order, with only initial states in feature columns."""
    horizons = sorted(split["horizons_days"])
    mu = (SUN_GM,) + tuple(PLANET_GM.values()) + (0,)
    for target in sorted(groups, key=int):
        states = groups[target]
        for i in start_indices(len(states)-1, stride, horizons):
            epoch, ap, av = states[i]
            pp = tuple(planets[k][i][1] for k in PLANET_GM)
            pv = tuple(planets[k][i][2] for k in PLANET_GM)
            p, v = ((0,0,0),) + pp + (ap,), ((0,0,0),) + pv + (av,)
            features = ap + av + tuple(q for rp,rv in zip(pp,pv) for q in rp+rv)
            previous = 0
            for horizon in horizons:
                p, v = propagate(p, v, mu, 86400/steps_per_day,
                                 (horizon-previous)*steps_per_day, "rk4")
                previous = horizon
                rp, rv = relative_state(p, v)
                final_epoch, target_p, target_v = states[i+horizon]
                yield (target, str(epoch), str(final_epoch), horizon, *features,
                       *rp, *rv, *target_p, *target_v)


def build(config, source, output):
    validate_config(config)
    source = Path(source)
    if json.loads((source/"config.json").read_text()) != config:
        raise ValueError("Frozen source configuration mismatch")
    with staged_directory(output) as stage:
        manifest = {"schema_version": 1, "config": config, "column_roles": ROLES,
                    "units": UNITS, "teacher_model": "Newtonian RK4 Sun + eight planetary barycenters",
                    "sun_gm_km3_s2": SUN_GM, "planetary_gm_km3_s2": PLANET_GM,
                    "step_seconds": 86400/config["steps_per_day"], "splits": {}}
        for name in SPLITS:
            split = config["splits"][name]
            start, end = date.fromisoformat(split["start"]), date.fromisoformat(split["end"])
            root = source/name
            planets, provenance = checked_reference(root/"planets", "planetary_barycenter",
                                                    PLANET_GM, start, end)
            sources = {"planets": provenance}
            path = stage/f"{name}.csv"
            counts = {str(h): {"rows": 0, "position_sum_km": 0., "velocity_sum_km_s": 0.,
                              "position_max_km": 0., "velocity_max_km_s": 0.}
                      for h in sorted(split["horizons_days"])}
            with path.open("w", newline="", encoding="utf-8") as stream:
                writer = csv.writer(stream, lineterminator="\n")
                writer.writerow(FIELDS)
                for index, batch in enumerate(batches(split["targets"])):
                    key = f"asteroids-{index:04d}"
                    groups, sources[key] = checked_reference(root/key, "asteroid", batch, start, end)
                    for row in examples(groups, planets, split, config["start_stride_days"],
                                        config["steps_per_day"]):
                        if not all(math.isfinite(q) for q in row[4:]):
                            raise ValueError("Nonfinite generated example")
                        pe, ve = math.dist(row[-12:-9], row[-6:-3]), math.dist(row[-9:-6], row[-3:])
                        if not math.isfinite(pe) or not math.isfinite(ve):
                            raise ValueError("Nonfinite discrepancy")
                        stats = counts[str(row[3])]
                        stats["rows"] += 1
                        stats["position_sum_km"] += pe
                        stats["velocity_sum_km_s"] += ve
                        stats["position_max_km"] = max(stats["position_max_km"], pe)
                        stats["velocity_max_km_s"] = max(stats["velocity_max_km_s"], ve)
                        writer.writerow(row)
            for stats in counts.values():
                stats["position_mean_km"] = stats.pop("position_sum_km")/stats["rows"]
                stats["velocity_mean_km_s"] = stats.pop("velocity_sum_km_s")/stats["rows"]
            manifest["splits"][name] = {"row_count": sum(s["rows"] for s in counts.values()),
                "csv_sha256": digest(path), "sources": sources, "by_horizon": counts}
        json_write(stage/"manifest.json", manifest)
        verify(stage)
    return manifest


def verify(directory):
    directory = Path(directory)
    manifest = json.loads((directory/"manifest.json").read_text())
    config = validate_config(manifest["config"])
    if (manifest["schema_version"] != 1 or manifest["column_roles"] != ROLES
            or manifest["units"] != UNITS or set(manifest["splits"]) != set(SPLITS)
            or manifest["sun_gm_km3_s2"] != SUN_GM or manifest["planetary_gm_km3_s2"] != PLANET_GM
            or manifest["step_seconds"] != 86400/config["steps_per_day"]):
        raise ValueError("Unexpected dataset metadata")
    for name in SPLITS:
        path = directory/f"{name}.csv"
        info = manifest["splits"][name]
        if digest(path) != info["csv_sha256"]:
            raise ValueError("Dataset CSV checksum mismatch")
        expected = expected_keys(config["splits"][name], config["start_stride_days"])
        if len(expected) != info["row_count"]:
            raise ValueError("Unexpected dataset row count")
        with path.open(newline="", encoding="utf-8") as stream:
            reader = csv.reader(stream)
            if tuple(next(reader)) != FIELDS:
                raise ValueError("Unexpected dataset columns")
            for row in reader:
                if len(row) != len(FIELDS) or not all(math.isfinite(float(q)) for q in row[4:]):
                    raise ValueError("Invalid dataset row")
                key = (row[0], Decimal(row[1]), Decimal(row[2]), int(row[3]))
                if key not in expected:
                    raise ValueError("Unexpected or duplicate example")
                expected.remove(key)
        if expected:
            raise ValueError("Missing examples")
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    acquire_parser = sub.add_parser("acquire")
    acquire_parser.add_argument("config", type=Path)
    acquire_parser.add_argument("--output", type=Path, required=True)
    build_parser = sub.add_parser("build")
    build_parser.add_argument("config", type=Path)
    build_parser.add_argument("--source", type=Path, required=True)
    build_parser.add_argument("--output", type=Path, required=True)
    verify_parser = sub.add_parser("verify")
    verify_parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    try:
        if args.command == "verify":
            result = verify(args.directory)
        else:
            config = json.loads(args.config.read_text())
            if args.command == "acquire":
                acquire(config, args.output)
                return
            result = build(config, args.source, args.output)
        print(json.dumps({name: result["splits"][name]["row_count"] for name in SPLITS},
                         sort_keys=True))
    except (ValueError, KeyError, TypeError, OSError, RuntimeError) as error:
        parser.exit(1, f"Dataset operation failed: {error}\n")


if __name__ == "__main__":
    main()
