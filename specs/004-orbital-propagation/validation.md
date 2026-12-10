# SPEC-004 validation (partial)

Offline CI: https://github.com/davbrican/asteroid-dynamics-ai/actions/runs/48530496420 (success).
Live benchmark: https://github.com/davbrican/asteroid-dynamics-ai/actions/runs/48530496632 (success).
Reference CSV SHA-256: bddf7b19e8c878064735ce046dd3432998980a908bdc6307348974de4f9f231d.
Three targets, eight daily TDB epochs, 2025-01-01 through 2025-01-08. 126 comparisons across three step sizes and two integrators.

## Final position error (km)

| Target | RK4 450 s | Verlet 450 s | RK4 900 s | Verlet 900 s | RK4 1800 s | Verlet 1800 s |
|---|---:|---:|---:|---:|---:|---:|
| Eros | 23.044405 | 23.046157 | 23.044405 | 23.051413 | 23.044405 | 23.072476 |
| Apophis | 14.821501 | 14.815996 | 14.821501 | 14.800581 | 14.821501 | 14.755490 |
| Bennu | 16.376453 | 16.387714 | 16.376453 | 16.421992 | 16.376453 | 16.566446 |

At 900 s, final RK4 velocity errors in km/s: Eros 0.0000762392, Apophis 0.0000489658, Bennu 0.0000568163. Verlet: 0.0000762391, 0.0000489259, 0.0000568326 respectively. Mean cumulative runtime across targets: RK4 24.824 ms, Verlet 7.959 ms. Single-run timings are descriptive, not robust performance estimates.

RK4 step refinement barely changes the discrepancy, suggesting model error dominates numerical truncation error for this sample. This does not isolate planetary perturbations from other omitted physics. Horizons ephemerides are calculated references, not independent observations. The Sun-only approximation is not a validated N-body heliocentric comparison.

## Remaining work

Implement heliocentric indirect acceleration or consistent barycentric states for planetary perturbations. Validate against analytic fixtures and real ephemerides. Do not close issue #4 or merge the draft PR until the remaining criteria are met.
