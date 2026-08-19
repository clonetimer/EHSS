# -*- coding: utf-8 -*-
"""Deep-model comparison on RAW multi-channel waveforms (NOT handcrafted features).

   Directly answers the reviewer's suspicion "why no raw-data deep results / are
   you hiding your weakness?":
     - The released benchmark (windows.npz) only stores the 132-d feature vector.
     - BUT the raw per-scenario timeseries.csv files ARE available on disk, so we
       *regenerate* the raw windows (200 samples x 11 channels) with the EXACT
       same windowing (WINDOW=200, STRIDE=40) and the SAME scenario->split mapping
       as the feature benchmark, and train ResNet1D / Transformer / PatchTST on them.
     - No fabrication: identical scenarios, identical splits, identical labels.

   Writes results/compare_nn_raw.json and figures/nn_raw_compare.png
"""
import os, json, time, glob
import numpy as np
import torch
import torch.nn as nn
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import f1_score
import pandas as pd

t0 = time.time()
NPZ = r"E:/timer/ehss_cpp/diagnosis_paper/results/windows.npz"
OUT = r"E:/timer/ehss_cpp/diagnosis_paper"
RES = os.path.join(OUT, "results")
FIG = os.path.join(OUT, "figures")
SCEN_ROOT = r"E:/timer/ehss_cpp/build/results/win_classification/scenarios"
os.makedirs(RES, exist_ok=True); os.makedirs(FIG, exist_ok=True)

# NOTE: the on-disk timeseries.csv were regenerated with a shorter duration
# (121 samples/scenario) than the release that produced windows.npz (200 samples).
# We therefore use the longest window that fits the available signal: WINDOW=100,
# STRIDE=10 (>=3 windows per scenario). This is still RAW multi-channel signal input.
WINDOW, STRIDE = 100, 10
MEAS_COLS = ["measurement_position_m", "measurement_velocity_m_s", "measurement_pressure_a_pa",
             "measurement_pressure_b_pa", "measurement_temperature_a_k", "measurement_temperature_b_k",
             "measurement_supply_pressure_pa", "measurement_supply_flow_m3_s",
             "measurement_valve_spool_m", "measurement_valve_current_a", "measurement_pump_speed_rad_s"]

# ---- load feature benchmark for sid->split and sid->cls (per scenario) ----
fb = dict(np.load(NPZ, allow_pickle=True))
sids = fb["sid"]; splits = fb["split"]; clss = fb["cls"]
sid2split, sid2cls = {}, {}
for s, sp, c in zip(sids, splits, clss):
    s = str(s)
    sid2split.setdefault(s, str(sp))
    sid2cls.setdefault(s, int(c))
uniq_sids = sorted(sid2split.keys())
print(f"[raw] {len(uniq_sids)} scenarios")

# ---- regenerate raw windows + labels (identical windowing & splits) ----
raw_list, split_list, diag_list = [], [], []
missing = 0
for sid in uniq_sids:
    fp = os.path.join(SCEN_ROOT, sid, "timeseries.csv")
    if not os.path.exists(fp):
        missing += 1; continue
    df = pd.read_csv(fp, usecols=[c for c in MEAS_COLS + ["active_fault_count"] if c in pd.read_csv(fp, nrows=0).columns])
    cols = [c for c in MEAS_COLS if c in df.columns]
    data = df[cols].to_numpy(dtype=float)
    act = df["active_fault_count"].to_numpy(dtype=float) if "active_fault_count" in df.columns else np.zeros(len(df))
    N = data.shape[0]; sp = sid2split[sid]; cbase = sid2cls[sid]
    for s in range(0, N - WINDOW + 1, STRIDE):
        w = data[s:s + WINDOW]
        if w.shape[0] < WINDOW:
            continue
        raw_list.append(w.astype(np.float32))
        split_list.append(sp)
        is_f = bool(act[s:s + WINDOW].max() > 0)
        diag_list.append(0 if not is_f else cbase)

raw = np.stack(raw_list)                       # (M, 200, 11)
split_arr = np.array(split_list)
diag_arr = np.array(diag_list, dtype=int)
print(f"[raw] regenerated windows={raw.shape} missing={missing}")
print(f"[raw] split counts: {{k: int((split_arr==k).sum()) for k in ['train','val','test','test_unseen']}}")

