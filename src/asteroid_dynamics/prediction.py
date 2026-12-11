"""Bounded orbital prediction service using initial states only."""
from datetime import date, datetime, timedelta, timezone
from hashlib import sha256
import json
import math

from .benchmark import SUN_GM, PLANET_GM, relative_state
from .horizons import SOURCE, parameters, parse_response, julian_day
from .propagation import propagate
from urllib.parse import urlencode
from urllib.request import urlopen

PLANETS = tuple(PLANET_GM)
WARNINGS = [
    "Experimental Newtonian point-mass model; no orbital covariance or uncertainty.",
    "Earth distance refers to the Earth-Moon barycenter, not Earth's center.",
    "Daily sampled minimum is not a continuous closest approach or impact risk estimate.",
    "Omitted effects include separate lunar motion, relativity and nongravitational acceleration.",
    "Validated only on bounded research cohorts; accuracy is not guaranteed for arbitrary targets.",
]


class UpstreamError(RuntimeError):
    """The upstream source could not provide a validated initial state."""


def fetch_payload(params):
    with urlopen(SOURCE+"?"+urlencode(params),timeout=15) as response:
        return json.load(response)


def initial_state(target, epoch, kind, fetch=fetch_payload):
    """Validate two daily rows, retain only the initial row as model input."""
    end = epoch+timedelta(days=1)
    query = parameters(target,epoch,end,kind)
    try:
        payload = fetch(query)
        records = parse_response(payload,target,epoch,end,kind)
        row = records[0]
        fingerprint = sha256(json.dumps(payload,sort_keys=True,separators=(",",":"),
                                       ensure_ascii=False,allow_nan=False).encode()).hexdigest()
    except (ValueError,TypeError,KeyError,OSError,RuntimeError) as error:
        raise UpstreamError("Unable to obtain validated Horizons initial state") from error
    state = {"position_km":tuple(row[k] for k in ("x_km","y_km","z_km")),
             "velocity_km_s":tuple(row[k] for k in ("vx_km_s","vy_km_s","vz_km_s"))}
    provenance = {"target":target,"kind":kind,"source":SOURCE,"query":query,
                  "retrieved_at_utc":datetime.now(timezone.utc).isoformat(),
                  "canonical_payload_sha256":fingerprint,"api_version":payload["signature"]["version"]}
    return state,provenance


def known_initial_states(target,epoch,fetch=fetch_payload):
    asteroid,provenance = initial_state(target,epoch,"asteroid",fetch)
    planets,refs = {},[provenance]
    for k in PLANETS:
        planets[k],prov = initial_state(k,epoch,"planetary_barycenter",fetch)
        refs.append(prov)
    return asteroid,planets,{"kind":"jpl_horizons","snapshots":refs}


def validate_epoch(epoch,days,steps):
    if (type(days) is not int or not 1<=days<=30 or type(steps) is not int or steps not in (4,96)
            or not date(1900,1,1)<=epoch<=date(2099,12,31)-timedelta(days=days)):
        raise ValueError("Invalid date, horizon or step count")


def validate_vector(state):
    p,v = tuple(state["position_km"]),tuple(state["velocity_km_s"])
    for values,limit in ((p,1e11),(v,1e4)):
        if len(values)!=3 or any(type(q) not in (int,float) or not math.isfinite(q)
                                 or abs(q)>limit for q in values):
            raise ValueError("Invalid or out-of-range Cartesian state")
    return tuple(map(float,p)),tuple(map(float,v))


def predict_trajectory(epoch,days,steps,asteroid,planets,provenance,target=None):
    """Return daily heliocentric states; all motion evolves from a single epoch."""
    validate_epoch(epoch,days,steps)
    if set(planets)!=set(PLANETS):
        raise ValueError("Expected exactly eight planetary barycenters")
    ap,av = validate_vector(asteroid)
    pvectors = [validate_vector(planets[k]) for k in PLANETS]
    p = ((0.,0.,0.),)+tuple(q[0] for q in pvectors)+(ap,)
    v = ((0.,0.,0.),)+tuple(q[1] for q in pvectors)+(av,)
    mu = (SUN_GM,)+tuple(PLANET_GM.values())+(0.,)
    samples = []
    for day in range(days+1):
        if day:
            p,v = propagate(p,v,mu,86400/steps,steps,"rk4")
        rp,rv = relative_state(p,v)
        body_positions = {k:relative_state(p,v,target=i+1)[0] for i,k in enumerate(PLANETS)}
        distance = math.dist(rp,body_positions["3"])
        if not math.isfinite(distance):
            raise ValueError("Nonfinite sampled distance")
        samples.append({"day":day,"date_tdb":str(epoch+timedelta(days=day)),
                        "jd_tdb":str(julian_day(epoch+timedelta(days=day))),
                        "position_km":rp,"velocity_km_s":rv,
                        "planetary_positions_km":body_positions,
                        "earth_moon_barycenter_distance_km":distance})
    closest = min(samples,key=lambda s:s["earth_moon_barycenter_distance_km"])
    return {"schema_version":1,"target_number":target,"initial_date_tdb":str(epoch),
            "horizon_days":days,"frame":"ICRF","center":"Sun (10)","time_scale":"TDB",
            "correction":"geometric","units":{"position":"km","velocity":"km/s","epoch":"JD TDB"},
            "model":{"name":"newtonian_nbody_rk4","steps_per_day":steps,"step_seconds":86400/steps,
                     "sun_gm_km3_s2":SUN_GM,"planetary_gm_km3_s2":PLANET_GM},
            "source":provenance,"warnings":WARNINGS,"samples":samples,
            "sampled_minimum":{"day":closest["day"],"date_tdb":closest["date_tdb"],
                               "distance_km":closest["earth_moon_barycenter_distance_km"],
                               "at_boundary":closest["day"] in (0,days),
                               "relative_to":"Earth-Moon barycenter (3)","sample_interval_days":1}}
