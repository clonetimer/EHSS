# -*- coding: utf-8 -*-
"""
EHSS 多阶段故障诊断方法 —— 数据驱动两阶段 (重构异常检测 + 随机森林分类)
===============================================================================
阶段一 (Anomaly Detection): 仅用健康(正常)数据训练重构模型 (PCA / 自编码器)，
    以重构误差为健康指标 HI，用训练集正常样本分位数设阈值 tau，实现对新故障/
    未知严重度的"新颖性"检测。
阶段二 (Fault Classification): 对被判异常的窗口，构造 [原始统计特征 + PCA 潜变量
    + HI] 的融合特征，用随机森林做 14 类(含 normal)多分类，并做严重度分级。

本脚本完成: 数据预处理(滑窗+特征) -> 阶段一/阶段二实验 -> 泛化性(未见严重度/
跨工况) -> 消融 -> 绘图 -> 汇总 JSON。

依赖: numpy pandas scipy scikit-learn matplotlib (均已在 venv 安装)
"""
import os
import re
import json
import glob
import time
import argparse
from datetime import datetime

import numpy as np
import pandas as pd
from scipy import stats

from sklearn.preprocessing import StandardScaler
from sklearn.decomposition import PCA
from sklearn.neural_network import MLPRegressor, MLPClassifier
from sklearn.ensemble import RandomForestClassifier, IsolationForest
from sklearn.svm import SVC
from sklearn.pipeline import Pipeline
from sklearn.metrics import (roc_auc_score, average_precision_score,
                             precision_recall_curve, roc_curve,
                             confusion_matrix, f1_score, accuracy_score,
                             classification_report)

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

# ----------------------------------------------------------------------------
# 配置
# ----------------------------------------------------------------------------
WINDOW = 200          # 窗口长度(样本) = 0.20 s @ dt=1e-3
STRIDE = 40           # 滑窗步长(样本) = 0.04 s
DT = 1e-3             # 采样周期(s)

# 13 类物理故障 + normal (索引0)。顺序即分类标签。
FAULT_NAMES = [
    "valve_internal_leakage", "valve_coil_resistance", "valve_spool_friction",
    "valve_asymmetry", "cylinder_internal_leakage", "cylinder_external_leakage",
    "cylinder_friction", "supply_pipe_blockage", "filter_blockage",
    "pump_vol_efficiency", "pump_leakage", "pump_speed_loss",
    "pump_regulator_drift",
]
CLASS_NAMES = ["normal"] + FAULT_NAMES          # 14 类
CLASS_IDX = {c: i for i, c in enumerate(CLASS_NAMES)}

# 11 路测量信号列(值, 不含 _valid/_updated), 顺序固定 (realistic_sensor_profile 顺序)
MEAS_COLS = [
    "measurement_position_m", "measurement_velocity_m_s", "measurement_pressure_a_pa",
    "measurement_pressure_b_pa", "measurement_temperature_a_k", "measurement_temperature_b_k",
    "measurement_supply_pressure_pa", "measurement_supply_flow_m3_s",
    "measurement_valve_spool_m", "measurement_valve_current_a", "measurement_pump_speed_rad_s",
]

# 场景 id 解析 (classification 数据集格式)
ID_RE = re.compile(
    r'^(?P<name>.+?)_s(?P<sev>\d+)_e_(?P<exp>motion|load_probe|supply_probe)'
    r'_(?P<split>train|val|test|test_unseen)_r(?P<seed>\d+)$')
NORMAL_RE = re.compile(
    r'^normal_e_(?P<exp>motion|load_probe|supply_probe)'
    r'_(?P<split>train|val|test|test_unseen)_r(?P<seed>\d+)$')
# 诊断数据集(27场景)的宽松回退格式: name_sev 或 normal_000
DIAG_RE = re.compile(r'^(?P<name>.+?)_(?P<sev>\d+)$')


def parse_scenario_id(sid):
    """返回 (name, severity, experiment, split_hint)。name in CLASS_NAMES 或 'normal'。"""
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
    # 完全未知 -> motion/normal
    return ("normal" if sid.startswith("normal") else sid), 0.0, "motion", None


