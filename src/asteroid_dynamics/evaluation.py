"""Frozen held-out evaluation of SPEC-006 checkpoints; no training."""
import argparse
import csv
import json
from datetime import date
from decimal import Decimal
from pathlib import Path
from statistics import median
from time import perf_counter_ns

import numpy as np

from .benchmark import SUN_GM, PLANET_GM, relative_state
from .dataset import (FEATURES, TEACHER, REFERENCE, verify, checked_reference,
                      batches, staged_directory)
from .ingest import digest, json_write
from .propagation import propagate
from .surrogate import checked_features, predictor, sun_only, full_teacher, OBJECTIVES

METHODS = ("persistence", "linear", "coarse_sun", "coarse_nbody", "direct", "residual", "teacher")
BOOTSTRAP_SEED = 707
BOOTSTRAP_REPLICATES = 1000


def load_frozen(dataset, models, observed):
    dataset, models = Path(dataset), Path(models)
    observed = json.loads(Path(observed).read_text())
    expected = observed["report"]
    if digest(dataset/"manifest.json") != expected["dataset_manifest_sha256"]:
        raise ValueError("Frozen dataset manifest hash mismatch")
    manifest = verify(dataset)
    for name in ("train", "validation", "test"):
        if manifest["splits"][name]["csv_sha256"] != observed["corpus"][name]["csv_sha256"]:
            raise ValueError("Frozen split hash mismatch")
    predictors = {}
    for kind in ("direct", "residual"):
        path = models/f"{kind}.json"
        if digest(path) != expected["models"][kind]["checkpoint_sha256"]:
            raise ValueError("Frozen checkpoint hash mismatch: "+kind)
        checkpoint = json.loads(path.read_text())
        if checkpoint["kind"] != kind:
            raise ValueError("Unexpected checkpoint kind")
        predictors[kind] = predictor(checkpoint)
    return manifest, predictors


def load_test_rows(directory):
    with (Path(directory)/"test.csv").open(newline="") as stream:
        rows = list(csv.DictReader(stream))
    def matrix(keys):
        return np.array([[float(r[k]) for k in keys] for r in rows], dtype=np.float64)
    keys = [(r["target_number"], Decimal(r["initial_jd_tdb"]), int(r["horizon_days"]))
            for r in rows]
    return keys, checked_features(matrix(FEATURES)), matrix(TEACHER), matrix(REFERENCE)


def load_test_sources(source, earth, manifest):
    source, earth = Path(source), Path(earth)
    config = manifest["config"]["splits"]["test"]
    start, end = date.fromisoformat(config["start"]), date.fromisoformat(config["end"])
    expected = manifest["splits"]["test"]["sources"]
    planets, prov = checked_reference(source/"test"/"planets", "planetary_barycenter",
                                      PLANET_GM, start, end)
    if prov != expected["planets"]:
        raise ValueError("Frozen planetary source mismatch")
    groups = {}
    for i, batch in enumerate(batches(config["targets"])):
        key = f"asteroids-{i:04d}"
        states, prov = checked_reference(source/"test"/key, "asteroid", batch, start, end)
        if prov != expected[key]:
            raise ValueError("Frozen asteroid source mismatch")
        groups.update(states)
    earth_states, earth_prov = checked_reference(earth, "earth_center", ["399"], start, end)
    return groups, planets, earth_states["399"], earth_prov


def linear(x):
    x = checked_features(x)
    return np.column_stack((x[:,1:4]+x[:,4:7]*x[:,0,None]*86400., x[:,4:7]))


def daily_nbody(row, days, steps):
    """Native float arithmetic and a single forward propagation per initial state."""
    row = checked_features(np.asarray(row)[None,:])[0]
    planets = row[7:].reshape(8,6)
    p = ((0.,0.,0.),)+tuple(tuple(map(float,q)) for q in planets[:,:3])+(tuple(map(float,row[1:4])),)
    v = ((0.,0.,0.),)+tuple(tuple(map(float,q)) for q in planets[:,3:])+(tuple(map(float,row[4:7])),)
    mu = (SUN_GM,)+tuple(PLANET_GM.values())+(0,)
    results = []
    for _ in range(days):
        p,v = propagate(p,v,mu,86400/steps,steps,"rk4")
        rp,rv = relative_state(p,v)
        results.append(rp+rv)
    return np.array(results)


