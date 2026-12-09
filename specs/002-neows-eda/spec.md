# SPEC-002: Reproducible exploratory analysis

Status: implemented and validated (see validation.md). Issue #2.

## Goal
Produce a deterministic data-quality and descriptive-statistics report for a completed SPEC-001 dataset, before using it for any scientific model.

## Requirements
- FR-01: Require the version-1 manifest, verify CSV and snapshot SHA-256 digests, and validate row count.
- FR-02: Validate encounter identifiers, dates, epochs, Earth body, numeric fields, units and diameter bounds; report invalid records without silently dropping them.
- FR-03: Report coverage dates, number of encounters, unique asteroids, repeated encounters, missing optional values, duplicate keys and potentially hazardous flags.
- FR-04: Report min, max, median and quartiles for speed, miss distance, estimated diameters and absolute magnitude; distinguish missing from zero and document the quantile method.
- FR-05: Export machine-readable JSON and a human-readable Markdown report, including provenance and selection-bias limitations.
- FR-06: Verify behavior on synthetic fixtures and a representative multi-window NASA dataset.

## Acceptance criteria
- AC-01: Corrupt CSV or manifest mismatch fails before reporting scientific statistics.
- AC-02: Known fixture produces expected counts, missingness and quantiles.
- AC-03: Empty datasets are handled explicitly; malformed measurements are identified.
- AC-04: Repeated encounters for the same object are distinguished from duplicate encounter keys.
- AC-05: Reports identify units and distinguish encounter statistics from population statistics.
- AC-06: A multi-window real sample is analyzed; report limitations and observed data-quality issues.

## Non-goals
No impact probability estimation or predictions. No claim that NeoWs encounter samples represent the full asteroid population. No model training or orbital state reconstruction.
