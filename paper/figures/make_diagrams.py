# -*- coding: utf-8 -*-
"""Generate two schematic figures for the EHSS two-stage diagnosis paper:
   Fig.1  EHSS system structure & signal flow
   Fig.2  Two-stage diagnosis framework
"""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.font_manager as fm
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch
import os

OUT = os.path.join(os.path.dirname(__file__))
# register a CJK font so Chinese labels render (no missing-glyph warnings)
fm.fontManager.addfont(r"C:/Windows/Fonts/simhei.ttf")
plt.rcParams["font.family"] = "SimHei"
plt.rcParams["axes.unicode_minus"] = False
plt.rcParams["axes.edgecolor"] = "#333333"

# ---------- helpers ----------
def box(ax, x, y, w, h, text, fc="#EAF1FB", ec="#2C5F8A"):
    p = FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.04",
                       linewidth=1.2, edgecolor=ec, facecolor=fc, zorder=2)
    ax.add_patch(p)
    ax.text(x + w / 2, y + h / 2, text, ha="center", va="center",
             fontsize=9, color="#1b2a3a", zorder=3)

def arrow(ax, x1, y1, x2, y2, color="#444444", rad=0.0):
    ax.add_patch(FancyArrowPatch((x1, y1), (x2, y2),
                 arrowstyle="-|>", mutation_scale=12, linewidth=1.2,
                 color=color, connectionstyle=f"arc3,rad={rad}", zorder=1))

# ================= Fig.1 : system structure =================
fig, ax = plt.subplots(figsize=(9.2, 4.6))
ax.set_xlim(0, 10); ax.set_ylim(0, 5); ax.axis("off")

# main flow boxes (y=2.4)
main = [("油箱", 0.2, 1.4), ("泵站\n(蓄能器+\n溢流阀)", 1.8, 1.9),
        ("过滤器", 3.9, 1.4), ("供油管", 5.2, 1.4),
        ("四通三位\n伺服阀", 6.5, 1.9), ("双作用\n作动缸", 8.1, 1.9),
        ("负载", 9.4, 1.2)]
for name, x, w in main:
    box(ax, x, 2.4, w, 1.0, name, fc="#EAF1FB", ec="#2C5F8A")
# connect main flow
arrow(ax, 1.6, 2.9, 1.8, 2.9)
arrow(ax, 3.7, 2.9, 3.9, 2.9)
arrow(ax, 5.3, 2.9, 5.2, 2.9)
arrow(ax, 6.6, 2.9, 6.5, 2.9)
arrow(ax, 8.4, 2.9, 8.1, 2.9)
arrow(ax, 9.3, 2.9, 9.4, 2.9, rad=0.0)

# return line (below)
box(ax, 8.1, 0.7, 1.9, 0.8, "回油管", fc="#FBEFE6", ec="#9C5B2E")
box(ax, 0.2, 0.7, 1.4, 0.8, "油箱", fc="#EAF1FB", ec="#2C5F8A")
arrow(ax, 8.1, 1.1, 1.6, 1.1, color="#9C5B2E", rad=0.25)
ax.text(4.6, 0.55, "回油 →", color="#9C5B2E", fontsize=8, ha="center")

# sensor annotations (above flow)
sensors = [("位置/速度传感器", 8.1, 3.7), ("阀芯位移传感器", 6.5, 3.7),
           ("A/B腔压力传感器", 7.3, 4.4), ("供油压力传感器", 2.6, 3.7),
           ("流量/温度传感器", 1.8, 3.7)]
for name, x, y in sensors:
    box(ax, x, y, 1.4, 0.55, name, fc="#F3F7EE", ec="#5B8C3A")
# dashed measurement lines
for (name, x, y) in sensors:
    arrow(ax, x + 0.7, y - 0.05, x + 0.7, y - 0.45, color="#5B8C3A", rad=0.0)

ax.text(5.0, 4.95, "图 1  EHSS 系统结构与信号流示意", fontsize=11,
        ha="center", fontweight="bold", color="#1b2a3a")
fig.tight_layout()
fig.savefig(os.path.join(OUT, "sys_structure.png"), dpi=160, bbox_inches="tight")
plt.close(fig)

# ================= Fig.2 : two-stage framework =================
fig, ax = plt.subplots(figsize=(7.6, 7.2))
ax.set_xlim(0, 8); ax.set_ylim(0, 12); ax.axis("off")

# column 1 (left): signal -> features
box(ax, 0.6, 10.4, 2.6, 1.0, "11路测量信号\nmeasurement_*", fc="#EAF1FB", ec="#2C5F8A")
box(ax, 0.6, 8.9, 2.6, 1.0, "滑窗分段\n(W=100, 步长10)", fc="#EAF1FB", ec="#2C5F8A")
box(ax, 0.6, 7.0, 2.6, 1.4, "特征提取\n132维统计+频谱\n+PCA潜变量+HI", fc="#EAF1FB", ec="#2C5F8A")
arrow(ax, 1.9, 10.4, 1.9, 9.9)
arrow(ax, 1.9, 8.9, 1.9, 8.4)

# Stage 1
box(ax, 0.6, 5.0, 2.6, 1.5, "阶段一 无监督异常检测\nPCA / AE / iForest\nHI vs 阈值 τ (召回0.95)",
     fc="#FFF6DA", ec="#C9A227")
arrow(ax, 1.9, 7.0, 1.9, 6.5)

# gate
box(ax, 0.6, 3.4, 2.6, 1.0, "门控: 正常 / 异常", fc="#FDEAEA", ec="#B0413E")
arrow(ax, 1.9, 5.0, 1.9, 4.4)

# Stage 2
box(ax, 0.6, 1.4, 2.6, 1.5, "阶段二 有监督分类\n随机森林 (300树)\n13类故障 + 严重度",
     fc="#EAFBF0", ec="#2E8B57")
arrow(ax, 1.9, 3.4, 1.9, 2.9)

# outputs
box(ax, 3.8, 3.6, 2.0, 0.7, "输出: 类别 0\n(健康)", fc="#F3F7EE", ec="#5B8C3A")
box(ax, 3.8, 1.6, 2.0, 0.9, "输出: 故障类型\n+ 严重度等级", fc="#EAFBF0", ec="#2E8B57")
arrow(ax, 3.2, 3.9, 3.8, 3.9, color="#5B8C3A")
arrow(ax, 3.2, 2.1, 3.8, 2.1, color="#2E8B57")

# novelty path
box(ax, 4.2, 5.2, 2.6, 0.9, "未知/未见故障\n→ 新颖性告警", fc="#FFF0D6", ec="#C9A227")
arrow(ax, 3.2, 5.4, 4.2, 5.4, color="#C9A227", rad=-0.2)
ax.text(5.5, 6.3, "Stage1 高 HI\n(无监督)", color="#C9A227", fontsize=8, ha="center")

ax.text(2.0, 11.7, "图 2  两阶段诊断总体框架", fontsize=11,
        ha="center", fontweight="bold", color="#1b2a3a")
fig.tight_layout()
fig.savefig(os.path.join(OUT, "framework.png"), dpi=160, bbox_inches="tight")
plt.close(fig)

print("figures written:", os.listdir(OUT))
