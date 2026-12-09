"""Audit and summarize a completed SPEC-001 dataset without modifying it."""

import argparse
import csv
import json
import math
import statistics
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from .ingest import FIELDS, SOURCE, atomic_write, digest, json_write, windows

UNITS = {"velocity_km_s": "km/s", "miss_distance_km": "km",
         "diameter_min_m": "m", "diameter_max_m": "m",
         "absolute_magnitude_h": "mag"}
OPTIONAL = ("diameter_min_m", "diameter_max_m", "absolute_magnitude_h")
LIMITATIONS = [
    "Statistics are encounter-weighted, not estimates of the asteroid population.",
    "Catalog coverage, discovery selection and the Earth encounter/date filter introduce bias.",
    "Historical encounter dates do not represent historical catalog snapshots.",
    "Diameter estimates depend on assumptions; hazard flags are not impact probabilities.",
    "Hashes check consistency, not authenticity or independent scientific accuracy.",
]


def verify(root):
    root = Path(root).resolve()
    manifest = json.loads((root / "manifest.json").read_text())
    if type(manifest["schema_version"]) is not int or manifest["schema_version"] != 1 or manifest["source"] != SOURCE:
        raise ValueError("Unsupported manifest schema or source.")
    if type(manifest["row_count"]) is not int or manifest["row_count"] < 0:
        raise ValueError("Invalid manifest row count.")
    start, end = date.fromisoformat(manifest["start"]), date.fromisoformat(manifest["end"])
    expected = list(windows(start, end))
    snapshots = manifest["snapshots"]
    if len(snapshots) != len(expected):
        raise ValueError("Manifest window coverage mismatch.")
    for snapshot, (first, last) in zip(snapshots, expected):
        path = f"raw/{first}_{last}.json"
        if (snapshot["path"], snapshot["start"], snapshot["end"]) != (path, str(first), str(last)):
            raise ValueError("Manifest window or path mismatch.")
        target = root / path
        if not target.resolve().is_relative_to(root):
            raise ValueError("Snapshot path escapes dataset.")
        if digest(target) != snapshot["sha256"]:
            raise ValueError("Snapshot checksum mismatch.")
        retrieved = datetime.fromisoformat(snapshot["retrieved_at"])
        if retrieved.utcoffset() != timedelta(0):
            raise ValueError("Retrieval timestamp must be UTC.")
    csv_path = root / "encounters.csv"
    if not csv_path.resolve().is_relative_to(root):
        raise ValueError("CSV path escapes dataset.")
    if digest(csv_path) != manifest["csv_sha256"]:
        raise ValueError("CSV checksum mismatch.")
    with csv_path.open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream)
        if tuple(reader.fieldnames or ()) != FIELDS:
            raise ValueError("CSV schema or units mismatch.")
        rows = list(reader)
    if len(rows) != manifest["row_count"]:
        raise ValueError("Manifest row count mismatch.")
    return manifest, rows, start, end


def validate(row, start, end):
    if None in row or any(value is None for value in row.values()):
        raise ValueError("Incorrect number of CSV fields.")
    if not row["asteroid_id"].strip() or not row["name"].strip():
        raise ValueError("Missing identifier or name.")
    day = date.fromisoformat(row["approach_date"])
    if str(day) != row["approach_date"] or not start <= day <= end:
        raise ValueError("Encounter date outside coverage or noncanonical.")
    epoch = int(row["epoch_ms"])
    if (datetime(1970, 1, 1, tzinfo=timezone.utc) + timedelta(milliseconds=epoch)).date() != day:
        raise ValueError("Epoch/date mismatch.")
    if row["orbiting_body"] != "Earth":
        raise ValueError("Unexpected orbiting body.")
    if row["potentially_hazardous"] not in ("True", "False"):
        raise ValueError("Invalid hazard flag.")
    values = {}
    for field in UNITS:
        if row[field] == "" and field in OPTIONAL:
            values[field] = None
            continue
        try:
            value = float(row[field])
        except ValueError:
            raise ValueError(f"Invalid numeric value: {field}") from None
        if not math.isfinite(value) or (field != "absolute_magnitude_h" and value < 0):
            raise ValueError(f"Invalid measurement: {field}")
        values[field] = value
    low, high = values["diameter_min_m"], values["diameter_max_m"]
    if low is not None and high is not None and low > high:
        raise ValueError("Inverted diameter bounds.")
    return (row["asteroid_id"], epoch, row["orbiting_body"]), values


def summarize(values):
    result = dict.fromkeys(("min", "q1", "median", "q3", "max"))
    result["n"] = len(values)
    if values:
        q1, _, q3 = statistics.quantiles(values, n=4, method="inclusive") if len(values) > 1 else [values[0]] * 3
        result.update(min=min(values), q1=q1, median=statistics.median(values),
                      q3=q3, max=max(values))
    return result


def histogram(values):
    if not values:
        return []
    lo, hi = min(values), max(values)
    if lo == hi:
        return [{"low": lo, "high": hi, "count": len(values)}]
    width = (hi - lo) / 10
    counts = [0] * 10
    for value in values:
        counts[min(9, int((value - lo) / width))] += 1
    return [{"low": lo + i * width, "high": hi if i == 9 else lo + (i + 1) * width,
             "count": count} for i, count in enumerate(counts)]