# ----------------------------------------------------------------------------
# 特征提取 (每通道 13 维统计/时频特征)
# ----------------------------------------------------------------------------
def channel_features(x):
    x = np.asarray(x, dtype=float)
    n = len(x)
    if n == 0:
        return np.zeros(13)
    f = []
    f.append(np.mean(x))
    f.append(np.std(x))
    f.append(np.min(x))
    f.append(np.max(x))
    f.append(np.sqrt(np.mean(x ** 2)))            # RMS
    # 线性斜率
    t = np.arange(n, dtype=float)
    if np.std(x) > 1e-12:
        slope = np.polyfit(t, x, 1)[0]
    else:
        slope = 0.0
    f.append(slope)
    # 过零率
    d = np.diff(np.sign(x - np.mean(x)))
    f.append(float(np.sum(d != 0)))
    # 偏度/峰度
    f.append(stats.skew(x) if np.std(x) > 1e-12 else 0.0)
    f.append(stats.kurtosis(x) if np.std(x) > 1e-12 else 0.0)
    # 频谱
    X = np.fft.rfft(x - np.mean(x))
    P = np.abs(X) ** 2
    P = P / (P.sum() + 1e-18)
    freqs = np.fft.rfftfreq(n, d=DT)
    f.append(float(freqs[np.argmax(P)]) if len(P) > 1 else 0.0)   # 主频
    f.append(float(P.max()))                                      # 谱集中度
    sent = float(-np.sum(P * np.log2(P + 1e-18)))                  # 谱熵
    f.append(sent)
    return np.array(f, dtype=float)


def window_features(data_win):
    """data_win: (W, C) -> (C*13,) 特征向量"""
    C = data_win.shape[1]
    return np.concatenate([channel_features(data_win[:, c]) for c in range(C)])


# ----------------------------------------------------------------------------
# 预处理: 读场景 -> 滑窗 -> 特征 -> 存 npz
# ----------------------------------------------------------------------------
def discover_scenarios(root):
    pat = os.path.join(root, "*", "timeseries.csv")
    return sorted(glob.glob(pat))


def preprocess(root, out_path):
    print(f"[preprocess] scanning {root}")
    files = discover_scenarios(root)
    print(f"[preprocess] found {len(files)} scenarios")
    feats, is_fault, sev, cls, exps, splits, sids = [], [], [], [], [], [], []
    value_re = re.compile(r'^measurement_(?!.*_(valid|updated)$)')

    for fp in files:
        scen_dir = os.path.dirname(fp)
        sid = os.path.basename(scen_dir)
        meta_path = os.path.join(scen_dir, "metadata.json")
        split = None
        if os.path.exists(meta_path):
            try:
                meta = json.load(open(meta_path))
                split = meta.get("split")
            except Exception:
                pass
        name, severity, experiment, split_hint = parse_scenario_id(sid)
        if split is None:
            split = split_hint or "train"
        cls_idx = CLASS_IDX.get(name, CLASS_IDX.get("normal"))

        try:
            # 仅读取所需列以降低内存占用
            usecols = list(MEAS_COLS) + ["active_fault_count", "max_fault_severity"]
            df = pd.read_csv(fp, usecols=usecols)
        except Exception as e:
            # 回退: 读全表再用正则挑列
            try:
                df = pd.read_csv(fp)
            except Exception as e2:
                print(f"  skip {sid}: {e2}")
                continue
        val_cols = [c for c in MEAS_COLS if c in df.columns]
        if not val_cols:                     # 极端回退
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
        nc = data.shape[1]
        for s in range(0, N - WINDOW + 1, STRIDE):
            w = data[s:s + WINDOW]
            fv = window_features(w)
            feats.append(fv)
            af = bool(act[s:s + WINDOW].max() > 0)
            is_fault.append(af)
            sev.append(float(sev_col[s:s + WINDOW].max()))
            cls.append(int(cls_idx))
            exps.append(experiment)
            splits.append(split)
            sids.append(sid)

    feats = np.array(feats, dtype=np.float32)
    out = {
        "features": feats,
        "is_fault": np.array(is_fault, dtype=bool),
        "severity": np.array(sev, dtype=np.float32),
        "cls": np.array(cls, dtype=np.int16),
        "experiment": np.array(exps, dtype=object),
        "split": np.array(splits, dtype=object),
        "sid": np.array(sids, dtype=object),
        "n_channels": nc,
        "feature_dim": feats.shape[1],
        "class_names": CLASS_NAMES,
    }
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    np.savez_compressed(out_path, **out)
    print(f"[preprocess] saved -> {out_path}  windows={feats.shape[0]} feat_dim={feats.shape[1]}")
    # 简要统计
    uniq, cnts = np.unique(out["cls"], return_counts=True)
    print("  class distribution:", {CLASS_NAMES[u]: int(c) for u, c in zip(uniq, cnts)})
    return out_path


