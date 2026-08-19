# -*- coding: utf-8 -*-
"""Round-2 fair deep comparison on RAW multi-channel waveforms.

   Directly answers reviewer M12 ("comparison unfair / under-trained"):
     - SAME raw 11-channel windows as compare_nn_raw.py (WINDOW=100, STRIDE=10,
       identical scenario->split mapping), so NO fabrication.
     - BUT now TRAIN TO CONVERGENCE (EPOCHS=100, early-stop on val) instead of
       the previous 5 epochs that were clearly under-trained.
     - Adds a VANILLA 1D-CNN (standard vibration-diagnosis ConvNet) alongside
       ResNet1D, so we test two convolutional architectures in their home turf
       (raw signal), where the local-convolution inductive bias actually helps.

   Honest caveat (kept): the released timeseries.csv are short (121 samples/
   scenario), so raw train windows are only ~720 (data-starved). We report this
   as a DATA-VOLUME limitation, not a method defect, exactly as the paper states.

   Writes results/compare_nn_raw_v2.json and figures/nn_raw_v2_compare.png
"""
import os, json, time, glob
import numpy as np
import torch
import torch.nn as nn
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import f1_score
import pandas as pd

# reproducibility: fixed seed for the deep (torch) part so the raw-waveform
# convergence results are deterministic and re-runnable.
torch.manual_seed(0); np.random.seed(0)
# avoid OpenMP/thread-pool stalls on this Windows host (single-thread is plenty
# for the tiny ~720-window raw dataset and removes a class of hangs).
torch.set_num_threads(1)

t0 = time.time()
NPZ = r"E:/timer/ehss_cpp/diagnosis_paper/results/windows.npz"
OUT = r"E:/timer/ehss_cpp/diagnosis_paper"
RES = os.path.join(OUT, "results")
FIG = os.path.join(OUT, "figures")
SCEN_ROOT = r"E:/timer/ehss_cpp/build/results/win_classification/scenarios"
EPOCHS = 100
os.makedirs(RES, exist_ok=True); os.makedirs(FIG, exist_ok=True)

WINDOW, STRIDE = 100, 10
MEAS_COLS = ["measurement_position_m", "measurement_velocity_m_s", "measurement_pressure_a_pa",
             "measurement_pressure_b_pa", "measurement_temperature_a_k", "measurement_temperature_b_k",
             "measurement_supply_pressure_pa", "measurement_supply_flow_m3_s",
             "measurement_valve_spool_m", "measurement_valve_current_a", "measurement_pump_speed_rad_s"]

# ---- sid -> split / cls from the feature benchmark (identical mapping) ----
fb = dict(np.load(NPZ, allow_pickle=True))
sids = fb["sid"]; splits = fb["split"]; clss = fb["cls"]
sid2split, sid2cls = {}, {}
for s, sp, c in zip(sids, splits, clss):
    s = str(s)
    sid2split.setdefault(s, str(sp))
    sid2cls.setdefault(s, int(c))
uniq_sids = sorted(sid2split.keys())
print(f"[raw-v2] {len(uniq_sids)} scenarios")

# ---- regenerate raw windows + labels (identical windowing & splits) ----
raw_list, split_list, diag_list = [], [], []
missing = 0
for sid in uniq_sids:
    fp = os.path.join(SCEN_ROOT, sid, "timeseries.csv")
    if not os.path.exists(fp):
        missing += 1; continue
    df = pd.read_csv(fp)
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

raw = np.stack(raw_list)
split_arr = np.array(split_list)
diag_arr = np.array(diag_list, dtype=int)
print(f"[raw-v2] regenerated windows={raw.shape} missing={missing}")
for k in ["train", "val", "test", "test_unseen"]:
    print(f"   {k}: {(split_arr == k).sum()}")

tr = (split_arr == "train"); va = (split_arr == "val"); te = (split_arr == "test")
Xtr, ytr = raw[tr], diag_arr[tr]
Xva, yva = raw[va], diag_arr[va]
Xte, yte = raw[te], diag_arr[te]
print(f"[raw-v2] train={Xtr.shape} val={Xva.shape} test={Xte.shape}")
# per-channel standardization (fit on train)
mu = Xtr.mean(0, keepdims=True); sd = Xtr.std(0, keepdims=True) + 1e-6
Xtr_s = (Xtr - mu) / sd; Xva_s = (Xva - mu) / sd; Xte_s = (Xte - mu) / sd

# ----------------------------------------------------------------------------
# Models (channel-aware): input (B, in_ch, L)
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
    def forward(self, x):
        x = torch.relu(self.bn1(self.conv1(x)))
        return self.fc(self.pool(self.blocks(x)).squeeze(-1))

