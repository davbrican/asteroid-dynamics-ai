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
- [ ] Implement vector acceleration and integrators with explicit units.
- [ ] Add deterministic circular-orbit and N-body conservation tests.
- [ ] Implement reference comparison and document frame conversion and limitations.
- [ ] Run offline CI and bounded external validation; report actual results.
- [ ] Update README and issue #4 after acceptance.
