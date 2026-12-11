# SPEC-005: Reproducible orbital learning datasets

Issue #5. Generate supervised trajectories using the SPEC-004 Newtonian model and separate Horizons reference labels for evaluation.

## Requirements and acceptance
- Explicit versioned configuration: train, validation and test have disjoint canonical asteroid IDs, strictly ordered nonoverlapping calendar windows (including forecast endpoints), and disjoint positive integer forecast horizons. Reject invalid configurations before network access. No random row split.
- Acquire and preserve checksummed SPEC-003 asteroid and eight planetary-system barycenter snapshots at daily geometric heliocentric ICRF/TDB epochs. Validate matching epochs, target identities and source CSV integrity. Batch asteroid requests (maximum ten per collection), with no silent dropping.
- Generate deterministic RK4 teacher trajectories from initial states only, using the moving-Sun conversion from SPEC-004. Sample multiple starting epochs per asteroid, propagate once per starting epoch through the longest requested horizon; output initial asteroid and planetary vectors, horizon, numerical teacher and Horizons reference states separately.
- Explicit feature, teacher, reference and metadata column roles; no target ID, future states or reference errors as features. No fit or normalization across splits. Store separate split CSVs and a manifest with config, units, gravitational parameters, source hashes, output hashes, counts and per-horizon position/velocity discrepancy summaries.
- Verify artifact integrity, deterministic replay from frozen snapshots, coverage, non-overlap, schema and finite values in offline tests. Validate a bounded live pilot on at least 12 distinct numbered near-Earth asteroids, three time windows and multiple horizons per split; at least 100 examples, with no silent omissions.
- Document actual results, runtime limitations and reproducible commands. Keep generated data out of Git.

## Technical plan
1. Define and validate a JSON configuration; include a small live pilot configuration.
2. Acquire each split's reference windows in sequential batches and preserve raw provenance. Build from frozen inputs without network access.
3. Produce deterministic CSVs and a manifest, publish only after successful full generation; verify checksums and leakage constraints.
4. Test analytically/synthetically, including corruption, leakage, no future input, deterministic regeneration, and numerical/reference distinction.
5. Run offline CI and live pilot; document observed counts and discrepancies, update roadmap and close issue through PR.

## Non-goals and limits
No model training, no operational risk estimation. The pilot is deliberately small and hand-picked; not representative of the NEO population. Disjoint object/date/horizon splits jointly test distribution shift and cannot identify each effect independently. Modern Horizons ephemerides are calculated, not historical information snapshots or independent observations. A larger corpus and factorial evaluation are future research work.

## Acceptance status
All criteria verified: see [validation.md](validation.md) and [pilot-observed.json](pilot-observed.json). Issue #5 closure linked in PR #13.
