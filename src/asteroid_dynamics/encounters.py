"""Separate frozen-model evaluation around catalogued Earth encounters."""
import argparse
import json
import re
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen

import numpy as np

from .benchmark import PLANET_GM
from .dataset import checked_reference, staged_directory
from .evaluation import (METHODS, load_frozen, trajectory_features, daily_nbody,
                         linear, approach_record, approach_summary, error_summary)
from .horizons import collect
from .ingest import digest, json_write
from .surrogate import sun_only

CAD_URL = "https://ssd-api.jpl.nasa.gov/cad.api"
CAD_QUERY = {"date-min":"2025-02-01","date-max":"2025-12-01","dist-max":"0.05",
             "body":"Earth","sort":"dist","neo":"true"}
AU_KM = Decimal("149597870.7")
EVENT_COUNT = 6


def select_events(payload, excluded):
    signature = payload["signature"]
    if signature["version"] != "1.5" or "Close Approach Data API" not in signature["source"]:
        raise ValueError("Unexpected CAD API signature")
    fields, data = payload["fields"], payload["data"]
    if len(fields)!=len(set(fields)) or not {"des","jd","dist","orbit_id","cd"}.issubset(fields):
        raise ValueError("Unexpected CAD schema")
    if len(data)!=int(payload["count"]):
        raise ValueError("Incomplete CAD response")
    candidates = []
    for row in data:
        if len(row)!=len(fields):
            raise ValueError("Invalid CAD row width")
        record = dict(zip(fields,row))
        target = str(record["des"]).strip()
        if not re.fullmatch(r"[1-9][0-9]{0,8}",target) or target in excluded:
            continue
        jd,dist = Decimal(record["jd"]),Decimal(record["dist"])
        if not jd.is_finite() or not dist.is_finite() or not 0 < dist <= Decimal("0.05"):
            raise ValueError("Invalid CAD nominal event")
        day = date.fromordinal(int(jd-Decimal("1721424.5")))
        if not date.fromisoformat(CAD_QUERY["date-min"]) <= day <= date.fromisoformat(CAD_QUERY["date-max"]):
            raise ValueError("CAD event outside declared interval")
        candidates.append((dist,jd,int(target),record,day))
    selected,seen = [],set()
    for dist,jd,number,record,day in sorted(candidates,key=lambda x:x[:3]):
        target = str(number)
        if target in seen:
            continue
        seen.add(target)
        selected.append({"target":target,"cad_jd_tdb":str(jd),"cad_calendar_tdb":record["cd"],
                         "cad_orbit_id":record["orbit_id"],"cad_nominal_distance_au":str(dist),
                         "cad_nominal_distance_km":float(dist*AU_KM),
                         "start":str(day-timedelta(days=7)),"end":str(day+timedelta(days=7))})
        if len(selected)==EVENT_COUNT:
            break
    if len(selected)!=EVENT_COUNT:
        raise ValueError("Fewer than six eligible numbered asteroids")
    return selected


def fetch_cad():
    with urlopen(CAD_URL+"?"+urlencode(CAD_QUERY),timeout=60) as response:
        return json.load(response)


def evaluate_encounters(dataset,models,observed,output):
    manifest,learned = load_frozen(dataset,models,observed)
    excluded = {t for split in manifest["config"]["splits"].values() for t in split["targets"]}
    payload = fetch_cad()
    selected = select_events(payload,excluded)
    predictions = {name:[] for name in METHODS}
    minima = {name:[] for name in METHODS}
    references = []
    predictors = {"persistence":lambda z:z[:,1:7],"linear":linear,
                  "coarse_sun":sun_only,**learned}
    with staged_directory(output) as stage:
        json_write(stage/"cad-raw.json",payload)
        json_write(stage/"selection.json",{"url":CAD_URL,"query":CAD_QUERY,
            "cad_sha256":digest(stage/"cad-raw.json"),"events":selected})
        for event in selected:
            target = event["target"]
            start,end = date.fromisoformat(event["start"]),date.fromisoformat(event["end"])
            root = stage/"sources"/target
            collect([target],start,end,root/"asteroid")
            collect(list(PLANET_GM),start,end,root/"planets",kind="planetary_barycenter")
            collect(["399"],start,end,root/"earth",kind="earth_center")
            asteroid,aprov = checked_reference(root/"asteroid","asteroid",[target],start,end)
            planets,pprov = checked_reference(root/"planets","planetary_barycenter",PLANET_GM,start,end)
            earth,eprov = checked_reference(root/"earth","earth_center",["399"],start,end)
            _,p,v = asteroid[target][0]
            row = np.array((14.,)+p+v+tuple(
                q for k in PLANET_GM for q in planets[k][0][1]+planets[k][0][2]))
            fx = trajectory_features(row,14)
            ref = np.array([rp+rv for _,rp,rv in asteroid[target][1:]])
            ep = np.array([rp for _,rp,_ in earth["399"][1:]])
            references.append(ref[-1])
            event["sources"] = {"asteroid":aprov,"planets":pprov,"earth":eprov}
            for name in METHODS:
                traj = (daily_nbody(row,14,96 if name=="teacher" else 4)
                        if name in ("teacher","coarse_nbody") else predictors[name](fx))
                predictions[name].append(traj[-1])
                a = approach_record(traj,ref,ep)
                a["target"] = target
                a["daily_reference_minus_cad_nominal_km"] = (
                    a["reference_min_km"]-event["cad_nominal_distance_km"])
                minima[name].append(a)
        ref = np.array(references)
        teacher = np.array(predictions["teacher"])
        report = {"schema_version":1,"cad_selection_sha256":digest(stage/"selection.json"),
                  "cad_raw_sha256":digest(stage/"cad-raw.json"),"events":selected,
                  "dataset_manifest_sha256":digest(Path(dataset)/"manifest.json"),
                  "checkpoint_sha256":{k:digest(Path(models)/f"{k}.json") for k in learned},
                  "models":{}}
        for name in METHODS:
            pred = np.array(predictions[name])
            rows = minima[name]
            report["models"][name] = {
                "against_teacher":error_summary(pred,teacher),
                "against_horizons":error_summary(pred,ref),
                "daily_minimum":approach_summary(rows),
                "daily_minimum_interior":approach_summary([a for a in rows if not a["reference_boundary"]]),
                "events":rows}
        json_write(stage/"report.json",report)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("dataset","models","observed","output"):
        parser.add_argument("--"+name,type=Path,required=True)
    args = parser.parse_args()
    report = evaluate_encounters(**vars(args))
    print("ENCOUNTER_META",json.dumps({k:v for k,v in report.items() if k not in ("models","events")},sort_keys=True))
    for event in report["events"]:
        print("ENCOUNTER_EVENT",json.dumps({k:v for k,v in event.items() if k!="sources"},sort_keys=True))
    for name,model in report["models"].items():
        print("ENCOUNTER_MODEL",name,json.dumps(model,sort_keys=True))


if __name__=="__main__":
    main()
