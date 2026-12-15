# SPEC-011 validation

## Implemented behavior

The detector works directly on verified normalized FITS files from SPEC-010, not display previews. Local tile median/MAD background, Gaussian-smoothed peaks, weighted centroids, compact-source moments and aperture SNR proxy reject many non-point artifacts. WCS converts each source to ICRS and a shared gnomonic tangent plane (east/north arcsec). Dithered images do not require pixel resampling; real exposure times use Astropy Time. Cross-frame stationary-like sources are removed, first/last source pairs seed constant angular-velocity tracks, ambiguous matches and equally supported shared-source hypotheses are rejected. Tracks need at least three detections, >=75% temporal support and both endpoints; the configured motion, displacement and residual limits apply. Source, peak, pair, hypothesis and candidate caps fail closed. These choices favor conservative review rather than maximum recall.

The deterministic report contains the verified input-manifest hash, exact settings, complete compact-source lists, diagnostic counts, candidate coordinates and UTC midpoints, fitted rates and residuals. Identical reports within the same numerical environment are saved once in the separate .detections namespace under the observation store; original sets remain immutable. The API returns report JSON and content-derived ID; local CLI can export a new output file. No confirmation, attribution or orbit fit.

## Evidence

- [Offline CI](https://github.com/davbrican/asteroid-dynamics-ai/actions/runs/49496824058): **70 tests passed** on Python 3.10 and 3.12. Includes the existing 64 tests, plus projection across RA wrap, stationary/transient rejection, missing middle frame, ambiguous and nonlinear track rejection, corrupted input, deterministic report and API validation.
- [Detector validation](https://github.com/davbrican/asteroid-dynamics-ai/actions/runs/49496824096) passed on implementation commit `2abb15eafc6b57a7b8ced9e76d8e963ad9b95dfb`. Default settings were defined before implementation; no per-case tuning. The 12 seeded synthetic cases are a bounded fixed benchmark, not an independent survey population; one case is also used for regression and browser testing. All 48 images have noise, a background gradient, dithered WCS, compact stationary sources, isolated cosmic-ray pixels and a single-frame transient. Eight sequences have one injected moving source, of which two lack one middle measurement; four null sequences have none. Sources are bright and compact, and intentional blending with stars was avoided. Truth is generated separately from measured centroids, using the injected source position and reference WCS. A matched track requires at least three measurements within 2 arcsec of truth with no mismatched frame.
- Results: **8 TP, 0 FP, 0 FN**; precision 100%, recall 100%, four null sequences with zero candidates. Both missing-middle cases recovered. Across 30 matched measurements, centroid RMS relative to injection truth **0.241020 arcsec**, maximum **1.262125 arcsec** (seed 1102); median detector runtime **0.083254 s** per four-frame 128×128 sequence, excluding ingestion. These are sample-only metrics; not an estimate of real survey accuracy. See [observed.json](observed.json) for all 12 results and the [full cohort artifact](https://github.com/davbrican/asteroid-dynamics-ai/actions/runs/49496824096/artifacts/16859345274) for measured tracks and injected truth.
- [Archive background injection](https://github.com/davbrican/asteroid-dynamics-ai/actions/runs/49496824096/artifacts/16857319909): frozen original WFC3/IR exposure from SPEC-010, SHA-256 `21b2876584378b9ccaa6fcc012c2a724d26f4a4c87aa68df74a5d52719824ace`. Unmodified single exposure correctly rejected as insufficient. Four copies of a fixed 192×192 central crop with simulated times and one synthetic compact moving source recovered exactly one track; zero unmatched candidates; four centroid discrepancies 0.0023–0.0046 arcsec. The background is real; the motion and times are synthetic. It is not a real asteroid recovery test.
- [Chromium browser evidence](https://github.com/davbrican/asteroid-dynamics-ai/actions/runs/49496824096/artifacts/16858266346): uploaded a four-frame synthetic FITS set via actual local HTTP, ran detection, reviewed one candidate with four measurements, selected an epoch, verified moving overlay, downloaded JSON, tested 390px mobile with no overflow or page exceptions. First browser attempt (49496412521) failed the mobile width assertion; fixed grid minimum-width and scroll containment, then both reruns passed. Existing prediction browser regression also passed (49496749596).

## Supplemental real FITS audit — validation debt

The separately predeclared [compatibility audit](https://github.com/davbrican/asteroid-dynamics-ai/actions/runs/49496824219) acquired all four real Pan-STARRS1 images of IASC practice set 203, from the pinned [public mirror](https://github.com/sid6767-nemo/asteroid-hunter/tree/9fa26e574d3ff47d6665b2a78c4aff1a995db9fa/data/set203), and verified each Git blob digest. Original practice sets: https://iasc.cosmosearch.org/Home/Astrometrica. Exposures are 45 s each, 2013-03-06 UTC, roughly 21 minutes apart. **0/4 compatible:** each image is 2423×2434 pixels, exceeding the current 2048px-per-side bound, and has 1949, 2344, 2294 or 2197 integer BLANK sentinel pixels. No data were repaired, cropped or passed into the detector. No real asteroid recovery/false-positive result exists for this cohort. [Audit artifact with header and source checksums](https://github.com/davbrican/asteroid-dynamics-ai/actions/runs/49496824219/artifacts/16858036981). The audit workflow passed by faithfully reporting the incompatibility, not by detecting an asteroid. All workflow artifacts expire after 30 days; archive outside Git.

**Follow-up [SPEC-011B issue #24](https://github.com/davbrican/asteroid-dynamics-ai/issues/24) is a priority before SPEC-012:** bounded larger survey frames, explicit mask propagation and mask-aware detection, followed by a real known-object validation with independent reference astrometry. Do not treat successful synthetic metrics as scientific validation. No changes were made to the original SPEC-011 thresholds or synthetic data in response to the audit.

## Local usage

```bash
python -m pip install -r requirements-api.txt
PYTHONPATH=src python -m uvicorn asteroid_dynamics.api:app --host 127.0.0.1 --port 8000
```

Open http://127.0.0.1:8000/observations. Upload or reopen a compatible set of 3–12 exposures, click **Detect moving sources**, select a candidate and inspect the source marker and astrometry at each exposure. Export the report JSON. The UI uses defaults. POST /v1/observations/{set_id}/detect accepts a JSON settings object ({} for defaults), validates the bounded range and returns report_id and report. Use CLI for local deterministic export:

```bash
PYTHONPATH=src python -m asteroid_dynamics.detection SET_ID --output data/tracklets.json
```

## Remaining limitations

Compact isolated sources only, no faint-source shift-and-stack, elongated trails, deblending, bad-pixel masks, catalog identification, independent WCS residual validation, orbit determination or uncertainty. First/last support excludes objects entering/exiting the field; stationary rejection may suppress slow movers, and constant velocity may fail on curved trajectories or acceleration. All measurements are unverified; the fit residual and SNR proxy are not astrometric covariance. No confirmed discovery or risk calculation. Real-world recovery remains outstanding; complete SPEC-011B before orbit determination. Prior research is unchanged.

## Acceptance

- [x] Verified input, common ICRS projection and bounded source extraction
- [x] Stationary and ambiguous-source rejection, conservative tracklet association
- [x] Deterministic reports, CLI and local API
- [x] UI overlay, diagnostics and export
- [x] Fixed synthetic and archive-background injection criteria
- [x] Offline and browser tests
- [x] Supplemental real compatibility audit documented (negative result, follow-up required)
