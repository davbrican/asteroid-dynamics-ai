"""Independent crowded-image fixtures and exact indexed-search checks."""
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
from astropy.coordinates import SkyCoord
from astropy.io import fits
from astropy.wcs import WCS

from asteroid_dynamics.detection import associate,detect_set,Settings,SearchBudget
from asteroid_dynamics.observations import ingest_set
from test_detection import source


def crowded_frames(seed,positive):
    rng=np.random.default_rng(seed)
    shape=(640,640)
    ref=WCS(naxis=2)
    ref.wcs.crpix=[320.5,320.5];ref.wcs.crval=[120,20]
    ref.wcs.cdelt=[-1.2/3600,1.2/3600]
    ref.wcs.ctype=["RA---TAN","DEC--TAN"];ref.wcs.radesys="ICRS"
    # More than 600 isolated static stars, central clear zone for track truth.
    stars=[(x+rng.uniform(-1,1),y+rng.uniform(-1,1),rng.uniform(90,180))
           for x in range(20,621,22) for y in range(20,621,22)
           if not (235<x<405 and 235<y<405)]
    inputs=[];truth=[[],[]] if positive else []
    def add(image,x,y,amplitude):
        ix,iy=int(x),int(y)
        yy,xx=np.mgrid[iy-5:iy+6,ix-5:ix+6]
        image[iy-5:iy+6,ix-5:ix+6]+=amplitude*np.exp(-((xx-x)**2+(yy-y)**2)/(2*1.15**2))
    for i in range(4):
        dx,dy=rng.uniform(-1.5,1.5,size=2)
        w=ref.deepcopy();w.wcs.crpix+=np.array([dx,dy])
        image=1000+rng.normal(0,3,size=shape)
        for x,y,a in stars:
            add(image,x+dx,y+dy,a)
        for _ in range(20):
            x,y=rng.integers(10,630,size=2);image[y,x]+=500
        # Independent transient, invalid pixels away from injected movers.
        add(image,80+dx,75+dy,120) if i==1 else None
        image[100:102,100:102]=np.nan
        if positive:
            for k,(x,y) in enumerate([(270+5*i,280+3*i),(365-5*i,355+2*i)]):
                if k==1 and i==1:continue
                add(image,x+dx,y+dy,150)
                sky=ref.pixel_to_world(x,y).icrs
                truth[k].append({"frame_id":f"{i:02d}","ra":float(sky.ra.deg),"dec":float(sky.dec.deg)})
        h=w.to_header();h["DATE-OBS"]=f"2025-01-01T00:{i*2:02d}:00"
        h["TIMESYS"]="UTC";h["EXPTIME"]=10.
        stream=io.BytesIO();fits.PrimaryHDU(image.astype(np.float32),header=h).writeto(stream)
        inputs.append((f"frame{i}.fits",stream.getvalue()))
    return inputs,truth


def score_tracks(candidates,truth):
    matched=set();false=0
    for candidate in candidates:
        compatible=[]
        for i,track in enumerate(truth):
            by_frame={t["frame_id"]:t for t in track}
            distances=[]
            for d in candidate["detections"]:
                t=by_frame.get(d["frame_id"])
                if t is None:break
                distances.append(SkyCoord(d["ra_icrs_deg"],d["dec_icrs_deg"],unit="deg").separation(
                    SkyCoord(t["ra"],t["dec"],unit="deg")).arcsec)
            if len(distances)==len(candidate["detections"]) and len(distances)>=3 and max(distances)<=2:
                compatible.append(i)
        if len(compatible)==1 and compatible[0] not in matched:matched.add(compatible[0])
        else:false+=1
    return {"tp":len(matched),"fp":false,"fn":len(truth)-len(matched)}


