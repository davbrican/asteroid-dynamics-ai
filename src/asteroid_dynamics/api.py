"""Local-first HTTP interface for the orbital prediction MVP."""
from datetime import date
from threading import Lock
from pathlib import Path
from typing import Annotated, Literal

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, StrictInt, StringConstraints, field_validator

from .observation_api import router as observation_router
from .detection_api import router as detection_router

from .prediction import (PLANETS, UpstreamError, known_initial_states,
                         predict_trajectory, validate_epoch, validate_vector)

app = FastAPI(title="Asteroid Dynamics AI",version="0.11.0",
              description="Experimental asteroid trajectory prediction; not an impact-risk service.")
app.include_router(observation_router)
app.include_router(detection_router)
_job_lock = Lock()
Number = Annotated[str,StringConstraints(pattern=r"^[1-9][0-9]{0,8}$")]
Vector = tuple[Annotated[float,Field(strict=True,allow_inf_nan=False)],
               Annotated[float,Field(strict=True,allow_inf_nan=False)],
               Annotated[float,Field(strict=True,allow_inf_nan=False)]]


class RequestBase(BaseModel):
    model_config = ConfigDict(extra="forbid")
    initial_date_tdb: date
    horizon_days: Annotated[StrictInt,Field(ge=1,le=30)]
    steps_per_day: Literal[4,96] = 4

    @field_validator("initial_date_tdb",mode="before")
    @classmethod
    def validate_date(cls,value):
        if not isinstance(value,str) or len(value)!=10:
            raise ValueError("Expected YYYY-MM-DD TDB date")
        return date.fromisoformat(value)

    @field_validator("steps_per_day",mode="before")
    @classmethod
    def validate_steps(cls,value):
        if type(value) is not int:
            raise ValueError("Expected integer steps per day")
        return value


class KnownRequest(RequestBase):
    target_number: Number


class State(BaseModel):
    model_config = ConfigDict(extra="forbid")
    position_km: Vector
    velocity_km_s: Vector

    @field_validator("position_km","velocity_km_s",mode="before")
    @classmethod
    def validate_components(cls,value):
        if not isinstance(value,(list,tuple)) or any(type(q) not in (int,float) for q in value):
            raise ValueError("Expected numeric vector components")
        return value


class ManualRequest(RequestBase):
    asteroid: State
    planets: dict[str,State]
    target_number: Number | None = None

    @field_validator("planets")
    @classmethod
    def validate_planets(cls,value):
        if set(value)!=set(PLANETS):
            raise ValueError("Expected planetary barycenter IDs 1 through 8")
        return value


class Sample(BaseModel):
    day: int
    date_tdb: str
    jd_tdb: str
    position_km: Vector
    velocity_km_s: Vector
    planetary_positions_km: dict[str,Vector]
    earth_moon_barycenter_distance_km: float


class Minimum(BaseModel):
    day: int
    date_tdb: str
    distance_km: float
    at_boundary: bool
    relative_to: str
    sample_interval_days: int


class PredictionResponse(BaseModel):
    schema_version: int
    target_number: str | None
    initial_date_tdb: str
    horizon_days: int
    frame: str
    center: str
    time_scale: str
    correction: str
    units: dict[str,str]
    model: dict
    source: dict
    warnings: list[str]
    samples: list[Sample]
    sampled_minimum: Minimum


@app.get("/health")
def health():
    return {"status":"ok","version":app.version}


def bounded_job(request,provider):
    try:
        validate_epoch(request.initial_date_tdb,request.horizon_days,request.steps_per_day)
    except ValueError as error:
        raise HTTPException(422,detail=str(error)) from None
    if not _job_lock.acquire(blocking=False):
        raise HTTPException(429,detail="A prediction is already running",headers={"Retry-After":"5"})
    try:
        asteroid,planets,source = provider()
        return predict_trajectory(request.initial_date_tdb,request.horizon_days,request.steps_per_day,
                                  asteroid,planets,source,request.target_number)
    except UpstreamError:
        raise HTTPException(502,detail="Unable to obtain validated Horizons initial state") from None
    except (ValueError,OverflowError,ZeroDivisionError):
        raise HTTPException(422,detail="Invalid or numerically unstable initial state") from None
    finally:
        _job_lock.release()


@app.post("/v1/propagate",response_model=PredictionResponse)
def propagate_known(request:KnownRequest):
    return bounded_job(request,lambda:known_initial_states(request.target_number,request.initial_date_tdb))


@app.post("/v1/propagate/state",response_model=PredictionResponse)
def propagate_manual(request:ManualRequest):
    return bounded_job(request,lambda:(request.asteroid.model_dump(),
        {k:v.model_dump() for k,v in request.planets.items()},{"kind":"user_supplied"}))


_WEB_ROOT = Path(__file__).with_name("web")
app.mount("/assets", StaticFiles(directory=_WEB_ROOT), name="assets")


@app.get("/", include_in_schema=False)
def web_app():
    return FileResponse(_WEB_ROOT/"index.html", media_type="text/html")


@app.get("/observations", include_in_schema=False)
def observations_page():
    return FileResponse(_WEB_ROOT/"observations.html",media_type="text/html")
