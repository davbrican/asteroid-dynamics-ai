# SPEC-011B.2 — Crowded survey-field association

Issue #27; parent #24 remains open. No reference asteroid positions may be used in detector development.

## Acceptance
- Preserve the existing source extraction, mask policy, default photometric/motion thresholds, stationary-like criterion and fit/conflict rules. Raise fixed source and peak budgets to 12,000 and 30,000 per frame, total compact sources 60,000 per set. No source truncation, threshold inflation, tiling-edge loss or candidate identity claims.
- Use global KD-tree spatial partitions with radius queries crossing partition boundaries. After stationary rejection, use direct endpoint-radius enumeration for at most 250,000 Cartesian pairs; otherwise exact intermediate-anchor pruning. Every acceptable track has at least one detection among the first (frame_count - required_support + 1) middle frames. For an anchor at fraction f of the baseline, a valid endpoint lies within association_radius/f of the endpoint extrapolated from that anchor; search with numerical padding, deduplicate endpoints, then apply the original exact endpoint/intermediate checks. Preserve ordering and conflict resolution. All bounds fail closed with explicit diagnostics, not partial reports. Bound cumulative neighbor visits, endpoint evaluations and intermediate queries (2 million each), hypotheses (5,000) and candidates (100). Record search mode and work counters; small-case ambiguity counts retain original meaning; pruned mode counts only evaluated seeds.
- Tests: direct/pruned equivalence on fixed randomized multi-object fields including missing middle epochs, ambiguous sources and spatial partition boundary crossings, budget failure, deterministic results; a crowded FITS sequence with >500 compact sources per frame and multiple injected moving objects, dithered WCS, noise, transients, invalid pixels away from injected objects and separate null control. Require all labelled isolated movers recovered (>=3 measurements within 2 arcsec), zero unmatched tracks in this fixed cohort. Rerun prior 12-case and HST legacy/masked regressions without altering historical results.
- Run the full pinned PS1 real sequence with unchanged default settings; require complete report, no source truncation, <=1.5 GiB peak RSS and <=120 s detection on Linux CI. Archive source counts, stationary counts, work counters, candidate report and timing. If work/field/astrometry limitations prevent completion, report explicitly and leave this iteration open. All candidates unverified; no matching against asteroid truth in this iteration.
- Browser regression and diagnostics visibility, offline Python 3.10/3.12. Record actual measured outcomes; merge only after acceptance. Preserve earlier experiments and original files.

## Plan / checklist
1. Implement bounded indexed seed enumeration and additive diagnostics.
2. Add equivalence, boundary and crowded image tests.
3. Validate pinned real sequence and prior regression; verify UI.
4. Record evidence and merge, then 011B.3 independent reference matching.

## Non-goals
New photometry, deblending, independent plate solving, changing mask semantics, orbit determination, identification, publication, risk assessment.

## First real-field checkpoint
Run 49566453016 passed the fixed synthetic crowded and frozen regressions, but the PS1 detector failed at 5,000 accepted hypotheses before global conflict resolution (12.95 s, 503 MiB RSS). This is not a detection pass. Preserve the same hypothesis acceptance and conflict semantics; use a set of compact index tuples instead of storing a coefficient/residual NumPy array for every hypothesis, recompute fits only for selected candidates, and bound the set to 100,000 (at most 12 index pairs each, within the 1.5 GiB process budget). Retain the 2 million work caps and 100 accepted-track cap, no motion/photometric threshold changes. Record the observed hypothesis count, elapsed time and RSS; if another limit is reached, fail closed. No truth positions consulted.

## Acceptance status
Implemented and validated at the revised, documented hypothesis storage bound. Complete real PS1 report with six unverified candidates; independent identities and astrometry remain unvalidated. See [validation](validation.md) and [observed results](observed.json). Parent #24 remains open.
