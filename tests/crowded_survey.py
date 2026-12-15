"""Run scalable detection on pinned real PS1 frames; no identity labels."""
import hashlib
import json
from pathlib import Path
import resource
import tempfile
import time
from urllib.request import urlopen

from astropy.io import fits
import numpy as np

from asteroid_dynamics.observations import ingest_set,get_set,MAX_FILE,digest_bytes
from asteroid_dynamics.detection import detect_set
from detection_real_audit import FILES,BASE,COMMIT

SHA256=[
 "f3b9d6373a811b67c6615ba9183cce8629dfbdebbd1cf523305a33edf0a582f1",
 "bc1fa72e844d2da3ee0596b95efa2f68bb26cf2ad041f9d99408cddbde28b8f3",
 "0a759d5fe2331e749abc94523310adb65575ff23ad9e9b3720ac8ef8daddf5a4",
 "c5c2ee045a1c778e29d8893b2984f083ef69272872b6cb583a5746e645798618",
]
MASKS=[1949,2344,2294,2197]


def main():
    output=Path("data/crowded-survey")
    output.mkdir(parents=True,exist_ok=True)
    inputs=[]
    for (name,blob_sha),sha in zip(FILES,SHA256):
        with urlopen(BASE+name,timeout=60) as response:
            raw=response.read(MAX_FILE+1)
        assert len(raw)<=MAX_FILE
        assert hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()==blob_sha
        assert digest_bytes(raw)==sha
        inputs.append((name,raw))
    with tempfile.TemporaryDirectory() as temp:
        root=Path(temp)
        start=time.perf_counter()
        manifest=ingest_set(root,inputs,source={"kind":"public_practice_sequence","mirror_commit":COMMIT,
                                                "urls":[BASE+n for n,_ in FILES]})
        ingest_seconds=time.perf_counter()-start
        assert get_set(root,manifest["set_id"])==manifest
        base=root/manifest["set_id"]
        for i,frame in enumerate(manifest["frames"]):
            assert frame["width"]==2423 and frame["height"]==2434
            assert frame["mask"]["blank"]==MASKS[i] and frame["mask"]["invalid"]==MASKS[i]
            assert frame["original"]["sha256"]==SHA256[i]
            with fits.open(base/frame["calibrated"]["path"],checksum=True) as hdus:
                mask=hdus["MASK"].data.astype(bool)
                assert np.array_equal(mask,~np.isfinite(hdus[0].data))
                assert int(mask.sum())==MASKS[i]
        (output/"manifest.json").write_text(json.dumps(manifest,indent=2))
        result={"frames":4,"width":2423,"height":2434,"invalid_counts":MASKS,
                "ingest_seconds":ingest_seconds,"mid_utc":[f["mid_utc_precise"] for f in manifest["frames"]],
                "source_checksums":SHA256,"storage_bytes":sum(p.stat().st_size for p in base.rglob("*") if p.is_file()),
                "identity_validated":False}
        start=time.perf_counter()
        try:
            report=detect_set(root,manifest["set_id"])
            (output/"report.json").write_text(json.dumps(report,indent=2,allow_nan=False))
            result.update({"outcome":"unverified_candidates","candidates":len(report["candidates"]),
                           "source_counts":[f["source_count"] for f in report["frames"]],
                           "diagnostics":report["diagnostics"]})
        except ValueError as error:
            result.update({"outcome":"detector_limit","blocker":str(error)})
        result["detect_seconds"]=time.perf_counter()-start
        result["peak_rss_mib"]=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024
        (output/"summary.json").write_text(json.dumps(result,indent=2,allow_nan=False))
        print("SURVEY_MASK_RESULT",json.dumps(result,allow_nan=False))
        assert result["peak_rss_mib"]<=1536
        assert result["detect_seconds"]<=120
        assert result["outcome"]=="unverified_candidates",result


if __name__=="__main__":
    main()
