# Development constitution

Use specification-driven development (SDD) for every feature.
1. Write a numbered specification with requirements, non-goals and measurable acceptance criteria.
2. Write a technical plan and task checklist before implementation.
3. Implement tests and production code on a feature branch.
4. Run offline tests, report live validation separately, and link the specification in a pull request.
5. Update the specification whenever behavior changes. Do not mark requirements verified without evidence.

Scientific principles: preserve source provenance and units; avoid data leakage; compare against numerical baselines; report uncertainty, failure cases and limitations. No operational impact-risk claims. Never commit secrets, raw bulk data or trained model weights. Python code and repository documentation are in English.

Product direction: prioritize a usable detection and prediction application and incremental working software releases. Preserve prior scientific work and negative results. Academic publication is deferred unless the owner explicitly requests it. Follow docs/roadmap.md. Prefer validated physics as the production default unless a learned model demonstrates incremental value.
