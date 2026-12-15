# Asteroid Dynamics AI

Software platform for asteroid detection and orbital trajectory prediction using astronomical observations, public NASA/JPL data, numerical physics and machine learning where validated. The first seven specifications form the research and prediction-engine foundation; product development is now the priority.

## Supporting research question
Can a learned surrogate accelerate numerical orbital propagation while maintaining a quantified level of accuracy on held-out asteroids and time horizons?

## Scope and limitations
NASA NeoWs is the initial data source, not a discovery image archive. Use JPL Horizons and the Small-Body Database for reference trajectories, consistent state vectors and orbital uncertainties as needed. This is not an operational impact-risk assessment system and is not affiliated with NASA or ESA.

## Roadmap
- [x] Collect and version a sample of NeoWs close-approach data (bounded live smoke test).
- [x] Inspect encounter units, dates and epochs, missing values and selection biases (SPEC-002; orbital-state epochs remain in SPEC-003).
- [x] Obtain reference states from JPL Horizons in a consistent frame and time scale (SPEC-003).
- [x] Implement and test a two-body baseline, followed by N-body numerical propagation (SPEC-004; bounded live comparison).
- [x] Generate training trajectories and separate test sets by asteroid and time (SPEC-005; bounded pilot and deterministic replay).
- [x] Train a surrogate and compare against classical numerical baselines (SPEC-006; validation only, mixed results).
- [x] Report position and velocity error, close-approach error and runtime, including failure cases (SPEC-007; frozen held-out and supplemental encounter evaluations).
- [x] SPEC-008: Deliver the versioned orbital prediction API (local MVP; live HTTP smoke passed).
- [x] SPEC-009: Interactive web app and 3D trajectory visualization (local MVP; browser validation passed).
- [x] SPEC-010: FITS observation ingestion and calibration (local MVP; real archive and browser validated).
- [x] SPEC-011: Moving-source candidate detector and review (bounded local MVP; synthetic and archive-background injection validated).
- [x] SPEC-011B.1: Survey-sized FITS and invalid-pixel masks (four real PS1 frames ingested and verified; issue #25).
- [x] SPEC-011B.2: Crowded survey-field association (full real PS1 report with six unverified candidates; issue #27).
- [ ] SPEC-011B.3: Independent known-asteroid recovery (parent issue #24; required before orbit determination).
- [ ] SPEC-012–014: Orbit determination, integrated workflows and uncertainty.
- Deferred research publication: original issue #8 remains open; no publication is required for the product.

See the [product roadmap](docs/roadmap.md).

## Data sources
- NASA Open APIs: https://api.nasa.gov/
- JPL Horizons: https://ssd.jpl.nasa.gov/horizons/
- JPL SBDB API: https://ssd-api.jpl.nasa.gov/doc/sbdb.html

## First experiment
Python 3.10+; no third-party dependencies for the initial ingestion script.

```bash
export NASA_API_KEY=DEMO_KEY
PYTHONPATH=src python -m asteroid_dynamics.neows 2025-01-01 2025-01-07 --output data/raw/neows.json
PYTHONPATH=src python -m unittest discover -s tests
```

Replace `DEMO_KEY` with your own NASA API key when needed. Never commit credentials or raw bulk datasets. The initial script fetches one date window only; the scientific model is not implemented yet.

## Reproducible multi-window ingestion (SPEC-001)

```bash
PYTHONPATH=src python -m asteroid_dynamics.ingest 2025-01-01 2025-01-31 --output data/neows-2025-01
# Resume after an interruption using the same dates and directory:
PYTHONPATH=src python -m asteroid_dynamics.ingest 2025-01-01 2025-01-31 --output data/neows-2025-01 --resume
```

The output includes sanitized raw window snapshots, a deduplicated Earth encounter CSV and a manifest with SHA-256 digests and retrieval timestamps. Use a new directory for a fresh snapshot. Do not treat currently calculated historical encounters as historical prediction snapshots.

Development follows [SDD](AGENTS.md). See [SPEC-001](specs/001-neows-ingestion/spec.md) for acceptance criteria. Offline tests and a bounded live NASA smoke test passed in GitHub Actions. A representative bulk dataset is still required for scientific analysis.

## Exploratory analysis (SPEC-002)

```bash
PYTHONPATH=src python -m asteroid_dynamics.ingest 2025-01-01 2025-01-30 --output data/live-eda
PYTHONPATH=src python -m asteroid_dynamics.eda data/live-eda --output data/live-report
```

Produces JSON, Markdown and SVG histogram reports after verifying manifest and snapshot integrity. See [validation results](specs/002-neows-eda/validation.md) for the real 30-day experiment and limitations. Invalid or duplicate rows withhold scientific statistics and cause a nonzero exit code.

## Reference trajectories (SPEC-003)

```bash
PYTHONPATH=src python -m asteroid_dynamics.horizons 2025-01-01 2025-01-08 --targets 433 99942 101955 --output data/horizons-sample
```

Produces validated heliocentric geometric Cartesian states with ICRF axes, TDB Julian epochs, km and km/s. Use a new empty directory; daily sampling accepts 2–31 days and up to 10 numbered minor planets per run. See [validation results](specs/003-horizons-states/validation.md) for the real 24-state sample, provenance and limitations. Reference ephemerides are computed, not independent observations.

## Classical orbital propagation (SPEC-004)

```bash
PYTHONPATH=src python -m asteroid_dynamics.horizons 2025-01-01 2025-01-08 --targets 1 2 3 4 5 6 7 8 --kind planetary_barycenter --output data/planets-sample
PYTHONPATH=src python -m asteroid_dynamics.benchmark data/horizons-sample --steps-per-day 96
PYTHONPATH=src python -m asteroid_dynamics.benchmark data/horizons-sample --planetary-directory data/planets-sample --steps-per-day 96
```

Compare Sun-only and eight-planet Newtonian propagation using RK4 and velocity Verlet. Only initial ephemeris states seed the integrators. See [validation](specs/004-orbital-propagation/validation.md) for the 252 comparisons, errors, runtime and limitations. The ML surrogate is not implemented yet.

## Orbital learning dataset (SPEC-005)

```bash
config=specs/005-training-dataset/pilot.json
PYTHONPATH=src python -m asteroid_dynamics.dataset acquire "$config" --output data/dataset-source
PYTHONPATH=src python -m asteroid_dynamics.dataset build "$config" --source data/dataset-source --output data/dataset-pilot
PYTHONPATH=src python -m asteroid_dynamics.dataset verify data/dataset-pilot
```

Separate train/validation/test CSVs have explicit feature, teacher, reference and metadata roles. Use only declared features, fit any transformations on train only, and reserve test for final evaluation. Build runs entirely offline from frozen source snapshots; use a new output directory. The pilot has 195 examples from 12 asteroids, three disjoint windows and eight distinct forecast horizons. See [validation](specs/005-training-dataset/validation.md) for hashes, discrepancy metrics and limitations. The pilot is insufficient for generalizable ML training; scale the corpus before drawing scientific conclusions. Archive frozen sources outside Git for reproducibility after CI artifact expiration.

## Neural orbital surrogates (SPEC-006)

```bash
pip install -r requirements-ml.txt
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
config=specs/006-ml-surrogate/corpus.json
PYTHONPATH=src python -m asteroid_dynamics.dataset acquire "$config" --output data/ml-source
PYTHONPATH=src python -m asteroid_dynamics.dataset build "$config" --source data/ml-source --output data/ml-dataset
PYTHONPATH=src python -m asteroid_dynamics.surrogate data/ml-dataset --output data/ml-models
```

Train two deterministic 55-64-64-6 NumPy MLPs on 880 training rows and select epochs on 208 validation rows; 216 test examples were reserved for SPEC-007. The residual model meets exploratory validation objectives against full RK4, but is less accurate than the cheap Sun-only baseline. See [validation](specs/006-ml-surrogate/validation.md) and [observed metrics](specs/006-ml-surrogate/observed.json). Archive the frozen corpus and checkpoints outside Git. The manual surrogate workflow optionally accepts an earlier workflow run ID to reproduce checkpoints from its frozen artifact.

## Frozen held-out scientific evaluation (SPEC-007)

Use the exact SPEC-006 frozen dataset and checkpoints from workflow run 48755333800. The [evaluation workflow](.github/workflows/evaluation-live.yml) verifies hashes, fetches Earth-center reference states, scores 216 test forecasts without training and archives row-level errors. The [supplemental workflow](.github/workflows/encounter-live.yml) evaluates six separately selected JPL CAD encounter windows without changing models. See [validation](specs/007-heldout-evaluation/validation.md) and [observed metrics](specs/007-heldout-evaluation/observed.json). The coarse full N-body RK4 implementation is ~24x faster than the fine teacher with similar errors against Horizons in the primary cohort. Neither learned model demonstrates incremental benefit over the cheap Sun-only baseline. Daily-grid encounter metrics are not continuous-time predictions or impact-risk estimates. Archive frozen inputs and artifacts outside Git; no model weights or raw bulk data are committed.

## Local prediction API (SPEC-008)

```bash
pip install -r requirements-api.txt
PYTHONPATH=src python -m uvicorn asteroid_dynamics.api:app --host 127.0.0.1 --port 8000
```

Open http://127.0.0.1:8000/docs for interactive OpenAPI documentation. POST /v1/propagate accepts a numbered asteroid, initial TDB date and 1–30 days; POST /v1/propagate/state accepts manually supplied geometric heliocentric ICRF vectors. The default 4-step/day N-body RK4 engine returns daily states and sampled Earth-Moon barycenter distances. It does not detect unknown objects or calculate impact risk. Keep the service local until authentication, quotas and deployment controls are implemented.

See [API validation](specs/008-prediction-api/validation.md) for the actual smoke result, endpoint example and limits.

## Interactive web workspace (SPEC-009)

Start the same local API command above and open http://127.0.0.1:8000. Search the curated known-asteroid catalog or enter any canonical numbered asteroid, choose a TDB date, 1–30 days and RK4 resolution, and run a real prediction. Rotate/zoom the equal-scale 3D projection, inspect daily state vectors and Earth–Moon barycenter distances, and export JSON or CSV. The UI is served locally, with no external frontend dependencies. See [browser validation](specs/009-web-app/validation.md), including real Eros smoke evidence, screenshots and limitations. The app does not discover unknown asteroids yet; image ingestion begins in SPEC-010.

## Observation workspace (SPEC-010)

Install the updated requirements-api.txt and start the same local server. Open http://127.0.0.1:8000/observations. Upload compatible uncompressed FITS science frames with valid UTC exposure metadata and equatorial WCS; declare calibrated inputs or supply bias, bias-subtracted dark rate and normalized flat masters. Original and calibrated FITS, manifests and PNG previews are saved in the bounded local store. See [validation and CLI instructions](specs/010-image-ingestion/validation.md). Real public MAST/Hubble ingestion and Chromium upload/reopen tests passed. No moving-object detection yet; SPEC-011 will consume these observation sets.

## Moving-source detection (SPEC-011)

Install the updated requirements-api.txt, start the local server and open http://127.0.0.1:8000/observations. Open a compatible 3–12-exposure set, run the detector, inspect unverified moving-source tracklets and export JSON. Default processing uses robust source extraction, WCS-aware stationary rejection and bounded linear association. The fixed synthetic cohort recovered all 8 injected objects and returned no candidates in 4 null controls; real HST-background injection passed. The separate real Pan-STARRS1 input audit failed compatibility (dimensions and BLANK pixels), so real asteroid recovery is not established. See [validation](specs/011-moving-object-detection/validation.md) and [priority follow-up](https://github.com/davbrican/asteroid-dynamics-ai/issues/24). No discovery, orbital solution or risk claims.

## Survey masks (SPEC-011B.1)

The local observation workspace now accepts bounded survey frames (up to 3072px per side and 6,000,000 pixels) and preserves invalid science pixels as NaN plus a uint8 MASK extension. Pink preview pixels are invalid, not measured flux. Four real PS1 practice images now ingest and verify correctly. The unchanged detector stops at its source cap on these real images; crowded-field association and independent astrometric recovery remain pending. See [validation](specs/011b-survey-masks/validation.md). No known asteroid recovery is established.

## Crowded-field detector (SPEC-011B.2)

The local detector now scales to bounded crowded survey fields with global KD-tree searches and exact anchor pruning. Four real PS1 practice-set frames produced six unverified candidate tracklets from 11,167 source measurements in about 18 seconds on CI. The fixed synthetic and legacy regressions remain intact. See [validation](specs/011b2-crowded-fields/validation.md). Known-object matching and independent astrometric validation are still required (011B.3); these are not confirmed asteroid detections.
