"""Train and validate direct and physics-guided orbital MLP surrogates."""
import argparse
import csv
import json
import math
from pathlib import Path
from statistics import median
from time import perf_counter_ns

import numpy as np

from .benchmark import SUN_GM, PLANET_GM, relative_state
from .dataset import FEATURES, TEACHER, REFERENCE, verify, staged_directory
from .ingest import digest, json_write
from .propagation import propagate

KINDS = ("direct", "residual")
SETTINGS = {"seed": 20261211, "hidden": [64, 64], "epochs": 160,
            "batch_size": 64, "learning_rate": 0.001, "coarse_steps_per_day": 4}
OBJECTIVES = {"position_rmse_km": 100., "velocity_rmse_km_s": 0.001, "speedup": 2.}
TEACHER_STEP_PER_DAY = 96


def load_split(directory, name):
    if name not in ("train", "validation"):
        raise ValueError("SPEC-006 does not score test")
    with (Path(directory)/f"{name}.csv").open(newline="") as stream:
        rows = list(csv.DictReader(stream))
    def columns(names):
        return np.array([[float(row[k]) for k in names] for row in rows], dtype=np.float64)
    return columns(FEATURES), columns(TEACHER), columns(REFERENCE)


def checked_features(x):
    x = np.asarray(x, dtype=np.float64)
    if x.ndim != 2 or x.shape[1] != len(FEATURES) or not np.isfinite(x).all():
        raise ValueError("Expected finite SPEC-005 feature matrix")
    if np.any(x[:,0] < 1) or np.any(x[:,0] != np.floor(x[:,0])) or np.any(x[:,0] > 30):
        raise ValueError("Expected integer forecast horizons 1–30 days")
    return x


def sun_only(x, steps_per_day=4):
    """Vectorized coarse two-body RK4, using initial asteroid state only."""
    x = checked_features(x)
    p, v = x[:,1:4].copy(), x[:,4:7].copy()
    total = x[:,0].astype(int)*steps_per_day
    dt = 86400./steps_per_day
    def a(q):
        norm = np.linalg.norm(q, axis=1, keepdims=True)
        if np.any(norm <= 0):
            raise ValueError("Singular Sun-only state")
        return -SUN_GM*q/norm**3
    for step in range(int(total.max(initial=0))):
        active = total > step
        q, u = p[active], v[active]
        k1 = a(q)
        q2, u2 = q+dt*u/2, u+dt*k1/2
        k2 = a(q2)
        q3, u3 = q+dt*u2/2, u+dt*k2/2
        k3 = a(q3)
        q4, u4 = q+dt*u3, u+dt*k3
        k4 = a(q4)
        p[active] = q+dt*(u+2*u2+2*u3+u4)/6
        v[active] = u+dt*(k1+2*k2+2*k3+k4)/6
    result = np.column_stack((p,v))
    if not np.isfinite(result).all():
        raise ValueError("Nonfinite coarse propagation")
    return result


def backbone(x, kind):
    if kind == "direct":
        return x[:,1:7].copy()
    if kind == "residual":
        return sun_only(x, SETTINGS["coarse_steps_per_day"])
    raise ValueError("Unknown model kind")


def standardize_fit(values):
    mean = values.mean(axis=0)
    scale = values.std(axis=0)
    scale = np.where(scale > 0, scale, 1.)
    return mean, scale


def forward(x, params):
    w1,b1,w2,b2,w3,b3 = params
    h1 = np.tanh(x@w1+b1)
    h2 = np.tanh(h1@w2+b2)
    return h2@w3+b3, h1, h2


