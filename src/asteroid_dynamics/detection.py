"""Conservative, bounded moving-point-source tracklet baseline."""
import argparse
from dataclasses import asdict, dataclass
import json
import math
from pathlib import Path
import tempfile
import os

import numpy as np
from astropy.coordinates import SkyCoord
from astropy.io import fits
from astropy.time import Time, TimeDelta
from astropy.wcs import WCS
from scipy.ndimage import gaussian_filter, maximum_filter
from scipy.spatial import cKDTree

from .observations import get_set, store_root, digest_path, locked_store, MAX_STORE, MAX_SIDE, MAX_PIXELS

ARCSEC = 180.0 / math.pi * 3600.0
SOURCE_CAP = 12000
PEAK_CAP = 30000
TOTAL_SOURCE_CAP = 60000
DIRECT_PAIR_LIMIT = 250000
WORK_CAP = 2000000
TRACK_CAP = 100
HYPOTHESIS_CAP = 100000
WARNINGS = [
    "Unverified moving-source candidates, not confirmed asteroids.",
    "Supplied WCS is not independently calibrated; catalog identification and observer location are not validated.",
    "Point-source, constant angular velocity approximation; no streak detection, orbital solution or uncertainty.",
    "SNR is an aperture proxy; residual is a fit diagnostic, not astrometric uncertainty.",
    "Stationary-source rejection may remove slow or blended movers; crowded fields and artifacts can produce false positives.",
]


@dataclass(frozen=True)
class Settings:
    peak_sigma: float = 5.0
    min_snr: float = 8.0
    stationary_arcsec: float = 1.5
    association_arcsec: float = 2.0
    min_rate_arcsec_min: float = 0.3
    max_rate_arcsec_min: float = 120.0
    max_rms_arcsec: float = 1.0
    min_displacement_arcsec: float = 5.0

    def __post_init__(self):
        bounds = {"peak_sigma": (4, 15), "min_snr": (5, 50),
                  "stationary_arcsec": (.5, 5), "association_arcsec": (.5, 5),
                  "min_rate_arcsec_min": (.1, 10), "max_rate_arcsec_min": (10, 300),
                  "max_rms_arcsec": (.1, 3), "min_displacement_arcsec": (2, 30)}
        for key, (low, high) in bounds.items():
            value = getattr(self, key)
            if type(value) not in (int, float) or not math.isfinite(value) or not low <= value <= high:
                raise ValueError("Invalid detection setting: " + key)
        if self.min_rate_arcsec_min >= self.max_rate_arcsec_min or self.max_rms_arcsec > self.association_arcsec:
            raise ValueError("Inconsistent detection settings")


def tangent_xy(ra_deg, dec_deg, center_ra_deg, center_dec_deg):
    """Gnomonic projection, east/north arcsec, continuous across RA=0."""
    ra, dec, ra0, dec0 = np.deg2rad([ra_deg, dec_deg, center_ra_deg, center_dec_deg])
    delta = ra-ra0
    denom = np.sin(dec0)*np.sin(dec)+np.cos(dec0)*np.cos(dec)*np.cos(delta)
    if denom < math.cos(math.radians(5)):
        raise ValueError("Source outside supported five-degree tangent field")
    return (float(ARCSEC*np.cos(dec)*np.sin(delta)/denom),
            float(ARCSEC*(np.cos(dec0)*np.sin(dec)-np.sin(dec0)*np.cos(dec)*np.cos(delta))/denom))


def robust_background(image, tile=64, mask=None):
    """Piecewise local median/MAD. Noise floor prevents zero-noise divisions."""
    background=np.empty_like(image)
    noise=np.empty_like(image)
    valid=image if mask is None else image[~mask]
    global_median=float(np.median(valid))
    floor=max(float(np.median(np.abs(valid-global_median)))*1.4826*.1,
              abs(global_median)*1e-12,1e-10)
    for y in range(0,image.shape[0],tile):
        for x in range(0,image.shape[1],tile):
            patch=image[y:y+tile,x:x+tile]
            if mask is not None:
                patch=patch[~mask[y:y+tile,x:x+tile]]
            med=float(np.median(patch)) if patch.size else global_median
            sigma=max(float(np.median(np.abs(patch-med)))*1.4826,floor) if patch.size else floor
            background[y:y+tile,x:x+tile]=med
            noise[y:y+tile,x:x+tile]=sigma
    return background,noise


