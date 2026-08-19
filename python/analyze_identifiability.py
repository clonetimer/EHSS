#!/usr/bin/env python3
"""Systematic local/empirical fault-identifiability analysis for EHSS datasets.

Evidence layers:
1. local finite-difference sensitivity rank;
2. Fisher-information spectrum and condition number;
3. pairwise sensitivity-direction cosine;
4. leave-one-severity-out practical classification;
5. sensor-set ablation;
6. optional multi-experiment feature concatenation.

The result is conditional on the simulated operating experiments, fault family,
severity grid, sensor placement and noise model. It is not a global symbolic
proof for every possible EHSS operating trajectory or physical installation.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import re
from pathlib import Path
from typing import Iterable

import numpy as np

MEASUREMENT_COLUMNS = [
    "measurement_position_m",
    "measurement_velocity_m_s",
    "measurement_pressure_a_pa",
    "measurement_pressure_b_pa",
    "measurement_temperature_a_k",
    "measurement_temperature_b_k",
    "measurement_supply_pressure_pa",
    "measurement_supply_flow_m3_s",
    "measurement_valve_spool_m",
    "measurement_valve_current_a",
    "measurement_pump_speed_rad_s",
]

SENSOR_SETS = {
    "standard_6": MEASUREMENT_COLUMNS[:6],
    "extended_11": MEASUREMENT_COLUMNS,
    "diagnostic_8": [
        "measurement_position_m",
        "measurement_velocity_m_s",
        "measurement_pressure_a_pa",
        "measurement_pressure_b_pa",
        "measurement_supply_pressure_pa",
        "measurement_supply_flow_m3_s",
        "measurement_valve_spool_m",
        "measurement_pump_speed_rad_s",
    ],
}

FEATURE_NAMES = (
    "mean", "standard_deviation", "rms", "minimum",
    "maximum", "final", "linear_trend", "peak_to_peak",
)

DESIGNED_PATTERN = re.compile(r"^(?P<family>.+)_s(?P<severity>\d+)_e_(?P<experiment>.+)$")
NORMAL_PATTERN = re.compile(r"^normal(?:_s0)?(?:_e_(?P<experiment>.+))?$")
SINGLE_PATTERN = re.compile(r"^(?P<family>.+)_s(?P<severity>\d+)$")


def load_rows(path: Path) -> dict[str, np.ndarray]:
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        data: dict[str, list[float]] = {"time_s": []}
        for column in MEASUREMENT_COLUMNS:
            data[column] = []
            data[column + "_valid"] = []
        for row in reader:
            data["time_s"].append(float(row["time_s"]))
            for column in MEASUREMENT_COLUMNS:
                data[column].append(float(row[column]))
                data[column + "_valid"].append(float(row[column + "_valid"]))
    return {key: np.asarray(value, dtype=float) for key, value in data.items()}


def scenario_identity(scenario_id: str) -> tuple[str, float, str]:
    normal = NORMAL_PATTERN.match(scenario_id)
    if normal:
        return "normal", 0.0, normal.group("experiment") or "default"
    designed = DESIGNED_PATTERN.match(scenario_id)
    if designed:
        return (
            designed.group("family"),
            float(designed.group("severity")) / 100.0,
            designed.group("experiment"),
        )
    single = SINGLE_PATTERN.match(scenario_id)
    if single:
        return single.group("family"), float(single.group("severity")) / 100.0, "default"
    return scenario_id, 1.0, "default"


def channel_features(time: np.ndarray, values: np.ndarray,
                     valid: np.ndarray, start: float) -> np.ndarray:
    mask = (time >= start) & (valid > 0.5) & np.isfinite(values)
    if np.count_nonzero(mask) < 3:
        return np.full(len(FEATURE_NAMES), np.nan)
    selected_time = time[mask]
    selected_values = values[mask]
    centered_time = selected_time - np.mean(selected_time)
    denominator = max(float(np.dot(centered_time, centered_time)), 1e-30)
    slope = float(np.dot(
        centered_time, selected_values - np.mean(selected_values)) / denominator)
    return np.array([
        np.mean(selected_values),
        np.std(selected_values),
        math.sqrt(float(np.mean(selected_values * selected_values))),
        np.min(selected_values),
        np.max(selected_values),
        selected_values[-1],
        slope,
        np.ptp(selected_values),
    ], dtype=float)


def extract_features(data: dict[str, np.ndarray], columns: Iterable[str],
                     start: float) -> np.ndarray:
    features: list[float] = []
    for column in columns:
        features.extend(channel_features(
            data["time_s"], data[column], data[column + "_valid"], start))
    return np.asarray(features, dtype=float)


def normalize(vector: np.ndarray) -> np.ndarray:
    return vector / max(float(np.linalg.norm(vector)), 1e-30)


def cosine_matrix(matrix: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(matrix, axis=0)
    denominator = np.outer(norms, norms)
    return np.divide(
        matrix.T @ matrix,
        denominator,
        out=np.zeros_like(denominator),
        where=denominator > 0,
    )


def confusion_metrics(confusion: np.ndarray, classes: list[str]) -> dict:
    supports = confusion.sum(axis=1)
    recalls = np.divide(
        np.diag(confusion), supports,
        out=np.zeros(len(classes), dtype=float),
        where=supports > 0,
    )
    total = int(confusion.sum())
    accuracy = float(np.trace(confusion) / total) if total else 0.0
    active = supports > 0
    return {
        "accuracy": accuracy,
        "macro_recall": float(np.mean(recalls[active])) if np.any(active) else 0.0,
        "per_class": {
            name: {"support": int(supports[index]), "recall": float(recalls[index])}
            for index, name in enumerate(classes)
            if supports[index] > 0
        },
    }


def aggregate_experiments(records: list[dict], columns: list[str], start: float
                          ) -> tuple[list[dict], list[str]]:
    experiments = sorted({record["experiment"] for record in records})
    raw_by_experiment: dict[str, dict[str, np.ndarray]] = {}

    for experiment in experiments:
        experiment_records = [
            record for record in records if record["experiment"] == experiment
        ]
        normal = next(
            (record for record in experiment_records if record["family"] == "normal"),
            None,
        )
        if normal is None:
            raise RuntimeError(f"experiment {experiment!r} has no normal baseline")

        raw = np.vstack([
            extract_features(record["data"], columns, start)
            for record in experiment_records
        ])
        median = np.nanmedian(raw, axis=0)
        median[~np.isfinite(median)] = 0.0
        raw = np.where(np.isfinite(raw), raw, median)
        scale = np.std(raw, axis=0)
        scale[scale < 1e-12] = 1.0
        normal_index = experiment_records.index(normal)
        standardized = (raw - raw[normal_index]) / scale
        raw_by_experiment[experiment] = {
            record["scenario_id"]: standardized[index]
            for index, record in enumerate(experiment_records)
        }

    identities = sorted({
        (record["family"], record["severity"])
        for record in records if record["family"] != "normal"
    })
    samples: list[dict] = [{
        "sample_id": "normal",
        "family": "normal",
        "severity": 0.0,
        "features": np.zeros(
            len(experiments) * len(columns) * len(FEATURE_NAMES), dtype=float),
    }]

    for family, severity in identities:
        vectors = []
        for experiment in experiments:
            record = next(
                (candidate for candidate in records
                 if candidate["family"] == family and
                    candidate["severity"] == severity and
                    candidate["experiment"] == experiment),
                None,
            )
            if record is None:
                raise RuntimeError(
                    f"missing experiment {experiment!r} for {family} severity {severity}")
            vectors.append(raw_by_experiment[experiment][record["scenario_id"]])
        samples.append({
            "sample_id": f"{family}_s{int(round(severity * 100))}",
            "family": family,
            "severity": severity,
            "features": np.concatenate(vectors),
        })

    return samples, experiments


def classify_cross_severity(samples: list[dict], labels: list[str], method: str
                            ) -> tuple[np.ndarray, dict]:
    classes = ["normal"] + labels
    confusion = np.zeros((len(classes), len(classes)), dtype=int)
    normal = next(sample for sample in samples if sample["family"] == "normal")

    for test in samples:
        if test["family"] == "normal":
            continue
        templates: dict[str, np.ndarray] = {"normal": normal["features"]}
        for label in labels:
            training = [
                sample["features"] for sample in samples
                if sample["family"] == label and sample["sample_id"] != test["sample_id"]
            ]
            if method == "direction":
                templates[label] = normalize(np.mean(
                    [normalize(vector) for vector in training], axis=0))
            else:
                templates[label] = np.mean(training, axis=0)

        observation = test["features"]
        if method == "direction":
            direction = normalize(observation)
            predicted = max(
                labels,
                key=lambda label: float(np.dot(direction, templates[label])),
            )
        else:
            predicted = min(
                classes,
                key=lambda label: float(np.linalg.norm(observation - templates[label])),
            )
        confusion[classes.index(test["family"]), classes.index(predicted)] += 1

    return confusion, confusion_metrics(confusion, classes)


def practical_verdict(full_rank: bool, condition: float,
                      max_cosine: float, direction_accuracy: float) -> str:
    if not full_rank:
        return "not_locally_identifiable"
    if condition <= 100.0 and max_cosine < 0.80 and direction_accuracy >= 0.80:
        return "strong_under_tested_conditions"
    if condition <= 1000.0 and max_cosine < 0.95 and direction_accuracy >= 0.60:
        return "partially_identifiable"
    return "locally_identifiable_but_practically_confusable"


def analyze_set(records: list[dict], columns: list[str], start: float) -> dict:
    samples, experiments = aggregate_experiments(records, columns, start)
    labels = sorted({sample["family"] for sample in samples if sample["family"] != "normal"})

    sensitivities = []
    for label in labels:
        candidates = sorted(
            (sample for sample in samples if sample["family"] == label),
            key=lambda sample: sample["severity"],
        )
        low = candidates[0]
        sensitivities.append(low["features"] / max(low["severity"], 1e-12))
    sensitivity_matrix = np.column_stack(sensitivities)

    singular_values = np.linalg.svd(sensitivity_matrix, compute_uv=False)
    tolerance = max(sensitivity_matrix.shape) * np.finfo(float).eps * (
        singular_values[0] if singular_values.size else 1.0)
    rank = int(np.sum(singular_values > tolerance))
    full_rank = rank == len(labels)

    fisher_information = sensitivity_matrix.T @ sensitivity_matrix
    fisher_eigenvalues = np.linalg.eigvalsh(fisher_information)
    floor = max(fisher_eigenvalues.max(initial=0.0) * 1e-12, 1e-18)
    positive = fisher_eigenvalues[fisher_eigenvalues > floor]
    condition = float(positive.max() / positive.min()) if positive.size else math.inf

    cosine = cosine_matrix(sensitivity_matrix)
    off_diagonal = cosine.copy()
    np.fill_diagonal(off_diagonal, 0.0)
    pair_index = np.unravel_index(np.argmax(np.abs(off_diagonal)), off_diagonal.shape)
    max_cosine = float(abs(off_diagonal[pair_index]))

    centroid_confusion, centroid_metrics = classify_cross_severity(
        samples, labels, "centroid")
    direction_confusion, direction_metrics = classify_cross_severity(
        samples, labels, "direction")

    return {
        "columns": columns,
        "experiments": experiments,
        "labels": labels,
        "rank": rank,
        "fault_count": len(labels),
        "singular_values": singular_values,
        "fisher_information": fisher_information,
        "fisher_eigenvalues": fisher_eigenvalues,
        "condition_number": condition,
        "cosine": cosine,
        "max_abs_pairwise_cosine": max_cosine,
        "most_confusable_pair": [labels[pair_index[0]], labels[pair_index[1]]],
        "classes": ["normal"] + labels,
        "centroid_confusion": centroid_confusion,
        "centroid_metrics": centroid_metrics,
        "direction_confusion": direction_confusion,
        "direction_metrics": direction_metrics,
        "locally_full_rank": full_rank,
        "verdict": practical_verdict(
            full_rank, condition, max_cosine, direction_metrics["accuracy"]),
    }


def write_matrix(path: Path, row_names: Iterable[str], col_names: Iterable[str],
                 matrix: np.ndarray) -> None:
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow([""] + list(col_names))
        for name, row in zip(row_names, matrix):
            writer.writerow([name] + [f"{float(value):.17g}" for value in row])


def serializable_result(result: dict) -> dict:
    return {
        "sensor_count": len(result["columns"]),
        "sensors": result["columns"],
        "experiments": result["experiments"],
        "fault_count": result["fault_count"],
        "sensitivity_rank": result["rank"],
        "locally_full_rank": result["locally_full_rank"],
        "condition_number": result["condition_number"],
        "max_abs_pairwise_cosine": result["max_abs_pairwise_cosine"],
        "most_confusable_pair": result["most_confusable_pair"],
        "centroid_accuracy": result["centroid_metrics"]["accuracy"],
        "direction_accuracy": result["direction_metrics"]["accuracy"],
        "per_fault_direction_recall": result["direction_metrics"]["per_class"],
        "verdict": result["verdict"],
        "singular_values": result["singular_values"].tolist(),
        "fisher_eigenvalues": result["fisher_eigenvalues"].tolist(),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--fault-start", type=float, default=0.40)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)

    records: list[dict] = []
    with (args.dataset / "scenario_index.csv").open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            scenario_id = row["scenario_id"]
            family, severity, experiment = scenario_identity(scenario_id)
            records.append({
                "scenario_id": scenario_id,
                "family": family,
                "severity": severity,
                "experiment": experiment,
                "data": load_rows(
                    args.dataset / "scenarios" / scenario_id / "timeseries.csv"),
            })

    results = {
        name: analyze_set(records, columns, args.fault_start)
        for name, columns in SENSOR_SETS.items()
    }
    primary = results["extended_11"]

    write_matrix(args.output / "fisher_information.csv",
                 primary["labels"], primary["labels"], primary["fisher_information"])
    write_matrix(args.output / "pairwise_sensitivity_cosine.csv",
                 primary["labels"], primary["labels"], primary["cosine"])
    write_matrix(args.output / "confusion_matrix_centroid.csv",
                 primary["classes"], primary["classes"], primary["centroid_confusion"])
    write_matrix(args.output / "confusion_matrix_direction.csv",
                 primary["classes"], primary["classes"], primary["direction_confusion"])

    summary = {name: serializable_result(result) for name, result in results.items()}
    (args.output / "identifiability_report.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")

    lines = [
        "# EHSS Fault Identifiability Report",
        "",
        "> Scope: local and empirical identifiability under the generated operating experiments.",
        "> This is not a global symbolic proof for all trajectories, uncertainties, fault combinations or hardware.",
        "",
        f"Experiments: `{', '.join(primary['experiments'])}`.",
        "",
        "## Evidence summary",
        "",
        "| Sensor set | Sensors | Rank/faults | FIM condition | Max cosine | Centroid accuracy | Direction accuracy | Verdict |",
        "|---|---:|---:|---:|---:|---:|---:|---|",
    ]
    for name, result in results.items():
        lines.append(
            f"| {name} | {len(result['columns'])} | {result['rank']}/{result['fault_count']} | "
            f"{result['condition_number']:.6g} | {result['max_abs_pairwise_cosine']:.6f} | "
            f"{result['centroid_metrics']['accuracy']:.3%} | "
            f"{result['direction_metrics']['accuracy']:.3%} | `{result['verdict']}` |")

    lines += [
        "",
        "## Primary extended-sensor result",
        "",
        f"- Local sensitivity rank: **{primary['rank']}/{primary['fault_count']}**.",
        f"- Fisher condition number: **{primary['condition_number']:.6g}**.",
        f"- Maximum pairwise sensitivity cosine: **{primary['max_abs_pairwise_cosine']:.6f}**.",
        f"- Most confusable pair: `{primary['most_confusable_pair'][0]}` vs "
        f"`{primary['most_confusable_pair'][1]}`.",
        f"- Cross-severity centroid accuracy: **{primary['centroid_metrics']['accuracy']:.3%}**.",
        f"- Cross-severity direction accuracy: **{primary['direction_metrics']['accuracy']:.3%}**.",
        f"- Conservative verdict: **`{primary['verdict']}`**.",
        "",
        "## Per-fault cross-severity recall",
        "",
        "| Fault family | Recall | Held-out severities |",
        "|---|---:|---:|",
    ]
    recalls = primary["direction_metrics"]["per_class"]
    for label in primary["labels"]:
        entry = recalls.get(label, {"recall": 0.0, "support": 0})
        lines.append(f"| {label} | {entry['recall']:.3%} | {entry['support']} |")

    lines += [
        "",
        "## Interpretation",
        "",
        "1. Full rank supports local weak identifiability only.",
        "2. Fisher conditioning estimates local noise amplification.",
        "3. Pairwise cosine exposes nearly parallel fault signatures.",
        "4. Cross-severity classification is retained as the practical negative/positive test.",
        "5. Multi-experiment concatenation tests whether additional excitation resolves confusable fault pairs.",
        "6. Real-hardware identifiability still requires uncertainty, unmodelled dynamics and experimental data.",
        "",
        "## Conservative verdict thresholds",
        "",
        "- Strong: full rank, condition <= 100, max cosine < 0.80, direction accuracy >= 80%.",
        "- Partial: full rank, condition <= 1000, max cosine < 0.95, direction accuracy >= 60%.",
        "- Practically confusable: full rank but practical thresholds not met.",
        "- Not locally identifiable: rank deficient.",
        "",
    ]
    (args.output / "IDENTIFIABILITY_REPORT.md").write_text(
        "\n".join(lines), encoding="utf-8")
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
