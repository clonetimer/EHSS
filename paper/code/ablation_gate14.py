# -*- coding: utf-8 -*-
# N2 ablation (reviewer m2 / R2 N2): "PCA gate + 14-class RF" variant.
# Isolation of the health-aware-label + HI-gate contribution:
#   train a SINGLE 14-class RF on ALL train-split diag labels (incl. normal),
#   gate with the SAME unsupervised PCA detector, and only classify windows
#   flagged anomalous by the gate as 14-class. This variant ALSO has an
#   open-set alarm exit (via the PCA gate) but does NOT use the
#   health-aware "train Stage-2 on fault-only (13 classes)" design.
# Mirrors compare_methods.py protocol exactly (same det_pca, same splits).
import os, json, time
import numpy as np
import ehss_diag as E
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import f1_score, accuracy_score

t0 = time.time()
NPZ = r"E:/timer/ehss_cpp/diagnosis_paper/results/windows.npz"
OUT = r"E:/timer/ehss_cpp/diagnosis_paper"

data = dict(np.load(NPZ, allow_pickle=True))
feats = data["features"].astype(np.float64)
is_fault = data["is_fault"].astype(bool)
cls = data["cls"].astype(int)
split = data["split"]
diag = np.where(~is_fault, 0, cls).astype(int)

def mask(**kw):
    cond = np.ones(len(split), dtype=bool)
    for k, v in kw.items():
        arr = data[k]
        cond &= (np.isin(arr, v) if isinstance(v, (list, tuple)) else (arr == v))
    return cond

healthy = mask(split="train") & (~is_fault)
X_norm = feats[healthy]
val = mask(split="val")
X_val, y_val = feats[val], is_fault[val].astype(int)

det = E.Stage1Detector(method="pca", n_components=0.95, target_recall=0.95).fit(X_norm, X_val, y_val)

# 14-class RF on ALL train-split diag labels (incl normal)
Xtr = feats[mask(split="train")]; ytr = diag[mask(split="train")].astype(int)
clf14 = RandomForestClassifier(n_estimators=300, n_jobs=-1, random_state=0, class_weight="balanced")
clf14.fit(Xtr, ytr)

def gated_eval(test_mask):
    X = feats[test_mask]; ytrue = diag[test_mask].astype(int)
    isf = det.predict(X)
    ypred = np.where(isf, -1, 0).astype(int)
    Xf = X[isf]
    if Xf.shape[0] > 0:
        ypred[isf] = clf14.predict(Xf)
    acc = float(accuracy_score(ytrue, ypred))
    mf1 = float(f1_score(ytrue, ypred, average="macro", labels=list(range(14)), zero_division=0))
    fm = is_fault[test_mask]
    f13 = float((ypred[fm] == ytrue[fm]).mean()) if fm.sum() else float("nan")
    # normal-class precision among windows the gate flagged as fault
    normal_pred_as_fault = (ypred == ytrue)  # placeholder
    nm = (~is_fault[test_mask]) & isf         # true-normal windows the gate flagged as anomaly
    if nm.sum() > 0:
        n_prec = float((ypred[nm] == 0).mean())  # fraction of gate-flagged normals correctly called normal
    else:
        n_prec = float("nan")
    return {"accuracy": acc, "macro_f1": mf1, "fault13_acc": f13,
            "normal_precision_among_gated": n_prec,
            "gate_recall_on_normal_false_alarm": float(nm.mean())}

res = gated_eval(mask(split="test"))
res["elapsed_sec"] = round(time.time() - t0, 1)

# also report the proposed (13-class Stage-2) for side-by-side
cmp = json.load(open(os.path.join(OUT, "results", "compare_methods.json"), encoding="utf-8"))
prop = cmp["end2end_pipeline"]["Proposed(PCA+RF)"]
out = {"PCA_gate_14class_RF": res,
       "Proposed(PCA+RF)_reference": prop}
json.dump(out, open(os.path.join(OUT, "results", "ablation_gate14.json"), "w", encoding="utf-8"),
          ensure_ascii=False, indent=2)
print(json.dumps(out, ensure_ascii=False, indent=1))