def extract_sources(image, wcs, center, settings, mask=None):
    if image.ndim!=2 or min(image.shape)<11 or max(image.shape)>MAX_SIDE or image.size>MAX_PIXELS:
        raise ValueError("Invalid calibrated image")
    if mask is not None:
        if mask.shape!=image.shape or mask.dtype!=bool or not np.isfinite(image[~mask]).all() or mask.mean()>.10+1e-12:
            raise ValueError("Invalid calibrated mask")
        if not mask.any():
            mask=None
    if mask is None and not np.isfinite(image).all():
        raise ValueError("Nonfinite pixels without explicit mask")
    background,noise=robust_background(image,mask=mask)
    residual=image-background
    if mask is not None:
        # Zero is only a convolution placeholder; no accepted peak or
        # aperture can touch its support, including the 4px Gaussian radius.
        residual[mask]=0
    smoothed=gaussian_filter(residual,.9)
    peaks=(smoothed==maximum_filter(smoothed,size=5)) & (smoothed>=settings.peak_sigma*noise)
    if mask is not None:
        peaks &= ~maximum_filter(mask,size=17)
    peaks[:5,:]=False;peaks[-5:,:]=False;peaks[:,:5]=False;peaks[:,-5:]=False
    ys,xs=np.nonzero(peaks)
    if len(xs)>PEAK_CAP:
        raise ValueError("Peak cap exceeded; use a less crowded field or higher threshold")
    sources=[]
    yy,xx=np.mgrid[-4:5,-4:5]
    disk=xx**2+yy**2<=16
    for y,x in zip(ys,xs):
        patch=residual[y-4:y+5,x-4:x+5]
        sigma=float(noise[y,x])
        weights=np.where(disk,np.maximum(patch-sigma,0),0)
        flux=float(weights.sum())
        snr=flux/(sigma*math.sqrt(int(disk.sum())))
        if flux<=0 or snr<settings.min_snr:
            continue
        dx=float((weights*xx).sum()/flux)
        dy=float((weights*yy).sum()/flux)
        if math.hypot(dx,dy)>1.5:
            continue
        cov=np.array([[(weights*(xx-dx)**2).sum(),(weights*(xx-dx)*(yy-dy)).sum()],
                      [(weights*(xx-dx)*(yy-dy)).sum(),(weights*(yy-dy)**2).sum()]])/flux
        widths=np.sqrt(np.maximum(np.linalg.eigvalsh(cov),0))
        if widths[0]<.60 or widths[1]>2.5 or widths[1]/widths[0]>2.5:
            continue
        px,py=float(x+dx),float(y+dy)
        sky=wcs.pixel_to_world(px,py).icrs
        ra,dec=float(sky.ra.deg),float(sky.dec.deg)
        east,north=tangent_xy(ra,dec,*center)
        sources.append({"source_id":len(sources),"x_px":px,"y_px":py,
                        "ra_icrs_deg":ra,"dec_icrs_deg":dec,"east_arcsec":east,"north_arcsec":north,
                        "snr_proxy":snr,"width_major_px":float(widths[1]),"width_minor_px":float(widths[0])})
        if len(sources)>SOURCE_CAP:
            raise ValueError("Source cap exceeded; use a less crowded field or higher threshold")
    return sources


def coordinates(sources):
    return np.array([[s["east_arcsec"],s["north_arcsec"]] for s in sources],dtype=float).reshape(-1,2)


def stationary_masks(frames,radius):
    """A source with sky matches in at least two other frames is stationary-like."""
    positions=[coordinates(f) for f in frames]
    trees=[cKDTree(p) for p in positions]
    masks=[]
    for i,points in enumerate(positions):
        counts=np.ones(len(points),dtype=int)
        for j,tree in enumerate(trees):
            if i!=j and len(points):
                distance,_=tree.query(points,distance_upper_bound=radius)
                counts+=np.isfinite(distance)
        masks.append(counts>=3)
    return masks


def fit_track(indices,positions,times):
    epochs=np.array([times[i] for i,_ in indices])
    points=np.array([positions[i][j] for i,j in indices])
    design=np.column_stack([np.ones(len(epochs)),epochs-epochs[0]])
    coefficients=np.linalg.lstsq(design,points,rcond=None)[0]
    residuals=np.linalg.norm(points-design@coefficients,axis=1)
    return coefficients,residuals


