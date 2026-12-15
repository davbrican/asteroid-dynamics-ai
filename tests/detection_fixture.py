"""Fixed, independently labelled synthetic sequence cohort (SPEC-011)."""
from datetime import datetime,timedelta
from io import BytesIO

import numpy as np
from astropy.io import fits
from astropy.wcs import WCS

# Predeclared cases: seed, x/y motion in pixels per 120s, brightness in noise
# sigmas, optional missing middle index. Nulls contain no moving source.
CASES=[
    (1101, (4.0,2.0), 40., None),
    (1102, (-4.2,2.4), 35., None),
    (1103, (5.0,-3.0), 50., None),
    (1104, (-5.5,-1.7), 45., None),
    (1105, (2.3,4.0), 32., None),
    (1106, (6.0,.4), 26., None),
    (1107, (-3.7,3.8), 38., 1),
    (1108, (3.4,-5.0), 33., 2),
    (1109, None, 0., None),
    (1110, None, 0., None),
    (1111, None, 0., None),
    (1112, None, 0., None),
]
SHAPE=(128,128)
YY,XX=np.indices(SHAPE,dtype=float)


def add_gaussian(image,x,y,amplitude,sigma=1.15):
    image+=amplitude*np.exp(-((XX-x)**2+(YY-y)**2)/(2*sigma**2))


def make_sequence(case):
    seed,motion,brightness,missing=case
    rng=np.random.default_rng(seed)
    # Independent static positions in the outer parts of the field; avoid
    # intentionally blending the labelled mover in this initial benchmark.
    stars=[(x+rng.uniform(-2,2),y+rng.uniform(-2,2),rng.uniform(25,75))
           for x in (16,30,96,110) for y in (16,36,58,80,106)]
    center=359.995 if seed in (1102,1111) else 120.0
    dec=20.
    reference=WCS(naxis=2)
    reference.wcs.crpix=[64.5,64.5]
    reference.wcs.crval=[center,dec]
    reference.wcs.cdelt=[-1.2/3600,1.2/3600]
    reference.wcs.ctype=["RA---TAN","DEC--TAN"]
    reference.wcs.radesys="ICRS"
    start=datetime(2025,1,1,0,0,0)
    inputs,truth=[],[]
    for i in range(4):
        dx,dy=rng.uniform(-2,2,size=2)
        wcs=reference.deepcopy()
        wcs.wcs.crpix+=np.array([dx,dy])
        image=1000+0.03*XX+0.02*YY+rng.normal(0,3,size=SHAPE)
        for x,y,amplitude in stars:
            add_gaussian(image,x+dx,y+dy,amplitude*3)
        # Isolated cosmic-ray pixels are not PSF-shaped sources.
        for _ in range(6):
            x,y=rng.integers(7,121,size=2)
            image[y,x]+=rng.uniform(300,600)
        # A compact transient appears only once and must not form a track.
        if i==1:
            add_gaussian(image,48+dx,25+dy,120)
        if motion is not None and i!=missing:
            x,y=64+motion[0]*(i-1.5),64+motion[1]*(i-1.5)
            add_gaussian(image,x+dx,y+dy,brightness*3)
            sky=reference.pixel_to_world(x,y).icrs
            truth.append({"frame_id":f"{i:02d}","ra_icrs_deg":float(sky.ra.deg),
                          "dec_icrs_deg":float(sky.dec.deg),"x_px":x+dx,"y_px":y+dy})
        header=wcs.to_header()
        header["DATE-OBS"]=(start+timedelta(seconds=i*120)).isoformat()
        header["TIMESYS"]="UTC"
        header["EXPTIME"]=10.
        header["BUNIT"]="ADU"
        header["TELESCOP"]="Synthetic benchmark"
        stream=BytesIO()
        fits.PrimaryHDU(image.astype(np.float32),header=header).writeto(stream)
        inputs.append((f"frame{i}.fits",stream.getvalue()))
    return inputs,truth
