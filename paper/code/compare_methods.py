# -*- coding: utf-8 -*-
"""Head-to-head comparison against representative LITERATURE methods.
   Answers the reviewer: "did you compare with other published methods?"

   Two comparison families (all on real windows.npz, no fabrication),
   using the SAME train/eval protocol as the rest of the paper
   (Stage-1/Stage-2 trained on ALL train-split windows; evaluated on test split):

   (A) Stage-1 unsupervised anomaly detection (open-set capability):
         PCA (proposed) vs AutoEncoder vs SVDD(One-Class SVM) vs IsolationForest
       metrics: ROC-AUC, PR-AUC, recall@tau, precision@tau (tau chosen by the
       SAME target-recall=0.95 criterion on the validation set for every method).

   (B) Full end-to-end diagnostic pipeline (14-class on test split):
         Proposed  : PCA detect  -> RF on [feat + pca20 + pca_latent + HI]
         SVDD+SVM   : OCSVM detect -> SVM(RBF) on raw features     (Wang 2022 style)
         AE+RF      : AE detect    -> RF on [feat + pca20 + ae_latent + HI] (IEEE Access 2025 style)
         Single-RF  : 14-class RF on raw 132-d features (no stage-1)
         Single-MLP : 14-class MLP on raw 132-d features (no stage-1)

   Writes results/compare_methods.json and figures roc_compare.png, pipeline_compare.png
"""
import os, json, time
import numpy as np
import ehss_diag as E
from sklearn.svm import OneClassSVM, SVC
from sklearn.ensemble import RandomForestClassifier
from sklearn.neural_network import MLPClassifier
from sklearn.preprocessing import StandardScaler
from sklearn.decomposition import PCA
from sklearn.pipeline import Pipeline
from sklearn.metrics import (roc_auc_score, average_precision_score,
                             f1_score, accuracy_score, roc_curve)
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

t0 = time.time()
NPZ = r"E:/timer/ehss_cpp/diagnosis_paper/results/windows.npz"
OUT = r"E:/timer/ehss_cpp/diagnosis_paper"
RES = os.path.join(OUT, "results")
FIG = os.path.join(OUT, "figures")
os.makedirs(RES, exist_ok=True)
os.makedirs(FIG, exist_ok=True)

data = dict(np.load(NPZ, allow_pickle=True))
feats = data["features"].astype(np.float64)
is_fault = data["is_fault"].astype(bool)
cls = data["cls"].astype(int)
split = data["split"]
diag = np.where(~is_fault, 0, cls).astype(int)   # health-aware label 0..13

def mask(**kw):
    cond = np.ones(len(split), dtype=bool)
    for k, v in kw.items():
        arr = data[k]
        if isinstance(v, (list, tuple)):
            cond &= np.isin(arr, v)
        else:
            cond &= (arr == v)
    return cond

# ----------------------------------------------------------------------------
# Stage-1 detectors  (SAME protocol as paper: train on ALL train-split healthy)
# ----------------------------------------------------------------------------
healthy = mask(split="train") & (~is_fault)
X_norm = feats[healthy]
val = mask(split="val")
X_val, y_val = feats[val], is_fault[val].astype(int)
print(f"[data] train-healthy windows={X_norm.shape[0]}, val={X_val.shape[0]}")

# paper's extra 20-d PCA projection of the 132-d features (for Stage-2 fusion)
pca_aux = Pipeline([("sc", StandardScaler()), ("pca", PCA(n_components=20, random_state=0))])
pca_aux.fit(X_norm)

class OCSVMDetector:
    """SVDD (One-Class SVM) anomaly detector, interface-compatible with Stage1Detector."""
    def __init__(self, target_recall=0.95, tau_quantile=0.995, nu=0.05):
        self.target_recall = target_recall
        self.tau_quantile = tau_quantile
        self.nu = nu
    def fit(self, Xn, Xv=None, yv=None):
        self.scaler = StandardScaler().fit(Xn)
        Xs = self.scaler.transform(Xn)
        self.model = OneClassSVM(kernel="rbf", gamma="scale", nu=self.nu)
        self.model.fit(Xs)
        sc = -self.model.score_samples(Xs)
        base_tau = float(np.quantile(sc, self.tau_quantile))
        if Xv is not None and yv is not None and len(np.unique(yv)) > 1:
            sv = self.score(Xv)
            cand = np.sort(np.unique(sv))
            best_tau, best_prec = base_tau, -1.0
            for t in cand:
                pred = (sv > t).astype(int)
                tp = int(((pred == 1) & (yv == 1)).sum())
                fp = int(((pred == 1) & (yv == 0)).sum())
                fn = int(((pred == 0) & (yv == 1)).sum())
                rec = tp / (tp + fn) if (tp + fn) else 0.0
                if rec >= self.target_recall:
                    prec = tp / (tp + fp) if (tp + fp) else 0.0
                    if prec > best_prec:
                        best_prec, best_tau = prec, float(t)
            self.tau = best_tau
        else:
            self.tau = base_tau
        return self
    def score(self, X):
        Xs = self.scaler.transform(X)
        return -self.model.score_samples(Xs)
    def predict(self, X):
        return self.score(X) > self.tau

