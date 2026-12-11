# SPEC-004 validation — accepted

Validated implementation commit: `b03f94e6809fe21571623455e2a8b894184a27b0`.

- Offline CI: [run 48744909531](https://github.com/davbrican/asteroid-dynamics-ai/actions/runs/48744909531), success on Python 3.10 and 3.12; 32 tests.
- Live benchmark: [run 48744909550](https://github.com/davbrican/asteroid-dynamics-ai/actions/runs/48744909550), success.
- Asteroid CSV SHA-256: `bddf7b19e8c878064735ce046dd3432998980a908bdc6307348974de4f9f231d`.
- Planetary CSV SHA-256: `f57a25f74bd9381f2c1732f997df94f42de5baa8395d6de07bcfc3b75fcb7fd5`.
- 24 asteroid and 64 planetary states at eight daily TDB epochs, 2025-01-01 to 2025-01-08. Two models, two integrators, three step sizes, three targets and seven noninitial epochs: 252 comparisons.
- Both models use the same asteroid initial state. The planetary model initializes the Sun and eight planetary-system barycenters in an inertial frame translated and boosted to the initial Sun state. It then subtracts the evolving solar position and velocity. No later planetary ephemeris states are injected.
- JPL DE440 GM values: https://ssd.jpl.nasa.gov/astro_par.html. Mercury and Venus equivalent IDs (1=199, 2=299) are accepted per https://ssd.jpl.nasa.gov/horizons/manual.html. The first live attempt failed on this distinction ([run 48744787699](https://github.com/davbrican/asteroid-dynamics-ai/actions/runs/48744787699)); regression tests and the successful rerun verify the fix.

## Final errors and cumulative runtime at day seven

All errors are differences from computed Horizons reference ephemerides, not independent observations. Runtime is one run on a CI runner, not a statistically robust performance estimate.

| Target | Model | Integrator | Step (s) | Position error (km) | Velocity error (km/s) | Runtime (ms) |
|---|---|---|---:|---:|---:|---:|
| Eros | planets | rk4 | 1800 | 0.007090377 | 2.336507e-8 | 130.186 |
| Eros | planets | rk4 | 900 | 0.007090398 | 2.336507e-8 | 262.605 |
| Eros | planets | rk4 | 450 | 0.007090759 | 2.336506e-8 | 533.994 |
| Eros | planets | verlet | 1800 | 0.057858346 | 2.234228e-8 | 35.538 |
| Eros | planets | verlet | 900 | 0.016606786 | 2.309782e-8 | 69.946 |
| Eros | planets | verlet | 450 | 0.008320483 | 2.329755e-8 | 143.225 |
| Eros | sun | rk4 | 1800 | 23.044405268 | 7.623919e-5 | 9.477 |
| Eros | sun | rk4 | 900 | 23.044405140 | 7.623919e-5 | 20.177 |
| Eros | sun | rk4 | 450 | 23.044405335 | 7.623919e-5 | 40.318 |
| Eros | sun | verlet | 1800 | 23.072475688 | 7.623884e-5 | 3.085 |
| Eros | sun | verlet | 900 | 23.051413102 | 7.623911e-5 | 10.695 |
| Eros | sun | verlet | 450 | 23.046156946 | 7.623917e-5 | 13.060 |
| Apophis | planets | rk4 | 1800 | 0.062852845 | 2.106822e-7 | 132.002 |
| Apophis | planets | rk4 | 900 | 0.062852963 | 2.106822e-7 | 260.641 |
| Apophis | planets | rk4 | 450 | 0.062852832 | 2.106822e-7 | 536.903 |
| Apophis | planets | verlet | 1800 | 0.833263906 | 1.076528e-7 | 35.969 |
| Apophis | planets | verlet | 900 | 0.211997673 | 1.730299e-7 | 70.227 |
| Apophis | planets | verlet | 450 | 0.077288244 | 2.009591e-7 | 144.587 |
| Apophis | sun | rk4 | 1800 | 14.821501075 | 4.896583e-5 | 9.737 |
| Apophis | sun | rk4 | 900 | 14.821500955 | 4.896583e-5 | 20.576 |
| Apophis | sun | rk4 | 450 | 14.821500938 | 4.896583e-5 | 40.424 |
| Apophis | sun | verlet | 1800 | 14.755490464 | 4.880618e-5 | 3.068 |
| Apophis | sun | verlet | 900 | 14.800580836 | 4.892590e-5 | 6.197 |
| Apophis | sun | verlet | 450 | 14.815996254 | 4.895585e-5 | 13.061 |
| Bennu | planets | rk4 | 1800 | 0.044935613 | 1.488928e-7 | 130.810 |
| Bennu | planets | rk4 | 900 | 0.044935586 | 1.488928e-7 | 261.823 |
| Bennu | planets | rk4 | 450 | 0.044935427 | 1.488928e-7 | 539.912 |
| Bennu | planets | verlet | 1800 | 0.617045028 | 4.188027e-8 | 35.321 |
| Bennu | planets | verlet | 900 | 0.159965258 | 1.220590e-7 | 70.186 |
| Bennu | planets | verlet | 450 | 0.058882439 | 1.421829e-7 | 144.676 |
| Bennu | sun | rk4 | 1800 | 16.376452556 | 5.681632e-5 | 9.673 |
| Bennu | sun | rk4 | 900 | 16.376452594 | 5.681632e-5 | 19.447 |
| Bennu | sun | rk4 | 450 | 16.376452566 | 5.681632e-5 | 40.693 |
| Bennu | sun | verlet | 1800 | 16.566445906 | 5.688151e-5 | 3.360 |
| Bennu | sun | verlet | 900 | 16.421992234 | 5.683260e-5 | 6.149 |
| Bennu | sun | verlet | 450 | 16.387713807 | 5.682039e-5 | 12.997 |

## Interpretation and limitations

At 900 s, RK4 final position errors fall from 23.044 km to 7.09 m (Eros), 14.822 km to 62.85 m (Apophis) and 16.376 km to 44.94 m (Bennu). The planetary model substantially reduces model discrepancy in this bounded experiment but costs more runtime. RK4 refinement yields nearly unchanged position errors, while Verlet position errors generally improve with smaller steps. Velocity errors need not decrease monotonically because model and truncation errors can partially cancel.

The model approximates each planetary system by a point mass at its barycenter and omits relativity, separate lunar motion, nonspherical gravity, Pluto, other asteroids, and nongravitational accelerations. It does not estimate orbital uncertainty, long-term accuracy, close-encounter performance or impact probability. No claim is made about population-wide generalization. More representative held-out trajectories and horizons are required before ML evaluation.

## Acceptance checklist

- [x] Circular orbit relative position, energy and angular momentum tolerances met in deterministic tests.
- [x] Unequal-mass isolated N-body momentum conservation tested.
- [x] Moving-center analytic relative orbit, metadata and initial-only benchmark wiring tested.
- [x] Real reference position/velocity errors, step sizes and runtimes recorded.
- [x] Offline and live CI successful on implementation commit.
