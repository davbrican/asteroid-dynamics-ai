"""Validate numerical reproducibility of frozen-corpus training across CPU runners."""
import argparse
import json
from pathlib import Path

import numpy as np

from .ingest import digest
from .surrogate import KINDS

RTOL = 1e-9
ATOL = 1e-10
ARRAY_KEYS = ("x_mean", "x_scale", "y_mean", "y_scale")


def compare_checkpoints(original, replay):
    exact_keys = ("schema_version", "kind", "settings", "feature_names", "best_epoch")
    for key in exact_keys:
        if original[key] != replay[key]:
            raise ValueError("Checkpoint metadata differs: " + key)
    for key in ARRAY_KEYS:
        np.testing.assert_allclose(replay[key], original[key], rtol=RTOL, atol=ATOL)
    if len(original["params"]) != len(replay["params"]):
        raise ValueError("Checkpoint layer count differs")
    for a,b in zip(original["params"],replay["params"]):
        np.testing.assert_allclose(b,a,rtol=RTOL,atol=ATOL)
    np.testing.assert_allclose(replay["best_validation_loss"],original["best_validation_loss"],
                               rtol=RTOL,atol=ATOL)


def compare_runs(original, replay):
    original,replay = Path(original),Path(replay)
    report = {}
    for kind in KINDS:
        a,b = original/f"{kind}.json",replay/f"{kind}.json"
        compare_checkpoints(json.loads(a.read_text()),json.loads(b.read_text()))
        h1,h2 = original/f"{kind}-history.json",replay/f"{kind}-history.json"
        h1_data,h2_data = json.loads(h1.read_text()),json.loads(h2.read_text())
        if [r["epoch"] for r in h1_data] != [r["epoch"] for r in h2_data]:
            raise ValueError("Epoch histories differ")
        for key in ("train_loss","validation_loss"):
            np.testing.assert_allclose([r[key] for r in h2_data],[r[key] for r in h1_data],
                                       rtol=RTOL,atol=ATOL)
        report[kind] = {"checkpoint_sha256_original":digest(a),"checkpoint_sha256_replay":digest(b),
                        "checkpoint_byte_identical":digest(a)==digest(b),
                        "history_byte_identical":digest(h1)==digest(h2)}
    return {"rtol":RTOL,"atol":ATOL,"models":report}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("original",type=Path)
    parser.add_argument("replay",type=Path)
    args = parser.parse_args()
    print("FROZEN_REPLAY",json.dumps(compare_runs(args.original,args.replay),sort_keys=True))


if __name__=="__main__":
    main()
