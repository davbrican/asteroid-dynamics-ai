import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
from astropy.coordinates import SkyCoord
from fastapi.testclient import TestClient

from asteroid_dynamics.api import app
from asteroid_dynamics.detection import (Settings,associate,detect_set,save_report,
    tangent_xy,extract_sources)
from asteroid_dynamics.observations import ingest_set
from detection_fixture import make_sequence,CASES
from test_observations import science_bytes


def source(x,y,index=0):
    return {"source_id":index,"east_arcsec":x,"north_arcsec":y}


class DetectionTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)

    def test_projection_ra_wrap(self):
        x,y=tangent_xy(.001,0,359.999,0)
        self.assertAlmostEqual(x,7.2,places=5)
        self.assertAlmostEqual(y,0,places=5)
        with self.assertRaises(ValueError):
            tangent_xy(90,0,0,0)

    def test_association_stationary_transient_and_missing_middle(self):
        frames=[[source(100,50),source(i*8,i*2,1)] if i!=1 else
                [source(100,50),source(40,-30,1)] for i in range(4)]
        candidates,diag=associate(frames,np.array([0.,120.,240.,360.]),Settings())
        self.assertEqual(len(candidates),1)
        self.assertEqual([d["frame_index"] for d in candidates[0]["detections"]],[0,2,3])
        self.assertEqual(diag["stationary_counts"],[1,1,1,1])
        self.assertAlmostEqual(candidates[0]["rate_arcsec_min"],np.hypot(4,1))

    def test_reject_nonlinear_and_ambiguous(self):
        times=np.array([0.,120.,240.,360.])
        nonlinear=[[source(0,0)],[source(5,20)],[source(15,-20)],[source(24,0)]]
        self.assertEqual(associate(nonlinear,times,Settings())[0],[])
        ambiguous=[[source(0,0)],[source(8,.8),source(8,-.8,1)],[source(16,0)],[source(24,0)]]
        candidates,diag=associate(ambiguous,times,Settings())
        self.assertEqual(candidates,[])
        self.assertGreater(diag["ambiguous_seeds"],0)

    def test_fixed_sequence_and_report_integrity(self):
        inputs,truth=make_sequence(CASES[0])
        result=ingest_set(self.root,inputs)
        manifest_path=self.root/result["set_id"]/"manifest.json"
        before=manifest_path.read_bytes()
        report=detect_set(self.root,result["set_id"])
        self.assertEqual(len(report["candidates"]),1)
        candidate=report["candidates"][0]
        self.assertEqual(candidate["status"],"unverified")
        self.assertEqual(len(candidate["detections"]),4)
        for d,t in zip(candidate["detections"],truth):
            self.assertEqual(d["frame_id"],t["frame_id"])
            a=SkyCoord(d["ra_icrs_deg"],d["dec_icrs_deg"],unit="deg")
            b=SkyCoord(t["ra_icrs_deg"],t["dec_icrs_deg"],unit="deg")
            self.assertLess(a.separation(b).arcsec,2)
        path=save_report(self.root,report)
        self.assertEqual(path,save_report(self.root,detect_set(self.root,result["set_id"])))
        self.assertEqual(json.loads(path.read_text()),report)
        self.assertEqual(manifest_path.read_bytes(),before)
        image=self.root/result["set_id"]/result["frames"][0]["calibrated"]["path"]
        image.write_bytes(b"corrupt")
        with self.assertRaisesRegex(ValueError,"checksum"):
            detect_set(self.root,result["set_id"])

    def test_null_and_hot_pixels(self):
        inputs,_=make_sequence(CASES[8])
        result=ingest_set(self.root,inputs)
        report=detect_set(self.root,result["set_id"])
        self.assertEqual(report["candidates"],[])
        self.assertGreater(min(f["stationary_count"] for f in report["frames"]),10)

    def test_short_invalid_settings_and_api(self):
        result=ingest_set(self.root,[("single.fits",science_bytes())])
        with self.assertRaisesRegex(ValueError,"3–12"):
            detect_set(self.root,result["set_id"])
        with self.assertRaises(ValueError):
            Settings(max_rms_arcsec=3,association_arcsec=1)
        with self.assertRaises(ValueError):
            Settings(peak_sigma=float("nan"))
        client=TestClient(app)
        with patch.dict(os.environ,{"ASTEROID_OBSERVATIONS_DIR":str(self.root)}):
            self.assertEqual(client.post("/v1/observations/unknown/detect",json={}).status_code,404)
            self.assertEqual(client.post("/v1/observations/"+result["set_id"]+"/detect",json={}).status_code,422)
            inputs,_=make_sequence(CASES[0])
            sequence=ingest_set(self.root,inputs)
            endpoint="/v1/observations/"+sequence["set_id"]+"/detect"
            response=client.post(endpoint,json={})
            self.assertEqual(response.status_code,200,response.text)
            self.assertEqual(len(response.json()["report"]["candidates"]),1)
            self.assertEqual(client.post(endpoint,json={"peak_sigma":2}).status_code,422)
            self.assertEqual(client.post(endpoint,json={"peak_sigma":"5"}).status_code,422)
            self.assertEqual(client.post(endpoint,json={"unknown":1}).status_code,422)
