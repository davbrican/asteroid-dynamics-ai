# Product roadmap

The primary goal is a usable asteroid detection and trajectory prediction application. Research supports product development rather than being a prerequisite for publication. Preserve all earlier experiments, negative results, code, specifications and artifacts. Original research publication issue #8 remains open and deferred; no submission or paper publication is required.

| Spec | Product deliverable | Status |
|---|---|---|
| 001–007 | Validated research prototype: data, propagation, ML, evaluation | Complete; research retained |
| 008 | Versioned known-asteroid prediction API | Complete (local MVP) |
| 009 | Interactive web app, asteroid search and 3D orbital visualization | Complete (local MVP) |
| 010 | Astronomical image ingestion and calibration | Complete (local MVP) |
| 011 | Moving-object candidate detection and association | Complete (bounded local MVP; synthetic/injection validation) |
| 011B.1 | Survey-sized FITS and invalid-pixel masks | Complete (real PS1 input compatibility; issue #25) |
| 011B.2 | Crowded survey-field association | Complete (six unverified tracks on real PS1 sequence; issue #27) |
| 011B.3 | Independent known-asteroid recovery and astrometric validation | Priority next (parent #24; required before SPEC-012) |
| 012 | Orbit determination from observations | Planned |
| 013 | Integrated detection-to-prediction workflow | Planned |
| 014 | Uncertainty propagation and experimental encounter notifications | Planned |

Prioritize a local working application. Use classical N-body propagation as the default until ML demonstrates added value. Detection and orbit determination require separate image/observation inputs and evaluation; NASA NeoWs alone cannot discover unknown objects. Distinguish candidate detection, established orbit, forecast, and uncertainty. No operational impact-risk or confirmed-discovery claims. Future academic work is optional and requires separate owner approval.
