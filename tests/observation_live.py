"""Bounded public MAST WFC3/IR calibrated exposure smoke; not a detection test."""
import json
from pathlib import Path
from urllib.request import urlopen
from asteroid_dynamics.observations import ingest_set,MAX_FILE

NAME="icqtbbc0q_flt.fits"
URL="https://mast.stsci.edu/api/v0.1/Download/file?uri=mast:HST/product/"+NAME


def main():
    root=Path("data/observations-live")
    root.mkdir(parents=True,exist_ok=True)
    with urlopen(URL,timeout=90) as response:
        raw=response.read(MAX_FILE+1)
    if len(raw)>MAX_FILE:
        raise ValueError("Archive fixture exceeds limit")
    result=ingest_set(root,[(NAME,raw)],source={"kind":"public_archive","archive":"MAST",
        "url":URL,"product":"HST WFC3 IR FLT","calibration":"archive pipeline, declared calibrated"})
    frame=result["frames"][0]
    print("OBS_LIVE",json.dumps({"set_id":result["set_id"],"width":frame["width"],"height":frame["height"],
        "mid_utc":frame["mid_utc"],"exposure_seconds":frame["exposure_seconds"],
        "wcs_frame":frame["wcs_frame"],"original_sha256":frame["original"]["sha256"],
        "calibrated_sha256":frame["calibrated"]["sha256"],"hdu":frame["source_hdu"]}))


if __name__=="__main__":
    main()
