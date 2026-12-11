# SPEC-006 validation — accepted implementation, mixed scientific results

## Evidence
- Initial expanded corpus and training: [run 48754590899](https://github.com/davbrican/asteroid-dynamics-ai/actions/runs/48754590899), commit `44b8b815d7eb3b70cd59190ffef497f63585e143`.
- Frozen-corpus replay and corrected timing: [run 48755333800](https://github.com/davbrican/asteroid-dynamics-ai/actions/runs/48755333800), commit `56dcd41f14cb1985964da024d40e944780b02140`. Both checkpoints and both loss histories were byte-identical in this particular replay. Same validation errors, same dataset manifest SHA-256 `cab42738b693de5fcb1ae603a6fd6b6dd9ee433a094c31f551ec25132248a0d4`.
- Offline CI: [run 48755333500](https://github.com/davbrican/asteroid-dynamics-ai/actions/runs/48755333500). Includes the regression test for native-float timing baseline.
- [observed.json](observed.json) records the exact corpus hashes and report. Checkpoints, source snapshots and datasets are workflow artifacts with 30-day retention; archive outside Git before expiry.

A subsequent [run 48755539896](https://github.com/davbrican/asteroid-dynamics-ai/actions/runs/48755539896) reproduced the selected epochs and validation metrics to numerical precision but not checkpoint bytes. Different CPU/BLAS arithmetic can change floating-point rounding even with a fixed seed and one thread. Cross-run reproducibility therefore uses explicit parameter/loss tolerances (rtol 1e-9, atol 1e-10), while exact checkpoint hashes are retained for frozen test evaluation. Do not claim byte-identical results across hardware.

## Corpus and training
36 distinct numbered near-Earth asteroids (20 train, 8 validation, 8 test), 1,304 examples: 880 train, 208 validation, 216 reserved test. January 2023/2024/2025 respectively; stride two days, teacher RK4 step 900 seconds. Training horizons 1/3/7/9, validation 2/5, test 4/10/14 days. The object IDs and dates are fixed in corpus.json. Only train teacher labels and train-derived scalers determine gradient updates; validation teacher loss selects checkpoint epoch. No test predictions or test scores computed in this phase.

Two 55-64-64-6 tanh MLPs, Adam, seed 20261211, 160 epochs, batch size 64, learning rate 0.001, NumPy 1.26.4 and one BLAS thread. Direct model learns displacement from the initial state; residual model adds a learned correction to a Sun-only RK4 backbone using four steps per day. This is physics-guided residual learning, not a PDE-residual PINN. Best epochs: direct 121, residual 14.

## Validation metrics (208 examples)
Position/velocity RMSE are norms of Cartesian error vectors, not per-coordinate averages. Inference latency is median over three repeats of eight fixed single-example validation inputs, after warmup, including feature transforms and physical backbone; checkpoint load excluded. Full Newtonian N-body RK4 baseline uses 96 steps/day, native Python floats and no cached outputs; median 242.102 ms. Initial run inadvertently used NumPy scalar arithmetic for that reference and overestimated its latency (393.220 ms); corrected replay below supersedes initial timings. Timings are descriptive, hardware and implementation dependent.

| Method | Position RMSE vs teacher (km) | Velocity RMSE vs teacher (km/s) | Position RMSE vs Horizons (km) | Median latency (ms) | Speedup vs full RK4 | Meets preregistered objectives |
|---|---:|---:|---:|---:|---:|---|
| Persistence | 7161439.762457 | 1.240333e+0 | 7161439.764674 | 0.000601 | 402831.40 | No |
| Coarse Sun-only RK4 | 10.656973 | 5.249630e-5 | 10.657156 | 2.154073 | 112.39 | Yes |
| Direct MLP | 8920952.118953 | 1.363466e+0 | 8920952.120944 | 0.043306 | 5590.49 | No |
| Physics-guided residual MLP | 13.681639 | 6.582499e-5 | 13.681968 | 2.206411 | 109.73 | Yes |
| Full N-body RK4 teacher | 0 | 0 | 0.009388 | 242.101672 | 1 | Reference |

Preregistered exploratory thresholds: <=100 km position RMSE, <=0.001 km/s velocity RMSE vs teacher and >=2x speedup. The residual MLP satisfies all three on validation, but coarse Sun-only RK4 also satisfies them and is more accurate on average and slightly faster. The direct MLP fails both accuracy criteria and even underperforms persistence. The learned residual has therefore **not demonstrated incremental predictive value over the cheap physical baseline**. Do not equate acceleration over the full teacher with a benefit specifically attributable to ML. Retain the negative result.

Teacher versus Horizons position RMSE is 9.388 m, much smaller than the cheap surrogate errors. The test set remains unscored. SPEC-007 must compare these frozen checkpoints on held-out objects and longer horizons, including close-approach failures and timing; no tuning on those test labels. If exploring a new physics-informed architecture, preregister a separate experiment and reserve a new final test cohort. The narrow, correlated, hand-selected corpus and combined object/time/horizon shift restrict conclusions; no population-wide or operational impact-risk claim.

## Acceptance
- [x] Expanded real corpus and verified disjoint splits.
- [x] Direct and physics-guided residual neural training and checkpoint selection.
- [x] Train-only normalization, teacher labels and test scoring guard.
- [x] Validation metrics and corrected repeated timings against classical baselines.
- [x] Deterministic frozen-corpus replay and checkpoint round-trip.
- [x] Offline and live CI; negative results documented.
