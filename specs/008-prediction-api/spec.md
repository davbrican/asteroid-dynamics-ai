# SPEC-008: Product MVP — orbital prediction API

Issue #16. Product-first pivot, preserving SPEC-001–007 and research publication issue #8 as deferred work.

## Acceptance criteria
- Versioned HTTP API with OpenAPI documentation and health endpoint. Predict for a canonical numbered known asteroid using a specified Gregorian TDB date and 1–30 days. Return initial plus daily geometric heliocentric ICRF Cartesian position and velocity in km and km/s, eight planetary barycenter positions, and sampled distance to Earth-Moon barycenter (not Earth center).
- Reuse the validated Newtonian RK4 N-body engine. Default 4 steps/day, optional 96 steps/day, explicitly expose step size and gravitational parameters. Never silently substitute an unvalidated ML model. Provide a pure initial-state service and manual-state API for offline use, requiring all eight planetary initial vectors.
- Fetch only two daily epochs per object from validated JPL Horizons, use only first epoch for prediction. Source identity, query, retrieval timestamp and canonical payload hash in response; distinguish user-supplied states. No future reference data enters propagation. Dates limited to 1900–2099 including endpoint, strict finite numeric inputs, bounded requests, single concurrent job per process, explicit 422/429/502 errors, no raw upstream errors leaked. Local-first, no public deployment or authentication yet.
- Daily minimum distance includes day zero and boundary flag, explicitly not a continuous encounter, uncertainty, detection or collision-risk estimate. Return limitations and method metadata.
- Offline tests and actual HTTP integration with a real numbered asteroid, comparison against separately fetched future Horizons state (smoke test <=100 km for Eros at 2 days, not a general accuracy guarantee). Install/run instructions and roadmap.
- Preserve all historical specifications, code, tests, metrics and research issue. No academic submission or external publication.

## Plan
1. Define product roadmap and record deferred research.
2. Build pure prediction service and verified JPL initial-state provider.
3. Expose FastAPI endpoints, typed schemas, concurrency and errors.
4. Test offline and run live HTTP smoke test; document evidence and merge.

## Non-goals
Image detection, orbit determination from observations, continuous encounter timing, probabilistic risk, arbitrary Horizons targets, public deployment or frontend. Those are later specifications.

## Acceptance status
Implemented and validated. See [validation.md](validation.md). Original research issue #8 remains deferred. No publication or deployment.
