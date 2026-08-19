# -*- coding: utf-8 -*-
"""
EHSS 诊断改进实验台 (机理驱动的富特征 + 更强分类器)  -- 向量化版
================================================================
目标: 把 test 划分 14 类宏 F1 从 ~0.88/0.92 提升到 0.95+。

机理驱动的富特征 (针对供油/回油路弱签名故障):
  - 逐通道频带能量 (固定频带) -> 压力/流量脉动频带线索
  - 波峰/波形/脉冲因子 -> 脉动锋利度
  - 全通道互相关 (上三角) -> 通道耦合动态 (流阻改变耦合)
  - 物理派生量: 差压 dP、导纳 proxy、阀驱电流×阀芯、低速段差压、供油压/流统计

分类器: RandomForest (现状) vs HistGradientBoosting。
门控: 级联 PCA 门控, 同时给"精确率优先"更紧阈值变体 (降 normal 误警)。
"""
import os, re, json, glob, time, argparse
import numpy as np
import pandas as pd
from scipy import stats

from sklearn.preprocessing import StandardScaler
from sklearn.decomposition import PCA
from sklearn.ensemble import (RandomForestClassifier, HistGradientBoostingClassifier)
from sklearn.metrics import (confusion_matrix, f1_score, accuracy_score,
                             classification_report)
from sklearn.pipeline import Pipeline

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

WINDOW = 200
STRIDE = 40
DT = 1e-3

FAULT_NAMES = [
    "valve_internal_leakage", "valve_coil_resistance", "valve_spool_friction",
    "valve_asymmetry", "cylinder_internal_leakage", "cylinder_external_leakage",
    "cylinder_friction", "supply_pipe_blockage", "filter_blockage",
    "pump_vol_efficiency", "pump_leakage", "pump_speed_loss",
    "pump_regulator_drift",
]
CLASS_NAMES = ["normal"] + FAULT_NAMES
CLASS_IDX = {c: i for i, c in enumerate(CLASS_NAMES)}

MEAS_COLS = [
    "measurement_position_m", "measurement_velocity_m_s", "measurement_pressure_a_pa",
    "measurement_pressure_b_pa", "measurement_temperature_a_k", "measurement_temperature_b_k",
    "measurement_supply_pressure_pa", "measurement_supply_flow_m3_s",
    "measurement_valve_spool_m", "measurement_valve_current_a", "measurement_pump_speed_rad_s",
]
IDX = {n: i for i, n in enumerate(MEAS_COLS)}
P_SUP = IDX["measurement_supply_pressure_pa"]
F_SUP = IDX["measurement_supply_flow_m3_s"]
PA = IDX["measurement_pressure_a_pa"]
PB = IDX["measurement_pressure_b_pa"]
SPOOL = IDX["measurement_valve_spool_m"]
CUR = IDX["measurement_valve_current_a"]
VEL = IDX["measurement_velocity_m_s"]

ID_RE = re.compile(r'^(?P<name>.+?)_s(?P<sev>\d+)_e_(?P<exp>motion|load_probe|supply_probe)_(?P<split>train|val|test|test_unseen)_r(?P<seed>\d+)$')
NORMAL_RE = re.compile(r'^normal_e_(?P<exp>motion|load_probe|supply_probe)_(?P<split>train|val|test|test_unseen)_r(?P<seed>\d+)$')
DIAG_RE = re.compile(r'^(?P<name>.+?)_(?P<sev>\d+)$')


def parse_scenario_id(sid):
    m = ID_RE.match(sid)
    if m:
        name = "normal" if m.group("name") == "normal" else m.group("name")
        return name, int(m.group("sev")) / 100.0, m.group("exp"), m.group("split")
    m = NORMAL_RE.match(sid)
    if m:
        return "normal", 0.0, m.group("exp"), m.group("split")
    m = DIAG_RE.match(sid)
    if m:
        name = "normal" if m.group("name") == "normal" else m.group("name")
        return name, int(m.group("sev")) / 100.0, "motion", None
    return ("normal" if sid.startswith("normal") else sid), 0.0, "motion", None


