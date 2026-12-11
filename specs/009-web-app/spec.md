# SPEC-009: Interactive asteroid prediction web application

Issue #18. Deliver the local-first user interface on top of SPEC-008, without replacing the validated orbital engine.

## Acceptance criteria
- Serve a responsive web app at / from the same FastAPI process; static assets served locally, no CDN, external runtime or API key. Existing API and OpenAPI remain accessible.
- Search a small explicitly curated catalog of known numbered asteroids by name/number, or enter any canonical numbered asteroid directly. No claim of comprehensive search or discovery. Select a Gregorian TDB date, horizon 1–30 days and RK4 resolution (4 or 96 steps/day). Default a reproducible historical example. Submit to /v1/propagate and handle loading, invalid input, upstream failure and concurrency; prevent duplicate in-flight requests. No fabricated results.
- Show a true 3D orthographic projection of the returned Cartesian trajectories using an interactive canvas (drag to rotate, wheel/buttons zoom, reset, keyboard controls, responsive drawing). Initial scale auto-fits asteroid and inner planets, optional outer planets; equal axis scales, explicit AU units, point markers enlarged for visibility; draw only sampled arcs, not full inferred orbits. Sun, planetary barycenters and asteroid, active daily sample, actual positions relative to Sun, no invented ephemerides. A slider and play/pause advance discrete daily samples with no interpolation. Respect reduced motion by not autoplaying.
- Display daily Earth–Moon barycenter distance chart, selected date/position/velocity, sampled minimum and boundary warning, numerical method, frame/time scale, limitations and provenance; export original API JSON and daily CSV. No risk score or continuous closest-approach claim.
- Accessible labels, focus, text equivalents, meaningful status, mobile layout and no external network except server-side Horizons calls. No public deployment.
- Offline API/static tests and browser end-to-end tests exercising search, arbitrary number, request parameters, error recovery, sample controls, chart, zoom/rotation, downloads and mobile viewport. Separate real browser-to-API-to-Horizons smoke for Eros, verifying returned samples and visible results. Archive screenshots in CI; document actual evidence and limitations.

## Plan
1. Define UX, catalog and coordinate/projection conventions.
2. Serve static UI and implement prediction request lifecycle and rendering.
3. Add unit/static and Playwright browser tests; run real browser smoke separately.
4. Record evidence, update roadmap and merge only after passing.

## Non-goals
Full catalog search, sky-image detection, orbit determination, uncertainty, complete orbital paths, continuous closest approach, deployment/authentication, scientific publication. These remain later work.

## Acceptance status
Implemented and validated on Chromium, including live backend/JPL smoke. See [validation.md](validation.md). No public deployment or discovery claims.
