import json
import math
import unittest
from unittest.mock import patch

import numpy as np

from asteroid_dynamics.benchmark import SUN_GM
from asteroid_dynamics.propagation import propagate
from asteroid_dynamics.replay import compare_checkpoints
from asteroid_dynamics.surrogate import (SETTINGS, fit, predictor, sun_only, metrics,
                                         load_split, standardize_fit, full_teacher)


def inputs(n=8):
    x = np.zeros((n,55))
    radius = 150e6
    for i in range(n):
        angle = i*0.1
        x[i,0] = 1+i%3
        x[i,1:4] = [radius*math.cos(angle),radius*math.sin(angle),0]
        speed = math.sqrt(SUN_GM/radius)
        x[i,4:7] = [-speed*math.sin(angle),speed*math.cos(angle),0]
        for j in range(8):
            x[i,7+6*j:10+6*j] = [3e8+j*1e8,2e8,0]
            x[i,10+6*j:13+6*j] = [0,10,0]
    return x


class SurrogateTests(unittest.TestCase):
    def test_sun_analytic(self):
        x = inputs(1)
        p = sun_only(x)[0]
        radius = x[0,1]
        omega = math.sqrt(SUN_GM/radius**3)
        a = omega*86400
        expected = np.array([radius*math.cos(a),radius*math.sin(a),0,
                             -radius*omega*math.sin(a),radius*omega*math.cos(a),0])
        self.assertLess(np.linalg.norm(p[:3]-expected[:3]),1.)
        self.assertLess(np.linalg.norm(p[3:]-expected[3:]),1e-5)

    def test_training_repeat_and_roundtrip(self):
        x = inputs(8)
        y = sun_only(x)+np.array([3.,4.,5.,1e-5,2e-5,3e-5])
        settings = {**SETTINGS,"epochs":5,"batch_size":4}
        for kind in ("direct","residual"):
            c,h = fit(kind,x[:6],y[:6],x[6:],y[6:],settings)
            c2,h2 = fit(kind,x[:6],y[:6],x[6:],y[6:],settings)
            self.assertEqual(c,c2)
            self.assertEqual(h,h2)
            self.assertEqual(c["best_epoch"],min(h,key=lambda r:r["validation_loss"])["epoch"])
            np.testing.assert_array_equal(predictor(c)(x),predictor(json.loads(json.dumps(c)))(x))
            np.testing.assert_allclose(c["x_mean"],x[:6].mean(axis=0))

    def test_validation_does_not_fit_scaler(self):
        x = inputs(8)
        y = sun_only(x)
        settings = {**SETTINGS,"epochs":2}
        c,_ = fit("direct",x[:6],y[:6],x[6:],y[6:],settings)
        changed = x[6:].copy()
        changed[:,1:4] *= 3
        d,_ = fit("direct",x[:6],y[:6],changed,y[6:]+100,settings)
        for key in ("x_mean","x_scale","y_mean","y_scale"):
            self.assertEqual(c[key],d[key])

    def test_metrics_and_test_guard(self):
        truth = np.zeros((2,6))
        pred = np.array([[3.,4.,0,0.003,0.004,0],[3.,4.,0,0.003,0.004,0]])
        result = metrics(pred,truth)
        self.assertEqual(result["position_rmse_km"],5)
        self.assertAlmostEqual(result["velocity_rmse_km_s"],0.005)
        with self.assertRaisesRegex(ValueError,"does not score test"):
            load_split("unused","test")
        with self.assertRaises(ValueError):
            sun_only(np.zeros((1,55)))

    def test_full_teacher_finite(self):
        x = inputs(1)
        self.assertTrue(np.isfinite(full_teacher(x,4)).all())
        self.assertEqual(full_teacher(x,4).shape,(1,6))

    def test_timing_baseline_uses_native_float_arithmetic(self):
        x = inputs(1)
        with patch("asteroid_dynamics.surrogate.propagate", wraps=propagate) as spy:
            result = full_teacher(x,4)
        args = spy.call_args.args
        self.assertTrue(all(type(q) is float for state in args[:2] for row in state for q in row))
        self.assertTrue(np.isfinite(result).all())

    def test_cross_cpu_replay_tolerance(self):
        x = inputs(8)
        y = sun_only(x)
        c,_ = fit("direct",x[:6],y[:6],x[6:],y[6:],{**SETTINGS,"epochs":2})
        d = json.loads(json.dumps(c))
        d["params"][0][0][0] += 1e-12
        compare_checkpoints(c,d)
        d["params"][0][0][0] += 0.1
        with self.assertRaises(AssertionError):
            compare_checkpoints(c,d)