# ----------------------------------------------------------------------------
# 阶段一: 重构异常检测
# ----------------------------------------------------------------------------
class Stage1Detector:
    def __init__(self, method="pca", n_components=0.95, hidden=(64, 16, 64),
                 tau_quantile=0.995, target_recall=0.95, random_state=0):
        self.method = method
        self.n_components = n_components
        self.hidden = hidden
        self.tau_quantile = tau_quantile
        self.target_recall = target_recall
        self.random_state = random_state

    def fit(self, X_normal, X_val=None, y_val=None):
        self.scaler = StandardScaler().fit(X_normal)
        Xs = self.scaler.transform(X_normal)
        if self.method == "pca":
            self.model = PCA(n_components=self.n_components, random_state=self.random_state)
            self.model.fit(Xs)
            recon = self._recon(Xs)
        elif self.method == "ae":
            self.model = MLPRegressor(hidden_layer_sizes=self.hidden,
                                     activation="relu", solver="adam",
                                     max_iter=400, early_stopping=True,
                                     random_state=self.random_state)
            self.model.fit(Xs, Xs)
            recon = self.model.predict(Xs)
        elif self.method == "iforest":
            self.model = IsolationForest(n_estimators=200, random_state=self.random_state)
            self.model.fit(Xs)
            recon = None
        else:
            raise ValueError(self.method)
        if recon is not None:
            hi = np.mean((Xs - recon) ** 2, axis=1)
            base_tau = float(np.quantile(hi, self.tau_quantile))
        else:
            sc = -self.model.score_samples(Xs)
            base_tau = float(np.quantile(sc, self.tau_quantile))
        # 若有验证集, 以"目标召回率下最大化精确率"原则选取工作阈值 tau
        # (诊断系统应以高召回为优先, 避免漏检故障; 验证集故障占优时 F1-max 会把
        #  阈值推得过高而掩盖弱签名故障, 故改用目标召回准则)
        if X_val is not None and y_val is not None and len(np.unique(y_val)) > 1:
            sc_val = self.score(X_val)
            cand = np.sort(np.unique(sc_val))
            target = self.target_recall
            best_tau, best_prec = base_tau, -1.0
            for t in cand:
                pred = (sc_val > t).astype(int)
                tp = int(((pred == 1) & (y_val == 1)).sum())
                fp = int(((pred == 1) & (y_val == 0)).sum())
                fn = int(((pred == 0) & (y_val == 1)).sum())
                rec = tp / (tp + fn) if (tp + fn) else 0.0
                if rec >= target:
                    prec = tp / (tp + fp) if (tp + fp) else 0.0
                    if prec > best_prec:
                        best_prec, best_tau = prec, float(t)
            # 若无任何阈值能达到目标召回(极端弱签名情形), 退而选最大召回点
            if best_prec < 0:
                best_rec, best_tau2 = -1.0, base_tau
                for t in cand:
                    pred = (sc_val > t).astype(int)
                    tp = int(((pred == 1) & (y_val == 1)).sum())
                    fn = int(((pred == 0) & (y_val == 1)).sum())
                    rec = tp / (tp + fn) if (tp + fn) else 0.0
                    if rec > best_rec:
                        best_rec, best_tau2 = rec, float(t)
                best_tau = best_tau2
            self.tau = best_tau
        else:
            self.tau = base_tau
        return self

    def _recon(self, Xs):
        if self.method == "pca":
            return self.model.inverse_transform(self.model.transform(Xs))
        else:
            return self.model.predict(Xs)

    def score(self, X):
        Xs = self.scaler.transform(X)
        if self.method == "iforest":
            return -self.model.score_samples(Xs)
        recon = self._recon(Xs)
        return np.mean((Xs - recon) ** 2, axis=1)

    def predict(self, X):
        return self.score(X) > self.tau

    def latent(self, X):
        """返回潜变量(用于阶段二特征融合); iforest 返回 HI 单维。"""
        Xs = self.scaler.transform(X)
        if self.method == "pca":
            return self.model.transform(Xs)
        else:
            return self.score(X).reshape(-1, 1)