def fit(kind, train_x, train_y, validation_x, validation_y, settings=None):
    """Train on teacher only; select epoch using validation teacher loss."""
    settings = dict(SETTINGS if settings is None else settings)
    train_x, validation_x = checked_features(train_x), checked_features(validation_x)
    train_y, validation_y = np.asarray(train_y), np.asarray(validation_y)
    for x,y in ((train_x,train_y),(validation_x,validation_y)):
        if len(x)==0 or y.shape!=(len(x),6) or not np.isfinite(y).all():
            raise ValueError("Invalid teacher targets")
    rng = np.random.default_rng(settings["seed"])
    xm,xs = standardize_fit(train_x)
    train_base, val_base = backbone(train_x,kind), backbone(validation_x,kind)
    train_delta, val_delta = train_y-train_base, validation_y-val_base
    ym,ys = standardize_fit(train_delta)
    x = (train_x-xm)/xs
    y = (train_delta-ym)/ys
    vx = (validation_x-xm)/xs
    vy = (val_delta-ym)/ys
    sizes = [len(FEATURES), *settings["hidden"], 6]
    params = []
    for left,right in zip(sizes,sizes[1:]):
        params.extend([rng.normal(0, math.sqrt(2/(left+right)), (left,right)), np.zeros(right)])
    m = [np.zeros_like(p) for p in params]
    v = [np.zeros_like(p) for p in params]
    best, best_loss, best_epoch, history, step = None, float("inf"), 0, [], 0
    for epoch in range(1,settings["epochs"]+1):
        order = rng.permutation(len(x))
        for start in range(0,len(x),settings["batch_size"]):
            indices = order[start:start+settings["batch_size"]]
            bx,by = x[indices],y[indices]
            prediction,h1,h2 = forward(bx,params)
            d3 = 2*(prediction-by)/prediction.size
            d2 = (d3@params[4].T)*(1-h2*h2)
            d1 = (d2@params[2].T)*(1-h1*h1)
            grads = [bx.T@d1,d1.sum(axis=0),h1.T@d2,d2.sum(axis=0),h2.T@d3,d3.sum(axis=0)]
            step += 1
            for i,g in enumerate(grads):
                m[i] = 0.9*m[i]+0.1*g
                v[i] = 0.999*v[i]+0.001*g*g
                params[i] -= settings["learning_rate"]*(m[i]/(1-0.9**step))/(np.sqrt(v[i]/(1-0.999**step))+1e-8)
        train_loss = float(np.mean((forward(x,params)[0]-y)**2))
        val_loss = float(np.mean((forward(vx,params)[0]-vy)**2))
        if not math.isfinite(train_loss+val_loss):
            raise ValueError("Nonfinite training loss")
        history.append({"epoch":epoch,"train_loss":train_loss,"validation_loss":val_loss})
        if val_loss < best_loss:
            best, best_loss, best_epoch = [p.copy() for p in params], val_loss, epoch
    return {"schema_version":1,"kind":kind,"settings":settings,"feature_names":list(FEATURES),
            "x_mean":xm.tolist(),"x_scale":xs.tolist(),"y_mean":ym.tolist(),"y_scale":ys.tolist(),
            "params":[p.tolist() for p in best],"best_epoch":best_epoch,
            "best_validation_loss":best_loss},history


def predictor(checkpoint):
    """Deserialize once; inference includes normalization, backbone and output scaling."""
    if checkpoint["schema_version"]!=1 or checkpoint["feature_names"]!=list(FEATURES):
        raise ValueError("Incompatible checkpoint")
    kind = checkpoint["kind"]
    if kind not in KINDS:
        raise ValueError("Unknown checkpoint kind")
    xm,xs,ym,ys = [np.asarray(checkpoint[k],dtype=np.float64)
                   for k in ("x_mean","x_scale","y_mean","y_scale")]
    params = [np.asarray(p,dtype=np.float64) for p in checkpoint["params"]]
    if (xm.shape!=(len(FEATURES),) or xs.shape!=xm.shape or ym.shape!=(6,) or ys.shape!=ym.shape
            or np.any(xs<=0) or np.any(ys<=0) or not all(np.isfinite(a).all() for a in [xm,xs,ym,ys,*params])):
        raise ValueError("Invalid checkpoint arrays")
    def predict(x):
        x = checked_features(x)
        delta = forward((x-xm)/xs,params)[0]*ys+ym
        result = backbone(x,kind)+delta
        if not np.isfinite(result).all():
            raise ValueError("Nonfinite prediction")
        return result
    return predict


def metrics(prediction, truth):
    p,v = np.linalg.norm(prediction[:,:3]-truth[:,:3],axis=1),np.linalg.norm(prediction[:,3:]-truth[:,3:],axis=1)
    return {"rows":len(p),"position_rmse_km":float(np.sqrt(np.mean(p*p))),
            "velocity_rmse_km_s":float(np.sqrt(np.mean(v*v))),
            "position_median_km":float(np.median(p)),"position_max_km":float(p.max()),
            "velocity_median_km_s":float(np.median(v)),"velocity_max_km_s":float(v.max())}


