#!/usr/bin/env python3
"""Align EHSS C++ Thermal Liquid CSV against MATLAB/Simscape V17 export."""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
import numpy as np

CPP_COLUMNS = {
    "position": "position", "velocity": "velocity", "pressure_a": "p_a", "pressure_b": "p_b",
    "temperature_a": "T_a", "temperature_b": "T_b", "valve_spool": "spool", "command": "command",
}
MATLAB_COLUMNS = {
    "position": "position_m", "velocity": "velocity_m_s", "pressure_a": "pressure_a_pa",
    "pressure_b": "pressure_b_pa", "temperature_a": "temperature_a_k", "temperature_b": "temperature_b_k",
    "valve_spool": "valve_spool_m", "command": "command_m",
}
FULL_SCALE = {"position": 0.08, "velocity": None, "pressure_a": None, "pressure_b": None,
              "temperature_a": None, "temperature_b": None, "valve_spool": 8e-4, "command": 0.015}


def read_csv(path: Path) -> dict[str, np.ndarray]:
    with path.open(newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    if not rows:
        raise ValueError(f"empty CSV: {path}")
    return {name: np.array([float(row[name]) for row in rows], dtype=float) for name in rows[0]}


def metric(reference: np.ndarray, candidate: np.ndarray, full_scale: float | None) -> dict[str, float]:
    error = candidate - reference
    rmse = float(np.sqrt(np.mean(error * error)))
    mae = float(np.mean(np.abs(error)))
    maximum = float(np.max(np.abs(error)))
    span = float(full_scale if full_scale else max(np.ptp(reference), np.max(np.abs(reference)), 1e-12))
    if np.std(reference) > 1e-15 and np.std(candidate) > 1e-15:
        corr = float(np.corrcoef(reference, candidate)[0, 1])
    else:
        corr = 1.0 if np.allclose(reference, candidate) else 0.0
    return {"rmse": rmse, "mae": mae, "max_abs": maximum, "nrmse": rmse / span,
            "correlation": corr, "final_error": float(error[-1])}


def align(cpp_path: Path, simscape_path: Path, output: Path) -> dict:
    cpp = read_csv(cpp_path)
    matlab = read_csv(simscape_path)
    t_cpp = cpp["time"]
    t_ref = matlab["time_s"]
    common_start = max(t_cpp[0], t_ref[0])
    common_end = min(t_cpp[-1], t_ref[-1])
    mask = (t_ref >= common_start) & (t_ref <= common_end)
    t = t_ref[mask]
    results = {}
    aligned = {"time_s": t}
    for signal in CPP_COLUMNS:
        ref = matlab[MATLAB_COLUMNS[signal]][mask]
        candidate = np.interp(t, t_cpp, cpp[CPP_COLUMNS[signal]])
        results[signal] = metric(ref, candidate, FULL_SCALE[signal])
        aligned[f"simscape_{signal}"] = ref
        aligned[f"cpp_{signal}"] = candidate
        aligned[f"error_{signal}"] = candidate - ref
    passed = (results["position"]["nrmse"] <= 0.15 and
              results["pressure_a"]["nrmse"] <= 0.30 and
              results["pressure_b"]["nrmse"] <= 0.30)
    report = {"schema_version": "ehss-simscape-alignment/1.0", "cpp_csv": str(cpp_path),
              "simscape_csv": str(simscape_path), "sample_count": int(t.size),
              "thresholds": {"position_nrmse": 0.15, "pressure_nrmse": 0.30},
              "metrics": results, "reference_thresholds_passed": passed,
              "formal_alignment_complete": True}
    output.mkdir(parents=True, exist_ok=True)
    (output / "alignment_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    with (output / "alignment_metrics.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f); writer.writerow(["signal", "rmse", "mae", "max_abs", "nrmse", "correlation", "final_error"])
        for name, values in results.items(): writer.writerow([name] + [values[k] for k in ("rmse","mae","max_abs","nrmse","correlation","final_error")])
    with (output / "aligned_timeseries.csv").open("w", newline="", encoding="utf-8") as f:
        names = list(aligned); writer = csv.writer(f); writer.writerow(names)
        for i in range(t.size): writer.writerow([aligned[name][i] for name in names])
    return report


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--cpp", required=True, type=Path)
    parser.add_argument("--simscape", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    report = align(args.cpp, args.simscape, args.output)
    print(json.dumps(report["metrics"], indent=2))
    return 0 if report["reference_thresholds_passed"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