# ----------------------------------------------------------------------------
# 阶段二: 故障分类 (融合特征 + 随机森林, 含基线)
# ----------------------------------------------------------------------------
def build_classifier(name, random_state=0):
    if name == "rf":
        return RandomForestClassifier(n_estimators=300, n_jobs=-1,
                                      random_state=random_state, class_weight="balanced")
    if name == "svm":
        return Pipeline([("sc", StandardScaler()),
                         ("svm", SVC(kernel="rbf", C=10, gamma="scale",
                                     class_weight="balanced", random_state=random_state))])
    if name == "mlp":
        return MLPClassifier(hidden_layer_sizes=(128, 64), max_iter=400,
                             early_stopping=True, random_state=random_state)
    raise ValueError(name)


def augment_features(X, detector, pca_aug, use_latent=True, use_hi=True):
    parts = [X]
    if use_latent and detector is not None:
        parts.append(detector.latent(X))
    if use_hi and detector is not None:
        parts.append(detector.score(X).reshape(-1, 1))
    if pca_aug is not None:
        parts.append(pca_aug.transform(X))   # pca_aug 为 StandardScaler+PCA 流水线
    return np.hstack(parts)


# ----------------------------------------------------------------------------
# 实验工具
# ----------------------------------------------------------------------------
def mask(data, **kw):
    cond = np.ones(len(data["split"]), dtype=bool)
    for k, v in kw.items():
        arr = data[k]
        if isinstance(v, (list, tuple)):
            cond &= np.isin(arr, v)
        else:
            cond &= (arr == v)
    return cond


def detection_metrics(det, X, y):
    """y: 0/1 (0=正常,1=故障)。返回 ROC-AUC, PR-AUC, 在 tau 下的 P/R/F1。"""
    sc = det.score(X)
    if len(np.unique(y)) < 2:
        return {"roc_auc": float("nan"), "pr_auc": float("nan"),
                "precision": float("nan"), "recall": float("nan"), "f1": float("nan")}
    roc = roc_auc_score(y, sc)
    pr = average_precision_score(y, sc)
    pred = (sc > det.tau).astype(int)
    tp = int(((pred == 1) & (y == 1)).sum())
    fp = int(((pred == 1) & (y == 0)).sum())
    fn = int(((pred == 0) & (y == 1)).sum())
    prec = tp / (tp + fp) if (tp + fp) else 0.0
    rec = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = 2 * prec * rec / (prec + rec) if (prec + rec) else 0.0
    return {"roc_auc": float(roc), "pr_auc": float(pr),
            "precision": float(prec), "recall": float(rec), "f1": float(f1)}


def classification_metrics(y_true, y_pred, labels=None):
    if len(y_true) == 0:
        return {"accuracy": float("nan"), "macro_f1": float("nan"), "report": {}}
    if labels is None:
        labels = list(range(len(CLASS_NAMES)))
    acc = accuracy_score(y_true, y_pred)
    macro_f1 = f1_score(y_true, y_pred, average="macro", labels=labels, zero_division=0)
    return {"accuracy": float(acc), "macro_f1": float(macro_f1),
            "report": classification_report(y_true, y_pred, labels=labels,
                                            target_names=[CLASS_NAMES[l] for l in labels],
                                            zero_division=0, output_dict=True)}


