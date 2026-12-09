# Technical plan

Implement standard-library asteroid_dynamics.horizons CLI using urllib, CSV, datetime/date and Decimal for Julian dates. Use JSON format and verify Horizons API signatures 1.2 and 1.3 (1.2 observed live; 1.3 documented). Parse only the CSV block between $$SOE and $$EOE; validate header metadata before parsing. Restrict dates to two through 31 inclusive Gregorian days from 1583. Derive midnight TDB JD from Gregorian date ordinal plus 1721424.5, not a UTC timestamp. Preserve numeric values as binary64 for downstream simulation. Query numbered asteroids sequentially with bounded timeout and no parallel requests. Do not retry permanent service errors automatically.

Store one raw JSON response per target plus states.csv and manifest.json with explicit provenance and checksums; reuse existing ingestion atomic write helpers. Keep output under ignored data/. Test wrong metadata, malformed data, duplicate/missing epochs, partial acquisition and CLI. Run live smoke via GitHub Actions on feature branch (3 requests), publish aggregate validation only, then integrate after CI.

Source: https://ssd-api.jpl.nasa.gov/doc/horizons.html and https://ssd.jpl.nasa.gov/horizons/manual.html.