def full_teacher(x, steps_per_day=TEACHER_STEP_PER_DAY):
    """Classical reference timing baseline; no cached outputs."""
    outputs = []
    for row in checked_features(x):
        # Match SPEC-004 native Python float arithmetic rather than slower NumPy scalars.
        planets = row[7:].reshape(8,6)
        p = ((0.,0.,0.),)+tuple(tuple(map(float,q)) for q in planets[:,:3])+(tuple(map(float,row[1:4])),)
        v = ((0.,0.,0.),)+tuple(tuple(map(float,q)) for q in planets[:,3:])+(tuple(map(float,row[4:7])),)
        p,v = propagate(p,v,(SUN_GM,)+tuple(PLANET_GM.values())+(0,),
                        86400/steps_per_day,int(row[0])*steps_per_day,"rk4")
        rp,rv = relative_state(p,v)
        outputs.append(rp+rv)
    return np.array(outputs)


def timing(predict,x,repeats=3):
    """Median of repeated single-example wall-clock latencies, including preprocessing."""
    predict(x[:1])
    times = []
    for _ in range(repeats):
        for row in x:
            t = perf_counter_ns()
            predict(row[None,:])
            times.append((perf_counter_ns()-t)/1e6)
    return float(median(times))


def train(directory,output):
    manifest = verify(directory)
    if manifest["config"]["steps_per_day"]!=TEACHER_STEP_PER_DAY:
        raise ValueError("Expected 96 teacher steps per day")
    train_x,train_y,_ = load_split(directory,"train")
    val_x,val_y,val_ref = load_split(directory,"validation")
    with staged_directory(output) as stage:
        report = {"schema_version":1,"dataset_manifest_sha256":digest(Path(directory)/"manifest.json"),
                  "train_csv_sha256":manifest["splits"]["train"]["csv_sha256"],
                  "validation_csv_sha256":manifest["splits"]["validation"]["csv_sha256"],
                  "train_rows":len(train_x),"validation_rows":len(val_x),"settings":SETTINGS,
                  "numpy_version":np.__version__,"objectives":OBJECTIVES,"models":{}}
        indices = np.linspace(0,len(val_x)-1,min(8,len(val_x)),dtype=int)
        sample = val_x[indices]
        report["timing"] = {"validation_indices":indices.tolist(),"repeats":3,
                            "full_teacher_median_ms":timing(full_teacher,sample)}
        predictors = {"persistence":lambda x:x[:,1:7],"coarse_sun":sun_only}
        for kind in KINDS:
            checkpoint,history = fit(kind,train_x,train_y,val_x,val_y)
            path = stage/f"{kind}.json"
            json_write(path,checkpoint)
            json_write(stage/f"{kind}-history.json",history)
            predictors[kind] = predictor(json.loads(path.read_text()))
            report["models"][kind] = {"checkpoint_sha256":digest(path),
                                      "best_epoch":checkpoint["best_epoch"],
                                      "best_validation_loss":checkpoint["best_validation_loss"]}
        report["models"]["teacher"] = {"against_horizons":metrics(val_y,val_ref),
                                        "against_teacher":metrics(val_y,val_y)}
        for name,predict in predictors.items():
            prediction = predict(val_x)
            latency = timing(predict,sample)
            speedup = report["timing"]["full_teacher_median_ms"]/latency
            summary = report["models"].setdefault(name,{})
            summary.update({"against_teacher":metrics(prediction,val_y),
                            "against_horizons":metrics(prediction,val_ref),
                            "median_inference_ms":latency,"speedup":speedup,
                            "by_horizon":{str(int(h)):metrics(prediction[val_x[:,0]==h],val_y[val_x[:,0]==h])
                                          for h in np.unique(val_x[:,0])}})
            summary["meets_objectives"] = (
                summary["against_teacher"]["position_rmse_km"]<=OBJECTIVES["position_rmse_km"]
                and summary["against_teacher"]["velocity_rmse_km_s"]<=OBJECTIVES["velocity_rmse_km_s"]
                and speedup>=OBJECTIVES["speedup"])
        json_write(stage/"report.json",report)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory",type=Path)
    parser.add_argument("--output",type=Path,required=True)
    args = parser.parse_args()
    print(json.dumps(train(args.directory,args.output),sort_keys=True,allow_nan=False))


if __name__=="__main__":
    main()
