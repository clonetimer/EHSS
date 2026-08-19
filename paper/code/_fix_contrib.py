# -*- coding: utf-8 -*-
"""Fix the contributions block in paper.md (rep#1 that failed earlier)."""
p = "E:/timer/ehss_cpp/diagnosis_paper/paper/paper.md"
lines = open(p, encoding="utf-8").read().split("\n")

start = None
end = None
for i, l in enumerate(lines):
    if l.startswith("1. 提出一种 PCA 重构误差驱动"):
        start = i
    if l.startswith("3. 在包含 642 个仿真场景"):
        end = i
        break

assert start is not None and end is not None, (start, end)

new1 = """1. 提出一种 PCA 重构误差驱动的无监督异常检测方法，在无需任何故障标签的情况下实现 EHSS 异常检测，并通过留一故障（leave-one-fault-out）验证其对全部 13 类未参与训练的故障类型均具有检测能力（平均召回 0.876，最低 0.81）；"""
new2 = """2. 提出健康感知标签定义 $y_{\\text{diag}}$ 与基于 HI 的无监督门控：前者将"故障注入前窗口"显式归为健康类、消除标签歧义，后者以 HI 阈值可靠分离健康与异常并为未知故障提供告警出口——二者构成方法相对单阶段监督方法的核心差异，而非依赖融合特征提升已激活样本的分类精度（该点由消融实验如实说明）；"""
new3 = """3. 在包含 642 个仿真场景、3 种工况激励与未见严重度的数据集上系统验证，给出异常检测、故障分类、严重度分级与跨域泛化的量化结果，并通过留一故障新颖性检测、分类器对比、特征消融与多工况缓解实验，客观呈现了弱签名故障与跨工况退化的局限及其可缓解性。"""

lines[start:end+1] = [new1, new2, new3]
open(p, "w", encoding="utf-8").write("\n".join(lines))
print("contributions fixed: replaced lines", start, "to", end)