class SearchBudget:
    """Count bounded work before allocating neighborhoods or fitting tracks."""
    def __init__(self):
        self.counts={"neighbor_visits":0,"endpoint_evaluations":0,"intermediate_queries":0}

    def add(self,key,count=1):
        self.counts[key]+=int(count)
        if self.counts[key]>WORK_CAP:
            raise ValueError(f"Association {key} budget exceeded ({WORK_CAP}); no partial report")

    def neighbors(self,tree,point,radius):
        # Count before materializing: never allocate an unbounded pair array.
        count=tree.query_ball_point(point,radius,return_length=True)
        self.add("neighbor_visits",count)
        return tree.query_ball_point(point,radius) if count else []


def endpoint_seeds(first, positions, trees, times, settings, required, budget, mode):
    p0=positions[0][first]
    span=times[-1]
    max_distance=settings.max_rate_arcsec_min*span/60
    if mode=="direct":
        return sorted(budget.neighbors(trees[-1],p0,max_distance))
    # Every track of the required support must hit one of these middle
    # epochs. A valid endpoint at fraction f satisfies
    # |anchor - (start + f*(endpoint-start))| <= association radius.
    # This implies the endpoint lies in a radius r/f around the
    # extrapolated anchor. Global KD queries include partition boundaries.
    possible=set()
    radius=settings.association_arcsec
    pad=1e-8
    for i in range(1,len(positions)-required+2):
        f=times[i]/span
        budget.add("intermediate_queries")
        for j in budget.neighbors(trees[i],p0,max_distance*f+radius+pad):
            endpoint=p0+(positions[i][j]-p0)/f
            budget.add("intermediate_queries")
            possible.update(budget.neighbors(trees[-1],endpoint,(radius+pad)/f))
    return sorted(possible)


def associate(frames,times,settings):
    if any(len(f)>SOURCE_CAP for f in frames) or sum(map(len,frames))>TOTAL_SOURCE_CAP:
        raise ValueError("Association source budget exceeded; no partial report")
    masks=stationary_masks(frames,settings.stationary_arcsec)
    moving=[[s for s,excluded in zip(f,mask) if not excluded] for f,mask in zip(frames,masks)]
    positions=[coordinates(f) for f in moving]
    trees=[cKDTree(p) for p in positions]
    count=len(frames)
    mode="direct" if len(positions[0])*len(positions[-1])<=DIRECT_PAIR_LIMIT else "anchor_pruned"
    budget=SearchBudget()
    required=max(3,math.ceil(.75*count))
    hypotheses=set()
    ambiguous_seeds=0
    for first,p0 in enumerate(positions[0]):
        last_ids=endpoint_seeds(first,positions,trees,times,settings,required,budget,mode)
        for last in last_ids:
            budget.add("endpoint_evaluations")
            displacement=positions[-1][last]-p0
            distance=float(np.linalg.norm(displacement))
            rate=distance*60/times[-1]
            if distance<settings.min_displacement_arcsec or not settings.min_rate_arcsec_min<=rate<=settings.max_rate_arcsec_min:
                continue
            indices=[(0,first)]
            ambiguous=False
            for i in range(1,count-1):
                guess=p0+displacement*times[i]/times[-1]
                budget.add("intermediate_queries")
                matches=budget.neighbors(trees[i],guess,settings.association_arcsec)
                if len(matches)>1:
                    ambiguous=True;break
                if matches:
                    indices.append((i,matches[0]))
            if ambiguous:
                ambiguous_seeds+=1;continue
            indices.append((count-1,last))
            if len(indices)<required:
                continue
            coefficients,residuals=fit_track(indices,positions,times)
            rms=float(np.sqrt(np.mean(residuals**2)))
            fitted_rate=float(np.linalg.norm(coefficients[1])*60)
            if (rms>settings.max_rms_arcsec or float(residuals.max())>settings.association_arcsec
                or not settings.min_rate_arcsec_min<=fitted_rate<=settings.max_rate_arcsec_min
                or fitted_rate*times[-1]/60<settings.min_displacement_arcsec):
                continue
            key=tuple(indices)
            hypotheses.add(key)
            if len(hypotheses)>HYPOTHESIS_CAP:
                raise ValueError(f"Track hypothesis cap exceeded ({HYPOTHESIS_CAP}); work={budget.counts}, sources={[len(f) for f in moving]}")
    # Prefer greater temporal support. Equally supported shared-source hypotheses
    # are all rejected; do not let an arbitrary residual tie invent identity.
    selected=[]
    used=set()
    conflicts=0
    for length in range(count,required-1,-1):
        group=[key for key in hypotheses if len(key)==length and not used.intersection(key)]
        occurrences={}
        for key in group:
            for index in key:
                occurrences[index]=occurrences.get(index,0)+1
        for key in sorted(group):
            if any(occurrences[index]>1 for index in key):
                conflicts+=1;continue
            selected.append(key);used.update(key)
            if len(selected)>TRACK_CAP:
                raise ValueError("Candidate track cap exceeded")
        # Ambiguous sources cannot seed lower-support identities either.
        used.update(index for index,n in occurrences.items() if n>1)
    result=[]
    for key in selected:
        coeff,residuals=fit_track(key,positions,times)
        rms=float(np.sqrt(np.mean(residuals**2)))
        detections=[{**moving[i][j],"frame_index":i,"fit_residual_arcsec":float(res)}
                    for (i,j),res in zip(key,residuals)]
        result.append({"candidate_id":f"C{len(result)+1:03d}","status":"unverified",
            "detections":detections,"rate_arcsec_min":float(np.linalg.norm(coeff[1])*60),
            "east_rate_arcsec_min":float(coeff[1,0]*60),"north_rate_arcsec_min":float(coeff[1,1]*60),
            "rms_arcsec":rms,"span_seconds":float(times[-1]),
            "displacement_arcsec":float(np.linalg.norm(coeff[1])*times[-1])})
    diagnostics={"stationary_counts":[int(m.sum()) for m in masks],
                 "nonstationary_counts":[len(f) for f in moving],
                 "hypotheses":len(hypotheses),"ambiguous_seeds":ambiguous_seeds,
                 "conflicting_hypotheses":conflicts,"search_mode":mode,
                 "search_work":budget.counts,"work_limit":WORK_CAP,
                 "endpoint_cartesian_pairs":len(positions[0])*len(positions[-1]),
                 "hypothesis_limit":HYPOTHESIS_CAP}
    return result,diagnostics


