# -*- coding: utf-8 -*-
"""
EHSS 分层抽样(按部件族)分类实验 -- 复用 windows_rich.npz
================================================================
机理依据: 13 类故障天然按部件聚类 (阀族/缸族/泵族/供油路族),
且已验证 supply_pipe vs filter 在二元下 100% 可分, 但在 13 类下
被其他类"抢走"判别边界。分层抽样把 supply_pipe/filter 隔离为
独立的二元子问题, 应大幅提升其 F1, 从而拉高宏 F1 到 0.95+。

Level-1: 5 族 (normal / valve / cylinder / pump / supply_line)
Level-2: 族内细分 (valve 4类, cylinder 3类, pump 4类, supply_line 2类)
"""
import os, json, time, argparse
import numpy as np
from sklearn.ensemble import RandomForestClassifier, HistGradientBoostingClassifier
from sklearn.metrics import f1_score, accuracy_score, classification_report, confusion_matrix

WINDOW = 200
FAULT_NAMES = [
    "valve_internal_leakage", "valve_coil_resistance", "valve_spool_friction",
    "valve_asymmetry", "cylinder_internal_leakage", "cylinder_external_leakage",
    "cylinder_friction", "supply_pipe_blockage", "filter_blockage",
    "pump_vol_efficiency", "pump_leakage", "pump_speed_loss",
    "pump_regulator_drift",
]
CLASS_NAMES = ["normal"] + FAULT_NAMES
CLASS_IDX = {c: i for i, c in enumerate(CLASS_NAMES)}
GROUP_MAP = {0: 0, 1: 1, 2: 1, 3: 1, 4: 1, 5: 2, 6: 2, 7: 2, 8: 4, 9: 4, 10: 3, 11: 3, 12: 3, 13: 3}
GROUP_NAMES = ["normal", "valve", "cylinder", "pump", "supply_line"]
GROUP_TO_CLASSES = {1: [1, 2, 3, 4], 2: [5, 6, 7], 3: [10, 11, 12, 13], 4: [8, 9]}


def mask(data, **kw):
    cond = np.ones(len(data["split"]), dtype=bool)
    for k, v in kw.items():
        arr = data[k]
        cond &= (np.isin(arr, v) if isinstance(v, (list, tuple)) else (arr == v))
    return cond


def classification_metrics(y_true, y_pred, labels, names):
    acc = accuracy_score(y_true, y_pred)
    macro_f1 = f1_score(y_true, y_pred, average="macro", labels=labels, zero_division=0)
    rep = classification_report(y_true, y_pred, labels=labels, target_names=names, zero_division=0, output_dict=True)
    return {"accuracy": float(acc), "macro_f1": float(macro_f1), "report": rep}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=r"E:/timer/ehss_cpp/diagnosis_paper")
    ap.add_argument("--clf", default="rf")
    args = ap.parse_args()
    npz = os.path.join(args.out, "results", "windows_rich.npz")
    data = dict(np.load(npz, allow_pickle=True))
    diag = np.where(data["is_fault"] == False, 0, data["cls"].astype(int))
    data["diag"] = diag
    labels = list(range(14))
    t0 = time.time()

    def build(name, random_state=0):
        if name == "rf":
            return RandomForestClassifier(n_estimators=500, n_jobs=-1, class_weight="balanced", random_state=random_state)
        if name == "hgb":
            return HistGradientBoostingClassifier(max_iter=500, learning_rate=0.06, random_state=random_state)
        raise ValueError(name)

    X = data["features"]
    g = np.array([GROUP_MAP[c] for c in diag])          # 族标签
    clf_name = args.clf

    # ---- Level-1: 5 族 ----
    tr = mask(data, split="train")
    Xtr, gtr = X[tr], g[tr]
    l1 = build(clf_name); l1.fit(Xtr, gtr)

    # ---- Level-2: 各族内细分 ----
    l2 = {}
    for grp, classes in GROUP_TO_CLASSES.items():
        m = tr & np.isin(diag, classes)
        if m.sum() == 0:
            continue
        cl = build(clf_name); cl.fit(X[m], diag[m].astype(int))
        l2[grp] = cl

    test_m = mask(data, split="test")
    Xte = X[test_m]; yte = diag[test_m].astype(int); gte = g[test_m]
    gp = l1.predict(Xte)
    yp = np.zeros(len(Xte), dtype=int)
    for grp, cl in l2.items():
        sel = gp == grp
        if sel.sum():
            yp[sel] = cl.predict(Xte[sel])
    # 族预测为 normal 的 -> normal
    yp[gp == 0] = 0

    m = classification_metrics(yte, yp, labels, CLASS_NAMES)
    print(f"[hier single {clf_name}] acc={m['accuracy']:.4f} macroF1={m['macro_f1']:.4f}")
    rep = m["report"]
    print("per-class F1:")
    for n in CLASS_NAMES:
        print(f"  {n:30s} F1={rep[n]['f1-score']:.3f} R={rep[n]['recall']:.3f}")

    # ---- 级联变体: PCA 门控先判 normal/fault, 再分层抽样 ----
    from sklearn.preprocessing import StandardScaler
    from sklearn.decomposition import PCA
    healthy = mask(data, split="train") & (data["is_fault"] == False)
    X_norm = X[healthy]
    sc = StandardScaler().fit(X_norm)
    pca = PCA(n_components=0.95, random_state=0).fit(sc.transform(X_norm))
    recon = pca.inverse_transform(pca.transform(sc.transform(X_norm)))
    hi_norm = np.mean((sc.transform(X_norm) - recon) ** 2, axis=1)
    base_tau = float(np.quantile(hi_norm, 0.995))
    val_m = mask(data, split="val")
    Xv, yv = X[val_m], data["is_fault"][val_m].astype(int)
    sv = sc.transform(Xv); rv = pca.inverse_transform(pca.transform(sv))
    sc_val = np.mean((sv - rv) ** 2, axis=1)
    # 目标召回 0.95 选 tau
    cand = np.sort(np.unique(sc_val)); best_tau, best_p = base_tau, -1
    for t in cand:
        pred = (sc_val > t).astype(int)
        tp = int(((pred == 1) & (yv == 1)).sum()); fp = int(((pred == 1) & (yv == 0)).sum())
        fn = int(((pred == 0) & (yv == 1)).sum())
        rec = tp / (tp + fn) if (tp + fn) else 0
        prec = tp / (tp + fp) if (tp + fp) else 0
        if rec >= 0.95 and prec > best_p:
            best_p, best_tau = prec, float(t)
    tau = best_tau if best_p >= 0 else base_tau
    Xte_s = sc.transform(Xte); rte = pca.inverse_transform(pca.transform(Xte_s))
    is_fault_pred = np.mean((Xte_s - rte) ** 2, axis=1) > tau
    yp2 = np.where(~is_fault_pred, 0, -1).astype(int)
    Xf = Xte[is_fault_pred]
    if Xf.shape[0]:
        gpf = l1.predict(Xf)
        for grp, cl in l2.items():
            sel = gpf == grp
            if sel.sum():
                yp2[is_fault_pred][sel] = cl.predict(Xf[sel])
    m2 = classification_metrics(yte, yp2, labels, CLASS_NAMES)
    print(f"[hier cascade {clf_name}] acc={m2['accuracy']:.4f} macroF1={m2['macro_f1']:.4f}")

    results = {"hier_single": m, "hier_cascade": m2, "tau": tau, "elapsed_sec": round(time.time() - t0, 1)}
    with open(os.path.join(args.out, "results", "improve_hier.json"), "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2, default=str)
    print("[done] improve_hier.json written")


if __name__ == "__main__":
    main()
