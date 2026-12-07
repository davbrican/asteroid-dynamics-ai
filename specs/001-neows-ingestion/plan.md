# Technical plan

Python 3.10+ standard library only. Keep the existing single-window CLI intact and implement a new ingestion CLI in asteroid_dynamics.ingest. Use urllib for HTTP, datetime for windows, JSON for sanitized snapshots, CSV for encounter rows and hashlib for integrity.

Output layout: request.json (schema version and requested dates), raw/YYYY-MM-DD_YYYY-MM-DD.json, raw/*.meta.json (retrieval time and digest), encounters.csv, manifest.json. The manifest is the completion marker. Use atomic file replacement for each output; resume only if request.json matches. No concurrency in v1. A failure during a window write can require re-fetching that window; a checksum mismatch fails closed.

Official source: https://api.nasa.gov/ (NeoWs feed). Retain the source endpoint without query credentials. Dates refer to the upstream encounter date; epoch is milliseconds. No orbit elements inferred from encounters.