def detect_set(root,set_id,settings=Settings()):
    manifest=get_set(root,set_id)
    directory=Path(root)/set_id
    frames=manifest["frames"]
    if not 3<=len(frames)<=12:
        raise ValueError("Detection requires 3–12 exposures")
    center=(frames[0]["center_ra_icrs_deg"],frames[0]["center_dec_icrs_deg"])
    origin=SkyCoord(*center,unit="deg",frame="icrs")
    source_lists,epochs,metadata=[],[],[]
    for frame in frames:
        path=directory/frame["calibrated"]["path"]
        with fits.open(path,memmap=False,checksum=True) as hdus:
            header=hdus[0].header
            image=np.asarray(hdus[0].data,dtype=np.float64)
            mask=None
            if "MASK" in hdus:
                raw_mask=hdus["MASK"].data
                if raw_mask.shape!=image.shape or np.any((raw_mask!=0)&(raw_mask!=1)):
                    raise ValueError("Invalid normalized MASK extension")
                mask=raw_mask.astype(bool)
                if not np.array_equal(mask,~np.isfinite(image)) or int(mask.sum())!=frame.get("mask",{}).get("invalid"):
                    raise ValueError("Normalized image and manifest mask mismatch")
            elif "mask" in frame:
                raise ValueError("Missing normalized MASK extension")
            if image.shape!=(frame["height"],frame["width"]):
                raise ValueError("Manifest/image dimension mismatch")
            wcs=WCS(header,naxis=2,relax=True)
            t=Time(header["DATE-OBS"],format="isot",scale="utc")+TimeDelta(float(header["EXPTIME"])/2,format="sec")
            if abs((t-Time(frame.get("mid_utc_precise",frame["mid_utc"]),format="isot",scale="utc")).sec)>.002:
                raise ValueError("Manifest/image epoch mismatch")
            x,y=wcs.world_to_pixel(origin)
            if not (math.isfinite(x) and math.isfinite(y) and 5<=x<image.shape[1]-5 and 5<=y<image.shape[0]-5):
                raise ValueError("Exposures must share a common central sky field")
            for x1,y1 in [(0,0),(image.shape[1]-1,0),(0,image.shape[0]-1),(image.shape[1]-1,image.shape[0]-1)]:
                sky=wcs.pixel_to_world(x1,y1).icrs
                tangent_xy(float(sky.ra.deg),float(sky.dec.deg),*center)
            sources=extract_sources(image,wcs,center,settings,mask)
        epochs.append(t)
        source_lists.append(sources)
        if sum(map(len,source_lists))>TOTAL_SOURCE_CAP:
            raise ValueError("Total compact source cap exceeded; no partial report")
        metadata.append({"frame_id":frame["frame_id"],"mid_utc":frame["mid_utc"],
                         "width":frame["width"],"height":frame["height"],"source_count":len(sources),
                         "invalid_pixel_count":frame.get("mask",{}).get("invalid",0),
                         "mid_utc_precise":frame.get("mid_utc_precise",frame["mid_utc"]),
                         "calibrated_sha256":frame["calibrated"]["sha256"]})
    times=np.array([(t-epochs[0]).sec for t in epochs])
    if not np.isfinite(times).all() or times[-1]>21600 or np.any(np.diff(times)<5-1e-6):
        raise ValueError("Require consecutive exposure midpoints >=5 seconds and span <=6 hours")
    candidates,diagnostics=associate(source_lists,times,settings)
    for i,meta in enumerate(metadata):
        meta["elapsed_seconds"]=float(times[i])
        meta["stationary_count"]=diagnostics["stationary_counts"][i]
        meta["sources"]=source_lists[i]
    for candidate in candidates:
        for detection in candidate["detections"]:
            f=metadata[detection["frame_index"]]
            detection.update({"frame_id":f["frame_id"],"mid_utc":f["mid_utc"],
                              "elapsed_seconds":f["elapsed_seconds"],"mid_utc_precise":f["mid_utc_precise"]})
    return {"schema_version":1,"algorithm":"compact-source-linear-tracklet-v2","set_id":set_id,
        "source_manifest_sha256":digest_path(directory/"manifest.json"),"settings":asdict(settings),
        "coordinate_system":{"sky":"ICRS","tangent_center_ra_deg":center[0],"tangent_center_dec_deg":center[1],
            "tangent_units":"arcsec","pixel_origin":0,"pixel_y_direction":"FITS upwards"},
        "frames":metadata,"candidates":candidates,"diagnostics":diagnostics,"warnings":WARNINGS}


