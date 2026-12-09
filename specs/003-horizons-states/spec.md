# SPEC-003: Reference Cartesian trajectories

Status: implemented and validated (see validation.md). Issue #3.

## Goal
Acquire auditable reference state vectors for known asteroids to initialize and assess orbital propagation.

## Requirements
- FR-01: Query the public JPL Horizons JSON API sequentially for explicit numbered minor planets, over inclusive daily epochs, bounded to two through 31 inclusive Gregorian days (from 1583) and 10 targets per run. Reject invalid or duplicate targets and dates before network access.
- FR-02: Request geometric heliocentric Cartesian states (Sun center 500@10, ICRF frame axes, KM-S, TDB, VEC_TABLE=2, CSV). Use a semicolon to disambiguate minor planets. Validate the returned target number, center, frame, units, correction, time scale and column layout; reject API errors and API signature versions other than 1.2 and 1.3.
- FR-03: Parse each epoch and six finite state components; require exact ordered daily Julian epochs matching the requested TDB calendar dates. Never equate TDB to UTC.
- FR-04: Save raw JSON, retrieval UTC, query parameters, SHA-256 and normalized state CSV; publish manifest last. Reject nonempty output directories. No credentials or raw bulk files in Git.
- FR-05: Test deterministically offline; run bounded live acquisition for Eros (433), Apophis (99942), Bennu (101955), 2025-01-01 to 2025-01-08. Selection is a convenience sample of well-studied NEAs, not a population sample.
- FR-06: Distinguish Horizons computed reference ephemerides from measured observations and document orbit solution limitations.

## Acceptance criteria
- AC-01: Requests use explicit target, center, frame, time and units; invalid input never reaches network.
- AC-02: Valid fixture returns exact daily six-component states; wrong target, units, frame, time, correction, nonfinite states and incomplete epochs fail.
- AC-03: Multi-target collection is deterministic in row order, records hashes and preserves raw provenance; partial failure never publishes a manifest.
- AC-04: Offline CI passes on Python 3.10/3.12.
- AC-05: Live sample yields 24 states, three targets and eight epochs; provenance verified and results documented.

## Non-goals
No orbit fitting, impact risk, uncertainty propagation or learned model. No implicit conversion between NeoWs UTC encounter times and Horizons TDB state epochs.