# ---------------------------------------------------------------------------
# 向量化富特征 (输入 W3: (nw, W, C) -> (nw, D))
# ---------------------------------------------------------------------------
BAND_EDGES = np.array([0.0, 2.0, 5.0, 10.0, 20.0, 50.0, 125.0, 250.0])
_rfft_freqs = np.fft.rfftfreq(WINDOW, d=DT)
_bidx = np.full(len(_rfft_freqs), -1, dtype=int)
for _k in range(len(BAND_EDGES) - 1):
    _m = (_rfft_freqs >= BAND_EDGES[_k]) & (_rfft_freqs < BAND_EDGES[_k + 1])
    _bidx[_m] = _k
_nB = len(BAND_EDGES) - 1

# 相关矩阵上三角索引
_C = len(MEAS_COLS)
_utri_i, _utri_j = [], []
for _i in range(_C):
    for _j in range(_i + 1, _C):
        _utri_i.append(_i); _utri_j.append(_j)
_utri_i = np.array(_utri_i); _utri_j = np.array(_utri_j)


def extract_rich(W3):
    nw, W, C = W3.shape
    eps = 1e-12
    mean = W3.mean(1, keepdims=True)
    std = W3.std(1, keepdims=True)
    rms = np.sqrt((W3 ** 2).mean(1, keepdims=True))
    t = np.arange(W, dtype=float)
    meant, vart = t.mean(), ((t - t.mean()) ** 2).mean()
    slope = ((W3 - mean) * (t - meant)[None, :, None]).mean(1) / vart          # (nw,C)
    zcr = (np.diff(np.sign(W3 - mean), axis=1) != 0).sum(1)       # (nw,C)
    sk = np.array([stats.skew(W3[..., c], axis=1) for c in range(C)]).T   # (nw,C)
    ku = np.array([stats.kurtosis(W3[..., c], axis=1) for c in range(C)]).T
    xd = W3 - mean
    F = np.fft.rfft(xd, axis=1)
    P = np.abs(F) ** 2
    Pn = P / (P.sum(1, keepdims=True) + eps)
    domf = _rfft_freqs[np.argmax(Pn, axis=1)]                     # (nw,C)
    speccon = Pn.max(1)
    specen = -np.sum(Pn * np.log2(Pn + eps), axis=1)              # (nw,C)
    # 频带能量
    Pn_flat = Pn.reshape(nw * C, -1)
    band = np.zeros((nw * C, _nB))
    for k in range(_nB):
        mm = _bidx == k
        if mm.any():
            band[:, k] = Pn_flat[:, mm].sum(1)
    band = band.reshape(nw, C, _nB).reshape(nw, C * _nB)
    amp = np.abs(W3)
    peak = amp.max(1, keepdims=True)
    mar = amp.mean(1, keepdims=True) + eps
    crest = (peak / (rms + eps)).reshape(nw, C)
    shape = (rms / mar).reshape(nw, C)
    impulse = (peak / mar).reshape(nw, C)

    base = np.concatenate([mean.reshape(nw, C), std.reshape(nw, C), W3.min(1), W3.max(1),
                           rms.reshape(nw, C), slope, zcr, sk, ku, domf, speccon, specen,
                           band, crest, shape, impulse], axis=1)   # (nw, 13C + C*nB)

    # 全通道互相关 (上三角)
    Xc = (W3 - mean) / (std + eps)
    cov = np.einsum('nwi,nwj->nij', Xc, Xc) / W                   # == correlation (Xc 已单位化)
    corr = cov[:, _utri_i, _utri_j]                               # (nw, 55)

    # 物理派生量
    dP = W3[:, :, PA] - W3[:, :, PB]
    flow = W3[:, :, F_SUP]; sp = W3[:, :, P_SUP]
    conductance = flow / (np.abs(sp)[..., None] + eps) if False else flow / (np.abs(sp) + eps)
    valve_drive = W3[:, :, SPOOL] * W3[:, :, CUR]
    vel = np.abs(W3[:, :, VEL])
    low_vel_mask = vel < 1e-3
    dP_lowvel = np.where(low_vel_mask, dP, 0.0)
    cnt = low_vel_mask.sum(1, keepdims=True) + eps
    derived = np.concatenate([
        dP.mean(1, keepdims=True), dP.std(1, keepdims=True),
        (dP.max(1) - dP.min(1))[:, None],
        conductance.mean(1, keepdims=True), conductance.std(1, keepdims=True),
        valve_drive.mean(1, keepdims=True), valve_drive.std(1, keepdims=True),
        (dP_lowvel.sum(1, keepdims=True) / cnt),
        sp.mean(1, keepdims=True), sp.std(1, keepdims=True),
        flow.mean(1, keepdims=True), flow.std(1, keepdims=True),
    ], axis=1)                                                    # (nw, 12)

    return np.concatenate([base, corr, derived], axis=1).astype(np.float32)


