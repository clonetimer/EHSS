# -*- coding: utf-8 -*-
"""Real ablation + baseline for the EHSS two-stage paper.
   Uses windows.npz (features=132-dim stats, cls, split, is_fault).
   Reports Stage2 fault classification on ACTIVATED-fault windows only
   (macro-F1 + fault-type accuracy), under different feature sets and
   different classifiers. No fabricated numbers.
"""
import json
import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.svm import SVC
from sklearn.neural_network import MLPClassifier
from sklearn.metrics import f1_score, accuracy_score
import ehss_diag as E

NPZ = r"E:/timer/ehss_cpp/diagnosis_paper/results/windows.npz"
data = dict(np.load(NPZ, allow_pickle=True))
feats = data["features"].astype(np.float64)
is_fault = data["is_fault"].astype(bool)
cls = data["cls"].astype(int)
split = data["split"]

def m(**kw):
    cond = np.ones(len(split), dtype=bool)
    for k, v in kw.items():
        cond &= (data[k] == v)
    return cond

# Stage1 PCA detector (exactly as in the paper pipeline)
train_healthy = m(split="train") & (~is_fault)
val_all = m(split="val")
det = E.Stage1Detector(method="pca", n_components=0.95, target_recall=0.95).fit(
    feats[train_healthy], feats[val_all], is_fault[val_all].astype(int))

latent = det.latent(feats)
hi = det.score(feats).reshape(-1, 1)

# activated-fault train/test windows
tr = m(split="train") & is_fault
te = m(split="test") & is_fault
y_tr, y_te = cls[tr], cls[te]

variants = {
    "V1_base(132维)": feats,
    "V2_+HI": np.hstack([feats, hi]),
    "V3_+latent": np.hstack([feats, latent]),
    "V4_全融合(+latent+HI)": np.hstack([feats, latent, hi]),
}

results = {"feature_ablation_rf": {}, "classifier_comparison_full": {}}

for name, X in variants.items():
    clf = RandomForestClassifier(n_estimators=300, n_jobs=-1,
                                 random_state=0, class_weight="balanced")
    clf.fit(X[tr], y_tr)
    p = clf.predict(X[te])
    results["feature_ablation_rf"][name] = {
        "macro_f1": round(float(f1_score(y_te, p, average="macro")), 4),
        "fault_type_acc": round(float(accuracy_score(y_te, p)), 4),
    }

# classifier comparison on the full fused feature set (V4)
X_full_tr = np.hstack([feats[tr], latent[tr], hi[tr]])
X_full_te = np.hstack([feats[te], latent[te], hi[te]])
for cname, clf in [
    ("RF(300)", RandomForestClassifier(n_estimators=300, n_jobs=-1, random_state=0, class_weight="balanced")),
    ("SVM(RBF)", SVC(kernel="rbf", C=10, gamma="scale", class_weight="balanced", random_state=0)),
    ("MLP", MLPClassifier(hidden_layer_sizes=(128, 64), max_iter=400, early_stopping=True, random_state=0)),
]:
    clf.fit(X_full_tr, y_tr)
    p = clf.predict(X_full_te)
    results["classifier_comparison_full"][cname] = {
        "macro_f1": round(float(f1_score(y_te, p, average="macro")), 4),
        "fault_type_acc": round(float(accuracy_score(y_te, p)), 4),
    }

print(json.dumps(results, ensure_ascii=False, indent=2))