class CrowdedTests(unittest.TestCase):
    def test_exact_pruned_equivalence_across_spatial_partitions(self):
        for seed in range(5):
            rng=np.random.default_rng(seed+2700)
            frames=[]
            # Distributed nonstationary distractors and two isolated tracks
            # crossing coordinate/quadrant boundaries; one middle miss.
            for i in range(4):
                points=rng.uniform(2000,12000,size=(120,2))
                points=np.vstack([points,[(-12+8*i,-8+5*i)]])
                if i!=1:points=np.vstack([points,[(90-7*i,20+3*i)]])
                if i==2:points=np.vstack([points,[(4.5,2.5)]]) if seed==2 else points
                frames.append([source(x,y,j) for j,(x,y) in enumerate(points)])
            times=np.array([0.,120.,240.,360.])
            with patch("asteroid_dynamics.detection.DIRECT_PAIR_LIMIT",10**9):
                direct,_=associate(frames,times,Settings())
            with patch("asteroid_dynamics.detection.DIRECT_PAIR_LIMIT",0):
                pruned,diag=associate(frames,times,Settings())
            self.assertEqual(direct,pruned)
            self.assertEqual(diag["search_mode"],"anchor_pruned")
            self.assertLessEqual(diag["search_work"]["endpoint_evaluations"],diag["endpoint_cartesian_pairs"])
            self.assertEqual((pruned,diag),associate_forced(frames,times))

    def test_budget_fails_closed(self):
        with patch("asteroid_dynamics.detection.WORK_CAP",1):
            with self.assertRaisesRegex(ValueError,"budget exceeded"):
                associate([[source(i*10,0)] for i in range(4)],np.array([0.,120.,240.,360.]),Settings())
        with patch("asteroid_dynamics.detection.TOTAL_SOURCE_CAP",2):
            with self.assertRaisesRegex(ValueError,"source budget"):
                associate([[source(i*10,0)] for i in range(4)],np.array([0.,120.,240.,360.]),Settings())

    def test_default_pruned_large_cartesian_field(self):
        rng=np.random.default_rng(77)
        frames=[]
        for i in range(4):
            # Nonstationary points in widely separated frame-specific bands;
            # none can reach another band at max allowed speed.
            points=rng.uniform(0,1000,size=(550,2))+np.array([2000+3000*i,2000])
            points=np.vstack([points,[(-10+8*i,-5+4*i)]])
            frames.append([source(x,y,j) for j,(x,y) in enumerate(points)])
        candidates,diag=associate(frames,np.array([0.,120.,240.,360.]),Settings())
        self.assertEqual(len(candidates),1)
        self.assertEqual(diag["search_mode"],"anchor_pruned")
        self.assertGreater(diag["endpoint_cartesian_pairs"],250000)
        self.assertLess(diag["search_work"]["endpoint_evaluations"],10)


def associate_forced(frames,times):
    with patch("asteroid_dynamics.detection.DIRECT_PAIR_LIMIT",0):
        return associate(frames,times,Settings())


def evaluate():
    output=Path("data/crowded-evaluation");output.mkdir(parents=True,exist_ok=True)
    records=[]
    with tempfile.TemporaryDirectory() as temp:
        for seed,positive in [(27001,True),(27002,False)]:
            inputs,truth=crowded_frames(seed,positive)
            manifest=ingest_set(Path(temp),inputs,source={"kind":"crowded_synthetic","seed":seed})
            report=detect_set(Path(temp),manifest["set_id"])
            scores=score_tracks(report["candidates"],truth)
            counts=[f["source_count"] for f in report["frames"]]
            record={"seed":seed,"truth":truth,"report":report,"scores":scores}
            records.append(record)
            print("CROWDED_CASE",json.dumps({"seed":seed,"source_counts":counts,**scores,
                                            "diagnostics":report["diagnostics"]}))
            assert min(counts)>500
            assert scores=={"tp":2 if positive else 0,"fp":0,"fn":0}
    (output/"evaluation.json").write_text(json.dumps(records,indent=2,allow_nan=False))


if __name__=="__main__":
    evaluate()