def coarse_nbody(x):
    return full_teacher(x,4)


def trajectory_features(row, days):
    result = np.repeat(row[None,:],days,axis=0)
    result[:,0] = np.arange(1,days+1)
    return result


def error_summary(prediction, truth):
    p = np.linalg.norm(prediction[:,:3]-truth[:,:3],axis=1)
    v = np.linalg.norm(prediction[:,3:]-truth[:,3:],axis=1)
    return {"rows":len(p), "position_rmse_km":float(np.sqrt(np.mean(p*p))),
            "velocity_rmse_km_s":float(np.sqrt(np.mean(v*v))),
            "position_median_km":float(np.median(p)), "position_p95_km":float(np.percentile(p,95)),
            "position_max_km":float(p.max()),
            "velocity_median_km_s":float(np.median(v)), "velocity_p95_km_s":float(np.percentile(v,95)),
            "velocity_max_km_s":float(v.max()),
            "position_over_100_km":int(np.sum(p>OBJECTIVES["position_rmse_km"])),
            "velocity_over_0_001_km_s":int(np.sum(v>OBJECTIVES["velocity_rmse_km_s"])),
            "either_threshold_exceeded":int(np.sum((p>OBJECTIVES["position_rmse_km"]) |
                                                  (v>OBJECTIVES["velocity_rmse_km_s"])))}


def cluster_interval(prediction, truth, targets):
    """Exploratory percentile bootstrap, sampling whole asteroid clusters."""
    targets = np.asarray(targets)
    groups = np.unique(targets)
    errors = np.sum((prediction[:,:3]-truth[:,:3])**2,axis=1)
    sums = np.array([errors[targets==g].sum() for g in groups])
    counts = np.array([np.sum(targets==g) for g in groups])
    rng = np.random.default_rng(BOOTSTRAP_SEED)
    indices = rng.integers(0,len(groups),size=(BOOTSTRAP_REPLICATES,len(groups)))
    rmse = np.sqrt(sums[indices].sum(axis=1)/counts[indices].sum(axis=1))
    return {"lower_km":float(np.percentile(rmse,2.5)),"upper_km":float(np.percentile(rmse,97.5)),
            "replicates":BOOTSTRAP_REPLICATES,"clusters":len(groups),"seed":BOOTSTRAP_SEED}


def minimum_distance(states, earth_positions):
    if (len(states)==0 or states.shape!=(len(earth_positions),6)
            or earth_positions.shape!=(len(states),3) or not np.isfinite(states).all()
            or not np.isfinite(earth_positions).all()):
        raise ValueError("Invalid daily trajectory")
    distances = np.linalg.norm(states[:,:3]-earth_positions,axis=1)
    index = int(np.argmin(distances))  # earliest sample wins ties
    return float(distances[index]), index+1


def approach_record(prediction, reference, earth):
    predicted, day = minimum_distance(prediction,earth)
    actual, ref_day = minimum_distance(reference,earth)
    return {"predicted_min_km":predicted,"reference_min_km":actual,
            "predicted_day":day,"reference_day":ref_day,
            "distance_bias_km":predicted-actual,"absolute_distance_error_km":abs(predicted-actual),
            "absolute_day_error":abs(day-ref_day),
            "reference_boundary":ref_day in (1,len(reference))}


def approach_summary(rows):
    if not rows:
        return {"rows":0}
    errors = np.array([r["absolute_distance_error_km"] for r in rows])
    return {"rows":len(rows),"distance_mae_km":float(errors.mean()),
            "distance_median_abs_km":float(np.median(errors)),
            "distance_p95_abs_km":float(np.percentile(errors,95)),
            "distance_max_abs_km":float(errors.max()),
            "mean_bias_km":float(np.mean([r["distance_bias_km"] for r in rows])),
            "mean_absolute_day_error":float(np.mean([r["absolute_day_error"] for r in rows])),
            "mismatched_days":sum(r["absolute_day_error"]!=0 for r in rows),
            "reference_boundary_count":sum(r["reference_boundary"] for r in rows)}


