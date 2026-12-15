"""Bounded local FITS observation sets with explicit calibration and astrometry."""
import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import fcntl
import hashlib
from io import BytesIO
import json
import math
import os
from pathlib import Path
import re
import shutil
import tempfile
import uuid

import numpy as np
from astropy.coordinates import SkyCoord
from astropy.io import fits
from astropy.time import Time, TimeDelta
from astropy.wcs import WCS, SingularMatrixError
from astropy.wcs.utils import wcs_to_celestial_frame
from PIL import Image

MAX_FILE = 16 * 1024**2
MAX_TOTAL = 64 * 1024**2
MAX_STORE = 512 * 1024**2
MAX_FRAMES = 12
MAX_SIDE = 3072
MAX_PIXELS = 6_000_000
MIN_VALID_FRACTION = .90
ID_PATTERN = re.compile(r"[a-f0-9]{32}")
MODES = ("calibrated", "raw")
ROLES = ("bias", "dark", "flat")


def digest_bytes(data):
    return hashlib.sha256(data).hexdigest()


def digest_path(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest() if hasattr(hashlib, "file_digest") else digest_bytes(stream.read())


def store_root():
    return Path(os.environ.get("ASTEROID_OBSERVATIONS_DIR", "data/observations"))


def read_bounded(path):
    with Path(path).open("rb") as stream:
        data = stream.read(MAX_FILE+1)
    if len(data)>MAX_FILE:
        raise ValueError("FITS exceeds per-file limit")
    return data


def filename(name):
    name = str(name)
    if not name or len(name)>150 or "/" in name or "\\" in name or any(ord(c)<32 for c in name):
        raise ValueError("Invalid input filename")
    return name


def read_image(raw, index=None, *, with_mask=False):
    """Strict legacy reader by default; opt in to explicit mask-aware science."""
    if not isinstance(raw,bytes) or not 0<len(raw)<=MAX_FILE or not raw.startswith(b"SIMPLE  ="):
        raise ValueError("Expected bounded uncompressed FITS")
    try:
        with fits.open(BytesIO(raw),memmap=False,lazy_load_hdus=False,do_not_scale_image_data=True) as hdus:
            if len(hdus)>16 or any(isinstance(h,fits.CompImageHDU) for h in hdus):
                raise ValueError("Unsupported HDU count or compression")
            hdus.verify("exception")
            choices=[i for i,h in enumerate(hdus) if isinstance(h,(fits.PrimaryHDU,fits.ImageHDU)) and h.header.get("NAXIS")==2 and h.name not in ("DQ","MASK")]
            if index is None:
                if len(choices)==1:
                    index=choices[0]
                else:
                    science=[i for i in choices if hdus[i].name=="SCI"]
                    if len(science)!=1:
                        raise ValueError("Select an unambiguous 2D science HDU")
                    index=science[0]
            if type(index) is not int or index not in choices:
                raise ValueError("Selected HDU must be a 2D numeric image")
            hdu=hdus[index]
            header=hdu.header.copy()
            if (not all(1<=header.get(k,0)<=MAX_SIDE for k in ("NAXIS1","NAXIS2"))
                    or header["NAXIS1"]*header["NAXIS2"]>MAX_PIXELS):
                raise ValueError("Image dimensions exceed supported limits")
            if header.get("BITPIX") not in (8,16,32,64,-32,-64):
                raise ValueError("Unsupported FITS numeric type")
            pixels=hdu.data
            if pixels is None or pixels.shape!=(header["NAXIS2"],header["NAXIS1"]):
                raise ValueError("Invalid image array")
            blank=np.zeros(pixels.shape,dtype=bool)
            if "BLANK" in header and header["BITPIX"]>0:
                blank=pixels==header["BLANK"]
            array=np.asarray(pixels,dtype=np.float64)
            array=array*float(header.get("BSCALE",1))+float(header.get("BZERO",0))
            nonfinite=~np.isfinite(array)&~blank
            dq=np.zeros(pixels.shape,dtype=bool)
            dq_indices=[j for j,h in enumerate(hdus) if h.name in ("DQ","MASK")
                        and h.header.get("EXTVER",1)==header.get("EXTVER",1)]
            if len(dq_indices)>1:
                raise ValueError("Ambiguous matching DQ/MASK extension")
            if dq_indices:
                q=hdus[dq_indices[0]]
                if (not isinstance(q,fits.ImageHDU) or q.header.get("NAXIS")!=2
                    or (q.header.get("NAXIS2"),q.header.get("NAXIS1"))!=pixels.shape
                    or q.header.get("BITPIX",0) not in (8,16,32,64)
                    or float(q.header.get("BSCALE",1))!=1
                    or float(q.header.get("BZERO",0)) not in (0,32768,2147483648,9223372036854775808)):
                    raise ValueError("Incompatible DQ/MASK image")
                # Unsigned FITS integer storage uses BZERO. A physical zero
                # corresponds to raw -BZERO; compare without float rounding.
                dq=q.data!= -int(q.header.get("BZERO",0))
                if "BLANK" in q.header:
                    dq |= q.data==q.header["BLANK"]
            mask=blank|nonfinite|dq
            counts={"blank":int(blank.sum()),"nonfinite":int(nonfinite.sum()),
                    "dq_nonzero":int(dq.sum()),"invalid":int(mask.sum()),
                    "dq_hdu":dq_indices[0] if dq_indices else None}
            if not with_mask and counts["invalid"]:
                raise ValueError("Invalid image pixels require mask-aware science ingestion")
            if counts["invalid"]>array.size*(1-MIN_VALID_FRACTION)+1e-8:
                raise ValueError("Image has less than 90 percent valid pixels")
            array[mask]=np.nan
            merged=hdus[0].header.copy()
            merged.extend(header,update=True,strip=False)
            return (array,merged,index,mask,counts) if with_mask else (array,merged,index)
    except (OSError,TypeError,IndexError,KeyError,OverflowError,fits.verify.VerifyError) as error:
        raise ValueError("Invalid or unsupported FITS image") from error


def celestial_wcs(header):
    """Use source primary celestial WCS; narrow explicit PS1 legacy TAN fallback."""
    try:
        return WCS(header,naxis=2,relax=True),"source_primary"
    except SingularMatrixError:
        # Some IASC PS1 practice files carry alternate focal-plane/legacy
        # polynomial cards which WCSLIB interprets as a singular primary
        # solution. Only extract an explicitly supplied primary linear TAN
        # convention, never synthesize coordinates or silently remove actual
        # primary distortion terms. Original header remains archived.
        if (str(header.get("TELESCOP","")).strip().upper()!="PS1"
            or str(header.get("INSTRUME","")).strip().upper()!="GPC1"
            or tuple(str(header.get(k,"")).strip().upper() for k in ("CTYPE1","CTYPE2"))!=("RA---TAN","DEC--TAN")):
            raise
        required=("CRPIX1","CRPIX2","CRVAL1","CRVAL2","CDELT1","CDELT2","CROTA2","EQUINOX")
        if (not all(k in header and math.isfinite(float(header[k])) for k in required)
            or float(header["CDELT1"])==0 or float(header["CDELT2"])==0
            or float(header["EQUINOX"])!=2000
            or any(str(header.get(k,"deg")).strip().lower()!="deg" for k in ("CUNIT1","CUNIT2"))
            or ("CROTA1" in header and not math.isclose(float(header["CROTA1"]),float(header["CROTA2"]),abs_tol=1e-8,rel_tol=0))):
            raise ValueError("Incomplete PS1 primary TAN convention")
        if any(re.fullmatch(r"(?:PC|CD)\d+_\d+|(?:PC|CD)\d{6}|(?:PV|PS)\d+_\d+|(?:A|B|AP|BP)_.*|CPDIS\d+|DET2IM\d+|D2IMDIS\d+",key)
               for key in header.keys()):
            raise ValueError("Conflicting primary WCS transformation; not safe to isolate linear TAN")
        primary=fits.Header()
        for key in ("NAXIS","NAXIS1","NAXIS2","WCSAXES","CTYPE1","CTYPE2","CRPIX1","CRPIX2",
                    "CRVAL1","CRVAL2","CUNIT1","CUNIT2","CDELT1","CDELT2","CROTA1","CROTA2",
                    "RADESYS","RADECSYS","EQUINOX","LONPOLE","LATPOLE"):
            if key in header:
                primary[key]=header[key]
        return WCS(primary,naxis=2,relax=False),"ps1_explicit_primary_linear_tan"


def observation_metadata(header,array):
    try:
        start=str(header["DATE-OBS"]).strip()
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}",start):
            start += "T"+str(header["TIME-OBS"]).strip()
        if "T" not in start or str(header.get("TIMESYS","UTC")).strip().upper()!="UTC":
            raise ValueError("Expected UTC DATE-OBS with exposure start time")
        if start.endswith("Z"):
            start=start[:-1]
        t=Time(start,format="isot",scale="utc")
        exposure=float(header["EXPTIME"])
        if not math.isfinite(exposure) or not 0<exposure<=86400:
            raise ValueError("Invalid exposure seconds")
        mid=t+TimeDelta(exposure/2,format="sec")
        wcs,wcs_source=celestial_wcs(header)
        if not wcs.has_celestial or wcs.pixel_n_dim!=2 or wcs.world_n_dim!=2 or not all(
                str(c).upper().startswith(prefix) for c,prefix in zip(wcs.wcs.ctype,("RA","DEC"))):
            raise ValueError("Expected equatorial RA/DEC celestial WCS")
        if any(getattr(wcs,key,None) is not None for key in ("cpdis1","cpdis2","det2im1","det2im2")):
            raise ValueError("Lookup-table WCS distortion is not supported")
        frame=wcs_to_celestial_frame(wcs)
        if frame.name!="icrs" and not (frame.name=="fk5" and abs(frame.equinox.jyear-2000)<1e-8):
            raise ValueError("Expected ICRS or FK5 J2000 WCS")
        ny,nx=array.shape
        xy=np.array([[0,0],[nx-1,0],[0,ny-1],[nx-1,ny-1],[(nx-1)/2,(ny-1)/2]])
        world=wcs.all_pix2world(xy,0)
        back=wcs.all_world2pix(world,0)
        if not np.isfinite(world).all() or not np.isfinite(back).all() or np.max(np.abs(back-xy))>0.01:
            raise ValueError("Invalid celestial WCS round trip")
        sky=SkyCoord(world[-1,0],world[-1,1],unit="deg",frame=frame).icrs
        t.precision=6;mid.precision=6
        precise_start,precise_mid=t.utc.isot,mid.utc.isot
        t.precision=3;mid.precision=3
        meta={"start_utc":t.utc.isot,"mid_utc":mid.utc.isot,
              "start_utc_precise":precise_start,"mid_utc_precise":precise_mid,"source_date_obs":str(header["DATE-OBS"]),"mid_jd_utc":float(mid.utc.jd),
              "exposure_seconds":exposure,"width":nx,"height":ny,"wcs_frame":frame.name.upper(),"wcs_source":wcs_source,
              "center_ra_icrs_deg":float(sky.ra.deg),"center_dec_icrs_deg":float(sky.dec.deg),
              "time_scale_assumption":"FITS TIMESYS or UTC default",
              "instrument":str(header.get("INSTRUME",""))[:100],"telescope":str(header.get("TELESCOP",""))[:100],
              "filter":str(header.get("FILTER",""))[:100],"input_bunit":str(header.get("BUNIT","unspecified"))[:100]}
        return meta,wcs
    except (ValueError,TypeError,KeyError,OverflowError,RuntimeError) as error:
        raise ValueError("Invalid exposure metadata or celestial WCS: "+str(error)[:250]) from error


