# -*- coding: utf-8 -*-
"""
读取 experiment_results.json, 将论文模板(paper.md / paper.tex)中的 [A]..[L] 占位符
替换为真实实验指标, 输出 paper_final.md / paper_final.tex。
"""
import json
import os
import argparse


def pct(x):
    try:
        return f"{float(x) * 100:.2f}"
    except Exception:
        return "—"


def auc(x):
    try:
        return f"{float(x):.3f}"
    except Exception:
        return "—"


def build_tokens(r):
    s1t = r.get("stage1_test", {})
    s1u = r.get("generalization_unseen_severity", {})  # placeholder, fixed below
    s1u = r.get("stage1_unseen", {})
    s2 = r.get("stage2", {})
    gen = r.get("generalization_cross_condition", {})
    gen_u = r.get("generalization_unseen_severity", {})
    sev = r.get("severity_grading", {})

    def g(d, *ks, default="—"):
        cur = d
        for k in ks:
            if not isinstance(cur, dict):
                return default
            cur = cur.get(k, default)
        return cur if cur != "—" else default

    pe = s2.get("proposed_end2end", {})
    ss = s2.get("single_stage_baseline", {})
    bn = s2.get("baseline_noaug_end2end", {})

    return {
        "A": auc(g(s1t, "pca", "roc_auc")),
        "B": pct(g(pe, "accuracy")),
        "C": pct(g(pe, "macro_f1")),
        "D": pct(g(gen_u, "accuracy")),
        "E": pct(g(gen, "train_motion_test_load_probe", "accuracy")),
        "F": pct(g(gen, "train_motion_test_supply_probe", "accuracy")),
        "G1": auc(g(s1t, "pca", "roc_auc")), "G2": auc(g(s1t, "pca", "pr_auc")),
        "G3": auc(g(s1u, "pca", "roc_auc")), "G4": auc(g(s1u, "pca", "pr_auc")),
        "G5": auc(g(s1t, "ae", "roc_auc")), "G6": auc(g(s1t, "ae", "pr_auc")),
        "G7": auc(g(s1u, "ae", "roc_auc")), "G8": auc(g(s1u, "ae", "pr_auc")),
        "G9": auc(g(s1t, "iforest", "roc_auc")), "G10": auc(g(s1t, "iforest", "pr_auc")),
        "G11": auc(g(s1u, "iforest", "roc_auc")), "G12": auc(g(s1u, "iforest", "pr_auc")),
        "H1": pct(g(ss, "accuracy")), "H2": pct(g(ss, "macro_f1")),
        "H3": pct(g(bn, "accuracy")), "H4": pct(g(bn, "macro_f1")),
        "H5": pct(g(s2, "baseline_noaug_fault13_acc")),
        "H6": pct(g(pe, "accuracy")), "H7": pct(g(pe, "macro_f1")),
        "H8": pct(g(s2, "proposed_fault13_acc")),
        "I": pct(g(gen_u, "accuracy")),
        "J": pct(g(gen, "train_motion_test_load_probe", "accuracy")),
        "K": pct(g(gen, "train_motion_test_supply_probe", "accuracy")),
        "L": pct(g(sev, "accuracy")),
    }


def fill(src, dst, tokens):
    with open(src, encoding="utf-8") as f:
        txt = f.read()
    for k, v in tokens.items():
        txt = txt.replace(f"[{k}]", v)
    # 清理残留占位说明行
    with open(dst, "w", encoding="utf-8") as f:
        f.write(txt)
    print(f"[fill] {src} -> {dst}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--results",
                    default=r"E:/timer/ehss_cpp/diagnosis_paper/results/experiment_results.json")
    ap.add_argument("--paper-dir", default=r"E:/timer/ehss_cpp/diagnosis_paper/paper")
    args = ap.parse_args()
    r = json.load(open(args.results, encoding="utf-8"))
    tokens = build_tokens(r)
    print("tokens:", tokens)
    md = os.path.join(args.paper_dir, "paper.md")
    tex = os.path.join(args.paper_dir, "paper.tex")
    if os.path.exists(md):
        fill(md, os.path.join(args.paper_dir, "paper_final.md"), tokens)
    if os.path.exists(tex):
        fill(tex, os.path.join(args.paper_dir, "paper_final.tex"), tokens)


if __name__ == "__main__":
    main()
