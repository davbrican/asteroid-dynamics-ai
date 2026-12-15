"""Fixed held-out synthetic detection cohort; report every case, no per-case tuning."""
import json
from pathlib import Path
import tempfile
import time

from astropy.coordinates import SkyCoord
import numpy as np

from asteroid_dynamics.detection import detect_set,Settings
from asteroid_dynamics.observations import ingest_set
from detection_fixture import CASES,make_sequence


def score(report,truth):
    by_frame={t["frame_id"]:t for t in truth}
    matched=False
    errors=[]
    tp=fp=0
    for candidate in report["candidates"]:
        distances=[]
        for d in candidate["detections"]:
            t=by_frame.get(d["frame_id"])
            if t:
                a=SkyCoord(d["ra_icrs_deg"],d["dec_icrs_deg"],unit="deg")
                b=SkyCoord(t["ra_icrs_deg"],t["dec_icrs_deg"],unit="deg")
                distances.append(float(a.separation(b).arcsec))
        if not matched and len(distances)>=3 and len(distances)==len(candidate["detections"]) and max(distances)<=2:
            tp+=1;matched=True;errors.extend(distances)
        else:
            fp+=1
    return {"tp":tp,"fp":fp,"fn":int(bool(truth) and not matched),"centroid_errors_arcsec":errors}


def main():
    output=Path("data/detection-evaluation")
    output.mkdir(parents=True,exist_ok=True)
    records=[]
    with tempfile.TemporaryDirectory() as temp:
        for case in CASES:
            inputs,truth=make_sequence(case)
            manifest=ingest_set(Path(temp),inputs,source={"kind":"synthetic_fixed_protocol","seed":case[0]})
            start=time.perf_counter()
            report=detect_set(Path(temp),manifest["set_id"],Settings())
            elapsed=time.perf_counter()-start
            scores=score(report,truth)
            record={"seed":case[0],"motion_px_per_120s":case[1],"brightness_sigma":case[2],
                    "missing_frame":case[3],"truth":truth,"report":report,"runtime_s":elapsed,**scores}
            records.append(record)
            print("DETECTION_CASE",json.dumps({k:v for k,v in record.items() if k not in ("truth","report")}))
    tp=sum(r["tp"] for r in records)
    fp=sum(r["fp"] for r in records)
    fn=sum(r["fn"] for r in records)
    errors=[x for r in records for x in r["centroid_errors_arcsec"]]
    result={"cohort":12,"positive_sequences":8,"null_sequences":4,"tp":tp,"fp":fp,"fn":fn,
            "precision":tp/max(tp+fp,1),"recall":tp/max(tp+fn,1),
            "null_fp":sum(r["fp"] for r in records if r["motion_px_per_120s"] is None),
            "centroid_rms_arcsec":float(np.sqrt(np.mean(np.square(errors)))) if errors else None,
            "max_centroid_error_arcsec":max(errors,default=None),
            "median_runtime_s":float(np.median([r["runtime_s"] for r in records]))}
    (output/"evaluation.json").write_text(json.dumps({"summary":result,"cases":records},indent=2,allow_nan=False))
    print("DETECTION_EVAL",json.dumps(result))
    assert result["recall"]>=.875 and result["precision"]>=.875 and result["null_fp"]==0


if __name__=="__main__":
    main()
