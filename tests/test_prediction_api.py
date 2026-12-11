import math
import unittest
from datetime import date
from unittest.mock import patch

from fastapi.testclient import TestClient

from asteroid_dynamics.api import app,_job_lock
from asteroid_dynamics.benchmark import SUN_GM
from asteroid_dynamics.prediction import predict_trajectory,initial_state,UpstreamError
from test_horizons import fixture


def manual():
    r=150e6
    return {"initial_date_tdb":"2025-01-01","horizon_days":2,
            "asteroid":{"position_km":[r,0,0],"velocity_km_s":[0,math.sqrt(SUN_GM/r),0]},
            "planets":{str(k):{"position_km":[-2e8-k*1e8,1e8,0],
                             "velocity_km_s":[0,10,0]} for k in range(1,9)}}


class PredictionTests(unittest.TestCase):
    def setUp(self):
        self.client=TestClient(app)

    def test_health_openapi_and_manual(self):
        self.assertEqual(self.client.get("/health").json()["status"],"ok")
        self.assertIn("/v1/propagate",self.client.get("/openapi.json").json()["paths"])
        payload=manual()
        response=self.client.post("/v1/propagate/state",json=payload)
        self.assertEqual(response.status_code,200,response.text)
        data=response.json()
        self.assertEqual(data["source"]["kind"],"user_supplied")
        self.assertEqual(data["model"]["steps_per_day"],4)
        self.assertEqual(len(data["samples"]),3)
        self.assertEqual(data["samples"][0]["position_km"],payload["asteroid"]["position_km"])
        self.assertEqual(set(data["samples"][2]["planetary_positions_km"]),set(payload["planets"]))
        self.assertEqual(data["samples"][2]["date_tdb"],"2025-01-03")
        for sample in data["samples"]:
            self.assertAlmostEqual(sample["earth_moon_barycenter_distance_km"],
                math.dist(sample["position_km"],sample["planetary_positions_km"]["3"]))
        self.assertEqual(data["sampled_minimum"]["distance_km"],
                         min(s["earth_moon_barycenter_distance_km"] for s in data["samples"]))

    def test_known_only_initial_and_errors(self):
        p=manual()
        with patch("asteroid_dynamics.api.known_initial_states",
                   return_value=(p["asteroid"],p["planets"],{"kind":"jpl_horizons","snapshots":[]})) as source:
            result=self.client.post("/v1/propagate",json={"target_number":"433",
                "initial_date_tdb":"2025-01-01","horizon_days":2})
            self.assertEqual(result.status_code,200,result.text)
            source.assert_called_once_with("433",date(2025,1,1))
        with patch("asteroid_dynamics.api.known_initial_states",side_effect=UpstreamError("secret upstream")):
            result=self.client.post("/v1/propagate",json={"target_number":"433",
                "initial_date_tdb":"2025-01-01","horizon_days":2})
            self.assertEqual(result.status_code,502)
            self.assertNotIn("secret",result.text)
        self.assertFalse(_job_lock.locked())

    def test_invalid_inputs_and_concurrency(self):
        for changed in ({"horizon_days":31},{"horizon_days":True},{"steps_per_day":4.0},
                        {"initial_date_tdb":"2099-12-31"},{"initial_date_tdb":20250101},
                        {"planets":{}},{"asteroid":{"position_km":[True,0,0],"velocity_km_s":[0,1,0]}}):
            p={**manual(),**changed}
            self.assertEqual(self.client.post("/v1/propagate/state",json=p).status_code,422,changed)
        _job_lock.acquire()
        try:
            self.assertEqual(self.client.post("/v1/propagate/state",json=manual()).status_code,429)
        finally:
            _job_lock.release()

    def test_fixture_initial_provider_ignores_future(self):
        p=fixture()
        state,prov=initial_state("433",date(2025,1,1),"asteroid",lambda q:p)
        self.assertEqual(prov["target"],"433")
        self.assertEqual(len(prov["canonical_payload_sha256"]),64)
        self.assertEqual(len(state["position_km"]),3)
        changed=fixture()
        changed["result"]=changed["result"].replace("1.51E8, 2.2E7", "9.51E8, 8.2E7")
        other,other_prov=initial_state("433",date(2025,1,1),"asteroid",lambda q:changed)
        self.assertEqual(other,state)
        self.assertNotEqual(prov["canonical_payload_sha256"],other_prov["canonical_payload_sha256"])
        with self.assertRaises(UpstreamError):
            initial_state("433",date(2025,1,1),"asteroid",lambda q:{"error":"unknown"})

    def test_singular_state_rejected(self):
        p=manual()
        p["asteroid"]["position_km"]=[0,0,0]
        self.assertEqual(self.client.post("/v1/propagate/state",json=p).status_code,422)
