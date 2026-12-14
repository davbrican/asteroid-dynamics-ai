# SPEC-010 validation

## Evidence

- [Offline CI](https://github.com/davbrican/asteroid-dynamics-ai/actions/runs/49291422907): 64 tests passed on Python 3.10 and 3.12. Tests cover calibration arithmetic, WCS round trip, exposure ordering, originals and hashes, checksum corruption, invalid timing/shape/pixels/flat, limits, atomic cleanup and upload/preview/download/list API. An intermediate implementation commit failed because the prior web test still expected API version 0.9.0; the test was updated alongside the 0.10.0 release and the complete suite passed.
- [Browser and public archive validation](https://github.com/davbrican/asteroid-dynamics-ai/actions/runs/49291423065): both jobs passed at commit `93ab1f130f4c2ef5b83a52e24fab268531508a55`. Chromium submitted two synthetic science exposures in reverse time order plus three master FITS files, verified chronological ordering and PNG preview, downloaded calibrated FITS, reopened a stored set after reload, and checked a 390px mobile viewport with zero page exceptions. [Browser evidence](https://github.com/davbrican/asteroid-dynamics-ai/actions/runs/49291423065/artifacts/16752268883).
- Real archive smoke downloaded the unmodified public Hubble WFC3/IR calibrated FLT exposure `icqtbbc0q_flt.fits` from MAST (https://mast.stsci.edu/api/v0.1/Download/file?uri=mast:HST/product/icqtbbc0q_flt.fits). The example is documented in the [STScI WFC3 notebook](https://spacetelescope.github.io/hst_notebooks/notebooks/WFC3/ir_ima_visualization/IR_IMA_Visualization_with_an_Example_of_Time_Variable_Background.html). Auto-selected science HDU 1, 1014×1014 pixels, ICRS WCS, exposure 1402.936768 s, mid-exposure UTC 2015-11-13T09:24:57.468. Original SHA-256 `21b2876584378b9ccaa6fcc012c2a724d26f4a4c87aa68df74a5d52719824ace`; normalized float64 FITS SHA-256 `b5216b403cfae6575a823edf1908bbe089b7174bf6e24e9d444e8f80f7c04898`. [Real archive artifact](https://github.com/davbrican/asteroid-dynamics-ai/actions/runs/49291423065/artifacts/16753112685) contains original FITS, normalized image, preview and manifest. This is a real single exposure, not a moving-object sequence or detection test. Both artifacts have 30-day retention; archive outside Git.

## Local usage

```bash
python -m pip install -r requirements-api.txt
PYTHONPATH=src python -m uvicorn asteroid_dynamics.api:app --host 127.0.0.1 --port 8000
```

Open http://127.0.0.1:8000/observations. Select 1–12 science FITS, declare already calibrated or provide the three master files (bias in ADU, bias-subtracted dark rate ADU/s, positive normalized flat). The workspace lists stored sets, displays the chronological frames and selected celestial/time metadata, and downloads the calibrated FITS. For local CLI:

```bash
PYTHONPATH=src python -m asteroid_dynamics.observations frame1.fits frame2.fits --mode calibrated
# Raw science with user-provided masters:
PYTHONPATH=src python -m asteroid_dynamics.observations frame1.fits frame2.fits --mode raw --bias bias.fits --dark dark-rate.fits --flat flat.fits
```

Use --hdu for a specific shared science HDU index; otherwise select the sole 2D image or unique SCI extension. The HTTP multipart endpoint POST /v1/observations accepts repeated science fields, mode and optional hdu plus bias/dark/flat in raw mode. Default store data/observations; override ASTEROID_OBSERVATIONS_DIR. This is local-first, immutable storage (no web deletion or public upload service). Input limits are 16 MiB/file, 64 MiB total, 2048 pixels per side, 12 science frames and 512 MiB committed store quota. A POSIX file lock serializes CLI/server writes. The PNG is display-only, the normalized FITS retains float64 pixel values and supported WCS. Precalibrated science is an identity transformation after FITS physical-value scaling. The raw formula is tested; calibration master units and normalization are declarations, not independently established.

## Limits and next step

No blind plate solving, bad-pixel/DQ mask application, image registration, photometric calibration, moving-object detection or astrometric residual validation against a star catalog. WCS and timing metadata come from source headers; UTC is the default when TIMESYS is absent, and DATE-OBS is assumed exposure start (including separate TIME-OBS where supplied). The real HST example validates the file pipeline, not detection performance; observer position and observatory location must be validated before orbit determination. Lookup-table WCS distortions and compressed FITS are unsupported. Full archive discovery/interactive download is not implemented; acquire compatible public FITS separately and upload or use CLI. The live test implements a fixed, bounded public archive acquisition. Existing orbital prediction and all research remain intact.

## Acceptance

- [x] FITS ingestion, exposure and celestial WCS validation
- [x] Raw master calibration and declared calibrated mode
- [x] Atomic local archive, hashes, float64 FITS and display preview
- [x] Local web and CLI workflows
- [x] Offline, browser and public archive validation
