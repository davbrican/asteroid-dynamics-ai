import math
import unittest

from asteroid_dynamics.propagation import propagate


class PropagationTests(unittest.TestCase):
    def test_circular_orbit(self):
        for method in ("rk4", "verlet"):
            with self.subTest(method=method):
                p, v = propagate([(0,0,0),(1,0,0)],
                                 [(0,0,0),(0,1,0)], [1,0],
                                 2*math.pi/1000, 1000, method)
                self.assertLess(math.dist(p[1], (1,0,0)), 0.001)
                energy = sum(x*x for x in v[1])/2 - 1/math.dist(p[1], (0,0,0))
                angular = p[1][0]*v[1][1] - p[1][1]*v[1][0]
                self.assertLess(abs(energy+0.5)/0.5, 0.001)
                self.assertLess(abs(angular-1), 0.001)

    def test_momentum(self):
        for method in ("rk4", "verlet"):
            _, v = propagate([(-1,0,0),(1,0,0),(0,3,0)],
                             [(0,1,0),(0,-0.5,0),(0,0,0)],
                             [1,2,0.5], 0.001, 100, method)
            for k in range(3):
                self.assertAlmostEqual(v[0][k]+2*v[1][k]+0.5*v[2][k], 0, places=12)

    def test_collision(self):
        with self.assertRaises(ValueError):
            propagate([(0,0,0)]*2, [(0,0,0)]*2, [1,1], 1, 1)

    def test_invalid_interval(self):
        with self.assertRaises(ValueError):
            propagate([(0,0,0)], [(0,0,0)], [1], -1, 1)
