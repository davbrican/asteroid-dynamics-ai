# SPEC-011B.2 validation

## Implementation

The compact-source thresholds, mask exclusion, stationary-like criterion, fit and conflict policy remain unchanged. The v2 detector allows up to 12,000 compact sources and 30,000 peaks per frame, 60,000 sources per set. Global cKDTree radius queries cross internal partition boundaries, with no sky-tile clipping. After stationary rejection, sets of at most 250,000 Cartesian endpoint pairs use direct radius enumeration; larger sets use exact intermediate-anchor pruning. An admissible track must contain one of the first frame_count-required_support+1 middle detections, and a valid final position must be within association_radius/f of its extrapolated position at fractional epoch f. Every enumerated endpoint still undergoes the original exact checks; seeds are deduplicated and sorted. Ambiguous-seed counts in pruned mode describe evaluated seeds, not all Cartesian pairs. This is a conservative filter, not an approximate nearest-neighbor method.

The first live attempt failed at the 5,000-hypothesis cap. In response, the implementation stores only compact index tuples and recomputes fits for selected tracks, with a revised fixed cap of 100,000 hypotheses. Three separate work counters are capped at two million each; the accepted-track limit remains 100. Caps fail closed, not with truncated reports. No extraction or motion thresholds were changed, and no known-object reference astrometry was queried.

## Evidence

- [Offline CI](https://github.com/davbrican/asteroid-dynamics-ai/actions/runs/49566772413): 79 tests passed on Python 3.10 and 3.12. Five seeded randomized coordinate cases compared direct and forced-pruned candidates exactly (including missing middle detections, ambiguity and crossing coordinate boundaries); deterministic repeat, budget failure and a default-pruned field with over 250,000 Cartesian pairs passed. These are bounded tests, not a proof of real-sky completeness.
- [Crowded validation](https://github.com/davbrican/asteroid-dynamics-ai/actions/runs/49566772417) all three jobs passed, implementation commit `c19871b484d9f7c7ce89cd418bb6fdb6aaa3af32`.
- Two separate crowded synthetic sequences, each 4 images of 640×640 with dithered WCS, noise, stationary stars, cosmic-ray pixels, a transient and masked pixels. Positive seed 27001: 721, 721, 720, 721 compact sources, 2/2 isolated injected movers recovered, including the missing-middle case, 0 unmatched candidates. Null seed 27002: 718, 720, 718, 720 sources and 0 candidates. Source neighborhoods around injections were intentionally clear; no claim of deblending or faint-source recovery. [Full synthetic truth and reports](https://github.com/davbrican/asteroid-dynamics-ai/actions/runs/49566772417/artifacts/16894985000).
- Original SPEC-011 fixed 12-case benchmark: 8 TP, 0 FP, 0 FN. All 30 position errors and four legacy HST injection errors match frozen values within 1e-8 arcsec. The mask-aware HST replay still correctly records a missed injection (0 TP, 0 FP, 1 FN), with DQ overlapping all four apertures. No modification of prior evidence or mask policy.
- [Chromium regression](https://github.com/davbrican/asteroid-dynamics-ai/actions/runs/49566772417/artifacts/16891844723): actual HTTP observation upload, masks, candidate overlay, export, diagnostic search counters and 390px mobile layout, no page exceptions. Prediction browser regression at earlier implementation commit ff5149e39015f7e4177893417c01373ccfc21ec3 passed in [run 49566466253](https://github.com/davbrican/asteroid-dynamics-ai/actions/runs/49566466253).

## Real survey compatibility result (not identity validation)

The four pinned PS1 IASC practice-set 203 originals were fetched and their Git blob SHA-1 and SHA-256 verified. Input masks and timestamps remain identical to 011B.1. The full sequence processed without a source or work limit failure, and produced a complete report containing six **unverified** candidates.

| Frame | Compact sources | Stationary-like | Remaining |
|---|---:|---:|---:|
| 00 | 2,463 | 2,062 | 401 |
| 01 | 2,694 | 2,344 | 350 |
| 02 | 2,845 | 2,427 | 418 |
| 03 | 3,165 | 2,447 | 718 |
| Total measurements | 11,167 | 9,280 | 1,887 |

Anchor-pruned search evaluated 26,507 endpoint seeds rather than all 287,918 Cartesian endpoint pairs (90.79% fewer evaluated pairs, not a measured runtime speedup). 384,664 neighbor visits, 355,374 intermediate queries, 17,440 accepted hypotheses before global conflict resolution, 7,350 ambiguous evaluated seeds, 2,421 conflicting hypotheses counted during selection; these diagnostics have different denominators and are not additive. 6 candidates remain; no identity labels were used. Ingestion 2.906 s, detection 18.061 s, peak RSS 502.76 MiB on Linux CI, under the predefined 120 s/1536 MiB limits. [Manifest, full report and summary](https://github.com/davbrican/asteroid-dynamics-ai/actions/runs/49566772417/artifacts/16894200280). These artifacts expire after 30 days; preserve externally. The raw originals are not committed.

The first run [49566453016](https://github.com/davbrican/asteroid-dynamics-ai/actions/runs/49566453016) failed at 5,000 hypotheses, despite successful synthetic tests. The compact-key revision resolved that resource limit without altering acceptance thresholds. No real asteroid has been confirmed. The PS1 primary linear TAN fallback is not independently calibrated, and the large number of conflicting hypotheses illustrates potential confusion in crowded or misregistered fields.

## Acceptance and next step

- [x] Bounded spatial-index search and exact pruned equivalence tests
- [x] Crowded multi-object and null FITS test
- [x] Frozen regression and negative HST mask result retained
- [x] Complete real survey report within time and memory limits
- [x] Browser diagnostics and offline regression
- [ ] Independent known-object recovery (SPEC-011B.3, parent #24)

Before SPEC-012, preregister independent astrometric validation with the observatory code F51, precise exposure midpoints, field/visibility inclusion criteria and angular tolerances. Match all eligible reference objects to candidate tracks after detection; report matches, misses and unverified extras, not just favorable examples. If the primary TAN solution is insufficient, measure independent astrometric residuals and revise with a separate calibration/evaluation protocol. No confirmed discoveries or risk claims.
