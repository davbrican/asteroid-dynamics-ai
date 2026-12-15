"""Inspect the primary WCS independently of alternate instrument metadata."""
from io import BytesIO
from urllib.request import urlopen
import json
from astropy.io import fits
from astropy.wcs import WCS
from detection_real_audit import FILES,BASE
from asteroid_dynamics.observations import read_image
for name,_ in FILES:
    with urlopen(BASE+name,timeout=60) as response:
        raw=response.read(16*1024**2+1)
    with fits.open(BytesIO(raw),do_not_scale_image_data=True) as hdus:
        original=hdus[0].header.copy()
    _,merged,_,_,_=read_image(raw,with_mask=True)
    results={}
    primary=fits.Header()
    for key in ("NAXIS","NAXIS1","NAXIS2","WCSAXES","CTYPE1","CTYPE2","CRPIX1","CRPIX2","CRVAL1","CRVAL2","CUNIT1","CUNIT2","CDELT1","CDELT2","CROTA1","CROTA2","RADESYS","RADECSYS","EQUINOX","LONPOLE","LATPOLE","PC1_1","PC1_2","PC2_1","PC2_2","CD1_1","CD1_2","CD2_1","CD2_2"):
        if key in original:
            primary[key]=original[key]
    for label,header,relax in [("original_relaxed",original,True),("original_strict",original,False),("merged_relaxed",merged,True),("primary_only",primary,False)]:
        try:
            w=WCS(header,naxis=2,relax=relax)
            results[label]={"matrix":w.pixel_scale_matrix.tolist(),"world":w.all_pix2world([[0,0],[1211,1216]],0).tolist(),"frame":w.wcs.radesys}
        except Exception as e:
            results[label]={"error":str(e)}
    print("PRIMARY_WCS",json.dumps({"name":name,"primary_cards":dict(primary),"results":results}),flush=True)
