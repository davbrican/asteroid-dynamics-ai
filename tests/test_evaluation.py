import json
import math
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

import numpy as np

from asteroid_dynamics.evaluation import (error_summary, cluster_interval, minimum_distance,
    approach_record, approach_summary, trajectory_features, daily_nbody, linear, load_frozen)
from asteroid_dynamics.horizons import parameters, parse_response
from asteroid_dynamics.propagation import propagate
from asteroid_dynamics.ingest import digest
from test_horizons import fixture
from test_surrogate import inputs


class EvaluationTests(unittest.TestCase):
    def test_metrics_and_cluster_bootstrap(self):
        y = np.zeros((3,6))
        p = y.copy()
        p[:,0] = [3.,4.,12.]
        p[:,3] = [0.,0.002,0.]
        m = error_summary(p,y)
        self.assertAlmostEqual(m["position_rmse_km"],math.sqrt(169/3))
        self.assertEqual(m["velocity_over_0_001_km_s"],1)
        c = cluster_interval(p,y,["a","a","b"])
        self.assertEqual(c,cluster_interval(p,y,["a","a","b"]))
        self.assertEqual(c["clusters"],2)
        self.assertAlmostEqual(c["upper_km"],12.)

    def test_daily_minima_tie_and_boundary(self):
        earth = np.zeros((3,3))
        reference = np.zeros((3,6))
        reference[:,0] = [3,1,1]
        prediction = reference.copy()
        prediction[:,0] = [0.5,2,3]
        self.assertEqual(minimum_distance(reference,earth),(1.,2))
        a = approach_record(prediction,reference,earth)
        self.assertEqual(a["absolute_day_error"],1)
        self.assertEqual(a["distance_bias_km"],-0.5)
        self.assertFalse(a["reference_boundary"])
        self.assertTrue(approach_record(reference,prediction,earth)["reference_boundary"])
        self.assertEqual(approach_summary([a])["mismatched_days"],1)

    def test_initial_only_daily_features_and_native_integrator(self):
        x = inputs(1)
        fx = trajectory_features(x[0],3)
        np.testing.assert_array_equal(fx[:,0],[1,2,3])
        np.testing.assert_array_equal(fx[:,1:],np.repeat(x[:,1:],3,axis=0))
        np.testing.assert_allclose(linear(fx)[1,:3],x[0,1:4]+2*86400*x[0,4:7])
        with patch("asteroid_dynamics.evaluation.propagate",wraps=propagate) as spy:
            result = daily_nbody(x[0],2,4)
        self.assertEqual(result.shape,(2,6))
        self.assertEqual(spy.call_count,2)
        self.assertTrue(all(type(q) is float for state in spy.call_args_list[0].args[:2]
                            for row in state for q in row))

    def test_earth_center_identity(self):
        start,end = date(2025,1,1),date(2025,1,2)
        self.assertEqual(parameters("399",start,end,"earth_center")["COMMAND"],"'399'")
        payload = fixture()
        payload["result"] = payload["result"].replace("433 Test (A1234 AB)","Earth (399)")
        self.assertEqual(len(parse_response(payload,"399",start,end,"earth_center")),2)
        payload["result"] = payload["result"].replace("Earth (399)","Earth-Moon Barycenter (3)")
        with self.assertRaises(ValueError):
            parse_response(payload,"399",start,end,"earth_center")

    def test_frozen_hash_rejects_before_scoring(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/"manifest.json").write_text("{}")
            observed = root/"observed.json"
            observed.write_text(json.dumps({"report":{"dataset_manifest_sha256":"bad"}}))
            with self.assertRaisesRegex(ValueError,"manifest hash"):
                load_frozen(root,root,observed)
            observed.write_text(json.dumps({"report":{"dataset_manifest_sha256":digest(root/"manifest.json"),
                "models":{"direct":{"checkpoint_sha256":"bad"}}},
                "corpus":{k:{"csv_sha256":"a"} for k in ("train","validation","test")}}))
            (root/"direct.json").write_text("{}")
            with patch("asteroid_dynamics.evaluation.verify",return_value={
                "splits":{k:{"csv_sha256":"a"} for k in ("train","validation","test")}}):
                with self.assertRaisesRegex(ValueError,"checkpoint hash"):
                    load_frozen(root,root,observed)