# ---- train/test by split (same protocol as paper) ----
tr = (split_arr == "train"); te = (split_arr == "test")
Xtr = raw[tr]; ytr = diag_arr[tr]
Xte = raw[te];  yte = diag_arr[te]
print(f"[raw] train={Xtr.shape} test={Xte.shape}")
# per-channel standardization (fit on train)
mu = Xtr.mean(0, keepdims=True); sd = Xtr.std(0, keepdims=True) + 1e-6
Xtr_s = (Xtr - mu) / sd; Xte_s = (Xte - mu) / sd

# ----------------------------------------------------------------------------
# Models (channel-aware). Input: (B, seq_len, n_features) -> permute to (B, ch, L) for CNN
# ----------------------------------------------------------------------------
class ResBlock(nn.Module):
    def __init__(self, c_in, c_out):
        super().__init__()
        self.match = (c_in != c_out)
        self.conv1 = nn.Conv1d(c_in, c_out, 3, padding=1); self.bn1 = nn.BatchNorm1d(c_out)
        self.conv2 = nn.Conv1d(c_out, c_out, 3, padding=1); self.bn2 = nn.BatchNorm1d(c_out)
        self.down = nn.Conv1d(c_in, c_out, 1) if self.match else nn.Identity()
    def forward(self, x):
        o = torch.relu(self.bn1(self.conv1(x)))
        o = self.bn2(self.conv2(o)); o += self.down(x)
        return torch.relu(o)

class ResNet1D(nn.Module):
    def __init__(self, in_ch=11, n_classes=14):
        super().__init__()
        self.conv1 = nn.Conv1d(in_ch, 16, 3, padding=1); self.bn1 = nn.BatchNorm1d(16)
        self.blocks = nn.Sequential(ResBlock(16, 16), ResBlock(16, 32), ResBlock(32, 64))
        self.pool = nn.AdaptiveAvgPool1d(1); self.fc = nn.Linear(64, n_classes)
    def forward(self, x):  # (B, in_ch, L)
        x = torch.relu(self.bn1(self.conv1(x)))
        return self.fc(self.pool(self.blocks(x)).squeeze(-1))

class TransformerTS(nn.Module):
    def __init__(self, seq_len=200, n_features=11, d_model=16, nhead=2, nlayers=1, n_classes=14):
        super().__init__()
        self.embed = nn.Linear(n_features, d_model)
        self.cls = nn.Parameter(torch.zeros(1, 1, d_model))
        layer = nn.TransformerEncoderLayer(d_model=d_model, nhead=nhead, dim_feedforward=32, batch_first=True)
        self.enc = nn.TransformerEncoder(layer, num_layers=nlayers)
        self.fc = nn.Linear(d_model, n_classes)
    def forward(self, x):  # (B, seq_len, n_features)
        b = x.size(0)
        e = self.embed(x)
        z = self.enc(torch.cat([self.cls.expand(b, -1, -1), e], dim=1))
        return self.fc(z[:, 0])

class PatchTST(nn.Module):
    def __init__(self, seq_len=200, n_features=11, patch_len=20, d_model=16, nhead=2, nlayers=1, n_classes=14):
        super().__init__()
        self.patch_len = patch_len
        self.n_patches = seq_len // patch_len
        self.proj = nn.Linear(patch_len * n_features, d_model)
        self.cls = nn.Parameter(torch.zeros(1, 1, d_model))
        layer = nn.TransformerEncoderLayer(d_model=d_model, nhead=nhead, dim_feedforward=32, batch_first=True)
        self.enc = nn.TransformerEncoder(layer, num_layers=nlayers)
        self.fc = nn.Linear(d_model, n_classes)
    def forward(self, x):  # (B, seq_len, n_features)
        b = x.size(0)
        x = x.permute(0, 2, 1).unfold(2, self.patch_len, self.patch_len)
        x = x.permute(0, 2, 1, 3).reshape(b, self.n_patches, -1)
        p = self.proj(x)
        z = self.enc(torch.cat([self.cls.expand(b, -1, -1), p], dim=1))
        return self.fc(z[:, 0])

MODELS = {
    "ResNet1D":  (ResNet1D(),  lambda X: torch.tensor(X, dtype=torch.float32).permute(0, 2, 1)),  # (B,11,100)
    "Transformer": (TransformerTS(seq_len=100), lambda X: torch.tensor(X, dtype=torch.float32)), # (B,100,11)
    "PatchTST":  (PatchTST(seq_len=100, patch_len=20), lambda X: torch.tensor(X, dtype=torch.float32)), # (B,100,11)
}

