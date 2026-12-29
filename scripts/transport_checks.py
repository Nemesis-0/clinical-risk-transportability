"""Aggregate-only sensitivity of frozen scores. No refit, network, unpickling or writes."""
import argparse
import bisect
import csv
import hashlib
import json
import math
from pathlib import Path
import random
import struct
from statistics import mean

NAMES = ("ridge", "elastic_net", "lightgbm")
DIGESTS = (
    "263f1e43740fecc681506ae98bd26b8546dafbb95097897e906241281747cf30",
    "8895bc6eda38eadeb3cbc74a5f4147d8c76c12c5083dc7611cc4c03d5eab02d8",
    "63bb14082fde628fe303d3fcddd3f12a71778167d4fab270ab4db90ad59eeae8")
EXPECTED = ((18699, 371, (.0193612127, .0192971336, .0192667457)),
            (17982, 175, (.0098815575, .0097910442, .0096702666)))


def check(ok):
    if not ok:
        raise ValueError("Study input or numerical parity check failed")


def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        yield from csv.DictReader(f)


def auc(p, y):
    neg = sorted(a for a,b in zip(p,y) if not b)
    return sum(bisect.bisect_left(neg,a)+bisect.bisect_right(neg,a)
               for a,b in zip(p,y) if b)/(2*len(neg)*sum(y))


def scores(p, y):
    return (mean(p), mean((a-b)**2 for a,b in zip(p,y)),
            -mean(math.log(a) if b else math.log1p(-a) for a,b in zip(p,y)), auc(p,y))


def calibration(p,y):
    """Joint logistic recalibration with an intercept, for description only."""
    x = [math.log(v)-math.log1p(-v) for v in p]
    a,b = 0.,1.
    for _ in range(60):
        s0 = s1 = m0 = m1 = m2 = 0.
        for t,v in zip(x,y):
            f = 1/(1+math.exp(-a-b*t))
            w = f*(1-f)
            s0 += v-f
            s1 += (v-f)*t
            m0 += w
            m1 += w*t
            m2 += w*t*t
        det = m0*m2-m1*m1
        check(det>1e-9)
        da,db = (s0*m2-s1*m1)/det, (s1*m0-s0*m1)/det
        a,b = a+da,b+db
        if max(abs(da),abs(db))<1e-9:
            return a,b
    raise ValueError("Nonconvergence")


def sample(p, y, rng, reps):
    """Stratify on outcome. Share each patient draw across the three models."""
    cases = [i for i,v in enumerate(y) if v]
    controls = [i for i,v in enumerate(y) if not v]
    n, m = len(cases), len(controls)
    ordering = []
    for col in p:
        order = sorted(controls, key=col.__getitem__)
        ref = [col[i] for i in order]
        limits = {i:(bisect.bisect_left(ref,col[i]), bisect.bisect_right(ref,col[i]))
                  for i in cases}
        ordering.append((order, limits))
    for _ in range(reps):
        draw = rng.choices(cases, k=n)
        counts = [0]*len(y)
        for i in rng.choices(controls,k=m):
            counts[i] += 1
        stats = []
        for order, limits in ordering:
            cum = [0]
            for i in order:
                cum.append(cum[-1]+counts[i])
            stats.append(sum(cum[limits[i][0]]+cum[limits[i][1]] for i in draw)/(2*n*m))
        yield stats


def q(s, level):
    pos = (len(s)-1)*level
    i = int(pos)
    return s[i]+(pos-i)*(s[min(len(s)-1,i+1)]-s[i])


def load_predictions(frozen):
    cohorts = []
    for j, filename in enumerate(("system_a_oof_predictions", "system_b_external_predictions")):
        records = list(rows(frozen/"predictions"/(filename+".csv")))
        ids = [r["patient_id"].strip() for r in records]
        y = [float(r["outcome"]) for r in records]
        n, events, brier = EXPECTED[j]
        check(len(set(ids))==len(y)==n and all(ids) and set(y)=={0,1} and sum(y)==events)
        p = [[float(r[k+"_probability"]) for r in records] for k in NAMES]
        for col, ref in zip(p,brier):
            check(all(0<a<1 for a in col) and abs(scores(col,y)[1]-ref)<1e-7)
        if j==0:
            folds = [int(float(r["outer_fold"])) for r in records]
            check(set(folds)==set(range(1,6)))
            rates = {k:mean(a for a,b in zip(y,folds) if b!=k) for k in set(folds)}
            null = [rates[k] for k in folds]
        else:
            null = [mean(cohorts[0][1])]*n
        print("AB"[j],"training-rate reference",fmt(scores(null,y)))
        cohorts.append((ids,y,p))
    return cohorts


