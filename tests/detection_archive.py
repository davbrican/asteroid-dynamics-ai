"""Archive-background injection, NOT real multi-epoch asteroid recovery."""
from datetime import datetime,timedelta
from io import BytesIO
import json
from pathlib import Path
import tempfile

import numpy as np
from astropy.io import fits
from astropy.wcs import WCS
from astropy.coordinates import SkyCoord

from asteroid_dynamics.detection import detect_set
from asteroid_dynamics.observations import ingest_set,digest_bytes
from detection_evaluation import score

NAME="icqtbbc0q_flt.fits"
SHA="21b2876584378b9ccaa6fcc012c2a724d26f4a4c87aa68df74a5d52719824ace"


def main():
    output=Path("data/detection-archive")
    output.mkdir(parents=True,exist_ok=True)
    matches=list(Path("data/frozen-hst").rglob("original/00.fits"))
    assert len(matches)==1,matches
    raw=matches[0].read_bytes()
    assert digest_bytes(raw)==SHA
    with tempfile.TemporaryDirectory() as temp:
        root=Path(temp)
        original=ingest_set(root,[(NAME,raw)],source={"kind":"public_archive","sha256":SHA})
        try:
            detect_set(root,original["set_id"])
        except ValueError as error:
            assert "3–12" in str(error)
        else:
            raise AssertionError("Single original image was not rejected")
        frame=original["frames"][0]
        with fits.open(root/original["set_id"]/frame["calibrated"]["path"]) as hdus:
            # Fixed central 192x192 cutout. Four copies of identical real
            # background, with simulated epoch labels and injected sources.
            y0=x0=411
            background=np.array(hdus[0].data[y0:y0+192,x0:x0+192],dtype=float)
            wcs=WCS(hdus[0].header).slice((slice(y0,y0+192),slice(x0,x0+192)))
        med=float(np.nanmedian(background))
        sigma=max(float(np.nanmedian(np.abs(background-med)))*1.4826,1e-8)
        yy,xx=np.indices(background.shape,dtype=float)
        inputs,truth=[],[]
        start=datetime(2015,11,13,9,0,0)
        for i in range(4):
            x,y=45+i*25,50+i*12
            image=background+80*sigma*np.exp(-((xx-x)**2+(yy-y)**2)/(2*1.15**2))
            header=wcs.to_header(relax=True)
            header["DATE-OBS"]=(start+timedelta(minutes=4*i)).isoformat()
            header["TIMESYS"]="UTC";header["EXPTIME"]=10.
            header["HISTORY"]="Synthetic injection and simulated time; original HST background."
            stream=BytesIO()
            fits.PrimaryHDU(image,header=header).writeto(stream)
            inputs.append((f"synthetic{i}.fits",stream.getvalue()))
            sky=wcs.pixel_to_world(x,y).icrs
            truth.append({"frame_id":f"{i:02d}","ra_icrs_deg":float(sky.ra.deg),"dec_icrs_deg":float(sky.dec.deg)})
        manifest=ingest_set(root,inputs,source={"kind":"synthetic_injection_on_real_background",
            "original_product":NAME,"original_sha256":SHA,"crop_xy":[411,411,192,192],
            "simulated_epochs":True,"same_original_background":True})
        report=detect_set(root,manifest["set_id"])
        result=score(report,truth)
        record={"source":manifest["source"],"truth":truth,"report":report,"score":result,
                "original_single_exposure_rejected":True}
        (output/"archive-injection.json").write_text(json.dumps(record,indent=2,allow_nan=False))
        print("DETECTION_ARCHIVE",json.dumps({**result,"candidates":len(report["candidates"]),
            "original_single_exposure_rejected":True,"synthetic":True}))
        assert result["tp"]==1 and result["fp"]==0


if __name__=="__main__":
    main()
