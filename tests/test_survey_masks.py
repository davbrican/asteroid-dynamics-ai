"""Survey mask and backwards-compatibility tests."""
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
from astropy.io import fits
from astropy.wcs import WCS
from PIL import Image

from asteroid_dynamics.observations import read_image,ingest_set,get_set,calibrate
from asteroid_dynamics.detection import extract_sources,Settings,detect_set
from test_observations import science_bytes
from detection_fixture import make_sequence,CASES


def masked_fits(kind="blank",bad_shape=False,ambiguous=False):
    with fits.open(io.BytesIO(science_bytes(shape=(64,64)))) as h:
        header=h[0].header.copy()
    data=np.full((64,64),100,dtype=np.int16 if kind=="blank" else np.float32)
    if kind=="blank":
        data[8,9]=32767
        header["BLANK"]=32767
    if kind=="nan":
        data[8,9]=np.nan
    primary=fits.PrimaryHDU(data,header=header)
    if kind=="blank":
        primary.header["BSCALE"]=2
        primary.header["BZERO"]=5
    hdus=[primary]
    if kind=="dq":
        dq=np.zeros((32,32) if bad_shape else (64,64),dtype=np.uint16)
        dq[8,9]=4
        hdus.append(fits.ImageHDU(dq,name="DQ"))
        if ambiguous:
            hdus.append(fits.ImageHDU(dq,name="DQ"))
    out=io.BytesIO()
    fits.HDUList(hdus).writeto(out)
    return out.getvalue()


class SurveyMasks(unittest.TestCase):
    def test_blank_scaling_and_nan_and_unsigned_dq(self):
        for kind in ("blank","nan","dq"):
            with self.subTest(kind=kind):
                raw=masked_fits(kind)
                with self.assertRaises(ValueError):
                    read_image(raw)
                array,header,index,mask,counts=read_image(raw,with_mask=True)
                self.assertEqual(counts["invalid"],1)
                self.assertTrue(mask[8,9])
                self.assertTrue(np.isnan(array[8,9]))
                self.assertEqual(array[0,0],205 if kind=="blank" else 100)
                self.assertEqual(counts[{"blank":"blank","nan":"nonfinite","dq":"dq_nonzero"}[kind]],1)
        for raw in (masked_fits("dq",bad_shape=True),masked_fits("dq",ambiguous=True)):
            with self.assertRaises(ValueError):
                read_image(raw,with_mask=True)

    def test_limits_and_invalid_fraction(self):
        with patch("asteroid_dynamics.observations.MAX_PIXELS",100):
            with self.assertRaisesRegex(ValueError,"dimensions"):
                read_image(masked_fits(),with_mask=True)
        with self.assertRaisesRegex(ValueError,"90 percent"):
            read_image(science_bytes(value=float("nan")),with_mask=True)

    def test_mask_storage_preview_raw_calibration(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            raw=masked_fits()
            result=ingest_set(root,[("survey.fits",raw)])
            frame=result["frames"][0]
            base=root/result["set_id"]
            self.assertEqual((base/frame["original"]["path"]).read_bytes(),raw)
            self.assertEqual(get_set(root,result["set_id"]),result)
            self.assertEqual(frame["mask"]["invalid"],1)
            with fits.open(base/frame["calibrated"]["path"],checksum=True) as hdus:
                self.assertEqual(hdus["MASK"].data.dtype,np.dtype("uint8"))
                self.assertEqual(hdus["MASK"].data[8,9],1)
                self.assertTrue(np.isnan(hdus[0].data[8,9]))
                self.assertEqual(hdus[0].data[0,0],205)
            with Image.open(base/frame["preview"]["path"]) as png:
                self.assertEqual(png.getpixel((9,63-8)),(255,40,120))
            array,_,_,mask,_=read_image(raw,with_mask=True)
            out=calibrate(array,np.ones_like(array),np.zeros_like(array),np.ones_like(array),10,mask)
            self.assertEqual(out[0,0],204)
            self.assertTrue(np.isnan(out[8,9]))

    def test_masked_source_aperture_exclusion(self):
        y,x=np.indices((96,96),dtype=float)
        rng=np.random.default_rng(42)
        image=rng.normal(100,1,(96,96))
        for cx,cy in [(24,24),(70,70)]:
            image+=80*np.exp(-((x-cx)**2+(y-cy)**2)/(2*1.2**2))
        w=WCS(naxis=2)
        w.wcs.crpix=[48,48]
        w.wcs.crval=[120,20]
        w.wcs.cdelt=[-.0003,.0003]
        w.wcs.ctype=["RA---TAN","DEC--TAN"]
        w.wcs.radesys="ICRS"
        mask=np.zeros(image.shape,dtype=bool);mask[25,25]=True
        image[mask]=np.nan
        sources=extract_sources(image,w,(120,20),Settings(),mask)
        self.assertEqual(len(sources),1)
        self.assertLess(abs(sources[0]["x_px"]-70),.5)
        self.assertLess(abs(sources[0]["y_px"]-70),.5)

    def test_legacy_normalized_frames(self):
        import json
        from asteroid_dynamics.observations import file_info
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            inputs,_=make_sequence(CASES[0])
            result=ingest_set(root,inputs)
            base=root/result["set_id"]
            for frame in result["frames"]:
                path=base/frame["calibrated"]["path"]
                with fits.open(path) as hdus:
                    primary=hdus[0].copy()
                primary.writeto(path,overwrite=True,checksum=True)
                frame["calibrated"]=file_info(path,frame["calibrated"]["path"])
                del frame["mask"]
            (base/"manifest.json").write_text(json.dumps(result))
            report=detect_set(root,result["set_id"])
            self.assertEqual(len(report["candidates"]),1)


    def test_explicit_ps1_primary_wcs_fallback(self):
        from astropy.wcs import SingularMatrixError
        from asteroid_dynamics.observations import celestial_wcs
        header=fits.Header()
        for key,value in {"NAXIS":2,"NAXIS1":64,"NAXIS2":64,"TELESCOP":"PS1","INSTRUME":"GPC1",
            "CTYPE1":"RA---TAN","CTYPE2":"DEC--TAN","CRPIX1":32.5,"CRPIX2":32.5,
            "CRVAL1":171.34,"CRVAL2":3.296,"CDELT1":7.12e-5,"CDELT2":7.08e-5,
            "CROTA1":84.17,"CROTA2":84.17,"EQUINOX":2000.}.items():
            header[key]=value
        def fail_full(h,*args,**kwargs):
            if "TELESCOP" in h:
                raise SingularMatrixError("synthetic full-header failure")
            return WCS(h,*args,**kwargs)
        with patch("asteroid_dynamics.observations.WCS",side_effect=fail_full):
            w,source=celestial_wcs(header)
            self.assertEqual(source,"ps1_explicit_primary_linear_tan")
            np.testing.assert_allclose(w.all_pix2world([[31.5,31.5]],0),[[171.34,3.296]],atol=1e-9)
            conflicting=header.copy()
            conflicting["CD1_1"]=0
            with self.assertRaises(ValueError):
                celestial_wcs(conflicting)
            other=header.copy()
            other["TELESCOP"]="Other"
            with self.assertRaises(SingularMatrixError):
                celestial_wcs(other)