def analyze(root):
    manifest, rows, start, end = verify(root)
    keys, objects, hazardous = Counter(), Counter(), set()
    flagged = 0
    invalid, duplicates = [], []
    missing = Counter({field: 0 for field in OPTIONAL})
    values = {field: [] for field in UNITS}
    for line, row in enumerate(rows, start=2):
        try:
            key, measurements = validate(row, start, end)
        except (ValueError, TypeError, OverflowError) as error:
            invalid.append({"line": line, "reason": str(error)})
            continue
        keys[key] += 1
        if keys[key] > 1:
            duplicates.append(line)
            continue
        objects[key[0]] += 1
        if row["potentially_hazardous"] == "True":
            flagged += 1
            hazardous.add(key[0])
        for field, value in measurements.items():
            if value is None:
                missing[field] += 1
            else:
                values[field].append(value)
    status = "invalid" if invalid or duplicates else ("valid" if rows else "empty")
    return {
        "status": status,
        "provenance": manifest,
        "manifest_sha256": digest(Path(root) / "manifest.json"),
        "units": UNITS,
        "quantile_method": "inclusive linear interpolation; singleton repeats its value; empty is null",
        "counts": {"encounters": len(rows), "valid_unique_encounters": len(keys),
                   "unique_asteroids": len(objects), "repeated_encounters": len(keys) - len(objects),
                   "asteroids_with_repeated_encounters": sum(n > 1 for n in objects.values()),
                   "duplicate_keys": len(duplicates), "invalid_records": len(invalid),
                   "hazardous_encounters": flagged, "hazardous_asteroids": len(hazardous)},
        "missing": dict(missing),
        "invalid_records": invalid, "duplicate_lines": duplicates,
        "statistics": None if status == "invalid" else {field: summarize(v) for field, v in values.items()},
        "speed_histogram": [] if status == "invalid" else histogram(values["velocity_km_s"]),
        "limitations": LIMITATIONS,
    }


def markdown(report):
    provenance = report["provenance"]
    lines = ["# NeoWs exploratory analysis", "", f"Status: **{report['status']}**", "",
             f"Requested coverage: {provenance['start']} through {provenance['end']}.",
             f"Source: {provenance['source']}", f"Verified windows: {len(provenance['snapshots'])}",
             f"Manifest SHA-256: `{report['manifest_sha256']}`", "",
             "## Counts (quality audit; valid unique rows for object-level counts)", ""]
    lines += [f"- {key.replace('_', ' ')}: {value}" for key, value in report["counts"].items()]
    lines += ["", "## Missing optional measurements (valid unique encounters)", ""]
    lines += [f"- {field}: {count}" for field, count in report["missing"].items()]
    lines += ["", "## Encounter-weighted statistics", "", report["quantile_method"], ""]
    if report["statistics"] is None:
        lines += ["Statistics withheld because the dataset contains invalid or duplicate records.", ""]
    else:
        lines += ["| Field | Unit | N | Min | Q1 | Median | Q3 | Max |",
                  "| --- | --- | --- | --- | --- | --- | --- | --- |"]
        for field, stats in report["statistics"].items():
            cells = [str(stats[k]) if stats[k] is not None else "NA" for k in ("n", "min", "q1", "median", "q3", "max")]
            lines.append("| " + " | ".join([field, UNITS[field], *cells]) + " |")
    lines += ["", "## Quality issues", ""]
    lines += [f"- CSV line {item['line']}: {item['reason']}" for item in report["invalid_records"]]
    lines += [f"- Duplicate encounter at CSV line {line}" for line in report["duplicate_lines"]]
    if not report["invalid_records"] and not report["duplicate_lines"]:
        lines += ["No invalid or duplicate records detected by the implemented checks."]
    lines += ["", "## Limitations", ""] + [f"- {item}" for item in report["limitations"]]
    return "\n".join(lines) + "\n"


def svg_histogram(bins):
    peak = max((b["count"] for b in bins), default=1)
    parts = ['<svg xmlns="http://www.w3.org/2000/svg" width="640" height="280" viewBox="0 0 640 280">',
             '<rect width="640" height="280" fill="white"/>',
             '<text x="320" y="24" text-anchor="middle" font-size="16">Encounter speed (km/s)</text>',
             '<path d="M50 40 V220 H610" fill="none" stroke="black"/>']
    if bins:
        for i, b in enumerate(bins):
            width = 560 / len(bins)
            height = 170 * b["count"] / max(peak, 1)
            parts.append(f'<rect x="{50+i*width}" y="{220-height}" width="{width-2}" height="{height}" fill="#527eae"/>')
        for x, value in ((50, bins[0]["low"]), (610, bins[-1]["high"])):
            parts.append(f'<text x="{x}" y="240" text-anchor="middle" font-size="12">{value:.3g}</text>')
        parts.append(f'<text x="45" y="50" text-anchor="end" font-size="12">{peak}</text>')
    else:
        parts.append('<text x="320" y="130" text-anchor="middle">No reportable measurements</text>')
    parts.append("</svg>")
    return "".join(parts)


def write_reports(root, out, report):
    root, out = Path(root).resolve(), Path(out).resolve()
    if out.is_relative_to(root) or root.is_relative_to(out):
        raise ValueError("Reports must be in a separate directory.")
    out.mkdir(parents=True, exist_ok=True)
    for name in ("report.json", "report.md", "speed_histogram.svg"):
        if (out / name).is_symlink() or (out / (name + ".tmp")).is_symlink():
            raise ValueError("Report paths must not be symbolic links.")
    atomic_write(out / "report.md", markdown(report).encode())
    atomic_write(out / "speed_histogram.svg", svg_histogram(report["speed_histogram"]).encode())
    json_write(out / "report.json", report)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    try:
        report = analyze(args.dataset)
        write_reports(args.dataset, args.output, report)
    except (ValueError, TypeError, KeyError, OSError, OverflowError) as error:
        parser.exit(1, f"Dataset verification failed: {error}\n")
    print(markdown(report))
    return 2 if report["status"] == "invalid" else 0


if __name__ == "__main__":
    raise SystemExit(main())
