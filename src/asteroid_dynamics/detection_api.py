"""Local detection endpoints with a bounded synchronous worker."""
from threading import Lock
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from .detection import Settings,detect_set,save_report
from .observations import store_root

router=APIRouter(prefix="/v1/observations",tags=["detection"])
_lock=Lock()


class DetectionRequest(BaseModel):
    model_config=ConfigDict(extra="forbid")
    peak_sigma:float=Field(default=5,ge=4,le=15,strict=True,allow_inf_nan=False)
    min_snr:float=Field(default=8,ge=5,le=50,strict=True,allow_inf_nan=False)
    stationary_arcsec:float=Field(default=1.5,ge=.5,le=5,strict=True,allow_inf_nan=False)
    association_arcsec:float=Field(default=2,ge=.5,le=5,strict=True,allow_inf_nan=False)
    min_rate_arcsec_min:float=Field(default=.3,ge=.1,le=10,strict=True,allow_inf_nan=False)
    max_rate_arcsec_min:float=Field(default=120,ge=10,le=300,strict=True,allow_inf_nan=False)
    max_rms_arcsec:float=Field(default=1,ge=.1,le=3,strict=True,allow_inf_nan=False)
    min_displacement_arcsec:float=Field(default=5,ge=2,le=30,strict=True,allow_inf_nan=False)


@router.post("/{set_id}/detect")
def detect(set_id:str,request:DetectionRequest):
    if not _lock.acquire(blocking=False):
        raise HTTPException(429,"Detection already running")
    try:
        report=detect_set(store_root(),set_id,Settings(**request.model_dump()))
        path=save_report(store_root(),report)
        return {"report_id":path.stem,"report":report}
    except FileNotFoundError:
        raise HTTPException(404,"Unknown observation set") from None
    except (ValueError,KeyError,TypeError,RuntimeError) as error:
        raise HTTPException(422,str(error)[:350]) from None
    except OSError:
        raise HTTPException(500,"Unable to read or save detection report") from None
    finally:
        _lock.release()