def save_report(root,report):
    """Deterministic report in a separate namespace; same store quota as ingestion."""
    import hashlib
    root=Path(root)
    raw=(json.dumps(report,sort_keys=True,indent=2,allow_nan=False)+"\n").encode()
    report_id=hashlib.sha256(raw).hexdigest()
    with locked_store(root):
        directory=root/".detections"/report["set_id"]
        directory.mkdir(parents=True,exist_ok=True)
        path=directory/(report_id+".json")
        if path.exists():
            if path.read_bytes()!=raw:
                raise ValueError("Stored detection report checksum mismatch")
            return path
        used=sum(p.stat().st_size for p in root.rglob("*") if p.is_file())
        if used+len(raw)>MAX_STORE:
            raise ValueError("Observation storage quota exceeded")
        fd,temp=tempfile.mkstemp(prefix=".report-",dir=directory)
        try:
            with os.fdopen(fd,"wb") as stream:
                stream.write(raw)
            os.replace(temp,path)
        finally:
            if os.path.exists(temp):
                os.unlink(temp)
    return path


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("set_id")
    parser.add_argument("--store",type=Path,default=store_root())
    parser.add_argument("--output",type=Path)
    args=parser.parse_args()
    try:
        report=detect_set(args.store,args.set_id)
        path=save_report(args.store,report)
        if args.output:
            with args.output.open("xb") as stream:
                stream.write(path.read_bytes())
        print(json.dumps({"set_id":args.set_id,"candidate_count":len(report["candidates"]),
                          "report_id":path.stem},allow_nan=False))
    except (OSError,ValueError,TypeError,KeyError) as error:
        parser.exit(1,f"Detection failed: {error}\n")


if __name__=="__main__":
    main()
