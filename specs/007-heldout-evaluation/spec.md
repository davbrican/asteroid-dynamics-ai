# SPEC-007: Frozen held-out scientific evaluation

Issue #7. Evaluate the original SPEC-006 checkpoints without retraining, tuning, or selecting on test. Negative outcomes count as evidence, not implementation failure.

## Acceptance and predeclared protocol
- Download the frozen corpus and checkpoints from successful SPEC-006 audit run 48755333800. Verify exact SHA-256 against its committed observed.json, including dataset manifest, all split CSVs and both checkpoint files. Reject mismatches before scoring. Verify raw test asteroid/planet snapshots against the frozen manifest. No training or checkpoint modification.
- Score all 216 original test examples (eight distinct asteroids, January 2025, horizons 4/10/14 days). Report position/velocity RMSE, median, 95th percentile, maximum vs frozen RK4 teacher and Horizons, pooled, per horizon and per asteroid. Include worst cases and counts above SPEC-006 accuracy thresholds (100 km, 0.001 km/s). Use an exploratory object-cluster bootstrap (1000 seeded replicates) for position RMSE; not population-wide confidence.
- Compare persistence, linear inertial extrapolation, coarse Sun-only RK4 (4 steps/day), coarse full N-body RK4 (4 steps/day), frozen direct MLP and frozen residual MLP; use full N-body RK4 (96 steps/day) as teacher reference. Timing uses three repeated single-input runs after warmup, two fixed evenly spaced rows per horizon, same inputs, includes preprocessing and backbone but excludes loading. Report per-horizon and pooled median, not optimized hardware-general speedups.
- Evaluate daily-sampled minimum Earth-center distance and epoch over days 1..H for every forecast window (same initial state, no future input to predictors). Acquire only Earth-center Horizons ID 399 for the test window; validate/hash raw and normalized states and archive them. Use the same reference Earth-center trajectory for every method, isolating asteroid forecast error. Compute absolute minimum-distance error, signed bias, absolute minimum-day error, mismatched days, interior vs boundary reference minima. Report daily-grid metrics, not continuous close-approach predictions or risk. For teacher and coarse N-body, integrate forward once per initial state, save each daily state. Verify recomputed teacher endpoints against stored teacher with <=0.0001 km and <=1e-8 km/s tolerance; verify raw Horizons endpoints exactly match CSV.
- Preregister comparison: neural success requires all SPEC-006 thresholds on held-out examples; incremental ML benefit requires lower pooled position and velocity RMSE than its identical coarse Sun backbone, while retaining >=2x speedup over full teacher. Report all methods regardless of outcome, no retraining. Report limitations and failures.
- Offline tests for metrics, tie handling/endpoint minima, cluster bootstrap, native float integration, frozen hash rejection, Earth-center identity and inference-only isolation. Run actual evaluation in CI and publish aggregate report and row-level artifacts (not weights/raw bulk in Git). Record test predictions as final for these checkpoints, not a tuning set.

## Technical plan
1. Freeze evaluation protocol and artifact identity before reading test outcomes.
2. Extend Horizons acquisition narrowly for Earth center; reuse SPEC-005 verification.
3. Implement inference-only evaluation, daily minima, group metrics, timing and detailed failure records.
4. Test offline; run on frozen artifacts; record measured outcomes and close via PR only after verification.

## Non-goals
Continuous or event-specific close-approach analysis, collision probabilities, new training, independent population inference, operational deployment. Test epochs and objects differ jointly; repeated windows are correlated. Daily minima may lie at a boundary and miss between-sample encounters. Future Earth reference is used only in scoring, not prediction. No claim of independent observational validation.
