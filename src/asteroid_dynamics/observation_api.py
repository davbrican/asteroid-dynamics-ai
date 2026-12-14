"""Local observation set HTTP interface."""
from threading import Lock
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile

from .observations import (MAX_FILE, MAX_TOTAL, MAX_FRAMES, ROLES, ingest_set, list_sets,
                           get_set, store_root)

router=APIRouter(prefix="/v1/observations",tags=["observations"])
_lock=Lock()


async def read_upload(file):
    if not isinstance(file,UploadFile):
        raise ValueError("Expected FITS upload")
    raw=await file.read(MAX_FILE+1)
    if len(raw)>MAX_FILE:
        raise ValueError("FITS exceeds per-file limit")
    return file.filename,raw


@router.post("")
async def upload(request:Request):
    try:
        size=int(request.headers.get("content-length","-1"))
    except ValueError:
        size=-1
    if not 0<size<=MAX_TOTAL+1024**2:
        raise HTTPException(413,"Upload exceeds limit or lacks Content-Length")
    if not _lock.acquire(blocking=False):
        raise HTTPException(429,"Observation ingestion already running")
    try:
        async with request.form(max_files=MAX_FRAMES+3,max_fields=4) as form:
            if set(form.keys())-{"science","mode","hdu",*ROLES}:
                raise ValueError("Unexpected multipart field")
            science_files=form.getlist("science")
            if not 1<=len(science_files)<=MAX_FRAMES or len(form.getlist("mode"))!=1:
                raise ValueError("Expected 1–12 science files and one declared mode")
            for key in ("hdu",*ROLES):
                if len(form.getlist(key))>1:
                    raise ValueError("Duplicate multipart field")
            science=[]
            total=0
            masters={}
            for file in science_files:
                item=await read_upload(file)
                total+=len(item[1])
                if total>MAX_TOTAL:
                    raise ValueError("Total upload exceeds limit")
                science.append(item)
            for role in ROLES:
                if role in form:
                    item=await read_upload(form[role])
                    total+=len(item[1])
                    if total>MAX_TOTAL:
                        raise ValueError("Total upload exceeds limit")
                    masters[role]=item
            hdu=form.get("hdu")
            return await run_in_threadpool(ingest_set,store_root(),science,str(form["mode"]),
                                           masters,int(hdu) if hdu not in (None,"") else None)
    except (ValueError,TypeError,OverflowError) as error:
        raise HTTPException(422,str(error)[:350]) from None
    except OSError:
        raise HTTPException(500,"Unable to store observation set") from None
    finally:
        _lock.release()


@router.get("")
def catalog():
    try:
        return {"sets":list_sets(store_root())}
    except (OSError,ValueError,KeyError):
        raise HTTPException(500,"Observation store is invalid") from None


def checked_manifest(set_id):
    try:
        return get_set(store_root(),set_id)
    except FileNotFoundError:
        raise HTTPException(404,"Unknown observation set") from None
    except (ValueError,OSError,KeyError,TypeError):
        raise HTTPException(409,"Observation integrity check failed") from None


@router.get("/{set_id}")
def manifest(set_id:str):
    return checked_manifest(set_id)


@router.get("/{set_id}/frames/{frame_id}/{kind}")
def frame(set_id:str,frame_id:str,kind:str):
    if kind not in ("preview","calibrated"):
        raise HTTPException(404,"Unknown frame resource")
    result=checked_manifest(set_id)
    item=next((f[kind] for f in result["frames"] if f["frame_id"]==frame_id),None)
    if item is None:
        raise HTTPException(404,"Unknown frame")
    return FileResponse(store_root()/set_id/item["path"],
        media_type="image/png" if kind=="preview" else "application/fits",
        filename=None if kind=="preview" else f"{set_id}-{frame_id}.fits")
