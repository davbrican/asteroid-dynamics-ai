"""Download a single NASA NeoWs close-approach feed window."""

import argparse
import json
import os
from datetime import date
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen


def fetch_feed(start: date, end: date, api_key: str) -> dict:
    if not 0 <= (end - start).days <= 6:
        raise ValueError("Choose a window of one to seven calendar days.")
    query = urlencode({"start_date": start.isoformat(), "end_date": end.isoformat(), "api_key": api_key})
    with urlopen(f"https://api.nasa.gov/neo/rest/v1/feed?{query}", timeout=30) as response:
        return json.load(response)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("start", type=date.fromisoformat)
    parser.add_argument("end", type=date.fromisoformat)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    payload = fetch_feed(args.start, args.end, os.environ.get("NASA_API_KEY", "DEMO_KEY"))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(f"Saved {payload.get('element_count', 'unknown')} entries to {args.output}")


if __name__ == "__main__":
    main()