# ----------------------------------------------------------------------------
# 主实验流程
# ----------------------------------------------------------------------------
def run_experiments(data, out_dir):
    results = {}
    t0 = time.time()

    # === 诊断标签消歧 ===
    # 关键: 旧版把"故障场景激活前窗口"标成故障类, 与正常窗口不可区分, 毒化分类。
    # 新标签: diag = 0 表示健康(is_fault==False, 含正常场景与激活前窗口),
    #         1..13 表示激活故障类型。歧义由此消除。
    diag = np.where(data["is_fault"] == False, 0, data["cls"].astype(int))
    data["diag"] = diag

    # === 阶段一: 异常检测 (无监督, 仅用健康窗口训练) ===
    healthy = mask(data, split="train") & (data["is_fault"] == False)
    X_norm_train = data["features"][healthy]
    if X_norm_train.shape[0] == 0:
        X_norm_train = data["features"][mask(data, split="train")]
    if X_norm_train.shape[0] == 0:
        X_norm_train = data["features"]

    val_mask = mask(data, split="val")
    X_val = data["features"][val_mask]
    y_val = data["is_fault"][val_mask].astype(int)

    def det_eval(splits_eval):
        m = mask(data, split=splits_eval)
        X = data["features"][m]
        y = data["is_fault"][m].astype(int)
        out, dets = {}, {}
        for method in ["pca", "ae", "iforest"]:
            det = Stage1Detector(method=method)
            det.fit(X_norm_train, X_val, y_val)
            out[method] = detection_metrics(det, X, y)
            dets[method] = det
        return out, m, dets

    results["stage1_test"], m_test, dets_test = det_eval(["test"])
    results["stage1_unseen"], m_unseen, _ = det_eval(["test_unseen"])
    # 级联耦合的 PCA 检测器(验证集目标召回阈值)
    det = dets_test["pca"]
    print(f"[stage1] test={results['stage1_test']}")
    print(f"[stage1] unseen={results['stage1_unseen']}")

    # 阶段二融合用的 PCA 潜变量提取器(自带 scaler)
    pca_aug = Pipeline([("sc", StandardScaler()),
                        ("pca", PCA(n_components=20, random_state=0))])
    pca_aug.fit(X_norm_train)

    # === 阶段二: 故障类型分类 (仅激活故障窗口训练, 13 类) ===
    def build_stage2(train_fault_mask, use_aug):
        Xtr = data["features"][train_fault_mask]
        ytr = data["cls"][train_fault_mask].astype(int)   # 1..13
        if use_aug:
            Xtr = augment_features(Xtr, det, pca_aug)
        clf = RandomForestClassifier(n_estimators=300, n_jobs=-1,
                                     random_state=0, class_weight="balanced")
        clf.fit(Xtr, ytr)
        return clf

    def end2end(test_mask, clf, use_aug):
        """阶段一级联阶段二: 阶段一判健康/故障, 故障窗送阶段二细分。
        返回 (ytrue14, ypred14, fault13_acc)。"""
        m = test_mask
        X = data["features"][m]
        ytrue = diag[m].astype(int)
        if X.shape[0] == 0:
            return ytrue, ytrue, float("nan")
        is_fault_pred = det.predict(X)
        ypred = np.where(is_fault_pred, -1, 0).astype(int)
        Xf = X[is_fault_pred]
        if Xf.shape[0] > 0:
            Xf_a = augment_features(Xf, det, pca_aug) if use_aug else Xf
            ypred[is_fault_pred] = clf.predict(Xf_a)
        # 故障类型精度: 在真实激活故障窗口上
        fm = data["is_fault"][m] == True
        fault13_acc = float((ypred[fm] == ytrue[fm]).mean()) if fm.sum() else float("nan")
        return ytrue, ypred, fault13_acc

    train_fault = mask(data, split="train") & (data["is_fault"] == True) & (data["cls"] != 0)
    clf_prop = build_stage2(train_fault, use_aug=True)
    clf_base = build_stage2(train_fault, use_aug=False)

    test_mask = mask(data, split="test")
    ytrue_test = diag[test_mask].astype(int)
    yte_prop, yp_prop, f13_prop = end2end(test_mask, clf_prop, True)
    _, yp_base, f13_base = end2end(test_mask, clf_base, False)

    # 单阶段基线: 14 类 RF 直接在 diag 标签上(含健康), 无阶段一
    Xtr_all = data["features"][mask(data, split="train")]
    ytr_all = diag[mask(data, split="train")].astype(int)
    clf_ss = RandomForestClassifier(n_estimators=300, n_jobs=-1,
                                    random_state=0, class_weight="balanced")
    clf_ss.fit(Xtr_all, ytr_all)
    yte_ss = clf_ss.predict(data["features"][test_mask])
    ss_fault13 = float((yte_ss[data["is_fault"][test_mask]]
                        == ytrue_test[data["is_fault"][test_mask]]).mean())

    results["stage2"] = {
        "proposed_cascade": classification_metrics(ytrue_test, yp_prop, labels=list(range(14))),
        "proposed_fault13_acc": f13_prop,
        "baseline_noaug_cascade": classification_metrics(ytrue_test, yp_base, labels=list(range(14))),
        "baseline_noaug_fault13_acc": f13_base,
        "single_stage_baseline": classification_metrics(ytrue_test, yte_ss, labels=list(range(14))),
        "single_stage_fault13_acc": ss_fault13,
    }
    print(f"[stage2] proposed_cascade acc={results['stage2']['proposed_cascade']['accuracy']:.4f} "
          f"macroF1={results['stage2']['proposed_cascade']['macro_f1']:.4f} fault13={f13_prop:.4f}")
    print(f"[stage2] single_stage acc={results['stage2']['single_stage_baseline']['accuracy']:.4f} "
          f"macroF1={results['stage2']['single_stage_baseline']['macro_f1']:.4f} fault13={ss_fault13:.4f}")

    cm = confusion_matrix(ytrue_test, yp_prop, labels=list(range(14)))
    np.save(os.path.join(out_dir, "confusion_matrix_test.npy"), cm)

    # === 泛化: 未见严重度 (阶段二训练用 seen 严重度故障) ===
    seen_sev = np.isin(data["severity"], [0.2, 0.5, 0.8])
    train_seen_fault = (mask(data, split="train") & (data["is_fault"] == True)
                        & (data["cls"] != 0) & seen_sev)
    clf_unseen = build_stage2(train_seen_fault, use_aug=True)
    yt_u, yp_u, _ = end2end(mask(data, split="test_unseen"), clf_unseen, True)
    mf_u = data["is_fault"][mask(data, split="test_unseen")] == True
    results["generalization_unseen_severity"] = classification_metrics(
        yt_u, yp_u, labels=list(range(14)))
    results["generalization_unseen_severity_fault13_acc"] = float(
        (yp_u[mf_u] == yt_u[mf_u]).mean()) if mf_u.sum() else float("nan")
    print(f"[gen] unseen_severity acc={results['generalization_unseen_severity']['accuracy']:.4f}")

    # === 泛化: 跨工况 (motion 训练, load_probe / supply_probe 测试) ===
    tr_motion_fault = (mask(data, split="train", experiment="motion")
                       & (data["is_fault"] == True) & (data["cls"] != 0))
    clf_motion = build_stage2(tr_motion_fault, use_aug=True)
    yt_l, yp_l, _ = end2end(mask(data, split="test", experiment="load_probe"), clf_motion, True)
    yt_s, yp_s, _ = end2end(mask(data, split="test", experiment="supply_probe"), clf_motion, True)
    results["generalization_cross_condition"] = {
        "train_motion_test_load_probe": classification_metrics(yt_l, yp_l, labels=list(range(14))),
        "train_motion_test_supply_probe": classification_metrics(yt_s, yp_s, labels=list(range(14))),
    }
    print(f"[gen] cross_condition computed")

    # === 泛化: 未见故障类型 (留出一类, 验证阶段一无监督新颖性检测) ===
    HELD = 13  # pump_regulator_drift
    train_known = (mask(data, split="train") & (data["is_fault"] == True)
                   & (data["cls"] != 0) & (data["cls"] != HELD))
    clf_known = build_stage2(train_known, use_aug=True)
    held_test = mask(data, split="test") & (data["cls"] == HELD)
    if held_test.sum() > 0:
        Xh = data["features"][held_test]
        stage1_rate = float(det.predict(Xh).mean())
        yp_held = clf_known.predict(augment_features(Xh, det, pca_aug))
        dist = {int(k): int((yp_held == k).sum()) for k in np.unique(yp_held)}
        results["novelty_unseen_type"] = {
            "held_type": CLASS_NAMES[HELD],
            "stage1_detection_rate": stage1_rate,
            "stage2_predicted_distribution_counts": dist,
        }
        print(f"[novelty] held={CLASS_NAMES[HELD]} stage1_rate={stage1_rate:.4f}")

    # === 严重度分级 (3 桶: 低<0.35, 中 0.35-0.65, 高>0.65) 仅激活故障窗口 ===
    def sev_bucket(s):
        return 0 if s < 0.35 else (1 if s <= 0.65 else 2)
    fault_test = mask(data, split="test") & (data["is_fault"] == True)
    Xf = data["features"][fault_test]
    yf = np.array([sev_bucket(s) for s in data["severity"][fault_test]])
    trf = mask(data, split="train") & (data["is_fault"] == True)
    clf_sev = RandomForestClassifier(n_estimators=300, n_jobs=-1, random_state=0)
    clf_sev.fit(augment_features(data["features"][trf], det, pca_aug),
                np.array([sev_bucket(s) for s in data["severity"][trf]]))
    yp_sev = clf_sev.predict(augment_features(Xf, det, pca_aug))
    results["severity_grading"] = classification_metrics(yf, yp_sev, labels=[0, 1, 2])
    print(f"[severity] {results['severity_grading']}")

    results["elapsed_sec"] = round(time.time() - t0, 1)

    return results, {"det": det, "pca_aug": pca_aug, "cm": cm,
                     "pair_test": (ytrue_test, yp_prop), "m_test": test_mask,
                     "X_norm_train": X_norm_train, "X_val": X_val, "y_val": y_val}


