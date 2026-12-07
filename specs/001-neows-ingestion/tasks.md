# Tasks
- [x] Define requirements and acceptance criteria.
- [x] Define technical design and output schema.
- [x] Implement date windows and retry policy.
- [x] Implement sanitized snapshot storage and resume.
- [x] Implement encounter normalization and CSV.
- [x] Add offline acceptance tests.
- [x] Execute offline tests and record results.
- [x] Perform live NASA sample ingestion and inspect output.
- [ ] Review and merge.

Offline CI: GitHub Actions run 47939923464 passed on Python 3.10 and 3.12. Live smoke run 47940206524 succeeded: 1 Earth encounter for 2025-01-01; CSV row count, date, and SHA-256 integrity verified. Local DNS access remains blocked; live validation used GitHub Actions.