def group_reports(pred, teacher, ref, keys):
    targets = np.array([k[0] for k in keys])
    horizons = np.array([k[2] for k in keys])
    def pair(mask):
        return {"against_teacher":error_summary(pred[mask],teacher[mask]),
                "against_horizons":error_summary(pred[mask],ref[mask])}
    result = pair(np.ones(len(keys),dtype=bool))
    result["by_horizon"] = {str(h):pair(horizons==h) for h in sorted(set(horizons))}
    result["by_asteroid"] = {str(t):pair(targets==t) for t in sorted(set(targets),key=int)}
    result["position_rmse_cluster_interval_against_teacher"] = cluster_interval(pred,teacher,targets)
    result["position_rmse_cluster_interval_against_horizons"] = cluster_interval(pred,ref,targets)
    errors = np.linalg.norm(pred[:,:3]-ref[:,:3],axis=1)
    worst = sorted(range(len(keys)),key=lambda i:(-errors[i],i))[:5]
    result["worst_horizons_position_cases"] = [
        {"target":keys[i][0],"initial_jd_tdb":str(keys[i][1]),"horizon_days":keys[i][2],
         "position_error_km":float(errors[i]),
         "velocity_error_km_s":float(np.linalg.norm(pred[i,3:]-ref[i,3:]))}
        for i in worst]
    return result


def timing_by_horizon(predict,x):
    horizon_times, indices = {}, {}
    predict(x[:1])
    for h in sorted(set(x[:,0].astype(int))):
        available = np.flatnonzero(x[:,0]==h)
        chosen = available[np.linspace(0,len(available)-1,min(2,len(available)),dtype=int)]
        indices[str(h)] = chosen.tolist()
        times = []
        for _ in range(3):
            for i in chosen:
                t = perf_counter_ns()
                predict(x[i:i+1])
                times.append((perf_counter_ns()-t)/1e6)
        horizon_times[str(h)] = times
    return {"indices":indices,"repeats":3,
            "by_horizon_median_ms":{h:median(t) for h,t in horizon_times.items()},
            "pooled_median_ms":median([v for t in horizon_times.values() for v in t])}


