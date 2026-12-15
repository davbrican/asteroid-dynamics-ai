"""Supplemental real-sequence input compatibility audit; no identity labels."""
import hashlib
from io import BytesIO
import json
from pathlib import Path
import tempfile
from urllib.request import urlopen

from astropy.io import fits
import numpy as np

from asteroid_dynamics.detection import detect_set
from asteroid_dynamics.observations import MAX_FILE, ingest_set,read_image,observation_metadata

COMMIT="9fa26e574d3ff47d6665b2a78c4aff1a995db9fa"
BASE="https://raw.githubusercontent.com/sid6767-nemo/asteroid-hunter/"+COMMIT+"/data/set203/"
FILES=[
    ("o6357g0257o.587518.ch.789285.XY73.p01.fits","58c002203b97a6e62e2a11a7bf559deea1c2715e"),
    ("o6357g0279o.587540.ch.789307.XY73.p01.fits","693da6894986fde5f0c6c24ac10696f67cd70d1a"),
    ("o6357g0301o.587562.ch.789329.XY73.p01.fits","b14556dd19c4cdc06c4a645989b75c539d74d77d"),
    ("o6357g0323o.587584.ch.789351.XY73.p01.fits","1eaaa12eced11d520422b2ff5b458bf98417ca22"),
]


def main():
    output=Path("data/detection-real-audit")
    output.mkdir(parents=True,exist_ok=True)
    records,inputs=[],[]
    for name,expected in FILES:
        url=BASE+name
        with urlopen(url,timeout=60) as response:
            raw=response.read(MAX_FILE+1)
        if len(raw)>MAX_FILE:
            raise ValueError("Pinned public input exceeds file limit")
        blob=hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()
        if blob!=expected:
            raise ValueError("Pinned source Git blob mismatch")
        inputs.append((name,raw))
        record={"filename":name,"url":url,"git_blob_sha1":blob,
                "sha256":hashlib.sha256(raw).hexdigest(),"bytes":len(raw)}
        with fits.open(BytesIO(raw),memmap=False,do_not_scale_image_data=True) as hdus:
            record["hdus"]=[]
            for hdu in hdus:
                h=hdu.header
                info={key:h[key] for key in ("NAXIS","NAXIS1","NAXIS2","BITPIX","BLANK","BSCALE","BZERO",
                  "DATE-OBS","TIME-OBS","MJD-OBS","EXPTIME","TIMESYS","CTYPE1","CTYPE2","RADESYS","EQUINOX","TELESCOP") if key in h}
                if h.get("NAXIS")==2 and hdu.data is not None:
                    if "BLANK" in h:
                        info["blank_pixels"]=int(np.count_nonzero(hdu.data==h["BLANK"]))
                    info["nonfinite_pixels"]=int(np.count_nonzero(~np.isfinite(hdu.data)))
                record["hdus"].append(info)
        try:
            array,header,index=read_image(raw)
            meta,_=observation_metadata(header,array)
            record.update({"compatible":True,"science_hdu":index,"mid_utc":meta["mid_utc"]})
        except (ValueError,TypeError,KeyError,RuntimeError) as error:
            record.update({"compatible":False,"blocker":str(error)})
        records.append(record)
        print("REAL_SEQUENCE_FRAME",json.dumps(record,allow_nan=False))
    result={"dataset":"IASC practice set 203 (public mirror)","mirror_commit":COMMIT,
            "original_program":"https://iasc.cosmosearch.org/Home/Astrometrica",
            "source_records":records,"compatible_frames":sum(r["compatible"] for r in records),
            "candidate_identity_validation":False,
            "note":"No independent epoch-level reference astrometry; no recall or discovery claim."}
    if all(r["compatible"] for r in records):
        with tempfile.TemporaryDirectory() as temp:
            try:
                manifest=ingest_set(Path(temp),inputs,source={"kind":"public_practice_sequence","mirror_commit":COMMIT})
                report=detect_set(Path(temp),manifest["set_id"])
                result.update({"outcome":"unverified_candidates","candidate_count":len(report["candidates"]),
                               "report":report})
            except (ValueError,TypeError,KeyError,RuntimeError) as error:
                result.update({"outcome":"incompatible_sequence","blocker":str(error)})
    else:
        result["outcome"]="incompatible_inputs"
    (output/"audit.json").write_text(json.dumps(result,indent=2,allow_nan=False))
    print("DETECTION_REAL_AUDIT",json.dumps({k:v for k,v in result.items() if k not in ("source_records","report")},allow_nan=False))


if __name__=="__main__":
    main()
