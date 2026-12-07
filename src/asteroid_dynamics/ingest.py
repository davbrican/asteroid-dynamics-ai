"""Collect and normalize auditable NeoWs encounter snapshots."""

import argparse
import csv
import hashlib
import io
import json
import math
import os
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError

from .neows import fetch_feed

SOURCE = "https://api.nasa.gov/neo/rest/v1/feed"
FIELDS = (
    "asteroid_id", "name", "approach_date", "epoch_ms", "orbiting_body",
    "velocity_km_s", "miss_distance_km", "diameter_min_m",
    "diameter_max_m", "absolute_magnitude_h", "potentially_hazardous",
)


def windows(start, end):
    if start > end:
        raise ValueError("Start date must not follow end date.")
    while start <= end:
        stop = start + timedelta(days=min(6, (end - start).days))
        yield start, stop
        if stop == end:
            break
        start = stop + timedelta(days=1)


def request_window(start, end, key, fetch=fetch_feed, sleep=time.sleep):
    for attempt in range(3):
        try:
            return fetch(start, end, key)
        except HTTPError as error:
            status = error.code
            if (status != 429 and not 500 <= status < 600) or attempt == 2:
                raise RuntimeError(f"NeoWs HTTP failure: {status}") from None
        except (URLError, TimeoutError, ConnectionError):
            if attempt == 2:
                raise RuntimeError("NeoWs network failure.") from None
        except (ValueError, TypeError):
            raise RuntimeError("NeoWs returned invalid JSON.") from None
        sleep(2 ** attempt)


def sanitize(value, key):
    if isinstance(value, dict):
        return {k: sanitize(v, key) for k, v in value.items()
                if k not in ("links", "api_key")}
    if isinstance(value, list):
        return [sanitize(v, key) for v in value]
    if isinstance(value, str) and key:
        return value.replace(key, "[REDACTED]")
    return value


def atomic_write(path, data):
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_bytes(data)
    temporary.replace(path)


def json_write(path, obj):
    atomic_write(path, (json.dumps(obj, indent=2, sort_keys=True,
                                  allow_nan=False) + "\n").encode())


def read_json(path):
    return json.loads(path.read_bytes())


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def number(value, optional=False):
    if value is None and optional:
        return None
    if isinstance(value, bool):
        raise ValueError("Boolean is not a numeric measurement.")
    result = float(value)
    if not math.isfinite(result):
        raise ValueError("Non-finite measurement.")
    return result


def encounter_rows(payload, start, end):
    groups = payload["near_earth_objects"]
    if not isinstance(groups, dict):
        raise ValueError("Invalid NeoWs encounter groups.")
    for objects in groups.values():
        for obj in objects:
            diameter = (obj.get("estimated_diameter") or {}).get("meters") or {}
            for event in obj["close_approach_data"]:
                if event["orbiting_body"] != "Earth":
                    continue
                day = date.fromisoformat(event["close_approach_date"])
                if not start <= day <= end:
                    continue
                asteroid_id = obj["id"]
                if not isinstance(asteroid_id, str) or not asteroid_id:
                    raise ValueError("Invalid asteroid ID.")
                epoch = event["epoch_date_close_approach"]
                if type(epoch) is not int:
                    raise ValueError("Invalid encounter epoch.")
                speed = number(event["relative_velocity"]["kilometers_per_second"])
                distance = number(event["miss_distance"]["kilometers"])
                if speed < 0 or distance < 0:
                    raise ValueError("Negative speed or distance.")
                hazard = obj["is_potentially_hazardous_asteroid"]
                if type(hazard) is not bool:
                    raise ValueError("Invalid hazard flag.")
                yield {
                    "asteroid_id": asteroid_id, "name": obj["name"],
                    "approach_date": day.isoformat(), "epoch_ms": epoch,
                    "orbiting_body": "Earth", "velocity_km_s": speed,
                    "miss_distance_km": distance,
                    "diameter_min_m": number(diameter.get("estimated_diameter_min"), True),
                    "diameter_max_m": number(diameter.get("estimated_diameter_max"), True),
                    "absolute_magnitude_h": number(obj.get("absolute_magnitude_h"), True),
                    "potentially_hazardous": hazard,
                }


def collect(start, end, output, key="DEMO_KEY", resume=False,
            fetch=fetch_feed, sleep=time.sleep):
    ranges = list(windows(start, end))
    output = Path(output)
    request = {"schema_version": 1, "start": start.isoformat(),
               "end": end.isoformat(), "source": SOURCE}
    request_path = output / "request.json"
    if output.exists() and any(output.iterdir()):
        if not resume or not request_path.exists() or read_json(request_path) != request:
            raise ValueError("Output directory is not an identical resumable dataset.")
    else:
        output.mkdir(parents=True, exist_ok=True)
        json_write(request_path, request)
    raw = output / "raw"
    raw.mkdir(exist_ok=True)
    (output / "manifest.json").unlink(missing_ok=True)
    records, snapshots = {}, []
    for first, last in ranges:
        stem = f"{first}_{last}"
        path = raw / f"{stem}.json"
        meta_path = raw / f"{stem}.meta.json"
        if path.exists() and meta_path.exists():
            meta = read_json(meta_path)
            if (meta["sha256"] != digest(path) or meta["start"] != str(first)
                    or meta["end"] != str(last) or meta["path"] != f"raw/{path.name}"):
                raise ValueError("Snapshot integrity check failed.")
            payload = read_json(path)
        else:
            payload = sanitize(request_window(first, last, key, fetch, sleep), key)
            # Validate before saving so a broken response is not a reusable window.
            list(encounter_rows(payload, first, last))
            json_write(path, payload)
            meta = {"start": str(first), "end": str(last), "path": f"raw/{path.name}",
                    "sha256": digest(path), "retrieved_at": datetime.now(timezone.utc).isoformat()}
            json_write(meta_path, meta)
        snapshots.append(meta)
        for row in encounter_rows(payload, first, last):
            identity = (row["asteroid_id"], row["epoch_ms"], row["orbiting_body"])
            if identity in records and records[identity] != row:
                raise ValueError("Conflicting duplicate encounter.")
            records[identity] = row
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=FIELDS)
    writer.writeheader()
    writer.writerows(sorted(records.values(), key=lambda row: (row["epoch_ms"], row["asteroid_id"])))
    csv_path = output / "encounters.csv"
    atomic_write(csv_path, buffer.getvalue().encode())
    manifest = {**request, "snapshots": snapshots, "row_count": len(records),
                "csv_sha256": digest(csv_path)}
    json_write(output / "manifest.json", manifest)
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("start", type=date.fromisoformat)
    parser.add_argument("end", type=date.fromisoformat)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    try:
        manifest = collect(args.start, args.end, args.output,
                           os.environ.get("NASA_API_KEY", "DEMO_KEY"), args.resume)
    except (ValueError, TypeError, KeyError, OSError, RuntimeError) as error:
        parser.exit(1, f"Ingestion failed: {type(error).__name__}. Check dates, schema, output and network.\n")
    print(f"Saved {manifest['row_count']} Earth encounters.")


if __name__ == "__main__":
    main()