def fit_det(method):
    if method == "svdd":
        return OCSVMDetector(target_recall=0.95).fit(X_norm, X_val, y_val)
    return E.Stage1Detector(method=method, target_recall=0.95).fit(X_norm, X_val, y_val)

det_pca  = fit_det("pca")
det_ae   = fit_det("ae")
det_if   = fit_det("iforest")
det_svdd = fit_det("svdd")

def det_metrics(det, m):
    X = feats[m]; y = is_fault[m].astype(int)
    if len(np.unique(y)) < 2:
        return {k: float("nan") for k in ["roc_auc","pr_auc","recall_at_tau","precision_at_tau","f1_at_tau"]}
    sc = det.score(X)
    roc = float(roc_auc_score(y, sc))
    pr = float(average_precision_score(y, sc))
    pred = (sc > det.tau).astype(int)
    tp = int(((pred == 1) & (y == 1)).sum())
    fp = int(((pred == 1) & (y == 0)).sum())
    fn = int(((pred == 0) & (y == 1)).sum())
    prec = tp / (tp + fp) if (tp + fp) else 0.0
    rec = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = 2 * prec * rec / (prec + rec) if (prec + rec) else 0.0
    return {"roc_auc": roc, "pr_auc": pr,
            "recall_at_tau": rec, "precision_at_tau": prec, "f1_at_tau": f1}

# (A) Stage-1 detection comparison
stage1 = {}
for name, det in [("PCA(ours)", det_pca), ("AE", det_ae),
                  ("SVDD(OCSVM)", det_svdd), ("iForest", det_if)]:
    stage1[name] = {
        "test":       det_metrics(det, mask(split="test")),
        "test_unseen(sev)": det_metrics(det, mask(split="test_unseen")),
    }
print("[stage1] detection comparison:")
for n, v in stage1.items():
    print(f"   {n:14s} test ROC-AUC={v['test']['roc_auc']:.4f}  "
          f"recall@tau={v['test']['recall_at_tau']:.4f}  "
          f"unseen ROC-AUC={v['test_unseen(sev)']['roc_auc']:.4f}")

# ----------------------------------------------------------------------------
# (B) End-to-end pipeline comparison (14-class on test split, ALL experiments)
# ----------------------------------------------------------------------------
tr_fault = mask(split="train") & is_fault & (cls != 0)
Xtr_f = feats[tr_fault]; ytr_f = cls[tr_fault].astype(int)
print(f"[data] train-fault windows={Xtr_f.shape[0]}")

def augment(det, X):
    """Paper's fusion: [132-d features + 20-d aux PCA + detector latent + HI]."""
    return np.hstack([X, pca_aux.transform(X), det.latent(X), det.score(X).reshape(-1, 1)])

def build_clf(kind):
    if kind == "rf":
        return RandomForestClassifier(n_estimators=300, n_jobs=-1,
                                      random_state=0, class_weight="balanced")
    if kind == "svm":
        return SVC(kernel="rbf", C=10, gamma="scale", class_weight="balanced", random_state=0)
    if kind == "mlp":
        return MLPClassifier(hidden_layer_sizes=(128, 64), max_iter=400,
                             early_stopping=True, random_state=0)
    raise ValueError(kind)

def cascade_eval(test_mask, det, X_aug_fn, clf, gate=True):
    X = feats[test_mask]; ytrue = diag[test_mask].astype(int)
    if gate and det is not None:
        isf_pred = det.predict(X)
    else:
        isf_pred = np.ones(X.shape[0], dtype=bool)   # single-stage: everything to classifier
    ypred = np.where(isf_pred, -1, 0).astype(int)
    Xf = X[isf_pred]
    if Xf.shape[0] > 0:
        Xf_a = X_aug_fn(Xf) if X_aug_fn is not None else Xf
        ypred[isf_pred] = clf.predict(Xf_a)
    acc = float(accuracy_score(ytrue, ypred))
    mf1 = float(f1_score(ytrue, ypred, average="macro", labels=list(range(14)), zero_division=0))
    fm = is_fault[test_mask]
    fault13 = float((ypred[fm] == ytrue[fm]).mean()) if fm.sum() else float("nan")
    return {"accuracy": acc, "macro_f1": mf1, "fault13_acc": fault13}

