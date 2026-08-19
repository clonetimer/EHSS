# -*- coding: utf-8 -*-
"""Head-to-head comparison against DEEP time-series baselines:
   ResNet1D, Transformer, PatchTST.

   Answers the reviewer: "did you compare with neural-network methods
   (Transformer / PatchTST / ResNet)?"

   Protocol is IDENTICAL to compare_methods.py and the rest of the paper:
   - 14-class labels = health-aware diag (0..13)
   - trained on split=="train" windows, evaluated on split=="test"
   - SAME 132-d features as our method (fair, identical input representation)
   - StandardScaler fit on train (standard for NN; our RF used raw feats)

   NOTE (honesty): deep models here take the 132-d handcrafted feature
   vector, NOT raw long waveforms. In literature they typically ingest raw
   signals where their inductive bias (local conv / patching) helps most;
   on a short 132-d vector that bias is partly wasted. We report this
   limitation rather than over-claim.

   Writes results/compare_nn.json and figures nn_compare.png
"""
import os, json, time
import numpy as np
import ehss_diag as E
import torch
import torch.nn as nn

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
        cond &= (np.isin(arr, v) if isinstance(v, (list, tuple)) else (arr == v))
    return cond

Xtr = feats[mask(split="train")]; ytr = diag[mask(split="train")].astype(int)
Xte = feats[mask(split="test")];  yte = diag[mask(split="test")].astype(int)
print(f"[data] train={Xtr.shape} test={Xte.shape}  classes={np.unique(ytr)}")

from sklearn.preprocessing import StandardScaler
sc = StandardScaler().fit(Xtr)
Xtr_s = sc.transform(Xtr); Xte_s = sc.transform(Xte)

# ----------------------------------------------------------------------------
# Models
# ----------------------------------------------------------------------------
class ResBlock(nn.Module):
    def __init__(self, c_in, c_out):
        super().__init__()
        self.match = (c_in != c_out)
        self.conv1 = nn.Conv1d(c_in, c_out, 3, padding=1); self.bn1 = nn.BatchNorm1d(c_out)
        self.conv2 = nn.Conv1d(c_out, c_out, 3, padding=1); self.bn2 = nn.BatchNorm1d(c_out)
        self.downsample = nn.Conv1d(c_in, c_out, 1) if self.match else nn.Identity()
    def forward(self, x):
        out = torch.relu(self.bn1(self.conv1(x)))
        out = self.bn2(self.conv2(out))
        out += self.downsample(x)
        return torch.relu(out)

class ResNet1D(nn.Module):
    """1D ResNet (ResNet-style for TSC) over the 132-d vector as a 1-channel signal."""
    def __init__(self, in_len=132, n_classes=14):
        super().__init__()
        self.conv1 = nn.Conv1d(1, 16, 3, padding=1); self.bn1 = nn.BatchNorm1d(16)
        self.blocks = nn.Sequential(ResBlock(16, 16), ResBlock(16, 32), ResBlock(32, 64))
        self.pool = nn.AdaptiveAvgPool1d(1)
        self.fc = nn.Linear(64, n_classes)
    def forward(self, x):  # (B,1,in_len)
        x = torch.relu(self.bn1(self.conv1(x)))
        x = self.blocks(x)
        return self.fc(self.pool(x).squeeze(-1))

class TransformerTS(nn.Module):
    """Vanilla Transformer encoder over the 132-d vector (seq_len=132, d_model)."""
    def __init__(self, seq_len=132, d_model=16, nhead=2, nlayers=1, n_classes=14):
        super().__init__()
        self.embed = nn.Linear(1, d_model)
        self.cls = nn.Parameter(torch.zeros(1, 1, d_model))
        layer = nn.TransformerEncoderLayer(d_model=d_model, nhead=nhead,
                                            dim_feedforward=32, batch_first=True)
        self.enc = nn.TransformerEncoder(layer, num_layers=nlayers)
        self.fc = nn.Linear(d_model, n_classes)
    def forward(self, x):  # (B, seq_len, 1)
        b = x.size(0)
        e = self.embed(x)
        cls = self.cls.expand(b, -1, -1)
        z = self.enc(torch.cat([cls, e], dim=1))
        return self.fc(z[:, 0])

class PatchTST(nn.Module):
    """PatchTST: partition 132-d into patches, project, Transformer over patch tokens."""
    def __init__(self, seq_len=132, patch_len=12, d_model=16, nhead=2, nlayers=1, n_classes=14):
        super().__init__()
        self.patch_len = patch_len
        self.n_patches = seq_len // patch_len
        self.proj = nn.Linear(patch_len, d_model)
        self.cls = nn.Parameter(torch.zeros(1, 1, d_model))
        layer = nn.TransformerEncoderLayer(d_model=d_model, nhead=nhead,
                                            dim_feedforward=32, batch_first=True)
        self.enc = nn.TransformerEncoder(layer, num_layers=nlayers)
        self.fc = nn.Linear(d_model, n_classes)
    def forward(self, x):  # (B, seq_len, 1)
        b = x.size(0)
        x = x.permute(0, 2, 1).unfold(2, self.patch_len, self.patch_len).squeeze(1)
        p = self.proj(x)
        cls = self.cls.expand(b, -1, -1)
        z = self.enc(torch.cat([cls, p], dim=1))
        return self.fc(z[:, 0])