def calibrate(raw,bias,dark,flat,exposure,mask=None):
    if any(a.shape!=raw.shape or not np.isfinite(a).all() for a in (bias,dark,flat)) or np.any(flat<=0):
        raise ValueError("Calibration masters must match image shape; flat must be strictly positive")
    mask=np.zeros(raw.shape,dtype=bool) if mask is None else mask
    if mask.shape!=raw.shape or not np.isfinite(raw[~mask]).all():
        raise ValueError("Invalid raw science pixels")
    result=(raw-bias-dark*exposure)/flat
    if not np.isfinite(result[~mask]).all():
        raise ValueError("Nonfinite calibrated pixels")
    result[mask]=np.nan
    return result


def preview(array,path,mask=None):
    mask=~np.isfinite(array) if mask is None else mask
    low,high=np.percentile(array[~mask],[1,99.5])
    if high<=low:
        scaled=np.zeros(array.shape,dtype=np.uint8)
    else:
        scaled=np.zeros(array.shape,dtype=np.uint8)
        scaled[~mask]=np.rint(np.clip((array[~mask]-low)/(high-low),0,1)*255).astype(np.uint8)
    if mask.any():
        rgb=np.repeat(scaled[...,None],3,axis=2)
        rgb[mask]=(255,40,120)
        image=Image.fromarray(np.flipud(rgb))
    else:
        image=Image.fromarray(np.flipud(scaled))
    image.thumbnail((768,768))
    image.save(path,format="PNG")
    return {"lower_percentile":1,"upper_percentile":99.5,"lower_value":float(low),"upper_value":float(high),
            "orientation":"FITS y increases upwards; display only",
            "invalid_pixel_color":"pink" if mask.any() else None}


