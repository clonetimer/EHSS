#!/usr/bin/env python3
"""Compare the componentized C++ Thermal Liquid DAE network with the C++ reduced nonlinear cylinder.

This is an internal C++-to-C++ consistency check. It is not evidence of MATLAB/Simscape parity.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
from pathlib import Path
from typing import Dict, Iterable, List, Tuple

import matplotlib.pyplot as plt
import numpy as np


def read_csv(path: Path) -> Dict[str, np.ndarray]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        rows = list(reader)
    if not rows:
        raise RuntimeError(f"empty CSV: {path}")
    result: Dict[str, np.ndarray] = {}
    for key in reader.fieldnames or []:
        result[key] = np.asarray([float(row[key]) for row in rows], dtype=float)
    return result


def finite_or_raise(name: str, values: np.ndarray) -> None:
    if not np.all(np.isfinite(values)):
        bad = np.flatnonzero(~np.isfinite(values))[:10].tolist()
        raise RuntimeError(f"{name} contains non-finite values at {bad}")


def aligned(reference_time: np.ndarray, source_time: np.ndarray, values: np.ndarray) -> np.ndarray:
    if source_time[0] > reference_time[0] or source_time[-1] < reference_time[-1]:
        raise RuntimeError("source time range does not cover reference time range")
    return np.interp(reference_time, source_time, values)


def metric(reference: np.ndarray, candidate: np.ndarray) -> Dict[str, float]:
    error = candidate - reference
    span = float(np.max(reference) - np.min(reference))
    scale = span if span > 1e-15 else max(float(np.max(np.abs(reference))), 1.0)
    rmse = float(np.sqrt(np.mean(error * error)))
    mae = float(np.mean(np.abs(error)))
    max_abs = float(np.max(np.abs(error)))
    bias = float(np.mean(error))
    if np.std(reference) > 1e-15 and np.std(candidate) > 1e-15:
        corr = float(np.corrcoef(reference, candidate)[0, 1])
    else:
        corr = 1.0 if np.allclose(reference, candidate) else float("nan")
    return {
        "rmse": rmse,
        "mae": mae,
        "max_abs_error": max_abs,
        "bias_tl_minus_ode": bias,
        "nrmse_by_reference_span": rmse / scale,
        "correlation": corr,
        "reference_final": float(reference[-1]),
        "tl_final": float(candidate[-1]),
    }


def window_metrics(time: np.ndarray, reference: np.ndarray, candidate: np.ndarray) -> Dict[str, Dict[str, float]]:
    windows = {
        "command_response_0p10_1p10": (0.10, 1.10),
        "supply_change_1p10_1p60": (1.10, 1.60),
        "temperature_change_1p60_2p10": (1.60, 2.10),
        "load_change_2p10_3p00": (2.10, 3.00 + 1e-12),
    }
    out: Dict[str, Dict[str, float]] = {}
    for name, (start, stop) in windows.items():
        mask = (time >= start) & (time < stop)
        if np.count_nonzero(mask) >= 2:
            out[name] = metric(reference[mask], candidate[mask])
    return out


def save_plot(path: Path, time: np.ndarray, ode: np.ndarray, tl: np.ndarray,
              ylabel: str, title: str, scale: float = 1.0) -> None:
    fig = plt.figure(figsize=(9, 5))
    plt.plot(time, ode * scale, label="C++ concentrated nonlinear ODE")
    plt.plot(time, tl * scale, linestyle="--", label="C++ Thermal Liquid DAE")
    plt.xlabel("Time (s)")
    plt.ylabel(ylabel)
    plt.title(title)
    plt.grid(True)
    plt.legend()
    plt.tight_layout()
    fig.savefig(path, dpi=160)
    plt.close(fig)


def fmt(value: float) -> str:
    if math.isnan(value):
        return "NaN"
    if abs(value) >= 1e4 or (0 < abs(value) < 1e-3):
        return f"{value:.6e}"
    return f"{value:.6f}"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--tl", type=Path, default=Path("results/thermal_liquid/thermal_liquid_network.csv"))
    parser.add_argument("--ode", type=Path, default=Path("results/ode_models/nonlinear/cylinder_all.csv"))
    parser.add_argument("--output", type=Path, default=Path("results/tl_vs_ode_validation"))
    args = parser.parse_args()

    args.output.mkdir(parents=True, exist_ok=True)
    tl = read_csv(args.tl)
    ode = read_csv(args.ode)
    time = tl["time"]
    finite_or_raise("TL time", time)

    mappings: List[Tuple[str, str, str, str, float]] = [
        ("position", "plant_position", "position", "Position (mm)", 1000.0),
        ("velocity", "plant_velocity", "velocity", "Velocity (m/s)", 1.0),
        ("pressure_a", "pressure_1", "p_a", "Pressure A (MPa absolute)", 1e-6),
        ("pressure_b", "pressure_2", "p_b", "Pressure B (MPa absolute)", 1e-6),
    ]

    metrics: Dict[str, Dict[str, object]] = {}
    for name, ode_key, tl_key, ylabel, scale in mappings:
        reference = aligned(time, ode["time"], ode[ode_key])
        candidate = tl[tl_key]
        finite_or_raise(f"ODE {name}", reference)
        finite_or_raise(f"TL {name}", candidate)
        metrics[name] = {
            "overall": metric(reference, candidate),
            "windows": window_metrics(time, reference, candidate),
        }
        save_plot(args.output / f"{name}.png", time, reference, candidate, ylabel,
                  f"EHSS {name.replace('_', ' ').title()}: ODE vs Thermal Liquid DAE", scale)

    diagnostics = {
        "tl_sample_count": int(time.size),
        "time_start_s": float(time[0]),
        "time_stop_s": float(time[-1]),
        "minimum_chamber_pressure_pa": float(min(np.min(tl["p_a"]), np.min(tl["p_b"]))),
        "minimum_valve_node_pressure_pa": float(min(np.min(tl["p_valve_p"]), np.min(tl["p_valve_t"]),
                                                   np.min(tl["p_valve_a"]), np.min(tl["p_valve_b"]))),
        "maximum_valve_constitutive_residual_m3_s": float(np.max(np.abs(tl["valve_constitutive_residual"]))),
        "maximum_manifold_storage_flow_m3_s": float(np.max(np.abs(tl["manifold_storage_flow"]))),
        "maximum_return_makeup_flow_m3_s": float(np.max(np.maximum(tl["return_makeup"], 0.0))),
        "maximum_relief_flow_m3_s": float(np.max(np.maximum(tl["relief_flow"], 0.0))),
        "position_min_m": float(np.min(tl["position"])),
        "position_max_m": float(np.max(tl["position"])),
        "temperature_a_min_k": float(np.min(tl["T_a"])),
        "temperature_a_max_k": float(np.max(tl["T_a"])),
        "temperature_b_min_k": float(np.min(tl["T_b"])),
        "temperature_b_max_k": float(np.max(tl["T_b"])),
    }

    pass_reference = {
        "position_nrmse_limit": 0.15,
        "pressure_nrmse_limit": 0.30,
        "position_nrmse_pass": bool(metrics["position"]["overall"]["nrmse_by_reference_span"] <= 0.15),
        "pressure_a_nrmse_pass": bool(metrics["pressure_a"]["overall"]["nrmse_by_reference_span"] <= 0.30),
        "pressure_b_nrmse_pass": bool(metrics["pressure_b"]["overall"]["nrmse_by_reference_span"] <= 0.30),
    }
    pass_reference["all_reference_thresholds_pass"] = all(
        pass_reference[key] for key in ["position_nrmse_pass", "pressure_a_nrmse_pass", "pressure_b_nrmse_pass"]
    )

    payload = {
        "comparison": "C++ Thermal Liquid DAE network versus C++ concentrated nonlinear cylinder_all ODE",
        "scope_warning": "This is not MATLAB/Simscape parity evidence.",
        "tl_csv": str(args.tl),
        "ode_csv": str(args.ode),
        "metrics": metrics,
        "physical_diagnostics": diagnostics,
        "project_reference_thresholds": pass_reference,
    }
    (args.output / "tl_vs_ode_validation.json").write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")

    lines = [
        "# EHSS C++ Thermal Liquid DAE 与集中参数 ODE 对比报告",
        "",
        "> 此报告仅比较本项目 C++ TL 网络与 C++ `cylinder_all` 集中参数模型。它不是 MATLAB/Simscape 一致性证据。",
        "",
        "## 1. 总体指标",
        "",
        "| 状态 | RMSE | MAE | 最大绝对误差 | NRMSE（按 ODE 跨度） | 相关系数 | TL终值 | ODE终值 |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for key in ["position", "velocity", "pressure_a", "pressure_b"]:
        m = metrics[key]["overall"]
        lines.append(
            f"| {key} | {fmt(m['rmse'])} | {fmt(m['mae'])} | {fmt(m['max_abs_error'])} | "
            f"{fmt(m['nrmse_by_reference_span'])} | {fmt(m['correlation'])} | "
            f"{fmt(m['tl_final'])} | {fmt(m['reference_final'])} |"
        )
    lines += [
        "",
        "## 2. 项目参考阈值",
        "",
        f"- 位置 NRMSE ≤ 0.15：`{pass_reference['position_nrmse_pass']}`",
        f"- A腔压力 NRMSE ≤ 0.30：`{pass_reference['pressure_a_nrmse_pass']}`",
        f"- B腔压力 NRMSE ≤ 0.30：`{pass_reference['pressure_b_nrmse_pass']}`",
        f"- 三项参考阈值全部满足：`{pass_reference['all_reference_thresholds_pass']}`",
        "",
        "这些阈值沿用项目先前的模型一致性参考目标，不是实物精度验收标准。",
        "",
        "## 3. 物理与数值诊断",
        "",
    ]
    for key, value in diagnostics.items():
        lines.append(f"- `{key}`：{fmt(float(value)) if isinstance(value, float) else value}")
    lines += [
        "",
        "## 4. 曲线",
        "",
        "![Position](position.png)",
        "",
        "![Velocity](velocity.png)",
        "",
        "![Pressure A](pressure_a.png)",
        "",
        "![Pressure B](pressure_b.png)",
        "",
        "## 5. 解释边界",
        "",
        "- TL 网络含管路惯性、管路热状态、阀口歧管控制容积、变容液压缸和隐式 DAE 步进；集中参数 ODE不含相同的内部网络状态。",
        "- 20 mL 阀口控制容积是为形成稳定指数-1 DAE而明确加入的歧管容积，不是 MATLAB模型中的直接标定参数。",
        "- 回油歧管补液支路用于保持单相 Thermal Liquid 的最低绝对压力域，不是原 Simscape框图中的一对一块映射。",
        "- 正式 MATLAB/Simscape 对齐仍需导出用户本机 `tl_state`、温度和阀芯轨迹后另行执行。",
    ]
    (args.output / "tl_vs_ode_validation.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(json.dumps({"metrics": {k: v["overall"] for k, v in metrics.items()},
                      "thresholds": pass_reference,
                      "diagnostics": diagnostics}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
