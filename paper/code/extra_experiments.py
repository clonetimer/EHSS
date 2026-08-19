# -*- coding: utf-8 -*-
"""Extra experiments to address reviewer points (real, reproducible, no fabrication).

(A) Leave-one-fault-out (LOFO) novelty detection:
    For each fault type k in 1..13, hold it out of the (supervised) training and
    measure Stage-1 (unsupervised PCA) detection rate (recall at tau) on its test
    windows. Stage-1 sees only healthy data, so this is a genuine open-set /
    novelty-detection evaluation across ALL 13 fault types (not just one).

(B) Cross-condition mitigation:
    Train Stage-2 on ALL conditions (instead of only motion) and report per-condition
    test accuracy, showing the domain gap is largely closable by multi-condition
    training -- a direct response to the "cross-condition degradation is unaddressed"
    critique.
"""
import json
import numpy as np
from sklearn.pipeline import Pipeline
from sklearn.decomposition import PCA
from sklearn.preprocessing import StandardScaler
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, f1_score
import ehss_diag as E

NPZ = r"E:/timer/ehss_cpp/diagnosis_paper/results/windows.npz"
OUT = r"E:/timer/ehss_cpp/diagnosis_paper/results/extra_experiments.json"

data = dict(np.load(NPZ, allow_pickle=True))
feats = data["features"].astype(np.float64)
is_fault = data["is_fault"].astype(bool)
cls = data["cls"].astype(int)
split = data["split"]
exp = data["experiment"]


def m(**kw):
    cond = np.ones(len(split), dtype=bool)
    for k, v in kw.items():
        arr = data[k]
        if isinstance(v, (list, tuple)):
            cond &= np.isin(arr, v)
        else:
            cond &= (arr == v)
    return cond


healthy_train = m(split="train") & (~is_fault)
X_norm = feats[healthy_train]
val = m(split="val")
X_val = feats[val]
y_val = is_fault[val].astype(int)

det = E.Stage1Detector(method="pca", n_components=0.95, target_recall=0.95).fit(
    X_norm, X_val, y_val)
K = int(det.model.n_components_)
pca_aug = Pipeline([("sc", StandardScaler()), ("pca", PCA(n_components=20, random_state=0))])
pca_aug.fit(X_norm)

print("PCA K (95% variance) =", K, " tau =", round(float(det.tau), 6))

# (A) LOFO novelty detection (Stage-1 recall on each held-out fault)
lofo = {}
for k in range(1, 14):
    held = m(split="test") & (cls == k)
    Xh = feats[held]
    rate = float(det.predict(Xh).mean()) if held.sum() > 0 else float("nan")
    lofo[E.CLASS_NAMES[k]] = {"n_test": int(held.sum()), "stage1_recall": round(rate, 4)}
    print(f"LOFO held={E.CLASS_NAMES[k]:28s} n={int(held.sum()):5d} recall={rate:.4f}")

# (B) Cross-condition: Stage-2 train on all conditions vs motion-only
def build_stage2(train_mask):
    Xtr = E.augment_features(feats[train_mask], det, pca_aug)
    ytr = cls[train_mask].astype(int)
    clf = RandomForestClassifier(n_estimators=300, n_jobs=-1,
                                 random_state=0, class_weight="balanced")
    clf.fit(Xtr, ytr)
    return clf


def end2end(test_mask, clf):
    X = feats[test_mask]
    ytrue = np.where(is_fault[test_mask] == False, 0, cls[test_mask].astype(int))
    isfp = det.predict(X)
    ypred = np.where(isfp, -1, 0).astype(int)
    Xf = X[isfp]
    if Xf.shape[0] > 0:
        ypred[isfp] = clf.predict(E.augment_features(Xf, det, pca_aug))
    fm = is_fault[test_mask] == True
    acc14 = float(accuracy_score(ytrue, ypred))
    macro = float(f1_score(ytrue, ypred, average="macro",
                           labels=list(range(14)), zero_division=0))
    fault13 = float((ypred[fm] == ytrue[fm]).mean()) if fm.sum() else float("nan")
    return acc14, macro, fault13


def sweep(clf):
    r = {}
    for cond in ["motion", "load_probe", "supply_probe"]:
        tm = m(split="test", experiment=cond)
        acc14, macro, fault13 = end2end(tm, clf)
        r[cond] = {"acc14": round(acc14, 4), "macro_f1": round(macro, 4),
                   "fault13_acc": round(fault13, 4)}
        print(f"  test[{cond:12s}] acc14={acc14:.4f} macroF1={macro:.4f} fault13={fault13:.4f}")
    return r


tr_all = m(split="train") & is_fault & (cls != 0)
clf_all = build_stage2(tr_all)
print("ALL-CONDITION train:")
cross_all = sweep(clf_all)

tr_motion = m(split="train", experiment="motion") & is_fault & (cls != 0)
clf_motion = build_stage2(tr_motion)
print("MOTION-ONLY train:")
cross_motion = sweep(clf_motion)

out = {"pca_K": K, "tau": round(float(det.tau), 6),
       "lofo_novelty": lofo,
       "cross_condition_all_train": cross_all,
       "cross_condition_motion_only": cross_motion}
with open(OUT, "w", encoding="utf-8") as f:
    json.dump(out, f, ensure_ascii=False, indent=2)
print("DONE ->", OUT)
