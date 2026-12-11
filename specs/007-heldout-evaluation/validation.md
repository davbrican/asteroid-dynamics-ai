# SPEC-007 validation — completed; no demonstrated incremental ML benefit

## Evidence and frozen protocol
- Primary test: [run 48766794841](https://github.com/davbrican/asteroid-dynamics-ai/actions/runs/48766794841), implementation commit `0009724c4a6ed68c6e255a19c4e864dd660eb360`, successful.
- Supplemental encounter test: [run 48767180107](https://github.com/davbrican/asteroid-dynamics-ai/actions/runs/48767180107), implementation commit `e825b57f54f7daf0a9554ec55bef72f6cc029eba`, successful. The supplemental protocol was committed before querying/scoring the extra cohort, after discovering the boundary-only limitation of the primary test.
- Offline CI: [run 48767179791](https://github.com/davbrican/asteroid-dynamics-ai/actions/runs/48767179791), 53 tests on Python 3.10 and 3.12.
- Exact SPEC-006 frozen artifact from run 48755333800 verified against committed hashes; no retraining, parameter updates, selection or tuning on either evaluation set. Dataset manifest SHA-256 `cab42738b693de5fcb1ae603a6fd6b6dd9ee433a094c31f551ec25132248a0d4`; direct checkpoint `1474bdcc20dc51ec295a224216c0d2aa53c26aa3c9a30a1da645a4087994175a`; residual checkpoint `fdf5c5ad36cd3ad45c9e9941258e6929947a1c7871f0a912afca4d9588ed1ff1`.
- Primary [artifact](https://github.com/davbrican/asteroid-dynamics-ai/actions/runs/48766794841/artifacts/16513483626) contains complete report (including by-asteroid statistics), row-level errors, daily minima and Earth-center snapshots. Supplemental [artifact](https://github.com/davbrican/asteroid-dynamics-ai/actions/runs/48767180107/artifacts/16512278789) contains full report, CAD payload/selection and matched reference snapshots. Both have 30-day workflow retention. Archive outside Git; [observed.json](observed.json) records logged aggregate results, group-by-horizon metrics, failure cases, selections and provenance without bulk data or weights.

## Primary held-out test
216 forecasts from 72 initial asteroid/epoch windows, eight unseen asteroid IDs, January 2025, 72 rows per horizon (4, 10, 14 days). Exact source and endpoint checks passed. All seven methods scored all rows. Full N-body teacher uses 96 RK4 steps/day; coarse N-body and Sun-only use 4 steps/day. RMSE is the root mean squared Euclidean position or velocity error. Speedups compare matched single-example timings on two fixed rows per horizon, three repeats after warmup; checkpoint load excluded. They characterize these implementations and this CI runner, not optimized or universal runtime.

| Method | Position RMSE vs teacher (km) | Velocity RMSE vs teacher (km/s) | Position RMSE vs Horizons (km) | Velocity RMSE vs Horizons (km/s) | Median latency (ms) | Speedup | Rows exceeding either threshold vs teacher |
|---|---:|---:|---:|---:|---:|---:|---:|
| Persistence | 26120907.293380 | 5.202436e+0 | 26120907.279553 | 5.202435e+0 | 0.000396 | 603409.80 | 216 |
| Linear extrapolation | 2797125.079916 | 5.202436e+0 | 2797124.988026 | 5.202435e+0 | 0.015017 | 15891.37 | 216 |
| Coarse Sun-only RK4 | 55.739054 | 1.037983e-4 | 55.737733 | 1.037949e-4 | 1.980230 | 120.52 | 18 |
| Coarse N-body RK4 | 0.000184 | 5.910261e-11 | 0.095364 | 1.799000e-7 | 10.023026 | 23.81 | 0 |
| Direct MLP | 34240466.826131 | 5.443343e+0 | 34240466.815377 | 5.443343e+0 | 0.019254 | 12394.75 | 216 |
| Physics-guided residual MLP | 56.345307 | 1.302568e-4 | 56.346506 | 1.302516e-4 | 1.981171 | 120.46 | 16 |
| Full N-body RK4 | 0.000000 | 0.000000e+0 | 0.095371 | 1.798485e-7 | 238.648574 | 1.00 | 0 |

### Position RMSE versus teacher by horizon (km)

| Method | 4 days | 10 days | 14 days |
|---|---:|---:|---:|
| Persistence | 10228851.246499 | 25610406.841073 | 35866182.639079 |
| Linear extrapolation | 349349.218089 | 2192517.510235 | 4306105.924060 |
| Coarse Sun-only RK4 | 6.976480 | 43.681922 | 85.812265 |
| Coarse N-body RK4 | 0.000069 | 0.000179 | 0.000255 |
| Direct MLP | 21693707.728396 | 34087533.996106 | 43412576.247827 |
| Physics-guided residual MLP | 19.404389 | 44.414078 | 84.706790 |
| Full N-body RK4 | 0.000000 | 0.000000 | 0.000000 |

### Exploratory clustered position RMSE interval versus teacher (km)

Percentile bootstrap (1000 seeded replicates, resampling eight whole asteroid clusters); overlapping forecast windows are correlated. These intervals describe this small cohort, not the NEO population.

| Method | 2.5th percentile | 97.5th percentile |
|---|---:|---:|
| Persistence | 21812943.515073 | 29954290.965664 |
| Linear extrapolation | 2065348.872568 | 3528005.819899 |
| Coarse Sun-only RK4 | 41.923563 | 68.136666 |
| Coarse N-body RK4 | 0.000077 | 0.000277 |
| Direct MLP | 28470793.795496 | 39009989.708912 |
| Physics-guided residual MLP | 39.817001 | 71.006614 |
| Full N-body RK4 | 0.000000 | 0.000000 |

The residual MLP meets the predeclared pooled thresholds of 100 km, 0.001 km/s and 2x acceleration, but fails the incremental-benefit criterion: its position and velocity RMSE exceed the identical Sun-only backbone. Direct MLP fails both accuracy objectives and even underperforms persistence. Coarse N-body RK4 is 23.81x faster than full N-body RK4 on this runner and differs from the teacher by only 0.184 m position RMSE, whereas both N-body methods differ from Horizons by about 95 m. This suggests model discrepancy dominates integration error for the chosen windows. No evidence that ML improves the speed/accuracy frontier of these tested classical implementations.

### Daily-grid minima for the primary cohort
All 216 reference minima fall on the first or last sampled day: no interior closest approach exists on this grid. Thus daily minimum distance errors describe boundary-limited windows, not actual encounter timing. This motivated the separate supplemental cohort below.

| Method | Minimum distance MAE (km) | Maximum absolute error (km) | Incorrect minimum day (of 216) |
|---|---:|---:|---:|
| Persistence | 6373135.368162 | 35168975.199824 | 108 |
| Linear extrapolation | 823922.955690 | 4921082.593888 | 27 |
| Coarse Sun-only RK4 | 9.885407 | 115.629157 | 0 |
| Coarse N-body RK4 | 0.033863 | 0.264562 | 0 |
| Direct MLP | 10916289.711823 | 26228170.200304 | 108 |
| Physics-guided residual MLP | 18.593611 | 103.796613 | 0 |
| Full N-body RK4 | 0.033894 | 0.264292 | 0 |

## Supplemental Earth encounter cohort
Selection: six closest eligible unique numbered asteroids in a fixed JPL CAD query for Earth approaches within 0.05 au, 2025-02-01 to 2025-12-01, excluding all 36 original corpus objects. Seven days before through seven days after each nominal CAD calendar day. The reference Earth center is Horizons ID 399, identical for all methods; the planetary force model still uses Earth-Moon barycenter. This isolates asteroid prediction error and does not model Earth forecast error. All six reference daily minima are interior. CAD and Horizons are computed ephemerides, not independent observations.

| Target | CAD nominal calendar TDB | Nominal distance (km) | Start | End |
|---|---|---:|---|---|
| 797455 | 2025-May-12 23:35 | 2513733.28 | 2025-05-05 | 2025-05-19 |
| 811221 | 2025-Apr-01 13:19 | 2532351.17 | 2025-03-25 | 2025-04-08 |
| 876954 | 2025-Sep-11 17:31 | 2613234.80 | 2025-09-04 | 2025-09-18 |
| 875163 | 2025-Aug-30 13:23 | 3108484.33 | 2025-08-23 | 2025-09-06 |
| 424482 | 2025-Jun-05 23:59 | 3492786.85 | 2025-05-29 | 2025-06-12 |
| 535844 | 2025-Mar-05 10:58 | 3672622.28 | 2025-02-26 | 2025-03-12 |

| Method | 14-day position RMSE vs Horizons (km) | Velocity RMSE vs Horizons (km/s) | Daily minimum distance MAE (km) | Wrong minimum day (of 6) |
|---|---:|---:|---:|---:|
| Persistence | 41877642.887220 | 7.026521e+0 | 6539682.177784 | 6 |
| Linear extrapolation | 4265696.492545 | 7.026521e+0 | 357578.895117 | 5 |
| Coarse Sun-only RK4 | 14829.879785 | 2.492466e-2 | 2407.841726 | 0 |
| Coarse N-body RK4 | 2.616841 | 4.711250e-6 | 0.198781 | 0 |
| Direct MLP | 49947858.083371 | 7.182627e+0 | 20225040.585274 | 6 |
| Physics-guided residual MLP | 14842.496577 | 2.495247e-2 | 2414.815868 | 0 |
| Full N-body RK4 | 2.616826 | 4.711252e-6 | 0.199065 | 0 |

The residual MLP has about 14,842 km position RMSE and 2,415 km daily minimum-distance MAE, slightly worse than its Sun-only backbone. Both N-body methods show about 2.617 km endpoint RMSE and 0.199 km daily minimum-distance MAE. The sampled reference minimum differs from CAD nominal distance by 0.11 to 69363.98 km; daily sampling and possible orbit-solution differences preclude interpreting a correct sampled day as a precise continuous-time encounter prediction. No claim about impact probabilities or operational safety.

## Conclusions and limitations
- The residual architecture is far more accurate than the direct neural model, but adds no demonstrated improvement over a cheap physical backbone on validation, the original test, or the selected encounter cohort. Its errors grow strongly on encounters; all six exceed the predeclared individual accuracy thresholds against the teacher.
- Coarse full N-body RK4 is the preferred classical baseline for further investigation within this experiment. Its agreement with the fine teacher is not equivalent to exact real-world trajectories; unmodeled lunar, relativistic, nongravitational and other effects, source ephemeris uncertainty and close-encounter geometry matter. No optimized vectorized or compiled N-body comparison was made.
- The cohorts are small and selected, with object/calendar/horizon shifts confounded and correlated windows. Cluster bootstrap is exploratory; no formal significance claim. The additional six-encounter cohort is exploratory and separate, selected after the primary result but before its own scoring.
- Neither final test cohort should be reused for tuning. Future model research needs new development and held-out cohorts, a stronger physical baseline and more representative high-resolution encounters. No inference about impact risks.

## Acceptance
- [x] Exact frozen hashes, source consistency and no training.
- [x] All 216 test forecasts, seven methods, grouped endpoint errors and failures.
- [x] Matched timing and exploratory object-cluster uncertainty.
- [x] Earth-center daily minima and explicit boundary limitation.
- [x] Six separately selected real encounter windows and interior minima.
- [x] Offline and live CI; full artifacts, observed aggregate metrics and limitations.