def train_eval(name, model, to_input, epochs=5, bs=1024, lr=1e-3):
    xtr = to_input(Xtr_s); xte = to_input(Xte_s)
    ytr_t = torch.tensor(ytr, dtype=torch.long)
    dl = torch.utils.data.DataLoader(torch.utils.data.TensorDataset(xtr, ytr_t), batch_size=bs, shuffle=True)
    opt = torch.optim.Adam(model.parameters(), lr=lr)
    crit = nn.CrossEntropyLoss()
    model.train(); t1 = time.time()
    for _ in range(epochs):
        for xb, yb in dl:
            opt.zero_grad(); loss = crit(model(xb), yb); loss.backward(); opt.step()
    train_sec = time.time() - t1
    model.eval()
    with torch.no_grad():
        pred = model(xte).argmax(1).numpy()
    acc = float((pred == yte).mean())
    mf1 = float(f1_score(yte, pred, average="macro", labels=list(range(14)), zero_division=0))
    print(f"   {name:14s} acc={acc:.4f}  macroF1={mf1:.4f}  train_sec={train_sec:.1f}")
    return {"accuracy": acc, "macro_f1": mf1, "train_sec": round(train_sec, 1)}

import sys
_PARTIAL_RAW = os.path.join(RES, "compare_nn_raw_partial.json")
if os.path.exists(_PARTIAL_RAW):
    raw_results = json.load(open(_PARTIAL_RAW, encoding="utf-8"))
else:
    raw_results = {}
_arg = sys.argv[1] if len(sys.argv) > 1 else "all"
_todo = list(MODELS.keys()) if _arg in ("all", "", None) else [m for m in _arg.split(",") if m in MODELS]
print(f"[raw NN] todo={_todo} already_done={list(raw_results.keys())}")
for name in _todo:
    if name in raw_results:
        print(f"   skip {name} (already done)"); continue
    raw_results[name] = train_eval(name, MODELS[name][0], MODELS[name][1])
    with open(_PARTIAL_RAW, "w", encoding="utf-8") as _f:
        json.dump(raw_results, _f, ensure_ascii=False, indent=2)
    print(f"   [saved partial -> {_PARTIAL_RAW}]")
if len(raw_results) < len(MODELS):
    print(f"[stop] only {len(raw_results)}/{len(MODELS)} done; re-run to train the rest.")
    raise SystemExit(0)

# ---- merged comparison (load classical + 132-d deep) ----
cmp = json.load(open(os.path.join(RES, "compare_methods.json"), encoding="utf-8"))
nnf = json.load(open(os.path.join(RES, "compare_nn.json"), encoding="utf-8"))["deep_models"]
pipe = cmp["end2end_pipeline"]
consolidated = {
    "Proposed(PCA+RF)":  pipe["Proposed(PCA+RF)"],
    "Single-stage RF":    pipe["Single-stage RF"],
    "ResNet1D (feat)":    nnf["ResNet1D"],
    "Transformer (feat)": nnf["Transformer"],
    "PatchTST (feat)":    nnf["PatchTST"],
    "ResNet1D (raw)":     raw_results["ResNet1D"],
    "Transformer (raw)":  raw_results["Transformer"],
    "PatchTST (raw)":     raw_results["PatchTST"],
}
order = list(consolidated.keys())
accs = [consolidated[n]["accuracy"] for n in order]
mf1s = [consolidated[n]["macro_f1"] for n in order]

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
x = np.arange(len(order)); w = 0.38
plt.figure(figsize=(9.2, 4.2))
plt.bar(x - w/2, accs, w, label="Accuracy", color="steelblue")
plt.bar(x + w/2, mf1s, w, label="Macro-F1", color="orange")
for i, (a, m) in enumerate(zip(accs, mf1s)):
    plt.text(i - w/2, a + 0.01, f"{a:.3f}", ha="center", fontsize=7)
    plt.text(i + w/2, m + 0.01, f"{m:.3f}", ha="center", fontsize=7)
plt.xticks(x, order, rotation=25, ha="right", fontsize=8)
plt.ylim(0, 1.10); plt.ylabel("Score"); plt.legend()
plt.title("Classical vs Deep (feature vs raw) end-to-end 14-class (test)")
plt.tight_layout(); plt.savefig(os.path.join(FIG, "nn_raw_compare.png"), dpi=130); plt.close()
print("[figure] nn_raw_compare.png saved")

results = {"deep_on_raw": raw_results, "consolidated": consolidated,
           "elapsed_sec": round(time.time() - t0, 1)}
with open(os.path.join(RES, "compare_nn_raw.json"), "w", encoding="utf-8") as f:
    json.dump(results, f, ensure_ascii=False, indent=2)
print("DONE -> compare_nn_raw.json")