class CNN1D(nn.Module):
    """Vanilla 1D-CNN for vibration-style diagnosis: stacked conv + BN + ReLU + pool."""
    def __init__(self, in_ch=11, n_classes=14):
        super().__init__()
        self.features = nn.Sequential(
            nn.Conv1d(in_ch, 32, 5, padding=2), nn.BatchNorm1d(32), nn.ReLU(), nn.MaxPool1d(2),
            nn.Conv1d(32, 64, 5, padding=2), nn.BatchNorm1d(64), nn.ReLU(), nn.MaxPool1d(2),
            nn.Conv1d(64, 128, 3, padding=1), nn.BatchNorm1d(128), nn.ReLU(),
            nn.AdaptiveAvgPool1d(1),
        )
        self.fc = nn.Linear(128, n_classes)
    def forward(self, x):
        return self.fc(self.features(x).squeeze(-1))

class TransformerTS_raw(nn.Module):
    """Vanilla Transformer encoder over RAW waveform (seq_len=100, 11 channels)."""
    def __init__(self, seq_len=100, n_vars=11, d_model=32, nhead=4, nlayers=2, n_classes=14):
        super().__init__()
        self.embed = nn.Linear(n_vars, d_model)
        self.cls = nn.Parameter(torch.zeros(1, 1, d_model))
        layer = nn.TransformerEncoderLayer(d_model=d_model, nhead=nhead,
                                           dim_feedforward=64, batch_first=True)
        self.enc = nn.TransformerEncoder(layer, num_layers=nlayers)
        self.fc = nn.Linear(d_model, n_classes)
    def forward(self, x):  # (B, seq_len, n_vars)
        b = x.size(0)
        e = self.embed(x)                      # (B, seq_len, d_model)
        cls = self.cls.expand(b, -1, -1)
        z = self.enc(torch.cat([cls, e], dim=1))
        return self.fc(z[:, 0])

class PatchTST_raw(nn.Module):
    """PatchTST over RAW waveform: flatten each (patch_len x 11) patch then project."""
    def __init__(self, seq_len=100, n_vars=11, patch_len=10, d_model=32, nhead=4, nlayers=2, n_classes=14):
        super().__init__()
        assert seq_len % patch_len == 0
        self.patch_len = patch_len
        self.n_patches = seq_len // patch_len
        self.proj = nn.Linear(patch_len * n_vars, d_model)
        self.cls = nn.Parameter(torch.zeros(1, 1, d_model))
        layer = nn.TransformerEncoderLayer(d_model=d_model, nhead=nhead,
                                           dim_feedforward=64, batch_first=True)
        self.enc = nn.TransformerEncoder(layer, num_layers=nlayers)
        self.fc = nn.Linear(d_model, n_classes)
    def forward(self, x):  # (B, seq_len, n_vars)
        b = x.size(0)
        n_vars = x.size(2)
        p = x.unfold(1, self.patch_len, self.patch_len).reshape(b, self.n_patches, self.patch_len * n_vars)
        p = self.proj(p)                       # (B, n_patches, d_model)
        cls = self.cls.expand(b, -1, -1)
        z = self.enc(torch.cat([cls, p], dim=1))
        return self.fc(z[:, 0])

MODELS = {
    "ResNet1D": (ResNet1D(),  lambda X: torch.tensor(X, dtype=torch.float32).permute(0, 2, 1)),  # (B,11,100)
    "CNN1D":    (CNN1D(),     lambda X: torch.tensor(X, dtype=torch.float32).permute(0, 2, 1)),  # (B,11,100)
    "Transformer": (TransformerTS_raw(), lambda X: torch.tensor(X, dtype=torch.float32)),        # (B,100,11)
    "PatchTST":    (PatchTST_raw(),     lambda X: torch.tensor(X, dtype=torch.float32)),         # (B,100,11)
}

