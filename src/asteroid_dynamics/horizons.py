"""Acquire auditable heliocentric Cartesian reference states from JPL Horizons."""

import argparse
import csv
import io
import json
import math
import re
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import urlopen

from .ingest import atomic_write, digest, json_write

SOURCE = "https://ssd.jpl.nasa.gov/api/horizons.api"
FIELDS = ("target_number", "jd_tdb", "x_km", "y_km", "z_km",
          "vx_km_s", "vy_km_s", "vz_km_s")
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


PLANET_TARGETS = tuple(str(i) for i in range(1, 9))


def validate_inputs(targets, start, end, kind="asteroid"):
    if not 1 <= len(targets) <= 10 or len(set(targets)) != len(targets):
        raise ValueError("Supply one to ten unique numbered minor planets.")
    if any(not isinstance(t, str) or not re.fullmatch(r"[1-9][0-9]{0,8}", t) for t in targets):
        raise ValueError("Targets must be canonical positive asteroid numbers.")
    if kind not in ("asteroid", "planetary_barycenter", "earth_center"):
        raise ValueError("Unknown target kind.")
    if kind == "planetary_barycenter" and any(t not in PLANET_TARGETS for t in targets):
        raise ValueError("Expected planetary barycenter IDs 1 through 8.")
    if kind == "earth_center" and targets != ["399"]:
        raise ValueError("Expected Earth center ID 399.")
    if start < date(1583, 1, 1) or not 1 <= (end - start).days <= 30:
        raise ValueError("Use Gregorian dates from 1583 and two to 31 inclusive days.")


def parameters(target, start, end, kind="asteroid"):
    validate_inputs([target], start, end, kind)
    settings = {
        "COMMAND": target + (";" if kind == "asteroid" else ""), "CENTER": "500@10",
        "MAKE_EPHEM": "YES", "OBJ_DATA": "NO",
        "EPHEM_TYPE": "VECTORS", "REF_PLANE": "FRAME",
        "REF_SYSTEM": "ICRF", "TIME_TYPE": "TDB",
        "OUT_UNITS": "KM-S", "VEC_CORR": "NONE",
        "VEC_TABLE": "2", "CSV_FORMAT": "YES",
        "VEC_LABELS": "YES", "VEC_DELTA_T": "NO",
        "START_TIME": str(start), "STOP_TIME": str(end), "STEP_SIZE": "1 d",
    }
    return {"format": "json", **{k: "'" + v + "'" for k, v in settings.items()}}


def fetch_response(params):
    try:
        with urlopen(SOURCE + "?" + urlencode(params), timeout=60) as response:
            return json.load(response)
    except (URLError, TimeoutError, ValueError):
        raise RuntimeError("Horizons request failed or returned invalid JSON.") from None


def julian_day(day):
    return Decimal(day.toordinal()) + Decimal("1721424.5")


