from io import BytesIO
from pathlib import Path
from urllib.request import urlopen
import json
import numpy as np
from astropy.io import fits
from detection_real_audit import FILES,BASE
from asteroid_dynamics.observations import read_image
for name,_ in FILES:
    with urlopen(BASE+name,timeout=60) as response:
        raw=response.read(16*1024**2+1)
    with fits.open(BytesIO(raw),do_not_scale_image_data=True) as hdus:
        print("PS1_HEADER",name,repr(hdus[0].header),flush=True)
matches=list(Path("data/frozen-hst").rglob("original/00.fits"))
if matches:
    arr,h,i,mask,counts=read_image(matches[0].read_bytes(),with_mask=True)
    crop=mask[411:603,411:603]
    print("HST_MASK",json.dumps({"counts":counts,"crop":int(crop.sum()),"local":[int(crop[y-8:y+9,x-8:x+9].sum()) for x,y in [(45+i*25,50+i*12) for i in range(4)]]}),flush=True)