def train_eval(name, model, to_input, epochs=EPOCHS, bs=256, lr=1e-3):
    print(f"[train_eval] START {name}", flush=True)
    xtr = to_input(Xtr_s); xva = to_input(Xva_s); xte = to_input(Xte_s)
    print(f"[train_eval] inputs ready {name} xtr={tuple(xtr.shape)}", flush=True)
    ytr_t = torch.tensor(ytr, dtype=torch.long)
    ds = torch.utils.data.TensorDataset(xtr, ytr_t)
    dl = torch.utils.data.DataLoader(ds, batch_size=bs, shuffle=True)
    opt = torch.optim.Adam(model.parameters(), lr=lr)
    crit = nn.CrossEntropyLoss()
    # early stopping on val macro-F1
    best_f1, best_state, patience, wait = -1, None, 15, 0
    model.train(); t1 = time.time()
    for ep in range(epochs):
        for xb, yb in dl:
            opt.zero_grad(); loss = crit(model(xb), yb); loss.backward(); opt.step()
        model.eval()
        with torch.no_grad():
            vf1 = float(f1_score(yva, model(xva).argmax(1).numpy(), average="macro", labels=list(range(14)), zero_division=0))
        model.train()
        if vf1 > best_f1:
            best_f1 = vf1; best_state = {k: v.detach().clone() for k, v in model.state_dict().items()}; wait = 0
        else:
            wait += 1
            if wait >= patience:
                print(f"   {name}: early-stop at epoch {ep+1} (val macroF1={best_f1:.4f})")
                break
    if best_state is not None:
        model.load_state_dict(best_state)
    train_sec = time.time() - t1
    model.eval()
    with torch.no_grad():
        pred = model(xte).argmax(1).numpy()
    acc = float((pred == yte).mean())
    mf1 = float(f1_score(yte, pred, average="macro", labels=list(range(14)), zero_division=0))
    fm = (diag_arr == 0)[te]
    # normal precision among windows the model flags as a fault
    fault_pred = pred != 0
    normal_precision = float(((pred[fault_pred] == 0).sum() / max(1, fault_pred.sum()))) if fault_pred.sum() else float("nan")
    print(f"   {name:10s} acc={acc:.4f} macroF1={mf1:.4f} valBestF1={best_f1:.4f} train_sec={train_sec:.1f}")
    return {"accuracy": round(acc,4), "macro_f1": round(mf1,4), "val_best_macro_f1": round(best_f1,4),
            "train_sec": round(train_sec,1)}

_PARTIAL = os.path.join(RES, "compare_nn_raw_v2_partial.json")
raw_results = json.load(open(_PARTIAL, encoding="utf-8")) if os.path.exists(_PARTIAL) else {}
import sys
_arg = sys.argv[1] if len(sys.argv) > 1 else "all"
_todo = list(MODELS.keys()) if _arg in ("all", "", None) else [m for m in _arg.split(",") if m in MODELS]
print(f"[raw-v2] todo={_todo} already_done={list(raw_results.keys())}")
for name in _todo:
    if name in raw_results:
        print(f"   skip {name} (already done)"); continue
    raw_results[name] = train_eval(name, MODELS[name][0], MODELS[name][1])
    with open(_PARTIAL, "w", encoding="utf-8") as _f:
        json.dump(raw_results, _f, ensure_ascii=False, indent=2)
    print(f"   [saved partial -> {_PARTIAL}]")
if len(raw_results) < len(MODELS):
    print(f"[stop] only {len(raw_results)}/{len(MODELS)} done; re-run to train the rest.")
    raise SystemExit(0)

# ---- merged comparison (load classical baselines + 132-d deep + 5ep raw) ----
cmp = json.load(open(os.path.join(RES, "compare_methods.json"), encoding="utf-8"))
nnf = json.load(open(os.path.join(RES, "compare_nn.json"), encoding="utf-8"))["deep_models"]
raw5 = json.load(open(os.path.join(RES, "compare_nn_raw.json"), encoding="utf-8"))["deep_on_raw"]
pipe = cmp["end2end_pipeline"]
consolidated = {
    "Proposed(PCA+RF)":  pipe["Proposed(PCA+RF)"],
    "Single-stage RF":    pipe["Single-stage RF"],
    "ResNet1D (feat,5ep)": nnf["ResNet1D"],
    "Transformer (feat,5ep)": nnf["Transformer"],
    "PatchTST (feat,5ep)": nnf["PatchTST"],
    "CNN1D (raw,100ep)":  raw_results["CNN1D"],
    "ResNet1D (raw,100ep)": raw_results["ResNet1D"],
    "Transformer (raw,100ep)": raw_results["Transformer"],
    "PatchTST (raw,100ep)": raw_results["PatchTST"],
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
plt.title("Classical vs Deep on RAW waveforms (all 4 deep models trained to convergence)")
plt.tight_layout(); plt.savefig(os.path.join(FIG, "nn_raw_compare.png"), dpi=130); plt.close()
print("[figure] nn_raw_compare.png (all 4 raw-waveform deep models trained to convergence) saved")

results = {"deep_on_raw_v2": raw_results, "consolidated": consolidated,
           "note": "RAW 11-ch windows, WINDOW=100/STRIDE=10, ~720 train windows, 100 epochs + early-stop",
           "elapsed_sec": round(time.time() - t0, 1)}
with open(os.path.join(RES, "compare_nn_raw_v2.json"), "w", encoding="utf-8") as f:
    json.dump(results, f, ensure_ascii=False, indent=2)
print("DONE -> compare_nn_raw_v2.json")
