# SPEC-001: Reproducible NeoWs ingestion

Status: acceptance smoke and offline CI passed; awaiting final integration. Issue #1.

## Goal
As a researcher, I can collect dated public NeoWs encounter data and produce a repeatable, auditable dataset for exploratory analysis.

## Functional requirements
- FR-01: Accept inclusive ISO dates and split the range into consecutive non-overlapping windows of at most seven calendar days.
- FR-02: Request NASA NeoWs using an environment-provided key (DEMO_KEY fallback). Retry transient network failures, HTTP 429 and 5xx up to three attempts with bounded exponential delay. Never expose the key in errors or stored provenance.
- FR-03: Save a sanitized raw response for each window (remove API links that may contain credentials), with retrieval timestamp, date bounds and SHA-256 digest in a manifest. Publish the manifest only after all windows succeed.
- FR-04: Export one CSV row per Earth encounter within the requested range, deduplicated by asteroid ID, encounter epoch and body. Preserve km, km/s and meters explicitly; missing optional diameters and magnitude remain empty. Reject malformed required fields.
- FR-05: Reuse saved complete windows on explicit --resume; verify their checksum. Reject nonempty output directories unless resuming. Do not overwrite or mix unrelated datasets.
- FR-06: Support deterministic offline tests with simulated responses.

## Acceptance criteria
- AC-01: A 15-day interval yields windows of 7, 7 and 1 day without gaps.
- AC-02: Reversed dates fail before network calls; transient errors retry and permanent failures do not.
- AC-03: Fixture containing duplicate and non-Earth encounters exports only unique in-range Earth encounters.
- AC-04: Manifest hashes match raw files; API credentials never appear in output files.
- AC-05: Resume reuses completed windows and rejects corrupt or mismatched snapshots.
- AC-06: A live sample is fetched and inspected before issue #1 closes.

## Non-goals
No orbital prediction, impact probability, discovery of new asteroids, frontend or ML training yet. NeoWs encounter data are catalog-derived predictions, not independent observations. A historical date query is not a historical snapshot of what was known at that time.

## Evidence
Offline CI: run 47939923464 (Python 3.10/3.12). Live smoke: run 47940206524 (one historical day, one Earth encounter, digest checks passed). This is a bounded integration test, not validation of a bulk scientific dataset.