def preprocess(root, out_path):
    print(f"[preprocess] scanning {root}")
    files = sorted(glob.glob(os.path.join(root, "*", "timeseries.csv")))
    print(f"[preprocess] found {len(files)} scenarios")
    feats, is_fault, sev, cls, exps, splits, sids = [], [], [], [], [], [], []
    value_re = re.compile(r'^measurement_(?!.*_(valid|updated)$)')
    for fp in files:
        scen_dir = os.path.dirname(fp); sid = os.path.basename(scen_dir)
        meta_path = os.path.join(scen_dir, "metadata.json")
        split = None
        if os.path.exists(meta_path):
            try:
                split = json.load(open(meta_path)).get("split")
            except Exception:
                pass
        name, severity, experiment, split_hint = parse_scenario_id(sid)
        if split is None:
            split = split_hint or "train"
        cls_idx = CLASS_IDX.get(name, CLASS_IDX.get("normal"))
        try:
            df = pd.read_csv(fp, usecols=list(MEAS_COLS) + ["active_fault_count", "max_fault_severity"])
        except Exception:
            df = pd.read_csv(fp)
        val_cols = [c for c in MEAS_COLS if c in df.columns]
        if not val_cols:
            val_cols = sorted([c for c in df.columns if value_re.match(c)])
        data = df[val_cols].to_numpy(dtype=float)
        if "active_fault_count" in df.columns:
            act = df["active_fault_count"].to_numpy(dtype=float)
        else:
            act = np.zeros(len(df))
        if "max_fault_severity" in df.columns:
            sev_col = df["max_fault_severity"].to_numpy(dtype=float)
        else:
            sev_col = np.full(len(df), severity)
        N = data.shape[0]
        if N < WINDOW:
            continue
        starts = range(0, N - WINDOW + 1, STRIDE)
        W3 = np.stack([data[s:s + WINDOW] for s in starts], axis=0)   # (nw,W,C)
        fv = extract_rich(W3)
        feats.append(fv)
        starts_a = np.array(list(starts))
        act_w = np.stack([act[s:s + WINDOW] for s in starts], axis=0)
        sev_w = np.stack([sev_col[s:s + WINDOW] for s in starts], axis=0)
        is_fault.append((act_w.max(1) > 0) if len(starts_a) else np.array([], bool))
        sev.append(sev_w.max(1).astype(float))
        cls.append(np.full(len(starts_a), int(cls_idx)))
        exps.append([experiment] * len(starts_a))
        splits.append([split] * len(starts_a))
        sids.append([sid] * len(starts_a))
    feats = np.concatenate(feats, 0)
    out = {
        "features": feats,
        "is_fault": np.concatenate(is_fault),
        "severity": np.concatenate(sev).astype(np.float32),
        "cls": np.concatenate(cls).astype(np.int16),
        "experiment": np.concatenate(exps).astype(object),
        "split": np.concatenate(splits).astype(object),
        "sid": np.concatenate(sids).astype(object),
        "feature_dim": feats.shape[1],
        "class_names": CLASS_NAMES,
    }
    np.savez_compressed(out_path, **out)
    print(f"[preprocess] saved windows_rich.npz windows={feats.shape[0]} dim={feats.shape[1]}")
    return out_path


