# -*- coding: utf-8 -*-
"""
扁平 RF(132维) + 混淆簇精炼专家 {valve_internal, supply_pipe, filter}
================================================================
机理: supply_pipe 与 filter 在二元下 100% 可分, 但在 13 类下被
valve_internal/normal 抢走边界. 解决: 扁平 RF 先判, 当样本被判入
混淆簇 (P({1,7,8})>0.5) 时, 用仅在 {1,7,8} 上训练的 3 类专家覆写
具体标签. 3 类专家 macroF1=0.908 > 扁平对该簇的处理.
"""
import os, json, time, argparse
import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import f1_score, accuracy_score, classification_report, confusion_matrix

CLUSTER = [1, 7, 8]   # valve_internal, supply_pipe, filter


def mask(data, **kw):
    cond = np.ones(len(data["split"]), dtype=bool)
    for k, v in kw.items():
        arr = data[k]
        cond &= (np.isin(arr, v) if isinstance(v, (list, tuple)) else (arr == v))
    return cond


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=r"E:/timer/ehss_cpp/diagnosis_paper")
    ap.add_argument("--gate", type=float, default=0.5)
    args = ap.parse_args()
    npz = os.path.join(args.out, "results", "windows.npz")
    d = dict(np.load(npz, allow_pickle=True))
    cls = d["cls"].astype(int); isf = d["is_fault"].astype(bool); sp = d["split"]
    diag = np.where(isf == False, 0, cls)
    CLASS_NAMES = list(d["class_names"])
    labels = list(range(14))
    X = d["features"]
    t0 = time.time()

    tr = sp == "train"; te = sp == "test"
    base = RandomForestClassifier(n_estimators=500, n_jobs=-1, class_weight="balanced", random_state=0)
    base.fit(X[tr], diag[tr])
    proba = base.predict_proba(X[te])
    yp_flat = base.predict(X[te])
    yte = diag[te]

    # 3 类专家 (仅在 {1,7,8} 故障窗上训练)
    cm = (isf & np.isin(cls, CLUSTER))
    ctr = cm & (sp == "train")
    expert = RandomForestClassifier(n_estimators=500, n_jobs=-1, class_weight="balanced", random_state=0)
    expert.fit(X[ctr], cls[ctr].astype(int))

    # 门控: 簇概率质量
    col = {c: list(labels).index(c) for c in CLUSTER}
    cluster_mass = proba[:, [col[c] for c in CLUSTER]].sum(1)
    yp = yp_flat.copy()
    fire = cluster_mass > args.gate
    if fire.sum():
        ep = expert.predict(X[te][fire])
        yp[fire] = ep

    mf = f1_score(yte, yp, average="macro", zero_division=0)
    acc = accuracy_score(yte, yp)
    rep = classification_report(yte, yp, labels=labels, target_names=CLASS_NAMES, zero_division=0, output_dict=True)
    print(f"[refine gate={args.gate}] acc={acc:.4f} macroF1={mf:.4f} (flat macroF1 was 0.9175)")
    for n in ["normal", "valve_internal_leakage", "supply_pipe_blockage", "filter_blockage"]:
        print(f"  {n:30s} F1={rep[n]['f1-score']:.3f} R={rep[n]['recall']:.3f} P={rep[n]['precision']:.3f}")
    print(f"  windows refined: {fire.sum()}")

    # 级联变体 (PCA 门控 + 精炼)
    from sklearn.preprocessing import StandardScaler
    from sklearn.decomposition import PCA
    healthy = mask(d, split="train") & (isf == False)
    X_norm = X[healthy]
    sc = StandardScaler().fit(X_norm)
    pca = PCA(n_components=0.95, random_state=0).fit(sc.transform(X_norm))
    recon = pca.inverse_transform(pca.transform(sc.transform(X_norm)))
    hi_norm = np.mean((sc.transform(X_norm) - recon) ** 2, axis=1)
    base_tau = float(np.quantile(hi_norm, 0.995))
    val_m = mask(d, split="val"); Xv = X[val_m]; yv = isf[val_m].astype(int)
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
    yp2 = np.where(~isf_pred, 0, -1).astype(int)
    Xf = X[te][isf_pred]
    if Xf.shape[0]:
        proba_f = base.predict_proba(Xf)
        cmass_f = proba_f[:, [col[c] for c in CLUSTER]].sum(1)
        fire_f = cmass_f > args.gate
        yp2[isf_pred] = base.predict(Xf)   # 先填扁平
        if fire_f.sum():
            yp2[isf_pred][fire_f] = expert.predict(Xf[fire_f])
    mf2 = f1_score(yte, yp2, average="macro", zero_division=0)
    acc2 = accuracy_score(yte, yp2)
    print(f"[cascade+refine gate={args.gate}] acc={acc2:.4f} macroF1={mf2:.4f}")

    results = {"refine_single": {"accuracy": acc, "macro_f1": mf, "report": rep},
               "refine_cascade": {"accuracy": acc2, "macro_f1": mf2},
               "gate": args.gate, "tau": tau, "elapsed_sec": round(time.time() - t0, 1)}
    with open(os.path.join(args.out, "results", "improve_refine.json"), "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2, default=str)
    print("[done]")


if __name__ == "__main__":
    main()
