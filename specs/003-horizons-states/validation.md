# SPEC-003 validation report

## Evidence

- [First live run 48287612861](https://github.com/davbrican/asteroid-dynamics-ai/actions/runs/48287612861) failed closed because the live API signature differed from the documentation version.
- [Corrected implementation f7fd6de](https://github.com/davbrican/asteroid-dynamics-ai/commit/f7fd6de1535249b1c841ff196f310d1d8d4a0027) allows documented signatures 1.2 and 1.3 while retaining strict response metadata and epoch checks. Actual returned signature: 1.2 for all three targets.
- [Offline CI run 48287712680](https://github.com/davbrican/asteroid-dynamics-ai/actions/runs/48287712680): 24 tests passed in both Python 3.10 and 3.12.
- [Live run 48287712714](https://github.com/davbrican/asteroid-dynamics-ai/actions/runs/48287712714): success; 24 state vectors, eight daily TDB epochs for each of three targets. Retrieved 2026-12-09 UTC; requested TDB dates 2025-01-01 through 2025-01-08. All CSV and snapshot checksums verified.
- Manifest SHA-256: acb3cbafbc4602feda8fb55525dcfd25acee2a56a1044c585a36c58dac18fcf3
- CSV SHA-256: bddf7b19e8c878064735ce046dd3432998980a908bdc6307348974de4f9f231d

## Observed results

Heliocentric geometric Cartesian states, ICRF axes, TDB Julian day epochs 2460676.5 to 2460683.5, positions in km and velocities in km/s. The ranges below are norms of the returned vectors, not component extrema.

| Target | Epochs | Min radius (km) | Max radius (km) | Min speed (km/s) | Max speed (km/s) |
| --- | ---: | ---: | ---: | ---: | ---: |
| 433 Eros | 8 | 254118841.91 | 255965819.09 | 20.7020 | 20.8833 |
| 99942 Apophis | 8 | 120350687.12 | 123563752.41 | 34.4428 | 35.2655 |
| 101955 Bennu | 8 | 134119128.43 | 134414323.13 | 34.4501 | 34.5132 |

Raw snapshots, normalized states and manifest are available in the live workflow artifact for seven days. Aggregate results and hashes are retained here permanently; repeated live queries can yield different orbit solutions.

## Acceptance evidence

- AC-01: explicit request and invalid-input fixtures pass.
- AC-02: positive parser and negative metadata, epochs, version and measurement fixtures pass.
- AC-03: deterministic order, integrity digests and partial failure tests pass.
- AC-04: both Python versions pass.
- AC-05: live workflow checks 24 records, correct target counts, ordered daily Julian epochs and hashes.

## Scientific limitations

Horizons returns calculated reference ephemerides, not independent measurements. This is a convenience sample of three numbered near-Earth asteroids over eight days, not a population sample or training dataset. The state origin is the Sun and the axes are aligned to ICRF; the origin is accelerating, so an N-body heliocentric model must include indirect terms, or use a consistent barycentric frame. No conversion between NeoWs UTC encounter times and TDB epochs is inferred. No covariance or uncertainty propagation was requested, and no accuracy of our own orbit model has yet been evaluated. The next step is a two-body baseline with conservation checks and comparison to Horizons over a bounded time span.