# ----------------------------------------------------------------------------
# 绘图
# ----------------------------------------------------------------------------
def make_figures(data, ctx, out_dir):
    det = ctx["det"]
    os.makedirs(out_dir, exist_ok=True)

    # 图1: 阶段一 ROC (test & unseen), 三种方法
    for tag, mkey, fname, title in [
        ("test", "test", "roc_test.png", "Stage-1 Anomaly Detection ROC (test)"),
        ("unseen", "unseen", "roc_unseen.png", "Stage-1 Anomaly Detection ROC (test_unseen, unseen severity)"),
    ]:
        m = ctx["m_test"] if tag == "test" else mask(data, split=["test_unseen"])
        X = data["features"][m]
        y = data["is_fault"][m].astype(int)
        plt.figure(figsize=(5.2, 4.2))
        for method, color in [("pca", "C0"), ("ae", "C1"), ("iforest", "C2")]:
            d2 = Stage1Detector(method=method)
            # 重新训练以绘图(快速), 并用验证集选 tau, 与报告指标一致
            d2.fit(ctx["X_norm_train"], ctx["X_val"], ctx["y_val"])
            sc = d2.score(X)
            if len(np.unique(y)) > 1:
                fpr, tpr, _ = roc_curve(y, sc)
                auc = roc_auc_score(y, sc)
                plt.plot(fpr, tpr, color=color, label=f"{method} (AUC={auc:.3f})")
        plt.plot([0, 1], [0, 1], "k--", lw=0.8)
        plt.xlabel("False Positive Rate"); plt.ylabel("True Positive Rate")
        plt.title(title); plt.legend(fontsize=8); plt.tight_layout()
        plt.savefig(os.path.join(out_dir, fname), dpi=130); plt.close()

    # 图2: 混淆矩阵 (提出方法, test)
    cm = ctx["cm"]
    plt.figure(figsize=(7.2, 6.2))
    im = plt.imshow(cm, cmap="Blues")
    plt.colorbar(im, fraction=0.046)
    plt.xticks(range(14), CLASS_NAMES, rotation=90, fontsize=7)
    plt.yticks(range(14), CLASS_NAMES, fontsize=7)
    plt.xlabel("Predicted"); plt.ylabel("True"); plt.title("Stage-2 Confusion Matrix (proposed, test)")
    th = cm.max() / 2.
    for i in range(14):
        for j in range(14):
            plt.text(j, i, cm[i, j], ha="center", va="center",
                     color="white" if cm[i, j] > th else "black", fontsize=6)
    plt.tight_layout()
    plt.savefig(os.path.join(out_dir, "confusion_matrix_test.png"), dpi=130); plt.close()

    # 图3: 各类 F1 (提出方法, test)
    yte, yp = ctx["pair_test"]
    rep = classification_report(yte, yp, labels=list(range(14)),
                                target_names=CLASS_NAMES, zero_division=0, output_dict=True)
    f1s = [rep[c]["f1-score"] for c in CLASS_NAMES]
    plt.figure(figsize=(7.5, 3.6))
    plt.bar(range(14), f1s, color="steelblue")
    plt.xticks(range(14), CLASS_NAMES, rotation=90, fontsize=7)
    plt.ylabel("F1-score"); plt.ylim(0, 1.05)
    plt.title("Stage-2 Per-class F1 (proposed, test)")
    plt.tight_layout()
    plt.savefig(os.path.join(out_dir, "per_class_f1.png"), dpi=130); plt.close()

    print(f"[figures] saved to {out_dir}")


