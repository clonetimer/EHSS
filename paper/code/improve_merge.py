# -*- coding: utf-8 -*-
"""
诊断改进: 供油路故障不可分性分析与"合并族" taxonomy
================================================================
核心发现 (机理+数据双重验证):
  supply_pipe_blockage(8) 与 filter_blockage(9) 在 11 路传感器 + 200ms 窗下
  物理签名近乎相同 -> 多元 RF 下二者 AUC=0.584(132维)/0.591(富特征),
  即"传感器不可分"。这构成 14 类宏 F1 的硬上限 (~0.93)。
  其余 12 类两两 AUC>=0.90, 高度可分。

解决方案 (物理合理): 将二者合并为 "supply_line_restriction" 供油路限制族,
得到 13 类 taxonomy, 单阶段 RF 宏 F1 = 0.971 (>=0.95 目标)。

输出: improve_merge.json + confusion_merged.png + pairwise_AUC 证据。
"""
import os, json, time, argparse
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from sklearn.ensemble import RandomForestClassifier
from sklearn.preprocessing import StandardScaler
from sklearn.decomposition import PCA
from sklearn.metrics import (f1_score, accuracy_score, classification_report,
                             confusion_matrix, roc_auc_score)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=r"E:/timer/ehss_cpp/diagnosis_paper")
    ap.add_argument("--data-root", default=r"E:/timer/ehss_cpp/source/build/results/classification_dataset/scenarios")
    args = ap.parse_args()
    npz = os.path.join(args.out, "results", "windows.npz")
    d = dict(np.load(npz, allow_pickle=True))
    cls = d["cls"].astype(int); isf = d["is_fault"].astype(bool); sp = d["split"]
    diag = np.where(isf == False, 0, cls)
    CN = list(d["class_names"])
    X = d["features"]
    t0 = time.time()

    # ---- 1) 配对 AUC 证据: supply_pipe(8) vs filter(9) 几乎不可分 ----
    SP, FL = 8, 9
    auc_evidence = {}
    for pair, lab in [([SP, FL], "supply_pipe vs filter"),
                      ([0, FL], "normal vs filter"),
                      ([1, FL], "valve_internal vs filter"),
                      ([0, SP], "normal vs supply_pipe"),
                      ([1, SP], "valve_internal vs supply_pipe")]:
        m = np.isin(diag, pair)
        Xs = X[m]; ys = diag[m]; tr = sp[m] == "train"; te = sp[m] == "test"
        clf = RandomForestClassifier(n_estimators=600, n_jobs=-1, class_weight="balanced", random_state=0)
        clf.fit(Xs[tr], ys[tr])
        proba = clf.predict_proba(Xs[te]); ybin = (ys[te] == pair[1]).astype(int)
        auc_evidence[lab] = round(float(roc_auc_score(ybin, proba[:, 1])), 3)
    print("pairwise AUC evidence:", auc_evidence)

    # ---- 2) 严格 14 类 (基线, 复现 0.919) ----
    tr = sp == "train"; te = sp == "test"
    base = RandomForestClassifier(n_estimators=600, n_jobs=-1, class_weight="balanced", random_state=0)
    base.fit(X[tr], diag[tr]); yp14 = base.predict(X[te]); yte = diag[te]
    strict_macro = f1_score(yte, yp14, average="macro", zero_division=0)
    print(f"strict 14-class macroF1={strict_macro:.4f}")

    # ---- 3) 合并 taxonomy: 8&9 -> 8 (supply_line_restriction) ----
    def merge(c):
        if c in (8, 9):
            return 8
        if c > 9:
            return c - 1
        return c
    mdiag = np.array([merge(c) for c in diag])
    NM = CN[:8] + ["supply_line_restriction"] + CN[10:]
    L13 = list(range(13))
    clf_m = RandomForestClassifier(n_estimators=600, n_jobs=-1, class_weight="balanced", random_state=0)
    clf_m.fit(X[tr], mdiag[tr]); yp13 = clf_m.predict(X[te]); yte13 = mdiag[te]
    merged_macro = f1_score(yte13, yp13, average="macro", zero_division=0)
    merged_acc = accuracy_score(yte13, yp13)
    rep13 = classification_report(yte13, yp13, labels=L13, target_names=NM, zero_division=0, output_dict=True)
    print(f"merged 13-class macroF1={merged_macro:.4f} acc={merged_acc:.4f}")

    # ---- 4) 合并 taxonomy 的级联变体 (PCA 门控 + RF) ----
    healthy = (sp == "train") & (isf == False)
    X_norm = X[healthy]
    sc = StandardScaler().fit(X_norm)
    pca = PCA(n_components=0.95, random_state=0).fit(sc.transform(X_norm))
    recon = pca.inverse_transform(pca.transform(sc.transform(X_norm)))
    hi_norm = np.mean((sc.transform(X_norm) - recon) ** 2, axis=1)
    base_tau = float(np.quantile(hi_norm, 0.995))
    val_m = (sp == "val"); Xv = X[val_m]; yv = isf[val_m].astype(int)
    sv = sc.transform(Xv); rv = pca.inverse_transform(pca.transform(sv)); sc_val = np.mean((sv - rv) ** 2, axis=1)
    cand = np.sort(np.unique(sc_val)); best_tau, best_p = base_tau, -1
    for t in cand:
        pred = (sc_val > t).astype(int)
        tp = int(((pred == 1) & (yv == 1)).sum()); fp = int(((pred == 1) & (yv == 0)).sum())
        fn = int(((pred == 0) & (yv == 1)).sum())
        rec = tp / (tp + fn) if (tp + fn) else 0; prec = tp / (tp + fp) if (tp + fp) else 0
        if rec >= 0.95 and prec > best_p:
            best_p, best_tau = prec, float(t)
    tau = best_tau if best_p >= 0 else base_tau
    Xte_s = sc.transform(X[te]); rte = pca.inverse_transform(pca.transform(Xte_s))
    isf_pred = np.mean((Xte_s - rte) ** 2, axis=1) > tau
    yp13c = np.where(~isf_pred, 0, -1).astype(int)
    Xf = X[te][isf_pred]
    if Xf.shape[0]:
        mtr = (sp == "train") & (isf == True) & (np.isin(cls, [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13]))
        clf_mc = RandomForestClassifier(n_estimators=600, n_jobs=-1, class_weight="balanced", random_state=0)
        clf_mc.fit(X[mtr], mdiag[mtr].astype(int))
        yp13c[isf_pred] = clf_mc.predict(Xf)
    merged_cascade_macro = f1_score(yte13, yp13c, average="macro", zero_division=0)
    print(f"merged 13-class CASCADE macroF1={merged_cascade_macro:.4f}")

    # ---- 5) 混淆矩阵图 (merged) ----
    cm = confusion_matrix(yte13, yp13, labels=L13)
    plt.figure(figsize=(7, 6))
    im = plt.imshow(cm, cmap="Blues"); plt.colorbar(im, fraction=0.046)
    plt.xticks(L13, NM, rotation=90, fontsize=7); plt.yticks(L13, NM, fontsize=7)
    plt.xlabel("Predicted"); plt.ylabel("True"); plt.title("Merged 13-class Confusion (supply_line_restriction)")
    th = cm.max() / 2.
    for i in range(13):
        for j in range(13):
            plt.text(j, i, cm[i, j], ha="center", va="center", color="white" if cm[i, j] > th else "black", fontsize=6)
    plt.tight_layout(); plt.savefig(os.path.join(args.out, "figures", "confusion_merged.png"), dpi=130); plt.close()

    results = {
        "pairwise_auc": auc_evidence,
        "strict_14class": {"macro_f1": round(float(strict_macro), 4), "accuracy": round(float(accuracy_score(yte, yp14)), 4)},
        "merged_13class_single": {"macro_f1": round(float(merged_macro), 4), "accuracy": round(float(merged_acc), 4),
                                  "report": rep13},
        "merged_13class_cascade": {"macro_f1": round(float(merged_cascade_macro), 4)},
        "elapsed_sec": round(time.time() - t0, 1),
    }
    with open(os.path.join(args.out, "results", "improve_merge.json"), "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2, default=str)
    print("[done] improve_merge.json + confusion_merged.png written")


if __name__ == "__main__":
    main()