# ---------------------------------------------------------------------------
# 检测器 / 分类器 / 工具
# ---------------------------------------------------------------------------
class Stage1Detector:
    def __init__(self, n_components=0.95, tau_quantile=0.995, target_recall=0.95, random_state=0):
        self.n_components = n_components; self.tau_quantile = tau_quantile
        self.target_recall = target_recall; self.random_state = random_state

    def fit(self, X_normal, X_val=None, y_val=None, precision_mode=False):
        self.scaler = StandardScaler().fit(X_normal)
        Xs = self.scaler.transform(X_normal)
        self.model = PCA(n_components=self.n_components, random_state=self.random_state).fit(Xs)
        recon = self.model.inverse_transform(self.model.transform(Xs))
        hi = np.mean((Xs - recon) ** 2, axis=1)
        base_tau = float(np.quantile(hi, self.tau_quantile))
        if X_val is not None and y_val is not None and len(np.unique(y_val)) > 1:
            sc_val = self.score(X_val); cand = np.sort(np.unique(sc_val))
            tgt = 0.90 if precision_mode else self.target_recall
            best_tau, best_other = base_tau, -1.0
            for t in cand:
                pred = (sc_val > t).astype(int)
                tp = int(((pred == 1) & (y_val == 1)).sum())
                fp = int(((pred == 1) & (y_val == 0)).sum())
                fn = int(((pred == 0) & (y_val == 1)).sum())
                rec = tp / (tp + fn) if (tp + fn) else 0.0
                other = tp / (tp + fp) if (tp + fp) else 0.0
                if rec >= tgt and other > best_other:
                    best_other, best_tau = other, float(t)
            if best_other < 0:
                best_tau = base_tau
            self.tau = best_tau
        else:
            self.tau = base_tau
        return self

    def _recon(self, Xs):
        return self.model.inverse_transform(self.model.transform(Xs))

    def score(self, X):
        Xs = self.scaler.transform(X)
        return np.mean((Xs - self._recon(Xs)) ** 2, axis=1)

    def predict(self, X):
        return self.score(X) > self.tau

    def latent(self, X):
        return self.model.transform(self.scaler.transform(X))


def build_classifier(name, random_state=0):
    if name == "rf":
        return RandomForestClassifier(n_estimators=400, n_jobs=-1, random_state=random_state, class_weight="balanced")
    if name == "hgb":
        return HistGradientBoostingClassifier(max_iter=400, learning_rate=0.08, random_state=random_state)
    raise ValueError(name)


