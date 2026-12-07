# Asteroid Dynamics AI

Independent research project exploring physics-based and machine-learning approaches to near-Earth asteroid orbital dynamics using public NASA/JPL data.

## Research question
Can a learned surrogate accelerate numerical orbital propagation while maintaining a quantified level of accuracy on held-out asteroids and time horizons?

## Scope and limitations
NASA NeoWs is the initial data source, not a discovery image archive. Use JPL Horizons and the Small-Body Database for reference trajectories, consistent state vectors and orbital uncertainties as needed. This is not an operational impact-risk assessment system and is not affiliated with NASA or ESA.

## Roadmap
- [ ] Collect and version a sample of NeoWs close-approach data.
- [ ] Inspect units, orbital epochs, missing values and selection biases.
- [ ] Obtain reference states from JPL Horizons in a consistent frame and time scale.
- [ ] Implement and test a two-body baseline, followed by N-body numerical propagation.
- [ ] Generate training trajectories and separate test sets by asteroid and time.
- [ ] Train a surrogate and compare against classical numerical baselines.
- [ ] Report position and velocity error, close-approach error and runtime, including failure cases.
- [ ] Publish reproducible experiments and document limitations.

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