def parse_response(payload, target, start, end, kind="asteroid"):
    validate_inputs([target], start, end, kind)
    if not isinstance(payload, dict) or payload.get("error"):
        raise ValueError("Horizons returned an API error.")
    version = payload.get("signature", {}).get("version")
    if version not in {"1.2", "1.3"}:
        raise ValueError(f"Unsupported Horizons API signature version: {version!r}.")
    result = payload.get("result")
    if not isinstance(result, str) or result.count("$$SOE") != 1 or result.count("$$EOE") != 1:
        raise ValueError("Missing or ambiguous Horizons ephemeris.")
    header, rest = result.split("$$SOE")
    block, _ = rest.split("$$EOE")

    def header_value(label):
        matches = re.findall(r"^\s*" + re.escape(label) + r"\s*:\s*([^\r\n]+)", header, flags=re.MULTILINE)
        if len(matches) != 1:
            raise ValueError("Missing or ambiguous header: " + label)
        return matches[0].strip()

    target_name = header_value("Target body name").split("{", 1)[0].strip()
    if kind == "earth_center":
        matches_target = re.search(r"^Earth\s+\(399\)$", target_name)
    elif kind == "planetary_barycenter":
        # Horizons treats Mercury and Venus centers as their barycenters.
        # https://ssd.jpl.nasa.gov/horizons/manual.html
        aliases = {"1": ("1", "199"), "2": ("2", "299")}.get(target, (target,))
        matches_target = any(re.search(r"\(" + re.escape(alias) + r"\)$", target_name)
                             for alias in aliases)
    else:
        matches_target = (re.match(r"^" + re.escape(target) + r"(?:\s|$)", target_name)
                          or re.search(r"\(" + re.escape(target) + r"\)$", target_name))
    if not matches_target:
        raise ValueError(f"Target number mismatch: requested {target}, got {target_name!r}.")
    if not re.match(r"^Sun \(10\)(?:\s|$)", header_value("Center body name")):
        raise ValueError("Expected Sun center.")
    if header_value("Center-site name") != "BODY CENTER":
        raise ValueError("Expected body-center site.")
    for label, accepted in (
        ("Output units", {"KM-S"}),
        ("Output type", {"GEOMETRIC cartesian states"}),
        ("Reference frame", {"ICRF", "ICRF/J2000.0"}),
    ):
        if header_value(label) not in accepted:
            raise ValueError("Unexpected " + label)

    def cells(line):
        parts = [part.strip() for part in next(csv.reader([line]))]
        if parts and parts[-1] == "":
            parts.pop()
        return parts

    headings = [cells(line) for line in header.splitlines() if line.strip().startswith("JDTDB,")]
    if headings != [["JDTDB", "Calendar Date (TDB)", "X", "Y", "Z", "VX", "VY", "VZ"]]:
        raise ValueError("Unexpected vector columns or time scale.")
    records = []
    for line in block.splitlines():
        if not line.strip():
            continue
        parts = cells(line)
        if len(parts) != 8:
            raise ValueError("Invalid vector row width.")
        day = start + timedelta(days=len(records))
        if day > end:
            raise ValueError("Too many epochs.")
        try:
            epoch = Decimal(parts[0])
            values = [float(value) for value in parts[2:]]
        except (ValueError, InvalidOperation):
            raise ValueError("Invalid state measurement.") from None
        if not epoch.is_finite() or epoch != julian_day(day):
            raise ValueError("Unexpected or duplicate Julian epoch.")
        calendar = f"A.D. {day.year:04d}-{MONTHS[day.month - 1]}-{day.day:02d} 00:00:00"
        if not re.fullmatch(re.escape(calendar) + r"(?:\.0+)?", parts[1]):
            raise ValueError("Calendar epoch does not match Julian epoch.")
        if not all(math.isfinite(value) for value in values):
            raise ValueError("Non-finite state component.")
        records.append(dict(zip(FIELDS, [target, str(julian_day(day)), *values])))
    if len(records) != (end - start).days + 1:
        raise ValueError("Missing expected daily epochs.")
    return records


def collect(targets, start, end, output, fetch=fetch_response, kind="asteroid"):
    targets = list(targets)
    validate_inputs(targets, start, end, kind)
    targets.sort(key=int)
    output = Path(output)
    if output.exists() and any(output.iterdir()):
        raise ValueError("Use a new empty output directory.")
    output.mkdir(parents=True, exist_ok=True)
    raw = output / "raw"
    raw.mkdir()
    records, snapshots = [], []
    for target in targets:
        params = parameters(target, start, end, kind)
        payload = fetch(params)
        retrieved = datetime.now(timezone.utc).isoformat()
        records.extend(parse_response(payload, target, start, end, kind))
        path = raw / f"{target}.json"
        json_write(path, payload)
        snapshots.append({"target_number": target, "path": f"raw/{target}.json",
                          "sha256": digest(path), "retrieved_at_utc": retrieved,
                          "query": params, "api_version": payload["signature"]["version"]})
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=FIELDS)
    writer.writeheader()
    writer.writerows(records)
    csv_path = output / "states.csv"
    atomic_write(csv_path, stream.getvalue().encode())
    manifest = {"schema_version": 1, "source": SOURCE, "targets": targets, "target_kind": kind,
                "start_tdb": str(start), "end_tdb": str(end), "step_days": 1,
                "center": "Sun (10)", "frame": "ICRF", "time_scale": "TDB",
                "correction": "geometric", "position_unit": "km", "velocity_unit": "km/s",
                "row_count": len(records), "csv_sha256": digest(csv_path),
                "snapshots": snapshots}
    json_write(output / "manifest.json", manifest)
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("start", type=date.fromisoformat)
    parser.add_argument("end", type=date.fromisoformat)
    parser.add_argument("--targets", nargs="+", required=True)
    parser.add_argument("--kind", choices=("asteroid", "planetary_barycenter", "earth_center"), default="asteroid")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        manifest = collect(args.targets, args.start, args.end, args.output, kind=args.kind)
    except (ValueError, KeyError, TypeError, OSError, RuntimeError) as error:
        parser.exit(1, f"Horizons acquisition failed: {error}\n")
    print(f"Saved {manifest['row_count']} heliocentric state vectors.")


if __name__ == "__main__":
    main()
