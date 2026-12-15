# SPEC-011B.1 — Survey-sized FITS and invalid-pixel masks

Issue #25; parent #24 remains open for independent known-object recovery (011B.2).

## Acceptance
- Increase image bounds to 3072 pixels per side, 6,000,000 pixels per science/master image, preserving 16 MiB per input file, 64 MiB total input and 512 MiB committed store limits. Bound output staging incrementally; no arbitrary image resizing/cropping. Process one science image at a time. Audit real peak RSS with resource.getrusage; target <= 1.5 GiB for four PS1 frames on Linux.
- Preserve original bytes and SHA. Mask integer BLANK before physical scaling, nonfinite physical values, and nonzero integer DQ from matching EXTVER (unique compatible DQ; reject ambiguity or shape mismatch). No interpolation or invented measurements. Explicit uint8 MASK extension (1 invalid, 0 valid) and NaN in invalid science pixels; hash whole normalized FITS, record per-reason counts and union count. Existing normalized single-HDU files remain readable. Require >=90% valid pixels for each image, reject fully invalid/mostly invalid; calibration masters must be finite/unmasked for this iteration (reject otherwise); retain calibrated raw arithmetic and reject nonpositive flat. Display invalid pixels distinctly, never use display PNG for detection. Preserve existing observation manifest schema with additive fields and exact original file metadata.
- Mask-aware tile robust statistics ignore invalid pixels; invalid regions excluded from peak selection and centroid aperture (including Gaussian support); do not treat masked values as measured zeros. Preserve unchanged algorithm/settings on all-valid pixels. Re-run SPEC-011 fixed 12-case benchmark and archive injection; require previous 8 TP, zero FP/FN and same centroid errors within 1e-8 arcsec. New fixed masked tests cover BLANK scaling, NaN, DQ, mask aperture rejection, valid source away from mask, incompatible DQ, invalid fraction, pixel cap, existing legacy FITS.
- Independently audit four pinned PS1 set203 originals and verify SHA-1 blob and SHA-256 from SPEC-011; ingest all, preserve mask counts and WCS/times, validate normalized data/checksums. Run unchanged default detector; record result or explicit limit failure (crowding/cap etc), not silently change thresholds, not claim identity. Archive manifest, report or blocker, resource and timing, not bulk FITS in Git. For browser review expose masked count and preview. Browser and offline regression evidence required.
- No claims of real asteroid detection until 011B.2, which must predeclare independently queried topocentric truth, inclusion criteria, positional tolerance and account for unmatched and missed objects. If default source caps prevent association, record separate algorithmic iteration before matching. No tuning on reference truth.

## Plan
1. Add explicit mask-aware FITS reader and output convention, maintain legacy strict reader for old tests/callers.
2. Update ingestion, preview, normalized loader and detector; enforce quotas and bounds.
3. Add unit/regression/browser tests and real compatibility workflow.
4. Record results and merge iteration only after acceptance. Keep parent issue open.

## Non-goals
DQ-bit-specific instrument policies, masked master-frame calibration, plate solving, larger mosaics, catalog matching, orbit fitting, scientific publication.

## Iteration checkpoint after first live run
The first run (49526305089) demonstrated the masks and larger frame support in unit tests but uncovered two independent blockers: the full PS1 header is rejected by WCSLIB as singular, and applying the previously ignored HST DQ extension masks pixels inside all four historical injection apertures (4/7/4/5 masked pixels within 17x17 windows). Do not remove DQ masks or retune injection locations to make the earlier experiment pass. Preserve the earlier experiment as an explicit legacy regression using the exact frozen normalized background without DQ (historical input contract), and record the mask-aware replay separately as a missed injected object if it remains blocked. The PS1 WCS interpretation needs a bounded diagnostic and documented source-coordinate convention before compatibility can be accepted; do not infer missing coefficients or silently replace a failed solution. If necessary, separate WCS normalization into a further iteration. Parent #24 remains open.
