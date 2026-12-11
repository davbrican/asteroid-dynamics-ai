# SPEC-006: Learned orbital propagation surrogates

Issue #6. Compare a direct neural surrogate with a physics-guided residual neural surrogate against SPEC-004 numerical propagation.

## Requirements and acceptance
- Expand the SPEC-005 corpus to at least 30 distinct numbered objects and 1000 forecast examples; preserve disjoint asteroid, calendar and horizon splits, raw source hashes and separate teacher/Horizons labels. Record exact selection and limitations.
- Implement two CPU-reproducible NumPy MLPs with identical architecture and optimizer: direct prediction of displacement from initial state; residual prediction on a deterministic Sun-only coarse RK4 backbone. The second is physics-guided residual learning, not a differential-equation PINN.
- Fit normalization and weights on train only; select epoch using validation teacher loss only; save frozen checkpoints and config; never use test labels or Horizons labels in training or selection.
- Compare persistence, coarse Sun-only RK4, direct MLP and physics-guided MLP on validation, measuring position/velocity error against teacher and Horizons, and inference timing including feature transforms and physical backbone. Record repeated median per-example latency, single CPU thread. Baseline full N-body RK4 timing on a fixed validation subset with identical teacher step.
- Predefine exploratory success objectives: validation position RMSE <= 100 km, velocity RMSE <= 0.001 km/s against teacher, and at least 2x faster median single-example inference than full N-body RK4. These are research targets, not acceptance gates: report failures, do not claim a successful surrogate unless achieved. No test scoring until SPEC-007.
- Verify deterministic training and checkpoint round-trip, normalization isolation, initial-only prediction, metrics and physical baseline against analytic fixture; offline CI plus actual expanded-corpus training run. Archive checkpoint, logs and frozen corpus as workflow artifacts, not in Git.

## Technical plan
1. Freeze expanded corpus configuration and training hyperparameters before execution.
2. Build dataset using SPEC-005 CLI; load train and validation only for training/evaluation (dataset integrity verification may read test schema but does not fit on it).
3. Implement fixed two-layer tanh MLP with Adam, standardization fitted exclusively on training data, and validation early selection.
4. Save JSON checkpoints and per-epoch history; measure validation errors and repeated single-example timings; retain provenance and hashes.
5. Run deterministic tests and real training, record all results including negative findings. Close only after evidence.

## Limitations
Bounded object sample and narrow calendar windows; correlated rows, combined distribution shifts; no claims about operational accuracy or impact risk. Full held-out test evaluation and close-approach metrics belong to SPEC-007.

## Acceptance status
Implementation and experiments completed; [validation.md](validation.md) documents mixed scientific outcomes. The residual MLP meets preregistered exploratory thresholds on validation but does not outperform the coarse Sun-only baseline. Test scoring remains reserved for SPEC-007.