def augment(X, det, pca_aug, use_latent=True, use_hi=True):
    parts = [X]
    if use_latent and det is not None:
        parts.append(det.latent(X))
    if use_hi and det is not None:
        parts.append(det.score(X).reshape(-1, 1))
    if pca_aug is not None:
        parts.append(pca_aug.transform(X))
    return np.hstack(parts)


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
    ap.add_argument("--data-root", default=r"E:/timer/ehss_cpp/source/build/results/classification_dataset/scenarios")
    ap.add_argument("--out", default=r"E:/timer/ehss_cpp/diagnosis_paper")
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()
    npz_path = os.path.join(args.out, "results", "windows_rich.npz")
    if args.force or not os.path.exists(npz_path):
        preprocess(args.data_root, npz_path)
    data = dict(np.load(npz_path, allow_pickle=True))
    print(f"[load] windows_rich dim={data['feature_dim']} n={len(data['cls'])}")

    t0 = time.time()
    diag = np.where(data["is_fault"] == False, 0, data["cls"].astype(int))
    data["diag"] = diag
    labels = list(range(14))
    healthy = mask(data, split="train") & (data["is_fault"] == False)
    X_norm = data["features"][healthy]
    val_m = mask(data, split="val")
    X_val = data["features"][val_m]; y_val = data["is_fault"][val_m].astype(int)
    pca_aug = Pipeline([("sc", StandardScaler()), ("pca", PCA(n_components=20, random_state=0))])
    pca_aug.fit(X_norm)

    results = {}
    Xtr = data["features"][mask(data, split="train")]
    ytr = diag[mask(data, split="train")].astype(int)
    test_m = mask(data, split="test")
    Xte = data["features"][test_m]; yte = diag[test_m].astype(int); sev_te = data["severity"][test_m]

    ss = {}
    for clf_name in ["rf", "hgb"]:
        clf = build_classifier(clf_name); clf.fit(Xtr, ytr)
        m = classification_metrics(yte, clf.predict(Xte), labels, CLASS_NAMES)
        ss[f"single_stage_{clf_name}"] = m
        print(f"[single {clf_name}] acc={m['accuracy']:.4f} macroF1={m['macro_f1']:.4f}")
    results["single_stage"] = ss

    det = Stage1Detector(target_recall=0.95).fit(X_norm, X_val, y_val)
    det_p = Stage1Detector(target_recall=0.95).fit(X_norm, X_val, y_val, precision_mode=True)
    train_fault = mask(data, split="train") & (data["is_fault"] == True) & (data["cls"] != 0)

    def end2end(detector, clf_name):
        clf = build_classifier(clf_name)
        clf.fit(augment(data["features"][train_fault], detector, pca_aug), data["cls"][train_fault].astype(int))
        is_f = detector.predict(Xte)
        yp = np.where(is_f, -1, 0).astype(int)
        Xf = Xte[is_f]
        if Xf.shape[0]:
            yp[is_f] = clf.predict(augment(Xf, detector, pca_aug))
        m = classification_metrics(yte, yp, labels, CLASS_NAMES)
        print(f"[cascade {clf_name}] acc={m['accuracy']:.4f} macroF1={m['macro_f1']:.4f}")
        return m

    results["cascade"] = {}
    for clf_name in ["rf", "hgb"]:
        results["cascade"][f"{clf_name}_recall"] = end2end(det, clf_name)
        results["cascade"][f"{clf_name}_precision"] = end2end(det_p, clf_name)

    # 弱类按严重度下钻 + 错分去向 (用单阶段 hgb)
    weak = ["valve_internal_leakage", "supply_pipe_blockage", "filter_blockage", "normal"]
    clf = build_classifier("hgb"); clf.fit(Xtr, ytr); yp = clf.predict(Xte)
    sev_break = {}
    for w in weak:
        wi = CLASS_IDX[w]; idx = np.where(yte == wi)[0]
        bysev = {}
        for s in [0.2, 0.5, 0.8]:
            j = idx[np.isclose(sev_te[idx], s)]
            if len(j):
                f1 = f1_score([wi] * len(j), yp[j], average="macro", labels=[wi], zero_division=0)
                bysev[str(s)] = {"support": int(len(j)), "recall": round(float((yp[j] == wi).mean()), 3), "f1": round(float(f1), 3)}
        conf = {}
        for p in range(14):
            if p == wi:
                continue
            c = int(((yte == wi) & (yp == p)).sum())
            if c > 0:
                conf[CLASS_NAMES[p]] = c
        sev_break[w] = {"by_severity": bysev, "misclassified_to": conf}
    results["weak_severity_breakdown"] = sev_break

    results["elapsed_sec"] = round(time.time() - t0, 1)
    with open(os.path.join(args.out, "results", "improve_results.json"), "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2, default=str)
    print("[done] improve_results.json written")
    for w in weak:
        print(f"\n=== {w} ===\n  by severity: {sev_break[w]['by_severity']}\n  misclassified to: {sev_break[w]['misclassified_to']}")


if __name__ == "__main__":
    main()