# ----------------------------------------------------------------------------
# 入口
# ----------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-root",
                    default=r"E:/timer/ehss_cpp/source/build/results/classification_dataset/scenarios")
    ap.add_argument("--out", default=r"E:/timer/ehss_cpp/diagnosis_paper")
    ap.add_argument("--skip-preprocess", action="store_true")
    args = ap.parse_args()

    code_dir = os.path.dirname(os.path.abspath(__file__))
    npz_path = os.path.join(args.out, "results", "windows.npz")
    fig_dir = os.path.join(args.out, "figures")
    res_dir = os.path.join(args.out, "results")
    os.makedirs(fig_dir, exist_ok=True)
    os.makedirs(res_dir, exist_ok=True)

    if not args.skip_preprocess or not os.path.exists(npz_path):
        preprocess(args.data_root, npz_path)

    print("[load] windows.npz")
    data = dict(np.load(npz_path, allow_pickle=True))
    print(f"  windows={len(data['cls'])} feat_dim={data['feature_dim']}")

    results, ctx = run_experiments(data, res_dir)
    with open(os.path.join(res_dir, "experiment_results.json"), "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2, default=str)
    print(f"[results] written experiment_results.json")

    make_figures(data, ctx, fig_dir)
    # 泛化柱状图需要 results, 重新载入
    results2 = json.load(open(os.path.join(res_dir, "experiment_results.json"), encoding="utf-8"))
    plot_generalization(results2, fig_dir)

    print("DONE")


def plot_generalization(results, fig_dir):
    s2 = results.get("stage2", {})
    prop = s2.get("proposed_cascade", {}).get("accuracy", float("nan"))
    un = results.get("generalization_unseen_severity", {}).get("accuracy", float("nan"))
    cc = results.get("generalization_cross_condition", {})
    gl = cc.get("train_motion_test_load_probe", {}).get("accuracy", float("nan"))
    gs = cc.get("train_motion_test_supply_probe", {}).get("accuracy", float("nan"))
    labels = ["Seen\n(test)", "Unseen\nseverity", "Cross\nload_probe", "Cross\nsupply_probe"]
    vals = [prop, un, gl, gs]
    plt.figure(figsize=(6.2, 4.0))
    bars = plt.bar(labels, vals, color=["seagreen", "orange", "steelblue", "purple"])
    for b, v in zip(bars, vals):
        plt.text(b.get_x() + b.get_width() / 2, v + 0.01, f"{v:.3f}",
                 ha="center", fontsize=9)
    plt.ylim(0, 1.05); plt.ylabel("Classification Accuracy")
    plt.title("Generalization: proposed method across test regimes")
    plt.tight_layout()
    plt.savefig(os.path.join(fig_dir, "generalization.png"), dpi=130); plt.close()
    print("[figures] generalization.png saved")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        import traceback as _tb
        _log = os.path.join(os.path.dirname(os.path.abspath(__file__)), "err.log")
        with open(_log, "w") as _f:
            _tb.print_exc(file=_f)
        raise
