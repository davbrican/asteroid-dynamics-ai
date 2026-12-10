"""Newtonian point-mass propagation in kilometres and seconds."""
from math import sqrt, isfinite

def propagate(positions, velocities, mu, dt, steps, method="verlet"):
    """Return final Cartesian states; mu is each body's GM in km^3/s^2.

    Zero GM represents a massless test particle. Inputs are inertial states.
    """
    p = tuple(tuple(row) for row in positions)
    v = tuple(tuple(row) for row in velocities)
    mu = tuple(mu)
    if not p or len(p) != len(v) or len(p) != len(mu):
        raise ValueError("Inconsistent body counts")
    if any(len(row) != 3 or not all(map(isfinite, row)) for row in p + v):
        raise ValueError("Expected finite Cartesian vectors")
    if any(not isfinite(m) or m < 0 for m in mu):
        raise ValueError("Invalid gravitational parameter")
    if not isfinite(dt) or dt <= 0 or type(steps) is not int or steps < 0:
        raise ValueError("Invalid integration interval")
    if method not in ("rk4", "verlet"):
        raise ValueError("Unknown integrator")

    def acceleration(x):
        result = []
        for i, body in enumerate(x):
            a = [0.0, 0.0, 0.0]
            for j, other in enumerate(x):
                if i == j:
                    continue
                d = [other[k] - body[k] for k in range(3)]
                r2 = sum(q*q for q in d)
                if r2 == 0:
                    raise ValueError("Coincident bodies")
                factor = mu[j] / (r2 * sqrt(r2))
                for k in range(3):
                    a[k] += factor * d[k]
            result.append(tuple(a))
        return tuple(result)

    def add(x, y, scale):
        return tuple(tuple(a + scale*b for a, b in zip(u, w))
                     for u, w in zip(x, y))

    def combine(x, a, b, c, d):
        return tuple(tuple(q + dt*(w+2*e+2*f+g)/6
                           for q,w,e,f,g in zip(*rows))
                     for rows in zip(x,a,b,c,d))

    a = acceleration(p)
    for _ in range(steps):
        if method == "verlet":
            half = add(v, a, dt/2)
            p = add(p, half, dt)
            a = acceleration(p)
            v = add(half, a, dt/2)
        else:
            b = acceleration(add(p, v, dt/2))
            v2 = add(v, a, dt/2)
            c = acceleration(add(p, v2, dt/2))
            v3 = add(v, b, dt/2)
            d = acceleration(add(p, v3, dt))
            v4 = add(v, c, dt)
            p = combine(p, v, v2, v3, v4)
            v = combine(v, a, b, c, d)
            a = acceleration(p)
        if not all(isfinite(q) for row in p+v for q in row):
            raise ValueError("Nonfinite integrated state")
    return p, v
