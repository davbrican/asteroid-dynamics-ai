import json
import os
from io import BytesIO
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from astropy.io import fits
from astropy.wcs import WCS
from fastapi.testclient import TestClient
import numpy as np

from asteroid_dynamics.api import app
from asteroid_dynamics.observations import (ingest_set,get_set,list_sets,read_image,
    calibrate,observation_metadata,MAX_FILE)


def science_bytes(epoch="2025-01-01T00:00:00",value=100.,shape=(16,20),extension=False,valid_wcs=True):
    w=WCS(naxis=2)
    w.wcs.crpix=[10,8]
    w.wcs.cdelt=[-0.001,0.001]
    w.wcs.crval=[120,20]
    w.wcs.ctype=["RA---TAN","DEC--TAN"]
    w.wcs.radesys="ICRS"
    header=w.to_header() if valid_wcs else fits.Header()
    header["DATE-OBS"]=epoch
    header["TIMESYS"]="UTC"
    header["EXPTIME"]=10.
    header["BUNIT"]="ADU"
    header["TELESCOP"]="Synthetic test instrument"
    pixels=np.full(shape,value,dtype=np.float32)
    stream=BytesIO()
    if extension:
        primary=fits.PrimaryHDU()
        primary.header["DATE-OBS"]=epoch
        primary.header["EXPTIME"]=10.
        del header["DATE-OBS"]
        del header["EXPTIME"]
        fits.HDUList([primary,fits.ImageHDU(pixels,header=header,name="SCI"),
                      fits.ImageHDU(np.zeros(shape),name="ERR")]).writeto(stream)
    else:
        fits.PrimaryHDU(pixels,header=header).writeto(stream)
    return stream.getvalue()


def master(value,shape=(16,20)):
    stream=BytesIO()
    fits.PrimaryHDU(np.full(shape,value,dtype=np.float32)).writeto(stream)
    return stream.getvalue()


class ObservationTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.client=TestClient(app)

    def test_raw_calibration_wcs_order_originals_and_preview(self):
        late=science_bytes("2025-01-01T00:03:00",120.,extension=True)
        early=science_bytes(value=100.)
        masters={k:(k+".fits",master(v)) for k,v in [("bias",10),("dark",1),("flat",2)]}
        result=ingest_set(self.root,[("late.fits",late),("early.fits",early)],"raw",masters)
        self.assertEqual([f["original"]["original_name"] for f in result["frames"]],["early.fits","late.fits"])
        self.assertEqual(result["frames"][0]["mid_utc"],"2025-01-01T00:00:05.000")
        directory=self.root/result["set_id"]
        for f,value,original in zip(result["frames"],[40.,50.],[early,late]):
            self.assertEqual((directory/f["original"]["path"]).read_bytes(),original)
            with fits.open(directory/f["calibrated"]["path"]) as hdus:
                np.testing.assert_array_equal(hdus[0].data,value*np.ones((16,20)))
                self.assertEqual(hdus[0].header["BITPIX"],-64)
                self.assertEqual(hdus[0].header["BUNIT"],"ADU")
                a=WCS(hdus[0].header).all_pix2world([[0,0],[10,8]],0)
                _,header,_=read_image(original)
                b=WCS(header,naxis=2).all_pix2world([[0,0],[10,8]],0)
                np.testing.assert_allclose(a,b,rtol=0,atol=1e-10)
            self.assertTrue((directory/f["preview"]["path"]).read_bytes().startswith(b"\x89PNG"))
        self.assertEqual(get_set(self.root,result["set_id"]),result)
        self.assertEqual(list_sets(self.root)[0]["frames"],2)
        (directory/result["frames"][0]["preview"]["path"]).write_bytes(b"corrupt")
        with self.assertRaisesRegex(ValueError,"checksum"):
            get_set(self.root,result["set_id"])

    def test_reject_invalid_and_atomic_cleanup(self):
        cases=[
            ([("bad.fits",b"not fits")],"calibrated",{}),
            ([("bad.fits",science_bytes(valid_wcs=False))],"calibrated",{}),
            ([("bad.fits",science_bytes(epoch="2025-01-01"))],"calibrated",{}),
            ([("bad.fits",science_bytes(value=float("nan")))],"calibrated",{}),
            ([("bad.fits",science_bytes(shape=(2,2049)))],"calibrated",{}),
            ([("a.fits",science_bytes()),("b.fits",science_bytes(value=101.))],"calibrated",{}),
            ([("a.fits",science_bytes()),("b.fits",science_bytes("2025-01-02T00:00:00",shape=(8,8)))],"calibrated",{}),
            ([("../evil.fits",science_bytes())],"calibrated",{}),
            ([("a.fits",science_bytes())],"raw",{}),
            ([("a.fits",science_bytes())],"raw",{"bias":("b.fits",master(0)),"dark":("d.fits",master(0)),"flat":("f.fits",master(0))}),
        ]
        for files,mode,masters in cases:
            with self.subTest(files=[n for n,_ in files],mode=mode):
                with self.assertRaises(ValueError):
                    ingest_set(self.root,files,mode,masters)
                self.assertEqual(list_sets(self.root),[])
                self.assertFalse(list(self.root.glob(".stage-*")))
        with patch("asteroid_dynamics.observations.MAX_STORE",100):
            with self.assertRaisesRegex(ValueError,"quota"):
                ingest_set(self.root,[("a.fits",science_bytes())])
        self.assertEqual(list_sets(self.root),[])

    def test_units_size_and_epoch_contract(self):
        data,header,_=read_image(science_bytes())
        header["TIMESYS"]="TDB"
        with self.assertRaises(ValueError):
            observation_metadata(header,data)
        with self.assertRaises(ValueError):
            read_image(b"SIMPLE  ="+b"x"*MAX_FILE)
        with self.assertRaises(ValueError):
            calibrate(np.ones((2,2)),np.zeros((1,1)),np.zeros((2,2)),np.ones((2,2)),1)

    def test_api_round_trip(self):
        with patch.dict(os.environ,{"ASTEROID_OBSERVATIONS_DIR":str(self.root)}):
            self.assertEqual(self.client.get("/observations").status_code,200)
            self.assertEqual(self.client.get("/v1/observations").json(),{"sets":[]})
            response=self.client.post("/v1/observations",data={"mode":"calibrated"},
                files=[("science",("a.fits",science_bytes(),"application/fits"))])
            self.assertEqual(response.status_code,200,response.text)
            result=response.json()
            base="/v1/observations/"+result["set_id"]
            self.assertEqual(self.client.get(base).json(),result)
            self.assertEqual(self.client.get(base+"/frames/00/preview").headers["content-type"],"image/png")
            self.assertEqual(self.client.get(base+"/frames/00/calibrated").status_code,200)
            self.assertEqual(self.client.get(base+"/frames/00/original").status_code,404)
            self.assertEqual(self.client.get("/v1/observations/unknown").status_code,404)
            bad=self.client.post("/v1/observations",data={"mode":"calibrated"},
                files=[("science",("bad.fits",b"invalid","application/fits"))])
            self.assertEqual(bad.status_code,422,bad.text)
            self.assertEqual(len(self.client.get("/v1/observations").json()["sets"]),1)
