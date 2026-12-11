# SPEC-004: Classical orbital propagation

## Requirements
Implement Newtonian two-body and N-body point-mass propagation in km and seconds with RK4 and velocity Verlet. Reject singularities and invalid inputs. Compare heliocentric asteroid states with SPEC-003 geometric ICRF/TDB reference states using consistent epochs and units.

## Acceptance criteria
- Circular orbit: relative position error below 0.001 after one period with 1000 steps for both integrators.
- Relative energy and angular momentum drift below 0.001 on that fixture.
- N-body isolated system conserves total momentum within floating-point tolerance; test unequal masses.
- Report position and velocity errors against real Horizons states separately from synthetic tests, including runtime and step size.
- Offline CI passes before merge.

## Non-goals
Relativistic corrections, operational risk estimates, ML training.

## Plan and tasks
- [x] Implement vector acceleration and integrators with explicit units.
- [x] Add deterministic circular-orbit and N-body conservation tests.
- [x] Implement reference comparison and document frame conversion and limitations.
- [x] Run offline CI and bounded external validation; report actual results.
- [x] Update README and link issue #4 for closure through PR #12.

## Planetary reference comparison plan
- Acquire planetary barycenter IDs 1–8 separately from numbered minor planets, with strict target identity, common ICRF/TDB heliocentric epochs and checksummed snapshots.
- Initialize the Sun at the origin with zero velocity in an inertial frame translated and boosted at the initial epoch; integrate the Sun, eight barycenters and a massless asteroid together. Subtract the moving Sun's state at each comparison epoch.
- Use JPL DE440 gravitational parameters (https://ssd.jpl.nasa.gov/astro_par.html), with Earth and Moon GM combined at their barycenter.
- Verify relative circular orbit under translation and boost, target identity, epoch and provenance checks, and initial-only reference usage. Compare Sun-only and planetary models with identical initial asteroid states, three step sizes, position/velocity errors and runtime.
- Treat point-mass barycenters, omitted relativity and other small-body perturbations as approximations; report results without assuming planetary perturbations eliminate every discrepancy.

## Validation
See [validation.md](validation.md) for all acceptance evidence and remaining scientific limitations. SPEC-004 implementation validated on commit `b03f94e6809fe21571623455e2a8b894184a27b0`.