@contextmanager
def locked_store(root):
    root=Path(root)
    root.mkdir(parents=True,exist_ok=True)
    with (root/".lock").open("a") as stream:
        fcntl.flock(stream,fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(stream,fcntl.LOCK_UN)


def file_info(path,relative,name=None):
    result={"path":relative,"sha256":digest_path(path),"bytes":path.stat().st_size}
    if name is not None:
        result["original_name"]=name
    return result


def write_json(path,value):
    path.write_text(json.dumps(value,indent=2,sort_keys=True,allow_nan=False)+"\n",encoding="utf-8")


def ingest_set(root,science,mode="calibrated",masters=None,hdu=None,source=None):
    """Science and masters are (original filename, bytes), not filesystem paths."""
    root=Path(root)
    masters=masters or {}
    if mode not in MODES or not 1<=len(science)<=MAX_FRAMES:
        raise ValueError("Invalid science count or calibration mode")
    if set(masters)!=(set(ROLES) if mode=="raw" else set()):
        raise ValueError("Raw mode requires exactly bias, dark rate and normalized flat masters")
    all_inputs=list(science)+list(masters.values())
    if any(not isinstance(raw,bytes) or not 0<len(raw)<=MAX_FILE for _,raw in all_inputs):
        raise ValueError("Invalid file size")
    if sum(len(raw) for _,raw in all_inputs)>MAX_TOTAL:
        raise ValueError("Total upload exceeds limit")
    if len({digest_bytes(raw) for _,raw in science})!=len(science):
        raise ValueError("Duplicate science image")
    for name,_ in all_inputs:
        filename(name)
    with locked_store(root):
        used=sum(p.stat().st_size for p in root.rglob("*") if p.is_file())
        if used>=MAX_STORE:
            raise ValueError("Observation storage quota exceeded")
        stage=Path(tempfile.mkdtemp(prefix=".stage-",dir=root))
        set_id=uuid.uuid4().hex
        try:
            (stage/"original").mkdir()
            (stage/"frames").mkdir()
            master_arrays,master_info={},{}
            for role in ROLES:
                if role not in masters:
                    continue
                name,raw=masters[role]
                arr,_,index=read_image(raw)
                master_arrays[role]=arr
                rel=f"original/{role}.fits"
                (stage/rel).write_bytes(raw)
                master_info[role]={**file_info(stage/rel,rel,name),"hdu":index}
            frames=[]
            shape=None
            for i,(name,raw) in enumerate(science):
                array,header,index,mask,mask_counts=read_image(raw,hdu,with_mask=True)
                meta,wcs=observation_metadata(header,array)
                if shape is None:
                    shape=array.shape
                if array.shape!=shape:
                    raise ValueError("Science image shapes do not match")
                if mode=="raw":
                    array=calibrate(array,*(master_arrays[k] for k in ROLES),meta["exposure_seconds"],mask=mask)
                prefix=f"{i:02d}"
                original=f"original/{prefix}.fits"
                calibrated=f"frames/{prefix}.fits"
                png=f"frames/{prefix}.png"
                (stage/original).write_bytes(raw)
                out=wcs.to_header(relax=True)
                out["DATE-OBS"]=meta["start_utc_precise"]
                out["TIMESYS"]="UTC"
                out["EXPTIME"]=meta["exposure_seconds"]
                out["BUNIT"]="ADU" if mode=="raw" else meta["input_bunit"]
                out["HISTORY"]="Asteroid Dynamics AI: user-declared "+mode+" input."
                if meta["wcs_source"]=="ps1_explicit_primary_linear_tan":
                    out["HISTORY"]="PS1 primary linear TAN only; alternate/instrument solution not applied."
                if mode=="raw":
                    out["HISTORY"]="(raw-bias-dark_rate*EXPTIME)/normalized_flat"
                out["HISTORY"]="Invalid pixels are NaN; MASK extension 1=invalid, 0=valid."
                # Bound staging before writing large output. Reserve FITS
                # headers/padding and worst-case preview plus manifest overhead.
                staged=sum(p.stat().st_size for p in stage.rglob("*") if p.is_file())
                reserve=array.size*9+4*1024**2
                if used+staged+reserve>MAX_STORE:
                    raise ValueError("Observation storage quota exceeded")
                mask_header=fits.Header()
                mask_header["MASKVAL"]=1
                mask_header["HISTORY"]="1 invalid; 0 valid. Union of BLANK, nonfinite and nonzero DQ."
                fits.HDUList([fits.PrimaryHDU(array,header=out),
                    fits.ImageHDU(mask.astype(np.uint8),header=mask_header,name="MASK")]).writeto(stage/calibrated,checksum=True)
                stretch=preview(array,stage/png,mask)
                frames.append({"frame_id":prefix,**meta,"source_hdu":index,"mask":{**mask_counts,"valid_fraction":1-mask_counts["invalid"]/array.size,
                    "extension":"MASK","invalid_value":1,"science_invalid_value":"NaN"},
                    "original":file_info(stage/original,original,name),
                    "calibrated":file_info(stage/calibrated,calibrated),
                    "preview":{**file_info(stage/png,png),**stretch}})
            frames.sort(key=lambda f:f["mid_jd_utc"])
            if any(b["mid_jd_utc"]-a["mid_jd_utc"]<1e-9 for a,b in zip(frames,frames[1:])):
                raise ValueError("Duplicate exposure epochs")
            manifest={"schema_version":1,"set_id":set_id,"created_at_utc":datetime.now(timezone.utc).isoformat(),
                "mode":mode,"source":source or {"kind":"user_upload"},
                "calibration":{"declaration":"user supplied; not independently verified",
                               "formula":"(raw-bias-dark_rate*exposure_seconds)/flat" if mode=="raw" else "identity",
                               "master_units":{"bias":"ADU","dark":"ADU/s (bias subtracted)","flat":"normalized dimensionless"},
                               "masters":master_info},
                "frames":frames,"warnings":["WCS is supplied by the FITS source; not independently plate solved.",
                    "PS1 legacy primary TAN fallback, if flagged, excludes alternate/instrument polynomials; positional accuracy unverified.",
                    "Invalid science pixels preserved as NaN and explicit MASK; nonzero matching DQ is conservatively invalid. No image registration, photometric calibration or observer ephemerides validated.",
                    "No candidates or asteroid identifications have been computed."]}
            write_json(stage/"manifest.json",manifest)
            verify_set(stage,manifest)
            added=sum(p.stat().st_size for p in stage.rglob("*") if p.is_file())
            if used+added>MAX_STORE:
                raise ValueError("Observation storage quota exceeded")
            stage.rename(root/set_id)
            return manifest
        finally:
            if stage.exists():
                shutil.rmtree(stage)


def verify_set(directory,manifest):
    items=list(manifest["calibration"]["masters"].values())
    for frame in manifest["frames"]:
        items.extend(frame[k] for k in ("original","calibrated","preview"))
    for item in items:
        relative=Path(item["path"])
        if len(relative.parts)!=2 or relative.parts[0] not in ("original","frames") or ".." in relative.parts:
            raise ValueError("Invalid manifest path")
        path=Path(directory)/relative
        if not path.is_file() or path.stat().st_size!=item["bytes"] or digest_path(path)!=item["sha256"]:
            raise ValueError("Observation checksum mismatch")


def get_set(root,set_id,verify=True):
    if not ID_PATTERN.fullmatch(set_id):
        raise FileNotFoundError("Unknown observation set")
    directory=Path(root)/set_id
    manifest=json.loads((directory/"manifest.json").read_text())
    if manifest["set_id"]!=set_id or manifest["schema_version"]!=1:
        raise ValueError("Invalid observation manifest")
    if verify:
        verify_set(directory,manifest)
    return manifest


def list_sets(root):
    result=[]
    for directory in sorted(Path(root).glob("*")):
        if directory.is_dir() and ID_PATTERN.fullmatch(directory.name):
            manifest=get_set(root,directory.name,verify=False)
            result.append({"set_id":manifest["set_id"],"created_at_utc":manifest["created_at_utc"],
                "mode":manifest["mode"],"frames":len(manifest["frames"]),
                "first_mid_utc":manifest["frames"][0]["mid_utc"]})
    return sorted(result,key=lambda m:m["created_at_utc"],reverse=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("science",nargs="+",type=Path)
    parser.add_argument("--store",type=Path,default=store_root())
    parser.add_argument("--mode",choices=MODES,default="calibrated")
    parser.add_argument("--hdu",type=int)
    for role in ROLES:
        parser.add_argument("--"+role,type=Path)
    args=parser.parse_args()
    try:
        science=[(p.name,read_bounded(p)) for p in args.science]
        masters={k:(p.name,read_bounded(p)) for k in ROLES if (p:=getattr(args,k)) is not None}
        result=ingest_set(args.store,science,args.mode,masters,args.hdu,{"kind":"local_files"})
        print(json.dumps(result,allow_nan=False))
    except (ValueError,OSError) as error:
        parser.exit(1,f"Observation ingestion failed: {error}\n")


if __name__=="__main__":
    main()
