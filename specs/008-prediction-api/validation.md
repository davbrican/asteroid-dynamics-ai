# SPEC-008 validation

## Results
- Offline CI: [run 48770354687](https://github.com/davbrican/asteroid-dynamics-ai/actions/runs/48770354687), 58 tests passed on Python 3.10 and 3.12. Covers OpenAPI, manual and known-asteroid requests, sampled distance, invalid input, concurrency, upstream error mapping and singular-state rejection.
- Live HTTP smoke: [run 48770354834](https://github.com/davbrican/asteroid-dynamics-ai/actions/runs/48770354834), implementation commit `de5fa0939da14f82cb7aad7709a76bc81d5ef5fe`. Uvicorn listened on loopback; a real HTTP POST requested asteroid 433 Eros from 2025-01-01 TDB for two days, with default 4 RK4 steps/day. Nine validated Horizons initial-state sources, three daily samples including day zero, final date 2025-01-03 TDB. Separately fetched Horizons final-state position discrepancy: **0.0005821346733503354 km (0.582 m)**. Passes predeclared 100 km smoke threshold. This is one bounded example, not a population-wide accuracy claim.
- [Smoke artifact](https://github.com/davbrican/asteroid-dynamics-ai/actions/runs/48770354834/artifacts/16516970174): JSON prediction, separate reference payload and server log (30-day retention).

## Product use

```bash
pip install -r requirements-api.txt
PYTHONPATH=src python -m uvicorn asteroid_dynamics.api:app --host 127.0.0.1 --port 8000
```

Open http://127.0.0.1:8000/docs or run:

```bash
curl -X POST http://127.0.0.1:8000/v1/propagate \
  -H 'Content-Type: application/json' \
  -d '{"target_number":"433","initial_date_tdb":"2025-01-01","horizon_days":14}'
```

The versioned API uses validated classical N-body RK4 by default; neural checkpoints and experimental code remain unchanged in the research track. The manual-state endpoint is offline, accepts all eight planetary barycenters and an asteroid initial state. The API returns daily heliocentric positions/velocities, planetary positions, sampled Earth-Moon barycenter distance, limitations and provenance. Horizons sources are requested sequentially, bounded by 15-second network timeouts per request and one active job per process. The response provides source payload fingerprints, not an archive of all upstream raw payloads.

## Limits
Local-first only. No deployment, authentication, user accounts, distributed quota, persistent job store, arbitrary date span or candidate detection yet. Horizons needs network access and known numbered objects. Daily minimum refers to Earth-Moon barycenter, not Earth center, and is not a continuous closest approach or impact risk estimate. No orbital uncertainty propagation. The API default is based on the SPEC-007 evidence; close-encounter and out-of-distribution accuracy is not guaranteed. UI, astronomical image ingestion and candidate detection remain future specifications. The original academic publication issue #8 remains open and deferred, not deleted or closed.

## Acceptance
- [x] Product-first roadmap preserving research
- [x] Versioned HTTP API and interactive docs
- [x] Known-asteroid and offline manual-state modes
- [x] Initial-only propagation and source provenance
- [x] Bounded inputs, concurrency and explicit error mapping
- [x] Offline and live HTTP validation