MODELS = {
    "ResNet1D":  (ResNet1D(),  lambda X: torch.tensor(X, dtype=torch.float32).unsqueeze(1)),     # (B,1,132)
    "Transformer": (TransformerTS(), lambda X: torch.tensor(X, dtype=torch.float32).unsqueeze(-1)),  # (B,132,1)
    "PatchTST":  (PatchTST(),  lambda X: torch.tensor(X, dtype=torch.float32).unsqueeze(-1)),        # (B,132,1)
}

def train_eval(name, model, to_input, epochs=5, bs=256, lr=1e-3):
    xtr = to_input(Xtr_s); xte = to_input(Xte_s)
    ytr_t = torch.tensor(ytr, dtype=torch.long)
    ds = torch.utils.data.TensorDataset(xtr, ytr_t)
    dl = torch.utils.data.DataLoader(ds, batch_size=bs, shuffle=True)
    opt = torch.optim.Adam(model.parameters(), lr=lr)
    crit = nn.CrossEntropyLoss()
    model.train(); t_train = time.time()
    for _ in range(epochs):
        for xb, yb in dl:
            opt.zero_grad(); loss = crit(model(xb), yb); loss.backward(); opt.step()
    train_sec = time.time() - t_train
    model.eval()
    with torch.no_grad():
        logits = model(xte)
        pred = logits.argmax(1).numpy()
    acc = float((pred == yte).mean())
    from sklearn.metrics import f1_score
    mf1 = float(f1_score(yte, pred, average="macro", labels=list(range(14)), zero_division=0))
    fm = is_fault[mask(split="test")]
    f13 = float((pred[fm] == yte[fm]).mean()) if fm.sum() else float("nan")
    print(f"   {name:14s} acc={acc:.4f}  macroF1={mf1:.4f}  fault13={f13:.4f}  train_sec={train_sec:.1f}")
    return {"accuracy": acc, "macro_f1": mf1, "fault13_acc": f13, "train_sec": round(train_sec, 1)}

_PARTIAL = os.path.join(RES, "compare_nn_partial.json")
# persistent merge: load any previously completed models so we can run
# one model per Bash call (avoids foreground-timeout kills).
if os.path.exists(_PARTIAL):
    nn_results = json.load(open(_PARTIAL, encoding="utf-8"))
else:
    nn_results = {}

# which models to train this run (argv[1]; "all" or comma-list or single)
import sys
_arg = sys.argv[1] if len(sys.argv) > 1 else "all"
if _arg in ("all", "", None):
    _todo = list(MODELS.keys())
else:
    _todo = [m for m in _arg.split(",") if m in MODELS]

print(f"[NN] todo={_todo} already_done={list(nn_results.keys())}")
for name in _todo:
    if name in nn_results:
        print(f"   skip {name} (already done)")
        continue
    nn_results[name] = train_eval(name, MODELS[name][0], MODELS[name][1])
    with open(_PARTIAL, "w", encoding="utf-8") as _f:
        json.dump(nn_results, _f, ensure_ascii=False, indent=2)
    print(f"   [saved partial -> {_PARTIAL}]")

if len(nn_results) < len(MODELS):
    print(f"[stop] only {len(nn_results)}/{len(MODELS)} done; re-run to train the rest.")
    raise SystemExit(0)

# ----------------------------------------------------------------------------
# Consolidated comparison vs classical baselines (load previous results)
# ----------------------------------------------------------------------------
cmp = json.load(open(os.path.join(RES, "compare_methods.json"), encoding="utf-8"))
pipe = cmp["end2end_pipeline"]
consolidated = {
    "Proposed(PCA+RF)": pipe["Proposed(PCA+RF)"],
    "Single-stage RF":   pipe["Single-stage RF"],
    "ResNet1D":          nn_results["ResNet1D"],
    "Transformer":       nn_results["Transformer"],
    "PatchTST":          nn_results["PatchTST"],
}
order = list(consolidated.keys())
accs = [consolidated[n]["accuracy"] for n in order]
mf1s = [consolidated[n]["macro_f1"] for n in order]

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
x = np.arange(len(order)); w = 0.38
plt.figure(figsize=(7.6, 4.0))
plt.bar(x - w/2, accs, w, label="Accuracy", color="steelblue")
plt.bar(x + w/2, mf1s, w, label="Macro-F1", color="orange")
for i, (a, m) in enumerate(zip(accs, mf1s)):
    plt.text(i - w/2, a + 0.01, f"{a:.3f}", ha="center", fontsize=7)
    plt.text(i + w/2, m + 0.01, f"{m:.3f}", ha="center", fontsize=7)
plt.xticks(x, order, rotation=20, ha="right", fontsize=8)
plt.ylim(0, 1.08); plt.ylabel("Score"); plt.legend()
plt.title("Classical vs Deep end-to-end 14-class (test)")
plt.tight_layout(); plt.savefig(os.path.join(FIG, "nn_compare.png"), dpi=130); plt.close()
print("[figure] nn_compare.png saved")

results = {"deep_models": nn_results, "consolidated": consolidated,
           "elapsed_sec": round(time.time() - t0, 1)}
with open(os.path.join(RES, "compare_nn.json"), "w", encoding="utf-8") as f:
    json.dump(results, f, ensure_ascii=False, indent=2)
print("DONE -> compare_nn.json")
