# SPEC-005 validation — accepted

Live implementation commit: `8051cd94b1f1e41e26132d98eff35b45698047df`. [Live run 48748977803](https://github.com/davbrican/asteroid-dynamics-ai/actions/runs/48748977803) completed successfully on Python 3.12. Frozen-source replay produced byte-identical split CSVs and manifest (recursive diff passed).

Final test commit: `9cb59bf2eb26e944ad8585f2fb07136e89563460`. [Offline run 48749099714](https://github.com/davbrican/asteroid-dynamics-ai/actions/runs/48749099714) passed on Python 3.10 and 3.12 with 39 tests (seven new dataset tests). Only tests changed after the live implementation commit.

## Pilot coverage
- 12 distinct numbered NEOs: train 433, 719, 887, 1036, 1620, 1862; validation 1981, 2062, 2100; test 2340, 25143, 162173.
- January 2023, January 2024 and January 2025, respectively. 31 daily epochs per window, 372 asteroid states and 744 planetary states (24 planet-window pairs).
- Step 900 s, initial epochs every four days. 72 initial asteroid/epoch pairs (36 train, 21 validation, 15 test), 195 forecast examples.
- 55 model inputs (horizon, 6 asteroid and 48 planetary components), 6 RK4 teacher outputs, 6 independent-of-integrator Horizons reference components, 3 metadata columns. The reference ephemerides are calculated, not independent observations. Neither metadata nor reference labels are inputs.

| Split | Horizon (days) | Rows | Mean position discrepancy (m) | Max position discrepancy (m) | Mean velocity discrepancy (mm/s) | Max velocity discrepancy (mm/s) |
|---|---:|---:|---:|---:|---:|---:|
| train | 1 | 36 | 0.140 | 0.318 | 0.0033 | 0.0074 |
| train | 3 | 36 | 1.264 | 2.861 | 0.0098 | 0.0221 |
| train | 7 | 36 | 6.884 | 15.602 | 0.0228 | 0.0517 |
| validation | 2 | 21 | 2.666 | 5.070 | 0.0307 | 0.0582 |
| validation | 5 | 21 | 16.432 | 30.880 | 0.0752 | 0.1400 |
| test | 4 | 15 | 6.401 | 10.313 | 0.0370 | 0.0596 |
| test | 10 | 15 | 39.829 | 64.138 | 0.0920 | 0.1481 |
| test | 14 | 15 | 77.936 | 125.431 | 0.1287 | 0.2070 |

These are teacher-vs-Horizons discrepancies, not ML accuracy. The three data splits intentionally combine asteroid, calendar and horizon shifts. The pilot cannot estimate independent contributions of each shift. Overlapping forecast windows within a split create correlated examples; 195 rows are not 195 independent trajectories. The test data must not be used for model selection, normalization or tuning. The current pilot is for pipeline verification, not adequate for training or population-wide conclusions.

The live generation/replay took approximately 15 seconds per build after source acquisition in a single CI run; timings are descriptive only. The source and dataset artifact is retained for 30 days by the workflow (subject to repository policy). Archive the frozen source externally before expiry for byte-identical reproduction; fresh Horizons retrieval may produce different ephemerides/provenance. [pilot-observed.json](pilot-observed.json) preserves observed output and source hashes and metrics, not raw data.

## Acceptance checklist
- [x] Strictly disjoint target, epoch and forecast horizon groups; invalid config rejected before acquisition.
- [x] Batched acquisition, validated epochs, checked raw and normalized source consistency.
- [x] Deterministic initial-only RK4 teacher and separate reference columns, explicit feature roles.
- [x] Checksummed per-split CSVs, source hashes and error summaries; verify row coverage and duplicate detection.
- [x] Offline tests including explicit future-state isolation and raw-to-CSV rehash rejection.
- [x] Bounded live 12-asteroid, 195-example pilot and byte-identical replay.
- [x] Documentation and commands; no raw bulk data or trained model weights in Git.