pipelines = {}
# 1. Proposed: PCA + RF (fused, faithful to paper)
clf_pr = build_clf("rf"); clf_pr.fit(augment(det_pca, Xtr_f), ytr_f)
pipelines["Proposed(PCA+RF)"] = cascade_eval(mask(split="test"), det_pca,
                                             lambda X: augment(det_pca, X), clf_pr, gate=True)
# 2. SVDD + SVM (Wang 2022 style)
clf_ss = build_clf("svm"); clf_ss.fit(Xtr_f, ytr_f)
pipelines["SVDD+SVM"] = cascade_eval(mask(split="test"), det_svdd, None, clf_ss, gate=True)
# 3. AE + RF (IEEE Access 2025 style)
clf_ae = build_clf("rf"); clf_ae.fit(augment(det_ae, Xtr_f), ytr_f)
pipelines["AE+RF"] = cascade_eval(mask(split="test"), det_ae,
                                  lambda X: augment(det_ae, X), clf_ae, gate=True)
# 4. Single-stage RF (no gate, full 14-class, raw 132-d) -- same protocol as paper Table 4
Xtr_all = feats[mask(split="train")]; ytr_all = diag[mask(split="train")].astype(int)
clf_srf = build_clf("rf"); clf_srf.fit(Xtr_all, ytr_all)
pipelines["Single-stage RF"] = cascade_eval(mask(split="test"), None, None, clf_srf, gate=False)
# 5. Single-stage MLP (no gate, full 14-class, raw 132-d)
clf_smlp = build_clf("mlp"); clf_smlp.fit(Xtr_all, ytr_all)
pipelines["Single-stage MLP"] = cascade_eval(mask(split="test"), None, None, clf_smlp, gate=False)

print("[pipeline] end-to-end 14-class (test split):")
for n, v in pipelines.items():
    print(f"   {n:18s} acc={v['accuracy']:.4f}  macroF1={v['macro_f1']:.4f}  fault13={v['fault13_acc']:.4f}")

# ----------------------------------------------------------------------------
# Figures
# ----------------------------------------------------------------------------
plt.figure(figsize=(5.4, 4.4))
for name, det, color in [("PCA(ours)", det_pca, "C0"), ("AE", det_ae, "C1"),
                         ("SVDD", det_svdd, "C2"), ("iForest", det_if, "C3")]:
    X = feats[mask(split="test")]; y = is_fault[mask(split="test")].astype(int)
    if len(np.unique(y)) < 2:
        continue
    fpr, tpr, _ = roc_curve(y, det.score(X))
    plt.plot(fpr, tpr, color=color, label=f"{name} (AUC={roc_auc_score(y,det.score(X)):.3f})")
plt.plot([0, 1], [0, 1], "k--", lw=0.8)
plt.xlabel("False Positive Rate"); plt.ylabel("True Positive Rate")
plt.title("Stage-1 Anomaly Detection ROC (test)")
plt.legend(fontsize=8); plt.tight_layout()
plt.savefig(os.path.join(FIG, "roc_compare.png"), dpi=130); plt.close()

names = list(pipelines.keys())
accs = [pipelines[n]["accuracy"] for n in names]
mf1s = [pipelines[n]["macro_f1"] for n in names]
x = np.arange(len(names)); w = 0.38
plt.figure(figsize=(7.6, 4.0))
plt.bar(x - w/2, accs, w, label="Accuracy", color="steelblue")
plt.bar(x + w/2, mf1s, w, label="Macro-F1", color="orange")
for i, (a, m) in enumerate(zip(accs, mf1s)):
    plt.text(i - w/2, a + 0.01, f"{a:.3f}", ha="center", fontsize=7)
    plt.text(i + w/2, m + 0.01, f"{m:.3f}", ha="center", fontsize=7)
plt.xticks(x, names, rotation=20, ha="right", fontsize=8)
plt.ylim(0, 1.05); plt.ylabel("Score"); plt.legend()
plt.title("End-to-end 14-class pipeline comparison (test)")
plt.tight_layout()
plt.savefig(os.path.join(FIG, "pipeline_compare.png"), dpi=130); plt.close()
print("[figures] roc_compare.png, pipeline_compare.png saved")

results = {"stage1_detection": stage1, "end2end_pipeline": pipelines,
           "elapsed_sec": round(time.time() - t0, 1)}
with open(os.path.join(RES, "compare_methods.json"), "w", encoding="utf-8") as f:
    json.dump(results, f, ensure_ascii=False, indent=2)
print("DONE -> compare_methods.json")