def make_predictor(frozen):
    """Read only named values from the three exact frozen binaries.

    The byte offsets refer only to this pair of little-endian joblib layouts.
    No pickle opcodes are executed. Check every original B probability before
    interpreting either masking scenario.
    """
    features = json.loads((frozen/"metadata/system_a_model_specification.json").read_bytes())["features"]
    names = features["feature_columns"]
    numeric = features["continuous_feature_columns"]
    binary = features["binary_feature_columns"]
    order = [names.index(name) for name in numeric+binary]
    check(len(numeric)==52 and sorted(order)==list(range(84)))
    blobs = [(frozen/"models"/(name+"_system_a.joblib")).read_bytes() for name in NAMES]
    for name, data, digest in zip(NAMES, blobs, DIGESTS):
        if hashlib.sha256(data).hexdigest() != digest:
            raise ValueError(f"Unexpected frozen model digest: {name}")
    def vec(blob, offset, n=52):
        return struct.unpack_from("<%dd" % n,blob,offset)
    impute, center, scale = [vec(blobs[0],i) for i in (5792,6400,7360)]
    check([vec(blobs[1],i) for i in (5792,6400,7360)]==[impute,center,scale])
    linear = [(vec(blob,i,84),vec(blob,i+736,1)[0])
              for blob,i in zip(blobs[:2],(9680,9696))]
    tree = blobs[2].split(b"tree\nversion=v4\n",1)[1].split(b"end of trees",1)[0].decode()
    check(tree.split("feature_names=",1)[1].splitlines()[0].split()==names)
    stumps = []
    for part in tree.split("\nTree=")[1:]:
        m = dict(s.split("=",1) for s in part.splitlines() if "=" in s)
        check((m["num_leaves"],m["left_child"],m["right_child"])==("2","-1","-2"))
        decision = int(m["decision_type"])
        check(decision in (2,8,10))
        left,right = map(float,m["leaf_value"].split())
        stumps.append((int(m["split_feature"]),float(m["threshold"]),decision,left,right))
    check(len(stumps)==600)
    def sigmoid(z):
        return 1/(1+math.exp(-z))
    def predict(x):
        values = [x[i] for i in order]
        for i in range(52):
            val = impute[i] if values[i] is None else values[i]
            values[i] = (val-center[i])/scale[i]
        ans = [sigmoid(b+sum(a*v for a,v in zip(w,values))) for w,b in linear]
        z = 0.
        for i,t,dt,left,right in stumps:
            v = x[i]
            if v is None and dt==2:
                v = 0.
            go_left = (dt==10) if v is None else (v<=t)
            z += left if go_left else right
        return ans+[sigmoid(z)]
    return names, predict


def fmt(values):
    return " ".join("%.7f"%v for v in values)


def calcium(root, frozen, cohort):
    ids,y,p = cohort
    index = {k:i for i,k in enumerate(ids)}
    names, predict = make_predictor(frozen)
    ca, recorded = names.index("Calcium__last"), names.index("Calcium__available")
    seen = set()
    observed = low = 0
    suppressed = [None]*len(y)
    flags = [i for i,k in enumerate(names) if k.endswith("__available")]
    scenarios = {key:[list(a) for a in p] for key in ("mask_value", "mask_value_and_flag")}
    def value(v):
        return None if v.strip().lower() in ("","na","none","null","nan") else float(v)
    for r in rows(root/"data/processed/system_b_features.csv"):
        i = index[r["patient_id"].strip()]
        check(i not in seen and float(r["outcome"])==y[i])
        seen.add(i)
        x = [value(r[k]) for k in names]
        check(all(v is None or math.isfinite(v) for v in x))
        check(max(abs(a-col[i]) for a,col in zip(predict(x),p))<1e-7)
        modified = x.copy()
        for j in flags:
            modified[j] = 0.
        suppressed[i] = predict(modified)[0]
        if x[ca] is None:
            continue
        observed += 1
        if x[ca] < 2:
            low += 1
            check(x[recorded]==1)
            x[ca] = None
            for tag, columns in scenarios.items():
                if tag=="mask_value_and_flag":
                    x[recorded] = 0.
                for col, v in zip(columns,predict(x)):
                    col[i] = v
    check((len(seen),observed,low)==(17982,8499,2143))
    print("System B scenario columns also include joint calibration intercept and slope")
    print("ridge_no_flag_contribution",fmt(scores(suppressed,y)+calibration(suppressed,y)))
    for tag, columns in [("unmodified",p)]+list(scenarios.items()):
        for name,col in zip(NAMES,columns):
            print(tag,name,fmt(scores(col,y)+calibration(col,y)))


def main(root,reps=1000):
    check(100<=reps<=10000)
    frozen = root/"results/frozen"
    print("Columns for point estimates: mean prediction, Brier, log loss, AUROC")
    print("Checking local predictions against cohort totals and published scores", flush=True)
    a,b = load_predictions(frozen)
    rng = random.Random(619)
    diffs = list(zip(*(tuple(v-u for u,v in zip(pa,pb)) for pa,pb in zip(
        sample(a[2],a[1],rng,reps),sample(b[2],b[1],rng,reps)))))
    for j,values in enumerate(diffs):
        ordered = sorted(values)
        d = auc(b[2][j],b[1])-auc(a[2][j],a[1])
        print("AUROC B minus A, 95% fixed-score percentile interval",NAMES[j],
              fmt([d,q(ordered,.025),q(ordered,.975)]))
    print("Checking model digests, prediction parity and calcium sensitivity", flush=True)
    calcium(root,frozen,b)


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root",type=Path,default=Path.cwd())
    parser.add_argument("--reps",type=int,default=1000)
    args = parser.parse_args()
    try:
        main(args.root,args.reps)
    except FileNotFoundError:
        raise SystemExit("Missing input. Check --root, the local tables and frozen models.") from None
    except PermissionError:
        raise SystemExit("Cannot read a required local file. Check file permissions.") from None
    except (ValueError, KeyError, IndexError, ArithmeticError, csv.Error, struct.error, OSError) as exc:
        # Values and paths in third-party exception messages can identify a record.
        message = f"{type(exc).__name__} in the last reported step. Check input schema and parity."
        if str(exc).startswith("Unexpected frozen model digest: "):
            message = str(exc)
        raise SystemExit(message) from None
