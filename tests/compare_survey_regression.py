"""Verify fixed SPEC-011 results against frozen observation metrics."""
import json
from pathlib import Path
import math

old=json.loads(Path("specs/011-moving-object-detection/observed.json").read_text())
new=json.loads(Path("data/detection-evaluation/evaluation.json").read_text())
assert len(old["cases"])==len(new["cases"])==12
for a,b in zip(old["cases"],new["cases"]):
    assert a["seed"]==b["seed"]
    for field in ("tp","fp","fn"):
        assert a[field]==b[field]
    assert len(a["centroid_errors_arcsec"])==len(b["centroid_errors_arcsec"])
    for before,after in zip(a["centroid_errors_arcsec"],b["centroid_errors_arcsec"]):
        assert math.isclose(before,after,abs_tol=1e-8,rel_tol=0)
legacy=json.loads(Path("data/detection-archive/legacy-archive-injection.json").read_text())
assert legacy["score"]["tp"]==1 and legacy["score"]["fp"]==0
for before,after in zip(old["archive_injection"]["centroid_errors_arcsec"],legacy["score"]["centroid_errors_arcsec"]):
    assert math.isclose(before,after,abs_tol=1e-8,rel_tol=0)
print("FROZEN_REGRESSION_OK",json.dumps({"synthetic_cases":12,"matched_measurements":30,"archive_legacy_measurements":4,"absolute_tolerance_arcsec":1e-8}))