def evaluate(dataset,models,source,earth,observed,output):
    manifest,learned = load_frozen(dataset,models,observed)
    groups,planets,earth_states,earth_prov = load_test_sources(source,earth,manifest)
    keys,x,teacher,ref = load_test_rows(dataset)
    if len(keys)!=216 or len(groups)!=8 or set(x[:,0])!={4.,10.,14.}:
        raise ValueError("Unexpected frozen test coverage")
    earth_by_epoch = {epoch:p for epoch,p,_ in earth_states}
    asteroid_by_epoch = {k:{epoch:p+v for epoch,p,v in rows} for k,rows in groups.items()}
    planet_by_epoch = {k:{epoch:p+v for epoch,p,v in rows} for k,rows in planets.items()}
    predictors = {"persistence":lambda z:z[:,1:7],"linear":linear,
                  "coarse_sun":sun_only,"coarse_nbody":coarse_nbody,
                  **learned,"teacher":full_teacher}
    endpoint_predictions = {name:np.empty_like(teacher) for name in METHODS}
    approach_rows = {name:[] for name in METHODS}
    groups_by_initial = {}
    for i,(target,epoch,horizon) in enumerate(keys):
        groups_by_initial.setdefault((target,epoch),[]).append(i)
    for (target,epoch), indices in groups_by_initial.items():
        first = indices[0]
        row = x[first]
        expected = asteroid_by_epoch[target][epoch]+tuple(
            q for planet in PLANET_GM for q in planet_by_epoch[planet][epoch])
        if not np.array_equal(row[1:],expected) or not all(np.array_equal(x[i,1:],row[1:]) for i in indices):
            raise ValueError("Frozen initial features disagree with raw states")
        days = max(keys[i][2] for i in indices)
        fx = trajectory_features(row,days)
        epochs = [epoch+d for d in range(1,days+1)]
        reference = np.array([asteroid_by_epoch[target][e] for e in epochs])
        earth_positions = np.array([earth_by_epoch[e] for e in epochs])
        trajectories = {name:(daily_nbody(row,days,96 if name=="teacher" else 4)
                              if name in ("teacher","coarse_nbody") else predictors[name](fx))
                        for name in METHODS}
        for i in indices:
            h = keys[i][2]
            if not np.array_equal(ref[i],reference[h-1]):
                raise ValueError("Frozen reference endpoint differs from raw source")
            recomputed = trajectories["teacher"][h-1]
            if (np.linalg.norm(recomputed[:3]-teacher[i,:3])>1e-4 or
                    np.linalg.norm(recomputed[3:]-teacher[i,3:])>1e-8):
                raise ValueError("Frozen teacher endpoint failed replay tolerance")
            for name in METHODS:
                endpoint_predictions[name][i] = trajectories[name][h-1]
                a = approach_record(trajectories[name][:h],reference[:h],earth_positions[:h])
                a.update({"target":target,"initial_jd_tdb":str(epoch),"horizon_days":h})
                approach_rows[name].append(a)
    report = {"schema_version":1,"dataset_manifest_sha256":digest(Path(dataset)/"manifest.json"),
              "checkpoint_sha256":{k:digest(Path(models)/f"{k}.json") for k in learned},
              "earth_center_source":earth_prov,"rows":len(keys),"asteroids":len(groups),
              "initial_windows":len(groups_by_initial),"horizons_days":[4,10,14],
              "objectives":OBJECTIVES,"models":{}}
    for name in METHODS:
        pred = endpoint_predictions[name]
        result = group_reports(pred,teacher,ref,keys)
        ar = approach_rows[name]
        result["daily_minimum"] = approach_summary(ar)
        result["daily_minimum_by_horizon"] = {str(h):approach_summary([a for a in ar if a["horizon_days"]==h])
                                              for h in (4,10,14)}
        result["daily_minimum_interior"] = approach_summary([a for a in ar if not a["reference_boundary"]])
        result["timing"] = timing_by_horizon(predictors[name],x)
        report["models"][name] = result
    base = report["models"]["teacher"]["timing"]["pooled_median_ms"]
    for result in report["models"].values():
        result["speedup_vs_teacher"] = base/result["timing"]["pooled_median_ms"]
        m = result["against_teacher"]
        result["meets_objectives"] = bool(m["position_rmse_km"]<=OBJECTIVES["position_rmse_km"]
            and m["velocity_rmse_km_s"]<=OBJECTIVES["velocity_rmse_km_s"]
            and result["speedup_vs_teacher"]>=OBJECTIVES["speedup"])
    residual = report["models"]["residual"]
    coarse = report["models"]["coarse_sun"]
    report["residual_incremental_benefit"] = bool(
        residual["against_teacher"]["position_rmse_km"]<coarse["against_teacher"]["position_rmse_km"]
        and residual["against_teacher"]["velocity_rmse_km_s"]<coarse["against_teacher"]["velocity_rmse_km_s"]
        and residual["speedup_vs_teacher"]>=OBJECTIVES["speedup"])
    with staged_directory(output) as stage:
        with (stage/"endpoints.csv").open("w",newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(["method","target_number","initial_jd_tdb","horizon_days",
                             "position_error_teacher_km","velocity_error_teacher_km_s",
                             "position_error_horizons_km","velocity_error_horizons_km_s"])
            for name,pred in endpoint_predictions.items():
                for i,key in enumerate(keys):
                    writer.writerow([name,*key,np.linalg.norm(pred[i,:3]-teacher[i,:3]),
                        np.linalg.norm(pred[i,3:]-teacher[i,3:]),np.linalg.norm(pred[i,:3]-ref[i,:3]),
                        np.linalg.norm(pred[i,3:]-ref[i,3:])])
        with (stage/"daily-minima.csv").open("w",newline="") as stream:
            fields = ["method",*approach_rows["teacher"][0].keys()]
            writer = csv.DictWriter(stream,fieldnames=fields)
            writer.writeheader()
            for name,rows in approach_rows.items():
                writer.writerows({"method":name,**row} for row in rows)
        report["artifact_sha256"] = {p.name:digest(p) for p in stage.glob("*.csv")}
        json_write(stage/"report.json",report)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("dataset","models","source","earth","observed","output"):
        parser.add_argument("--"+name,type=Path,required=True)
    args = parser.parse_args()
    report = evaluate(**vars(args))
    print("EVALUATION",json.dumps({k:v for k,v in report.items() if k!="models"},sort_keys=True))
    for name,v in report["models"].items():
        print("MODEL",name,json.dumps({k:val for k,val in v.items() if k!="by_asteroid"},sort_keys=True))


if __name__=="__main__":
    main()
