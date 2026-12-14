# SPEC-010: FITS observation ingestion and calibration

Issue #20. Build the observation-set input layer for the moving-object detector (SPEC-011).

## Acceptance
- Local immutable observation sets of 1–12 science FITS images, bounded to 16 MiB per file, 64 MiB total, 2048x2048 pixels and 16 HDUs. Only uncompressed FITS with a selected 2D numeric image HDU; no cubes, compressed HDUs, remote arbitrary URLs or path traversal. Require valid finite 2D celestial ICRS WCS and explicit exposure start DATE-OBS (UTC) plus positive EXPTIME seconds; derive mid-exposure UTC JD. Reject duplicate epochs, incompatible dimensions, invalid WCS, nonfinite image pixels and metadata. Support primary or extension image with metadata from primary and selected extension. Require equatorial RA/DEC WCS, celestial frame ICRS (or explicit FK5 J2000 converted with Astropy); no fabricated astrometry.
- Accept either pre-calibrated science declared by user, or raw science with master bias, bias-subtracted master dark in ADU/s and normalized master flat. Apply (raw-bias-dark_rate*exposure)/flat; validate same shape, finite and strictly positive flat; preserve floating point calibrated image and WCS without interpolation or sky registration. Explicitly label user declarations, not independently verified. Do not silently calibrate unknown data.
- Archive original science/calibration bytes, SHA-256, observation metadata, processing assumptions, calibrated FITS output with explicit provenance and lossless float64 pixels, PNG preview with percentile stretch (display only). Generate ordered manifest and verify output hashes; atomic commit into locally configured store (default data/observations), no partial sets. Store not exposed as static paths; list, retrieve manifest, preview and calibrated FITS via ID-validated endpoints. Limit parallel ingestion and bounded total storage per store (default 512 MiB).
- Add local web observation workspace integrated with existing prediction UI: select multiple FITS, choose science mode and calibration masters, inspect sorted exposure times, preview selected frame and download calibrated FITS, reopen stored sets. No fake detections.
- Provide CLI local ingestion and a narrowly scoped real public archive validation fixture (WCS-bearing ground-based calibrated images, or NASA/ESA archive science exposure with documented timestamp conversion when needed). Preserve original public archive files and provenance for live verification; do not mutate source timestamps or fabricate WCS. If archive access fails, report separately, no claim of live pass. Unit/integration tests using synthetic FITS include calibration arithmetic, WCS round trip, ordering, malformed/time errors, checksums, size limits, atomicity and API access. Browser validation for upload/preview/list. Record actual results.
- All existing research, API and web features preserved. No public deployment.

## Plan
1. Define FITS contract and bounded local storage.
2. Implement parser, calibration, manifest, CLI and API.
3. Add observation workspace; test with synthetic fixtures and real archive exposure.
4. Record evidence and merge after acceptance.

## Non-goals
Blind plate solving, raw master-frame construction, photometric calibration, stacking, reprojection, motion detection, candidate attribution, observatory automation, orbit determination, public upload service. Unknown timing/WCS must be rejected, not inferred.

## Acceptance status
Implemented and validated on synthetic fixtures, Chromium and a real public HST calibrated exposure. See [validation.md](validation.md). Public archive search is deferred; the live validation acquires a fixed known archive product.
