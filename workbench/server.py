#!/usr/bin/env python3
"""Local EHSS workbench backed by the real C++ Thermal Liquid CLI.

No simulation equations are reimplemented here. Each run invokes ehss_tl_cli and
serves the CSV/summary produced by the native kernel.
"""
from __future__ import annotations

import argparse
import bisect
import csv
import ctypes
import json
import math
import os
import platform
from pathlib import Path
import shutil
import subprocess
import sys
import threading
import time
import uuid
import zipfile
import hashlib
import html
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

# The Windows embeddable Python runtime may not prepend the script directory to sys.path.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from parameters import GROUPS, GROUP_FOR_ID, PARAMETERS


ROOT = Path(__file__).resolve().parents[1]
STATIC = Path(__file__).resolve().parent / "static"
RUNS = ROOT / "results" / "workbench"
DATASETS = RUNS / "datasets"
PARAMETER_PROFILES = RUNS / "parameter_profiles"
EXPERIMENTS = RUNS / "experiments"
NATIVE_LOCK = threading.Lock()
DATASET_LOCK = threading.Lock()
DATASET_RUNNING = False
LIVE_LOCK = threading.Lock()
LIVE_STATE: dict = {"status": "idle", "history": []}
DATASET_MODES = {
    "default": ("默认诊断集", []),
    "identifiability": ("单激励可辨识性集", ["--identifiability"]),
    "designed": ("多激励可辨识性集", ["--identifiability-designed"]),
    "classification": ("分类训练评估集", ["--classification"]),
}
CHANNELS = {
    "position": ("position", "位移", "m"),
    "velocity": ("velocity", "速度", "m/s"),
    "pressure_a": ("p_a", "A 腔压力", "Pa"),
    "pressure_b": ("p_b", "B 腔压力", "Pa"),
    "supply_pressure": ("pump_outlet_pressure", "泵出口压力", "Pa"),
    "flow_supply": ("q_supply", "供油流量", "m³/s"),
    "spool": ("spool", "阀芯位移", "m"),
    "coil_current": ("valve_coil_current", "阀线圈电流", "A"),
    "command": ("command", "作动器位置指令", "m"),
}
RUN_LOCK = threading.Lock()
RUNNING = False
FAULT_TYPES = {
    "none": "无故障",
    "valve_internal_leakage": "方向阀内泄漏",
    "valve_coil_resistance": "阀线圈电阻增加",
    "valve_spool_friction": "阀芯摩擦增加",
    "valve_asymmetry": "阀口不对称",
    "cylinder_internal_leakage": "液压缸内泄漏",
    "cylinder_external_leakage": "液压缸外泄漏",
    "cylinder_friction": "液压缸摩擦增加",
    "supply_pipe_blockage": "供油管堵塞",
    "filter_blockage": "过滤器堵塞",
    "pump_vol_efficiency": "泵容积效率下降",
    "pump_leakage": "泵内泄漏增加",
    "pump_speed_loss": "泵转速下降",
    "pump_regulator_drift": "泵调压漂移",
}
PUMP_FAULTS = {"pump_vol_efficiency", "pump_leakage", "pump_speed_loss", "pump_regulator_drift"}


def cli_path(build_dir: Path) -> Path:
    name = "ehss_tl_cli.exe" if os.name == "nt" else "ehss_tl_cli"
    candidate = build_dir / name
    if candidate.is_file():
        return candidate
    candidate = build_dir / "Release" / name
    if candidate.is_file():
        return candidate
    candidate = build_dir / "bin" / name
    if candidate.is_file():
        return candidate
    raise FileNotFoundError(
        f"找不到 {name}：请先使用 CMake 构建 EHSS，当前构建目录为 {build_dir}"
    )


def finite_number(value: object, name: str, low: float, high: float) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{name} 必须是数字") from None
    if not math.isfinite(number) or not low <= number <= high:
        raise ValueError(f"{name} 必须在 {low:g} 到 {high:g} 之间")
    return number


def load_run(run_dir: Path) -> dict:
    summary_path = run_dir / "thermal_liquid_network_summary.json"
    csv_path = run_dir / "thermal_liquid_network.csv"
    if not summary_path.is_file() or not csv_path.is_file():
        raise FileNotFoundError("运行结果文件不完整")
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    rows = []
    with csv_path.open("r", encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream)
        for row in reader:
            rows.append(row)
    if not rows:
        raise ValueError("仿真没有生成采样数据")
    stride = max(1, math.ceil(len(rows) / 1800))
    sampled = rows[::stride]
    if sampled[-1] is not rows[-1]:
        sampled.append(rows[-1])
    raw_time = [float(row["time"]) for row in rows]
    if any(not math.isfinite(value) for value in raw_time):
        raise ValueError("运行结果时间轴包含非有限值")
    if any(right <= left for left, right in zip(raw_time, raw_time[1:])):
        raise ValueError("运行结果时间轴必须严格递增")
    series = {}
    raw_series = {}
    for key, (column, label, unit) in CHANNELS.items():
        raw_values = []
        for row in rows:
            try:
                value = float(row[column])
            except (KeyError, ValueError, TypeError):
                value = None
            raw_values.append(value if value is not None and math.isfinite(value) else None)
        raw_series[key] = {"label": label, "unit": unit, "values": raw_values}
        series[key] = {
            "label": label, "unit": unit,
            "values": [raw_values[index] for index in range(len(rows)) if index % stride == 0]
        }
        if len(series[key]["values"]) != len(sampled):
            series[key]["values"].append(raw_values[-1])
    return {
        "summary": summary,
        "time": [float(row["time"]) for row in sampled],
        "series": series,
        "raw_time": raw_time,
        "raw_series": raw_series,
        "sample_count": len(rows),
        "raw_sample_count": len(rows),
    }




def dataset_cli_path(build_dir: Path) -> Path:
    name = "ehss_dataset_cli.exe" if os.name == "nt" else "ehss_dataset_cli"
    for candidate in (build_dir / name, build_dir / "Release" / name, build_dir / "bin" / name):
        if candidate.is_file():
            return candidate
    raise FileNotFoundError(f"找不到 {name}：请先构建 EHSS")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def canonical_json_sha256(payload: object) -> str:
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def write_json_atomic(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(path)


def audit_dataset(root: Path) -> dict:
    manifest_path = root / "dataset_manifest.json"
    index_path = root / "scenario_index.csv"
    if not manifest_path.is_file() or not index_path.is_file():
        raise ValueError("数据集缺少 manifest 或 scenario_index")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("schema_version") != "ehss-diagnosis-dataset/1.3":
        raise ValueError("数据集协议版本不匹配")
    if manifest.get("finite") is not True:
        raise ValueError("C++ 数据集生成器报告存在非有限结果")
    required_measurement = {
        f"measurement_{name}" for name in (
            "position_m", "velocity_m_s", "pressure_a_pa", "pressure_b_pa",
            "temperature_a_k", "temperature_b_k", "supply_pressure_pa",
            "supply_flow_m3_s", "valve_spool_m", "valve_current_a", "pump_speed_rad_s",
        )
    }
    scenario_count = 0
    sample_count = 0
    splits: dict[str, int] = {}
    fault_scenarios = 0
    fault_modes: dict[str, int] = {}
    task_profiles: dict[str, int] = {}
    measurement_valid_counts = {name: 0 for name in required_measurement}
    measurement_updated_counts = {name: 0 for name in required_measurement}
    measurement_row_count = 0
    seen: set[str] = set()
    with index_path.open("r", encoding="utf-8", newline="") as stream:
        index = csv.DictReader(stream)
        expected = {"scenario_id", "split", "sample_count", "finite", "path"}
        if not expected.issubset(set(index.fieldnames or [])):
            raise ValueError("scenario_index 缺少必需字段")
        for item in index:
            scenario_id = item["scenario_id"]
            if not scenario_id or scenario_id in seen:
                raise ValueError(f"场景 ID 为空或重复：{scenario_id}")
            seen.add(scenario_id)
            if item["finite"] != "1":
                raise ValueError(f"场景 {scenario_id} 非有限")
            scenario_dir = root / "scenarios" / scenario_id
            metadata_path = scenario_dir / "metadata.json"
            timeseries_path = scenario_dir / "timeseries.csv"
            if not metadata_path.is_file() or not timeseries_path.is_file():
                raise ValueError(f"场景 {scenario_id} 缺少 metadata 或 timeseries")
            metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
            required_metadata = {
                "schema_version", "model_version", "parameter_profile", "experiment_id",
                "task_id", "scenario_id", "split", "seed", "faults", "sensors",
                "sample_count", "finite",
            }
            if not required_metadata.issubset(metadata):
                raise ValueError(f"场景 {scenario_id} 元数据缺少必需字段")
            if metadata.get("schema_version") != manifest["schema_version"] or metadata.get("finite") is not True:
                raise ValueError(f"场景 {scenario_id} 元数据协议或 finite 标记异常")
            if metadata.get("scenario_id") != scenario_id or metadata.get("split") != item["split"]:
                raise ValueError(f"场景 {scenario_id} 元数据 ID 或 split 不一致")
            if metadata.get("parameter_profile") not in ("simscape_compatible", "diagnosis_extended", "custom"):
                raise ValueError(f"场景 {scenario_id} 参数档无效")
            if metadata.get("split") not in ("train", "val", "validation", "test", "test_unseen", "identifiability"):
                raise ValueError(f"场景 {scenario_id} split 标签不符合数据协议")
            sensors = metadata.get("sensors")
            if not isinstance(sensors, list) or len(sensors) != 11 or len({sensor.get("channel") for sensor in sensors}) != 11:
                raise ValueError(f"场景 {scenario_id} 传感器配置不完整或通道重复")
            task_id = metadata.get("task_id", "unknown")
            task_profiles[task_id] = task_profiles.get(task_id, 0) + 1
            for fault in metadata.get("faults", []):
                label = f"{fault.get('target', 'unknown')} / {fault.get('mode', 'unknown')}"
                fault_modes[label] = fault_modes.get(label, 0) + 1
            with timeseries_path.open("r", encoding="utf-8", newline="") as csv_stream:
                reader = csv.DictReader(csv_stream)
                fields = set(reader.fieldnames or [])
                if not required_measurement.issubset(fields):
                    raise ValueError(f"场景 {scenario_id} 缺少测量通道")
                measurement_fields = {name for name in fields if name.startswith("measurement_") and not name.endswith(("_valid", "_updated"))}
                truth_fields = {name for name in fields if name.startswith("truth_")}
                if not truth_fields or measurement_fields & truth_fields:
                    raise ValueError(f"场景 {scenario_id} measurement/truth 字段混淆或缺失")
                validity_fields = {f"{name}_valid" for name in measurement_fields}
                update_fields = {f"{name}_updated" for name in measurement_fields}
                if not validity_fields.issubset(fields) or not update_fields.issubset(fields):
                    raise ValueError(f"场景 {scenario_id} 缺少 measurement valid/updated 标记")
                rows = 0
                for row in reader:
                    rows += 1
                    for name in truth_fields:
                        value = float(row[name])
                        if not math.isfinite(value):
                            raise ValueError(f"场景 {scenario_id} truth 通道 {name} 出现非有限值")
                    measurement_row_count += 1
                    for name in measurement_fields:
                        valid = row[f"{name}_valid"]
                        updated = row[f"{name}_updated"]
                        if valid not in ("0", "1") or updated not in ("0", "1"):
                            raise ValueError(f"场景 {scenario_id} 测量有效性/更新标记非法：{name}")
                        if valid == "1":
                            measurement_valid_counts[name] += 1
                            if not math.isfinite(float(row[name])):
                                raise ValueError(f"场景 {scenario_id} 有效测量值非有限：{name}")
                        if updated == "1":
                            measurement_updated_counts[name] += 1
                if rows != int(metadata.get("sample_count", -1)) or rows != int(item["sample_count"]):
                    raise ValueError(f"场景 {scenario_id} 采样数与索引/元数据不一致")
            scenario_count += 1
            sample_count += rows
            split = item["split"]
            splits[split] = splits.get(split, 0) + 1
            if metadata.get("faults"):
                fault_scenarios += 1
    if scenario_count != int(manifest.get("scenario_count", -1)):
        raise ValueError("manifest 场景数与索引不一致")
    if sample_count != int(manifest.get("sample_count", -1)):
        raise ValueError("manifest 样本数与索引不一致")
    return {
        "passed": True,
        "schema_version": manifest["schema_version"],
        "scenario_count": scenario_count,
        "sample_count": sample_count,
        "fault_scenarios": fault_scenarios,
        "fault_modes": fault_modes,
        "task_profiles": task_profiles,
        "splits": splits,
        "measurement_valid_ratio": {name: round(count / measurement_row_count, 6) for name, count in measurement_valid_counts.items()} if measurement_row_count else {},
        "measurement_update_ratio": {name: round(count / measurement_row_count, 6) for name, count in measurement_updated_counts.items()} if measurement_row_count else {},
        "measurement_truth_separated": True,
        "truth_values_finite": True,
    }


def build_dataset_archive(root: Path, archive_path: Path, audit: dict) -> dict:
    files = sorted(path for path in root.rglob("*") if path.is_file() and path.name not in {"workbench_audit.json", "dataset.zip"})
    checksums = {}
    for path in files:
        digest = hashlib.sha256()
        with path.open("rb") as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(block)
        checksums[path.relative_to(root).as_posix()] = digest.hexdigest()
    audit_payload = {**audit, "sha256": checksums}
    write_json_atomic(root / "workbench_audit.json", audit_payload)
    with zipfile.ZipFile(archive_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for path in sorted(p for p in root.rglob("*") if p.is_file() and p != archive_path):
            archive.write(path, path.relative_to(root.parent).as_posix())
    return audit_payload


def dataset_worker(job_id: str, executable: Path, mode: str, stop: float, output_dt: float,
                   scenario_id: str | None, expected_scenarios: int) -> None:
    global DATASET_RUNNING
    job_dir = DATASETS / job_id
    output_dir = job_dir / "dataset"
    job_path = job_dir / "job.json"
    started = time.time()
    state = {
        "dataset_id": job_id, "name": DATASET_MODES[mode][0], "mode": mode,
        "status": "running", "scenario_count_expected": expected_scenarios,
        "stop_time": stop, "output_dt": output_dt, "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    write_json_atomic(job_path, state)
    command = [str(executable), "--output", str(output_dir), "--stop", str(stop), "--output-dt", str(output_dt)]
    command.extend(DATASET_MODES[mode][1])
    if scenario_id:
        command.extend(["--scenario", scenario_id])
    try:
        with NATIVE_LOCK:
            completed = subprocess.run(command, cwd=ROOT, capture_output=True, text=True,
                                       timeout=3600, check=False)
        (job_dir / "generator.log").write_text(
            (completed.stdout or "") + "\n" + (completed.stderr or ""), encoding="utf-8"
        )
        if completed.returncode != 0:
            raise RuntimeError((completed.stderr or completed.stdout or "数据集生成失败")[-5000:])
        audit = audit_dataset(output_dir)
        archive_path = job_dir / "dataset.zip"
        audit = build_dataset_archive(output_dir, archive_path, audit)
        state.update({
            "status": "completed", "audit": audit,
            "elapsed_seconds": round(time.time() - started, 3),
            "archive_size_bytes": archive_path.stat().st_size,
            "download_url": f"/api/datasets/{job_id}/download",
        })
    except Exception as exc:
        state.update({"status": "failed", "error": str(exc), "elapsed_seconds": round(time.time() - started, 3)})
    finally:
        write_json_atomic(job_path, state)
        with DATASET_LOCK:
            DATASET_RUNNING = False


def prepare_dataset_job(payload: dict, build_dir: Path) -> dict:
    mode = payload.get("mode", "default")
    if mode not in DATASET_MODES:
        raise ValueError("不支持的数据集模式")
    stop = finite_number(payload.get("stop_time", 0.8), "数据集仿真时长", 0.05, 3.0)
    output_dt = finite_number(payload.get("output_dt", 0.01), "数据集输出间隔", 0.001, 0.05)
    if stop / output_dt > 3000:
        raise ValueError("单场景采样点数不能超过 3001")
    scenario_id = payload.get("scenario_id") or None
    if scenario_id is not None and (not isinstance(scenario_id, str) or not scenario_id.replace("_", "").isalnum()):
        raise ValueError("场景 ID 格式无效")
    executable = dataset_cli_path(build_dir)
    list_command = [str(executable), "--list", "--stop", str(stop), "--output-dt", str(output_dt)]
    list_command.extend(DATASET_MODES[mode][1])
    listed = subprocess.run(list_command, cwd=ROOT, capture_output=True, text=True, timeout=60, check=False)
    if listed.returncode != 0:
        raise RuntimeError((listed.stderr or listed.stdout or "无法读取场景清单")[-3000:])
    scenario_ids = [line.strip() for line in listed.stdout.splitlines() if line.strip()]
    if scenario_id:
        scenario_ids = [value for value in scenario_ids if value == scenario_id]
        if not scenario_ids:
            raise ValueError("指定场景不属于当前数据集模式")
    scenario_count = len(scenario_ids)
    if scenario_count == 0:
        raise ValueError("当前模式没有可生成场景")
    if scenario_count > 1000:
        raise ValueError(f"本地工作台单批最多生成 1000 个场景；当前模式需要 {scenario_count} 个")
    estimated_samples = scenario_count * (math.ceil(stop / output_dt) + 1)
    if estimated_samples > 2_000_000:
        raise ValueError(f"预计采样点 {estimated_samples} 超过工作台单批上限 2000000")
    return {
        "executable": executable, "mode": mode, "stop": stop, "output_dt": output_dt,
        "scenario_id": scenario_id, "scenario_count": scenario_count,
    }




class _LiveStepReport(ctypes.Structure):
    _fields_ = [
        ("accepted", ctypes.c_int), ("attempted_step", ctypes.c_double),
        ("suggested_step", ctypes.c_double), ("error_norm", ctypes.c_double),
        ("newton_converged", ctypes.c_int), ("newton_iterations", ctypes.c_size_t),
        ("newton_residual_norm", ctypes.c_double),
    ]


class _LiveFaultEvent(ctypes.Structure):
    _fields_ = [
        ("id", ctypes.c_char * 64), ("target", ctypes.c_int), ("mode", ctypes.c_int),
        ("profile", ctypes.c_int), ("start_time_s", ctypes.c_double),
        ("end_time_s", ctypes.c_double), ("severity", ctypes.c_double),
        ("value", ctypes.c_double), ("time_constant_s", ctypes.c_double),
        ("period_s", ctypes.c_double), ("duty_cycle", ctypes.c_double),
        ("seed", ctypes.c_ulonglong),
    ]


LIVE_FAULTS = {
    "valve_internal_leakage": (0, 0, 0.0),
    "valve_coil_resistance": (0, 24, 0.0),
    "valve_spool_friction": (0, 28, 0.0),
    "valve_asymmetry": (0, 27, 0.0),
    "cylinder_internal_leakage": (5, 0, 0.0),
    "cylinder_external_leakage": (5, 1, 0.0),
    "cylinder_friction": (5, 7, 0.0),
    "supply_pipe_blockage": (1, 6, 0.0),
    "filter_blockage": (10, 6, 0.0),
    "pump_vol_efficiency": (19, 20, 0.0),
    "pump_leakage": (19, 23, 0.0),
    "pump_speed_loss": (20, 22, 0.0),
    "pump_regulator_drift": (21, 29, -0.2),
}
LIVE_COMMANDS = {"step": 0, "ramp": 1, "sine": 2, "doublet": 3, "multistep": 4, "random": 5}
LIVE_FAULT_PROFILES = {"step": 0, "ramp": 1, "exponential": 2, "pulse": 3, "intermittent": 4}


def live_library_path(build_dir: Path) -> Path:
    names = ("ehss.dll", "libehss.dll", "libehss.so", "libehss.dylib")
    candidates = [build_dir / name for name in names]
    candidates += [build_dir / "Release" / name for name in names]
    candidates += [build_dir / "bin" / name for name in names]
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    raise FileNotFoundError("找不到 EHSS C ABI 动态库（ehss.dll / libehss.so），请重新构建 EHSS_BUILD_SHARED=ON")


def read_default_parameters(build_dir: Path, profile: str) -> dict[int, float]:
    """通过 C ABI 读取指定档案的 55 个部件物理参数默认值。"""
    library = ctypes.CDLL(str(live_library_path(build_dir).resolve()))
    library.ehss_last_error.restype = ctypes.c_char_p
    library.ehss_tl_session_create.restype = ctypes.c_void_p
    library.ehss_tl_session_set_model_profile.argtypes = [ctypes.c_void_p, ctypes.c_int]
    library.ehss_tl_session_get_parameter.argtypes = [
        ctypes.c_void_p, ctypes.c_int, ctypes.POINTER(ctypes.c_double)
    ]
    library.ehss_tl_session_destroy.argtypes = [ctypes.c_void_p]
    handle = library.ehss_tl_session_create()
    if not handle:
        raise RuntimeError((library.ehss_last_error() or b"session create failed").decode("utf-8", "replace"))
    values: dict[int, float] = {}
    try:
        library.ehss_tl_session_set_model_profile(handle, 0 if profile == "simscape" else 1)
        for parameter_id in range(55):
            out = ctypes.c_double()
            code = library.ehss_tl_session_get_parameter(handle, parameter_id, ctypes.byref(out))
            if code != 0:
                raise RuntimeError(f"读取参数 {parameter_id} 失败（C ABI 返回 {code}）")
            values[parameter_id] = out.value
    finally:
        library.ehss_tl_session_destroy(handle)
    return values


def model_parameters_payload(build_dir: Path, profile: str) -> dict:
    defaults = read_default_parameters(build_dir, profile)
    return {
        "profile": profile,
        "profile_name": "Simscape 对齐档" if profile == "simscape" else "诊断扩展档",
        "groups": [
            {
                "id": group_id,
                "label": label,
                "description": description,
                "parameters": [
                    {
                        "id": parameter_id,
                        "name": name,
                        "unit": unit,
                        "minimum": minimum,
                        "maximum": maximum,
                        "step": step,
                        "default": defaults[parameter_id],
                    }
                    for parameter_id, name, unit, minimum, maximum, step in PARAMETERS
                    if GROUP_FOR_ID[parameter_id] == group_id
                ],
            }
            for group_id, label, description in GROUPS
        ],
    }


class NativeLiveSession:
    """Thin stdlib-only ctypes adapter to the existing C++ ThermalLiquidSession."""
    def __init__(self, library: Path, profile: str, payload: dict):
        self.lib = ctypes.CDLL(str(library.resolve()))
        ptr = ctypes.POINTER(ctypes.c_double)
        self.lib.ehss_last_error.restype = ctypes.c_char_p
        self.lib.ehss_tl_session_create.restype = ctypes.c_void_p
        self.lib.ehss_tl_session_set_model_profile.argtypes = [ctypes.c_void_p, ctypes.c_int]
        self.lib.ehss_tl_session_set_parameter.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_double]
        self.lib.ehss_tl_session_add_fault.argtypes = [ctypes.c_void_p, ctypes.POINTER(_LiveFaultEvent)]
        self.lib.ehss_tl_session_step_adaptive.argtypes = [ctypes.c_void_p, ctypes.c_double, ctypes.POINTER(_LiveStepReport)]
        self.lib.ehss_tl_session_time.argtypes = [ctypes.c_void_p]
        self.lib.ehss_tl_session_time.restype = ctypes.c_double
        self.lib.ehss_tl_session_get_state.argtypes = [ctypes.c_void_p, ptr, ptr]
        self.lib.ehss_tl_session_get_input.argtypes = [ctypes.c_void_p, ptr]
        self.lib.ehss_tl_session_get_diagnostics.argtypes = [ctypes.c_void_p, ptr]
        self.lib.ehss_tl_session_destroy.argtypes = [ctypes.c_void_p]
        self.handle = self.lib.ehss_tl_session_create()
        if not self.handle:
            raise RuntimeError(self.error())
        try:
            self.check(self.lib.ehss_tl_session_set_model_profile(self.handle, 0 if profile == "simscape" else 1))
            settings = [
                (55, float(LIVE_COMMANDS[payload["command_profile"]])),
                (56, payload["command_start"]), (57, payload["command_before"]),
                (58, payload["command_after"]), (59, payload["command_amplitude"]),
                (60, payload["command_frequency"]), (61, payload["command_rate"]),
                (62, payload["command_phase"]), (63, float(payload["command_seed"])),
            ]
            for parameter_id, value in settings:
                self.check(self.lib.ehss_tl_session_set_parameter(self.handle, parameter_id, float(value)))
            if payload["fault_type"] != "none":
                target, mode, value = LIVE_FAULTS[payload["fault_type"]]
                event = _LiveFaultEvent()
                event.id = payload["fault_type"].encode("ascii")
                event.target, event.mode = target, mode
                event.profile = LIVE_FAULT_PROFILES[payload["fault_profile"]]
                event.start_time_s = payload["fault_start"]
                event.end_time_s = payload["fault_end"]
                event.severity = payload["fault_severity"]
                event.value = value
                event.time_constant_s, event.period_s, event.duty_cycle = 0.25, 0.25, 0.5
                event.seed = payload["command_seed"]
                self.check(self.lib.ehss_tl_session_add_fault(self.handle, ctypes.byref(event)))
        except Exception:
            self.close()
            raise

    def error(self) -> str:
        raw = self.lib.ehss_last_error()
        return raw.decode("utf-8", errors="replace") if raw else "unknown C ABI error"

    def check(self, code: int) -> None:
        if code != 0:
            raise RuntimeError(self.error())

    @property
    def time(self) -> float:
        return float(self.lib.ehss_tl_session_time(self.handle))

    def step(self, maximum_advance: float) -> None:
        report = _LiveStepReport()
        self.check(self.lib.ehss_tl_session_step_adaptive(self.handle, maximum_advance, ctypes.byref(report)))

    def snapshot(self) -> dict:
        differential = (ctypes.c_double * 26)()
        algebraic = (ctypes.c_double * 4)()
        inputs = (ctypes.c_double * 4)()
        diagnostics = (ctypes.c_double * 63)()
        self.check(self.lib.ehss_tl_session_get_state(self.handle, differential, algebraic))
        self.check(self.lib.ehss_tl_session_get_input(self.handle, inputs))
        self.check(self.lib.ehss_tl_session_get_diagnostics(self.handle, diagnostics))
        return {
            "time": self.time,
            "command": inputs[0], "supply_pressure": inputs[1],
            "position": differential[12], "velocity": differential[13],
            "pressure_a": differential[8], "pressure_b": differential[9],
            "spool": differential[14], "pump_speed": differential[22],
            "coil_current": differential[24], "flow_supply": diagnostics[4],
            "pump_pressure": diagnostics[45],
        }

    def close(self) -> None:
        if getattr(self, "handle", None):
            self.lib.ehss_tl_session_destroy(self.handle)
            self.handle = None


def live_worker(session: NativeLiveSession, stop_time: float, speed: float) -> None:
    global LIVE_STATE
    target_time = 0.0
    last_wall = time.monotonic()
    last_publish = -1.0
    try:
        while True:
            with LIVE_LOCK:
                status = LIVE_STATE.get("status")
                if status in ("stopping", "stopped"):
                    break
                paused = status == "paused"
            now = time.monotonic()
            if paused:
                last_wall = now
                time.sleep(0.05)
                continue
            target_time = min(stop_time, target_time + max(0.0, now - last_wall) * speed)
            last_wall = now
            steps = 0
            while session.time + 1e-12 < target_time and steps < 5000:
                with NATIVE_LOCK:
                    session.step(min(0.002, target_time - session.time))
                steps += 1
            snapshot = session.snapshot()
            with LIVE_LOCK:
                LIVE_STATE["simulation_time"] = snapshot["time"]
                LIVE_STATE["snapshot"] = snapshot
                if snapshot["time"] - last_publish >= 0.04 or snapshot["time"] >= stop_time:
                    LIVE_STATE["history"].append(snapshot)
                    LIVE_STATE["history"] = LIVE_STATE["history"][-600:]
                    last_publish = snapshot["time"]
                LIVE_STATE["steps_last_tick"] = steps
            if snapshot["time"] >= stop_time - 1e-9:
                with LIVE_LOCK:
                    LIVE_STATE["status"] = "completed"
                break
            time.sleep(0.01)
        with LIVE_LOCK:
            if LIVE_STATE.get("status") == "stopping":
                LIVE_STATE["status"] = "stopped"
    except Exception as exc:
        with LIVE_LOCK:
            LIVE_STATE["status"] = "failed"
            LIVE_STATE["error"] = str(exc)
    finally:
        session.close()


class Handler(BaseHTTPRequestHandler):
    build_dir: Path = ROOT / "build-release"

    def log_message(self, fmt: str, *args) -> None:
        print("[EHSS Workbench] " + fmt % args)

    def send_json(self, value: object, status: int = 200) -> None:
        body = json.dumps(value, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        if path == "/api/datasets":
            DATASETS.mkdir(parents=True, exist_ok=True)
            jobs = []
            for job_path in sorted(DATASETS.glob("*/job.json"), key=lambda p: p.stat().st_mtime, reverse=True):
                try:
                    jobs.append(json.loads(job_path.read_text(encoding="utf-8")))
                except (OSError, json.JSONDecodeError):
                    continue
            self.send_json({"datasets": jobs[:30]})
            return
        if path.startswith("/api/datasets/"):
            parts = path.strip("/").split("/")
            if len(parts) < 3 or len(parts) > 5 or not parts[2].isalnum():
                self.send_json({"error": "无效的数据集 ID"}, 400)
                return
            job_dir = DATASETS / parts[2]
            dataset_root = job_dir / "dataset"
            if len(parts) == 4 and parts[3] == "download":
                archive = job_dir / "dataset.zip"
                if not archive.is_file():
                    self.send_json({"error": "数据集压缩包尚未生成"}, 404)
                    return
                body = archive.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "application/zip")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Content-Disposition", f'attachment; filename="EHSS_dataset_{parts[2]}.zip"')
                self.end_headers()
                self.wfile.write(body)
                return
            if len(parts) == 4 and parts[3] == "scenarios":
                try:
                    index_path = dataset_root / "scenario_index.csv"
                    if not index_path.is_file():
                        raise FileNotFoundError
                    with index_path.open("r", encoding="utf-8", newline="") as stream:
                        scenarios = list(csv.DictReader(stream))
                    self.send_json({"dataset_id": parts[2], "scenarios": scenarios})
                except FileNotFoundError:
                    self.send_json({"error": "数据集场景索引尚未生成"}, 404)
                except (OSError, csv.Error) as exc:
                    self.send_json({"error": str(exc)}, 500)
                return
            if len(parts) == 5 and parts[3] == "scenarios":
                scenario_id = parts[4]
                if not scenario_id.replace("_", "").isalnum():
                    self.send_json({"error": "无效的场景 ID"}, 400)
                    return
                query = parse_qs(urlparse(self.path).query)
                view = query.get("view", ["measurement"])[0]
                if view not in ("measurement", "truth"):
                    self.send_json({"error": "view 只能是 measurement 或 truth"}, 400)
                    return
                scenario_dir = dataset_root / "scenarios" / scenario_id
                csv_path = scenario_dir / "timeseries.csv"
                metadata_path = scenario_dir / "metadata.json"
                try:
                    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
                    with csv_path.open("r", encoding="utf-8", newline="") as stream:
                        reader = csv.DictReader(stream)
                        fields = reader.fieldnames or []
                        if view == "measurement":
                            selected = [name for name in fields if name.startswith("measurement_") and not name.endswith(("_valid", "_updated"))]
                        else:
                            selected = [name for name in fields if name.startswith("truth_")]
                        if not selected:
                            raise ValueError("所选视图没有可用通道")
                        rows = list(reader)
                    stride = max(1, math.ceil(len(rows) / 1800))
                    sampled = rows[::stride]
                    if sampled and sampled[-1] is not rows[-1]:
                        sampled.append(rows[-1])
                    channels = {}
                    for name in selected:
                        values = []
                        for row in sampled:
                            try:
                                value = float(row[name])
                            except (ValueError, TypeError):
                                value = None
                            values.append(value if value is not None and math.isfinite(value) else None)
                        channel = name.removeprefix("measurement_").removeprefix("truth_")
                        valid = [row.get(name + "_valid") == "1" for row in sampled] if view == "measurement" else None
                        updated = [row.get(name + "_updated") == "1" for row in sampled] if view == "measurement" else None
                        channels[channel] = {"label": channel, "values": values, "valid": valid, "updated": updated}
                    self.send_json({
                        "dataset_id": parts[2], "scenario": metadata, "view": view,
                        "time": [float(row["time_s"]) for row in sampled], "channels": channels,
                    })
                except FileNotFoundError:
                    self.send_json({"error": "场景文件不存在"}, 404)
                except (OSError, ValueError, json.JSONDecodeError, csv.Error) as exc:
                    self.send_json({"error": str(exc)}, 500)
                return
            try:
                self.send_json(json.loads((job_dir / "job.json").read_text(encoding="utf-8")))
            except FileNotFoundError:
                self.send_json({"error": "数据集任务不存在"}, 404)
            except (OSError, json.JSONDecodeError) as exc:
                self.send_json({"error": str(exc)}, 500)
            return
        if path.startswith("/api/components/") and path.endswith("/datasets"):
            parts = path.strip("/").split("/")
            component_id = parts[2] if len(parts) == 4 else ""
            registry_path = Path(__file__).resolve().parent / "device_registry.json"
            try:
                registry = json.loads(registry_path.read_text(encoding="utf-8"))
                component = next((item for item in registry["components"] if item["id"] == component_id), None)
                if component is None:
                    self.send_json({"error": "未知设备部件"}, 404)
                    return
                target_components = {
                    "directional_valve": "valve", "valve_spool_sensor": "valve",
                    "actuator": "cylinder", "relief_valve": "relief",
                    "supply_filter": "filter", "supply_accumulator": "accumulator",
                    "supply_pump": "pump", "pump_motor": "pump", "pump_regulator": "pump",
                    "supply_pipe": "reservoir", "return_pipe": "reservoir",
                    "a_pipe": "reservoir", "b_pipe": "reservoir", "fluid": "reservoir",
                    "position_sensor": "sensors", "velocity_sensor": "sensors",
                    "pressure_a_sensor": "sensors", "pressure_b_sensor": "sensors",
                    "temperature_a_sensor": "sensors", "temperature_b_sensor": "sensors",
                    "supply_pressure_sensor": "sensors", "supply_flow_sensor": "sensors",
                    "valve_current_sensor": "sensors", "pump_speed_sensor": "sensors",
                }
                related = []
                for job_path in sorted(DATASETS.glob("*/job.json"), key=lambda item: item.stat().st_mtime, reverse=True):
                    try:
                        job = json.loads(job_path.read_text(encoding="utf-8"))
                        if job.get("status") != "completed":
                            continue
                        dataset_root = job_path.parent / "dataset"
                        index_path = dataset_root / "scenario_index.csv"
                        if not index_path.is_file():
                            continue
                        with index_path.open("r", encoding="utf-8", newline="") as stream:
                            scenarios = list(csv.DictReader(stream))
                        for row in scenarios:
                            scenario_id = row.get("scenario_id", "")
                            if not scenario_id or not scenario_id.replace("_", "").isalnum():
                                continue
                            metadata_path = dataset_root / "scenarios" / scenario_id / "metadata.json"
                            try:
                                metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
                            except (OSError, json.JSONDecodeError):
                                continue
                            matched_faults = [
                                fault for fault in metadata.get("faults", [])
                                if target_components.get(fault.get("target")) == component_id
                            ]
                            if not matched_faults:
                                continue
                            related.append({
                                "dataset_id": job.get("dataset_id"), "dataset_name": job.get("name"),
                                "scenario_id": scenario_id, "split": metadata.get("split"),
                                "task_id": metadata.get("task_id"), "experiment_id": metadata.get("experiment_id"),
                                "sample_count": metadata.get("sample_count"),
                                "faults": matched_faults,
                            })
                            if len(related) >= 50:
                                break
                    except (OSError, csv.Error, json.JSONDecodeError):
                        continue
                    if len(related) >= 50:
                        break
                self.send_json({
                    "component": component, "related_scenarios": related,
                    "scenario_count": len(related),
                    "status_label": "找到关联故障场景" if related else "暂无关联故障场景",
                    "scope": "仅按数据集场景 metadata.faults[].target 精确关联；正常场景不计入故障场景。",
                })
            except (OSError, json.JSONDecodeError, KeyError) as exc:
                self.send_json({"error": str(exc)}, 500)
            return
        if path.startswith("/api/components/") and path.endswith("/experiments"):
            parts = path.strip("/").split("/")
            component_id = parts[2] if len(parts) == 4 else ""
            registry_path = Path(__file__).resolve().parent / "device_registry.json"
            try:
                registry = json.loads(registry_path.read_text(encoding="utf-8"))
                component = next((item for item in registry["components"] if item["id"] == component_id), None)
                if component is None:
                    self.send_json({"error": "未知设备部件"}, 404)
                    return
                fault_components = {
                    "valve_internal_leakage": "valve", "valve_coil_resistance": "valve",
                    "valve_spool_friction": "valve", "valve_asymmetry": "valve",
                    "cylinder_internal_leakage": "cylinder", "cylinder_external_leakage": "cylinder",
                    "cylinder_friction": "cylinder", "supply_pipe_blockage": "reservoir",
                    "filter_blockage": "filter", "pump_vol_efficiency": "pump",
                    "pump_leakage": "pump", "pump_speed_loss": "pump", "pump_regulator_drift": "pump",
                }
                related = []
                for meta_path in sorted(RUNS.glob("*/run.json"), key=lambda item: item.stat().st_mtime, reverse=True):
                    try:
                        meta = json.loads(meta_path.read_text(encoding="utf-8"))
                    except (OSError, json.JSONDecodeError):
                        continue
                    fault_match = fault_components.get(meta.get("fault_type")) == component_id
                    overrides = meta.get("physical_parameters", {})
                    parameter_match = False
                    for raw_id in overrides:
                        try:
                            parameter_match = parameter_match or GROUP_FOR_ID.get(int(raw_id)) == component.get("parameter_group")
                        except (TypeError, ValueError):
                            continue
                    if fault_match or parameter_match:
                        related.append({
                            "run_id": meta.get("run_id"), "created_at": meta.get("created_at"),
                            "profile_name": meta.get("profile_name"), "fault_name": meta.get("fault_name"),
                            "fault_type": meta.get("fault_type"), "fault_severity": meta.get("fault_severity"),
                            "status": meta.get("status"), "match": "fault" if fault_match else "parameter",
                            "sample_count": meta.get("sample_count"), "stop_time": meta.get("stop_time"),
                        })
                    if len(related) >= 20:
                        break
                latest_fault = next((item for item in related if item["match"] == "fault"), None)
                status = "historical_fault_experiment" if latest_fault else ("parameter_modified" if related else "no_related_experiment")
                self.send_json({
                    "component": component, "status": status,
                    "status_label": {
                        "historical_fault_experiment": "存在历史故障实验",
                        "parameter_modified": "存在参数修改实验",
                        "no_related_experiment": "暂无关联实验记录",
                    }[status],
                    "status_scope": "历史实验记录，不代表当前设备实时故障状态",
                    "related_runs": related,
                })
            except (OSError, json.JSONDecodeError, KeyError) as exc:
                self.send_json({"error": str(exc)}, 500)
            return
        if path == "/api/device-registry":
            registry_path = Path(__file__).resolve().parent / "device_registry.json"
            try:
                registry = json.loads(registry_path.read_text(encoding="utf-8"))
                self.send_json(registry)
            except (OSError, json.JSONDecodeError) as exc:
                self.send_json({"error": str(exc)}, 500)
            return
        if path == "/api/live/state":
            with LIVE_LOCK:
                state = dict(LIVE_STATE)
                state["history"] = list(LIVE_STATE.get("history", []))
            state.pop("thread", None)
            self.send_json(state)
            return
        if path == "/api/capabilities":
            try:
                executable = str(cli_path(self.build_dir))
                ready = True
                error = None
            except FileNotFoundError as exc:
                executable, ready, error = None, False, str(exc)
            self.send_json({
                "ready": ready,
                "engine": "EHSS C++ Thermal Liquid DAE",
                "profiles": [
                    {"id": "simscape", "name": "Simscape 对齐档", "description": "受控压力源与等效方向阀，用于轨迹对齐"},
                    {"id": "diagnosis", "name": "诊断扩展档", "description": "启用非理想泵站与详细方向阀等诊断模型"},
                ],
                "channels": {k: {"label": v[1], "unit": v[2]} for k, v in CHANNELS.items()},
                "executable": executable,
                "error": error,
                "command_profiles": [
                    {"id": "step", "name": "阶跃"}, {"id": "ramp", "name": "斜坡"},
                    {"id": "sine", "name": "正弦"}, {"id": "doublet", "name": "双脉冲"},
                    {"id": "multistep", "name": "多阶跃"}, {"id": "random", "name": "带限随机"},
                ],
                "fault_types": [{"id": key, "name": value} for key, value in FAULT_TYPES.items()],
                "fault_profiles": ["step", "ramp", "exponential", "pulse", "intermittent"],
                "fault_injection": True,
                "note": "首版支持单故障预设实验；组合故障和传感器故障配置尚未开放。",
            })
            return
        if path == "/api/experiments":
            EXPERIMENTS.mkdir(parents=True, exist_ok=True)
            items = []
            for experiment_path in sorted(EXPERIMENTS.glob("*/experiment.json"), key=lambda item: item.stat().st_mtime, reverse=True):
                try:
                    item = json.loads(experiment_path.read_text(encoding="utf-8"))
                    items.append({
                        "experiment_id": item.get("experiment_id"), "name": item.get("name"),
                        "objective": item.get("objective"), "created_at": item.get("created_at"),
                        "updated_at": item.get("updated_at"),
                        "run_count": sum(len(group.get("run_ids", [])) for group in item.get("groups", [])),
                        "groups": [{"id": group.get("id"), "label": group.get("label"), "run_count": len(group.get("run_ids", []))} for group in item.get("groups", [])],
                    })
                except (OSError, json.JSONDecodeError):
                    continue
            self.send_json({"experiments": items[:100]})
            return
        if path.startswith("/api/experiments/") and path.endswith("/analysis"):
            parts = path.strip("/").split("/")
            if len(parts) != 4 or not parts[2].isalnum():
                self.send_json({"error": "实验 ID 无效"}, 400)
                return
            try:
                experiment = json.loads((EXPERIMENTS / parts[2] / "experiment.json").read_text(encoding="utf-8"))
                groups = []
                run_metadata = {}
                comparison_keys = (
                    "profile", "stop_time", "output_dt", "command_profile", "command_start",
                    "command_before", "command_after", "command_amplitude", "command_frequency",
                    "command_rate", "command_phase", "command_seed",
                )
                for group in experiment.get("groups", []):
                    group_runs = []
                    for run_id in group.get("run_ids", []):
                        if run_id not in run_metadata:
                            run_path = RUNS / run_id / "run.json"
                            run_meta = json.loads(run_path.read_text(encoding="utf-8"))
                            result = load_run(RUNS / run_id)
                            run_metadata[run_id] = {
                                "run": run_meta,
                                "time": result["raw_time"],
                                "series": result["raw_series"],
                                "display_time": result["time"],
                                "display_series": result["series"],
                                "raw_sample_count": result["raw_sample_count"],
                            }
                        item = run_metadata[run_id]
                        run = item["run"]
                        group_runs.append({
                            "run_id": run_id, "created_at": run.get("created_at"),
                            "profile_name": run.get("profile_name"),
                            "fault_name": run.get("fault_name"), "fault_type": run.get("fault_type"),
                            "fault_severity": run.get("fault_severity"),
                            "parameter_profile_id": run.get("parameter_profile_id"),
                            "parameter_profile_name": run.get("parameter_profile_name"),
                            "physical_parameters": run.get("physical_parameters", {}),
                            "command_seed": run.get("command_seed"),
                            "stop_time": run.get("stop_time"), "output_dt": run.get("output_dt"),
                            "sample_count": run.get("sample_count"),
                            "configuration_sha256": run.get("configuration_sha256"),
                            "reproducibility_manifest_sha256": run.get("reproducibility_manifest_sha256"),
                            "analysis_sample_count_source": "thermal_liquid_network.csv",
                        })
                    groups.append({"id": group.get("id"), "label": group.get("label"), "runs": group_runs})
                # Select a shared analysis interval from the overlap of all included runs.
                query = parse_qs(parsed.query)
                def optional_time(name):
                    raw = query.get(name, [None])[0]
                    if raw in (None, ""):
                        return None
                    value = float(raw)
                    if not math.isfinite(value):
                        raise ValueError(f"{name} 必须是有限数值")
                    return value
                requested_start = optional_time("start_time")
                requested_end = optional_time("end_time")
                steady_start = optional_time("steady_start")
                steady_end = optional_time("steady_end")
                requested_resample_dt = optional_time("resample_dt")
                if requested_resample_dt is not None and requested_resample_dt <= 0:
                    raise ValueError("resample_dt 必须大于零")
                all_run_items = [item for group in groups for item in group["runs"]]
                all_times = [run_metadata[item["run_id"]]["time"] for item in all_run_items]
                if not all_times:
                    raise ValueError("实验中没有可分析的 Run")
                # First establish each source grid's cadence and compatibility.
                reference_times = all_times[0]
                if len(reference_times) < 2:
                    raise ValueError("基准 Run 时间轴不足两个采样点")
                reference_steps = [right - left for left, right in zip(reference_times, reference_times[1:])]
                reference_dt = sorted(reference_steps)[len(reference_steps) // 2]
                if not math.isfinite(reference_dt) or reference_dt <= 0:
                    raise ValueError("基准 Run 采样间隔无效")
                time_axis_checks = []
                source_cadences = []
                source_max_steps = []
                for run_item in all_run_items:
                    run_id = run_item["run_id"]
                    times = run_metadata[run_id]["time"]
                    if len(times) < 2:
                        raise ValueError(f"Run {run_id} 时间轴不足两个采样点")
                    steps = [right - left for left, right in zip(times, times[1:])]
                    cadence = sorted(steps)[len(steps) // 2]
                    source_cadences.append(cadence)
                    source_max_steps.append(max(steps))
                    tolerance = max(1e-9, abs(reference_dt) * 1e-5)
                    uniform = all(abs(step - cadence) <= max(1e-9, abs(cadence) * 1e-5) for step in steps)
                    same_cadence = abs(cadence - reference_dt) <= tolerance
                    phase_cycles = (times[0] - reference_times[0]) / reference_dt
                    aligned = abs(phase_cycles - round(phase_cycles)) * reference_dt <= tolerance
                    check = {
                        "run_id": run_id, "cadence_s": cadence,
                        "uniform": uniform, "same_cadence_as_reference": same_cadence,
                        "aligned_to_reference_grid": aligned,
                        "compatible": uniform and same_cadence and aligned,
                    }
                    time_axis_checks.append(check)
                incompatible = [item for item in time_axis_checks if not item["compatible"]]
                overlap_start = max(times[0] for times in all_times if times)
                overlap_end = min(times[-1] for times in all_times if times)
                analysis_start = overlap_start if requested_start is None else requested_start
                analysis_end = overlap_end if requested_end is None else requested_end
                if analysis_start < overlap_start - 1e-9 or analysis_end > overlap_end + 1e-9 or analysis_end <= analysis_start:
                    raise ValueError(f"分析时间窗必须位于所有 Run 的共同时间范围 [{overlap_start}, {overlap_end}] 内")
                if (steady_start is None) != (steady_end is None):
                    raise ValueError("稳态窗口必须同时提供开始和结束时间")
                if steady_start is not None and (steady_start < analysis_start or steady_end > analysis_end or steady_end <= steady_start):
                    raise ValueError("稳态窗口必须位于分析时间窗内部")
                resampling_info = {
                    "applied": False, "method": "none",
                    "target_dt_s": None, "target_sample_count": None,
                    "source_cadences_s": source_cadences,
                    "interpolation_error": None,
                    "policy": "Source grids must be uniform, cadence-matched and phase-aligned unless an explicit resample_dt is supplied.",
                }
                if incompatible and requested_resample_dt is None:
                    first = incompatible[0]
                    raise ValueError(
                        f"Run {first['run_id']} 的采样时间轴与基准 Run 不兼容 "
                        f"(uniform={first['uniform']}, same_cadence={first['same_cadence_as_reference']}, aligned={first['aligned_to_reference_grid']})；"
                        "如需比较，请显式提供 resample_dt，系统不会自动重采样"
                    )
                if requested_resample_dt is not None:
                    max_source_dt = max(source_max_steps)
                    if requested_resample_dt < max_source_dt - max(1e-9, max_source_dt * 1e-5):
                        raise ValueError("resample_dt 不得小于最粗源采样间隔；当前仅支持不升采样的线性重采样")
                    target_count = int(math.floor((analysis_end - analysis_start) / requested_resample_dt + 1e-10)) + 1
                    if target_count < 2:
                        raise ValueError("所选重采样间隔在分析窗口内不足两个目标采样点")
                    if target_count > 1_000_000:
                        raise ValueError("重采样目标点数超过 1000000 上限")
                    target_times = [analysis_start + index * requested_resample_dt for index in range(target_count)]
                    actual_end = target_times[-1]
                    analysis_end = actual_end
                    if (steady_start is not None and
                            (steady_start < analysis_start or steady_end > analysis_end or steady_end <= steady_start)):
                        raise ValueError("重采样后的分析时间窗未完整覆盖所指定的稳态窗口")
                    interpolation_errors = []
                    for run_item in all_run_items:
                        cached = run_metadata[run_item["run_id"]]
                        source_times = cached["time"]
                        source_series = cached["series"]
                        target_series = {}
                        for key, channel in source_series.items():
                            source_values = channel["values"]
                            target_values = []
                            for target_time in target_times:
                                right = bisect.bisect_left(source_times, target_time)
                                if right < len(source_times) and abs(source_times[right] - target_time) <= 1e-10:
                                    value = source_values[right]
                                elif right == 0 or right >= len(source_times):
                                    value = None
                                else:
                                    left = right - 1
                                    y0, y1 = source_values[left], source_values[right]
                                    if y0 is None or y1 is None:
                                        value = None
                                    else:
                                        fraction = (target_time - source_times[left]) / (source_times[right] - source_times[left])
                                        value = y0 + fraction * (y1 - y0)
                                target_values.append(value)
                            # Leave-one-out linear reconstruction residual is a descriptive
                            # local curvature indicator, not a guaranteed interpolation bound.
                            residuals = []
                            for index in range(1, len(source_times) - 1):
                                y0, y1, y2 = source_values[index - 1:index + 2]
                                if y0 is None or y1 is None or y2 is None:
                                    continue
                                fraction = ((source_times[index] - source_times[index - 1]) /
                                            (source_times[index + 1] - source_times[index - 1]))
                                estimate = y0 + fraction * (y2 - y0)
                                residuals.append(y1 - estimate)
                            if residuals:
                                interpolation_errors.append({
                                    "run_id": run_item["run_id"], "channel": key,
                                    "unit": channel["unit"],
                                    "leave_one_out_max_abs_residual": max(abs(value) for value in residuals),
                                    "leave_one_out_rmse": math.sqrt(sum(value * value for value in residuals) / len(residuals)),
                                    "residual_sample_count": len(residuals),
                                })
                            target_series[key] = {
                                "label": channel["label"], "unit": channel["unit"],
                                "values": target_values,
                            }
                        cached["time"] = target_times
                        cached["series"] = target_series
                    resampling_info = {
                        "applied": True, "method": "piecewise_linear",
                        "target_dt_s": requested_resample_dt,
                        "target_start_s": analysis_start, "target_end_s": actual_end,
                        "target_sample_count": target_count,
                        "source_cadences_s": source_cadences,
                        "interpolation_error": interpolation_errors,
                        "error_interpretation": "Leave-one-out local linear reconstruction residual on source samples; descriptive diagnostic only, not a rigorous error bound.",
                        "policy": "Explicit piecewise-linear interpolation onto a common grid; no upsampling; values adjacent to missing source samples remain missing.",
                    }
                analysis_window = {"start_time": analysis_start, "end_time": analysis_end}
                steady_window = None if steady_start is None else {"start_time": steady_start, "end_time": steady_end}
                for group in groups:
                    for run_item in group["runs"]:
                        cached = run_metadata[run_item["run_id"]]
                        times = cached["time"]
                        indices = [index for index, value in enumerate(times) if analysis_start - 1e-9 <= value <= analysis_end + 1e-9]
                        if len(indices) < 2:
                            raise ValueError(f"Run {run_item['run_id']} 在分析时间窗内不足两个采样点")
                        def summarize_window(window_indices):
                            summary = {}
                            for key, channel in cached["series"].items():
                                values = [channel["values"][index] for index in window_indices
                                          if index < len(channel["values"]) and channel["values"][index] is not None
                                          and math.isfinite(channel["values"][index])]
                                if not values:
                                    continue
                                summary[key] = {
                                    "label": channel["label"], "unit": channel["unit"],
                                    "min": min(values), "max": max(values),
                                    "mean": sum(values) / len(values),
                                    "rms": math.sqrt(sum(value * value for value in values) / len(values)),
                                    "last": values[-1], "sample_count": len(values),
                                }
                            return summary
                        cached["metrics"] = summarize_window(indices)
                        cached["analysis_sample_count"] = len(indices)
                        if steady_window:
                            steady_indices = [index for index in indices if steady_start - 1e-9 <= times[index] <= steady_end + 1e-9]
                            if len(steady_indices) < 2:
                                raise ValueError(f"Run {run_item['run_id']} 在稳态窗口内不足两个采样点")
                            cached["steady_metrics"] = summarize_window(steady_indices)
                            cached["steady_sample_count"] = len(steady_indices)
                        else:
                            cached["steady_metrics"] = {}
                            cached["steady_sample_count"] = 0
                        run_item["metrics"] = cached["metrics"]
                        run_item["steady_metrics"] = cached["steady_metrics"]
                        run_item["analysis_sample_count"] = cached["analysis_sample_count"]
                        run_item["steady_sample_count"] = cached["steady_sample_count"]
                baseline_runs = next((group["runs"] for group in groups if group["id"] == "baseline"), [])
                reference = run_metadata[baseline_runs[0]["run_id"]]["run"] if baseline_runs else None
                consistency = []
                for group in groups:
                    for run_item in group["runs"]:
                        candidate = run_metadata[run_item["run_id"]]["run"]
                        differences = []
                        if reference:
                            for key in comparison_keys:
                                if candidate.get(key) != reference.get(key):
                                    differences.append({"field": key, "reference": reference.get(key), "candidate": candidate.get(key)})
                        consistency.append({
                            "run_id": run_item["run_id"], "group_id": group["id"],
                            "compatible_with_baseline": not differences, "differences": differences,
                        })
                # Explicit independent-variable deltas against the first baseline run.
                parameter_differences = []
                reference_parameters = (reference or {}).get("physical_parameters", {})
                reference_fault = (reference or {}).get("fault_type", "none")
                reference_severity = (reference or {}).get("fault_severity", 0.0)
                for group in groups:
                    for run_item in group["runs"]:
                        candidate = run_metadata[run_item["run_id"]]["run"]
                        candidate_parameters = candidate.get("physical_parameters", {})
                        changed_ids = sorted(
                            set(reference_parameters) | set(candidate_parameters),
                            key=lambda value: int(value) if str(value).isdigit() else 10**9,
                        )
                        parameter_changes = []
                        for parameter_id in changed_ids:
                            before = reference_parameters.get(parameter_id)
                            after = candidate_parameters.get(parameter_id)
                            if before != after:
                                parameter_changes.append({
                                    "parameter_id": parameter_id, "baseline": before, "candidate": after,
                                })
                        parameter_differences.append({
                            "run_id": run_item["run_id"], "group_id": group["id"],
                            "fault_type": candidate.get("fault_type", "none"),
                            "baseline_fault_type": reference_fault,
                            "fault_changed": candidate.get("fault_type", "none") != reference_fault,
                            "fault_severity": candidate.get("fault_severity", 0.0),
                            "baseline_fault_severity": reference_severity,
                            "parameter_changes": parameter_changes,
                        })
                def summarize_run_dispersion(values):
                    count = len(values)
                    if count < 2:
                        return {
                            "sample_stddev": None, "standard_error": None,
                            "cv_percent": None, "dispersion_status": "insufficient_runs",
                        }
                    mean_value = sum(values) / count
                    variance = sum((value - mean_value) ** 2 for value in values) / (count - 1)
                    stddev = math.sqrt(variance)
                    cv = None if abs(mean_value) <= 1e-12 else stddev / abs(mean_value) * 100.0
                    return {
                        "sample_stddev": stddev,
                        "standard_error": stddev / math.sqrt(count),
                        "cv_percent": cv,
                        "dispersion_status": "mean_near_zero" if cv is None else "descriptive",
                    }

                group_summaries = []
                for group in groups:
                    keys = set.intersection(*(set(run_item["metrics"]) for run_item in group["runs"])) if group["runs"] else set()
                    channels = {}
                    for key in sorted(keys):
                        records = [run_item["metrics"][key] for run_item in group["runs"]]
                        channels[key] = {
                            "label": records[0]["label"], "unit": records[0]["unit"],
                            "run_count": len(records),
                            "mean_of_run_means": sum(item["mean"] for item in records) / len(records),
                            "mean_of_run_rms": sum(item["rms"] for item in records) / len(records),
                            "run_mean_dispersion": summarize_run_dispersion([item["mean"] for item in records]),
                            "run_rms_dispersion": summarize_run_dispersion([item["rms"] for item in records]),
                            "min": min(item["min"] for item in records),
                            "max": max(item["max"] for item in records),
                        }
                    group_summaries.append({"id": group["id"], "label": group["label"], "run_count": len(group["runs"]), "channels": channels})
                steady_group_summaries = []
                if steady_window:
                    for group in groups:
                        keys = set.intersection(*(set(run_item["steady_metrics"]) for run_item in group["runs"])) if group["runs"] else set()
                        channels = {}
                        for key in sorted(keys):
                            records = [run_item["steady_metrics"][key] for run_item in group["runs"]]
                            channels[key] = {
                                "label": records[0]["label"], "unit": records[0]["unit"],
                                "run_count": len(records),
                                "mean_of_run_means": sum(item["mean"] for item in records) / len(records),
                                "mean_of_run_rms": sum(item["rms"] for item in records) / len(records),
                                "run_mean_dispersion": summarize_run_dispersion([item["mean"] for item in records]),
                                "run_rms_dispersion": summarize_run_dispersion([item["rms"] for item in records]),
                                "min": min(item["min"] for item in records),
                                "max": max(item["max"] for item in records),
                            }
                        steady_group_summaries.append({"id": group["id"], "label": group["label"], "run_count": len(group["runs"]), "channels": channels})
                baseline_summary = next((item for item in group_summaries if item["id"] == "baseline"), None)
                effects = []
                if baseline_summary:
                    baseline_channels = baseline_summary["channels"]
                    for group in group_summaries:
                        if group["id"] == "baseline":
                            continue
                        for key, metric in group["channels"].items():
                            baseline_metric = baseline_channels.get(key)
                            if not baseline_metric:
                                continue
                            baseline_value = baseline_metric["mean_of_run_means"]
                            candidate_value = metric["mean_of_run_means"]
                            delta = candidate_value - baseline_value
                            percent = None if abs(baseline_value) <= 1e-12 else (delta / abs(baseline_value)) * 100.0
                            effects.append({
                                "group_id": group["id"], "group_label": group["label"],
                                "channel": key, "label": metric["label"], "unit": metric["unit"],
                                "baseline_mean": baseline_value, "candidate_mean": candidate_value,
                                "absolute_delta": delta, "percent_change": percent,
                                "percent_change_status": "baseline_near_zero" if percent is None else "available",
                            })
                analysis_limitations = [
                    "The default analysis window is the common time overlap of all included Runs.",
                    "Steady-window statistics are only calculated when a researcher explicitly supplies both steady_start and steady_end.",
                    "Group summaries weight each Run equally, not each sample equally.",
                    "Run-to-run standard deviation, standard error and CV are descriptive dispersion only; they are not confidence intervals or inferential statistics.",
                    "No confidence intervals or statistical significance tests are computed.",
                    "A configuration match is necessary but does not alone establish a scientifically fair comparison.",
                ]
                if resampling_info["applied"]:
                    analysis_limitations.extend([
                        "Explicit piecewise-linear resampling was applied; leave-one-out local residuals are descriptive diagnostics, not guaranteed interpolation error bounds.",
                        "Resampling does not create new physical information and may smooth dynamics between source samples.",
                    ])
                self.send_json({
                    "experiment_id": experiment["experiment_id"], "name": experiment["name"],
                    "objective": experiment.get("objective"), "groups": groups,
                    "group_summaries": group_summaries,
                    "steady_group_summaries": steady_group_summaries, "consistency": consistency,
                    "parameter_differences": parameter_differences,
                    "effects_vs_baseline": effects,
                    "analysis_window": analysis_window,
                    "steady_window": steady_window,
                    "time_axis_compatibility": {
                        "compatible": not incompatible or resampling_info["applied"],
                        "source_grids_compatible": not incompatible,
                        "reference_cadence_s": reference_dt,
                        "runs": time_axis_checks,
                        "resampling": resampling_info,
                    },
                    "comparison_basis": ("Metrics use every original CSV sample when source grids are compatible; when explicit resampling is requested, metrics use the declared piecewise-linear common grid. Display charts remain downsampled. Group mean is the arithmetic mean of per-run means; group RMS is the arithmetic mean of per-run RMS values."),
                    "steady_window_basis": "Steady-window summaries are calculated only for the explicitly user-selected interval; the application does not infer steady state automatically.",
                    "consistency_basis": "Checks model profile, simulation duration, output interval and excitation settings against the first baseline run. Fault and physical-parameter changes are treated as independent variables.",
                    "effect_basis": "Absolute delta = candidate group mean - baseline group mean. Percent change = delta / abs(baseline group mean) * 100; suppressed when baseline magnitude is <= 1e-12 in the channel's native unit.",
                    "limitations": analysis_limitations,
                })
            except FileNotFoundError:
                self.send_json({"error": "实验或运行结果不存在"}, 404)
            except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
                self.send_json({"error": str(exc)}, 400)
            return
        if path.startswith("/api/experiments/"):
            parts = path.strip("/").split("/")
            if len(parts) == 3 and parts[2].isalnum():
                try:
                    item = json.loads((EXPERIMENTS / parts[2] / "experiment.json").read_text(encoding="utf-8"))
                    self.send_json(item)
                except FileNotFoundError:
                    self.send_json({"error": "实验不存在"}, 404)
                except (OSError, json.JSONDecodeError) as exc:
                    self.send_json({"error": str(exc)}, 500)
                return
        if path == "/api/parameter-profiles":
            PARAMETER_PROFILES.mkdir(parents=True, exist_ok=True)
            profiles = []
            for profile_path in sorted(PARAMETER_PROFILES.glob("*.json"), key=lambda item: item.stat().st_mtime, reverse=True):
                try:
                    item = json.loads(profile_path.read_text(encoding="utf-8"))
                    profiles.append({key: item.get(key) for key in ("profile_id", "name", "model_profile", "created_at", "updated_at", "parameter_count")})
                except (OSError, json.JSONDecodeError):
                    continue
            self.send_json({"profiles": profiles[:100]})
            return
        if path.startswith("/api/parameter-profiles/"):
            profile_id = path.rsplit("/", 1)[-1]
            if not profile_id.isalnum():
                self.send_json({"error": "无效的参数配置档案 ID"}, 400)
                return
            try:
                item = json.loads((PARAMETER_PROFILES / (profile_id + ".json")).read_text(encoding="utf-8"))
                self.send_json(item)
            except FileNotFoundError:
                self.send_json({"error": "参数配置档案不存在"}, 404)
            except (OSError, json.JSONDecodeError) as exc:
                self.send_json({"error": str(exc)}, 500)
            return
        if path == "/api/model/parameters":
            profile = parse_qs(parsed.query).get("profile", ["simscape"])[0]
            if profile not in ("simscape", "diagnosis"):
                self.send_json({"error": "不支持的模型档案"}, 400)
                return
            try:
                self.send_json(model_parameters_payload(self.build_dir, profile))
            except (OSError, RuntimeError, ValueError) as exc:
                self.send_json({"error": str(exc)}, 500)
            return
        if path == "/api/runs":
            RUNS.mkdir(parents=True, exist_ok=True)
            items = []
            for meta_path in sorted(RUNS.glob("*/run.json"), key=lambda p: p.stat().st_mtime, reverse=True):
                try:
                    items.append(json.loads(meta_path.read_text(encoding="utf-8")))
                except (OSError, json.JSONDecodeError):
                    continue
            self.send_json({"runs": items[:50]})
            return
        if path.startswith("/api/runs/") and path.endswith("/reproducibility"):
            parts = path.strip("/").split("/")
            if len(parts) != 4 or not parts[2].isalnum():
                self.send_json({"error": "无效的运行 ID"}, 400)
                return
            run_dir = RUNS / parts[2]
            try:
                meta = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
                manifest_path = run_dir / "reproducibility.json"
                manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
                checks = []
                for name, record in manifest.get("artifacts", {}).items():
                    artifact_path = run_dir / name
                    exists = artifact_path.is_file()
                    actual_hash = sha256_file(artifact_path) if exists else None
                    checks.append({
                        "artifact": name, "exists": exists,
                        "expected_sha256": record.get("sha256"),
                        "actual_sha256": actual_hash,
                        "matches": exists and actual_hash == record.get("sha256"),
                    })
                config_hash_matches = canonical_json_sha256(manifest.get("configuration", {})) == manifest.get("configuration_sha256")
                manifest_hash = sha256_file(manifest_path)
                recorded_manifest_hash = meta.get("reproducibility_manifest_sha256")
                self.send_json({
                    "run_id": parts[2], "manifest": manifest,
                    "manifest_sha256": manifest_hash,
                    "recorded_manifest_sha256": recorded_manifest_hash,
                    "manifest_matches_run_record": recorded_manifest_hash == manifest_hash,
                    "configuration_hash_matches": config_hash_matches,
                    "artifacts": checks,
                    "integrity_ok": (
                        recorded_manifest_hash == manifest_hash and config_hash_matches
                        and all(item["matches"] for item in checks)
                    ),
                })
            except FileNotFoundError:
                self.send_json({"error": "运行复现清单或结果文件不存在"}, 404)
            except (OSError, ValueError, KeyError, json.JSONDecodeError) as exc:
                self.send_json({"error": str(exc)}, 500)
            return
        if path.startswith("/api/runs/") and path.endswith("/report"):
            parts = path.strip("/").split("/")
            if len(parts) != 4 or not parts[2].isalnum():
                self.send_json({"error": "无效的运行 ID"}, 400)
                return
            run_dir = RUNS / parts[2]
            try:
                meta = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
                try:
                    manifest = json.loads((run_dir / "reproducibility.json").read_text(encoding="utf-8"))
                except FileNotFoundError:
                    # Preserve report access for R1 Runs created before reproducibility manifests existed.
                    manifest = {"engine": {}, "artifacts": {}}
                result = load_run(run_dir)
                summary = result["summary"]
                rows = []
                for key, series in result["series"].items():
                    values = [value for value in series["values"] if value is not None]
                    if values:
                        rows.append(
                            "<tr><td>" + html.escape(series["label"]) + "</td><td>" +
                            html.escape(series["unit"]) + "</td><td>" +
                            html.escape(f"{min(values):.8g}") + "</td><td>" +
                            html.escape(f"{max(values):.8g}") + "</td><td>" +
                            html.escape(f"{values[-1]:.8g}") + "</td></tr>"
                        )
                config = [
                    ("运行 ID", meta.get("run_id")), ("创建时间", meta.get("created_at")),
                    ("模型档案", meta.get("profile_name")), ("仿真时长 (s)", meta.get("stop_time")),
                    ("输出间隔 (s)", meta.get("output_dt")), ("激励类型", meta.get("command_profile")),
                    ("故障类型", meta.get("fault_name")), ("故障演化", meta.get("fault_profile")),
                    ("故障严重度", meta.get("fault_severity")), ("故障起止 (s)", f"{meta.get('fault_start')} / {meta.get('fault_end')}"),
                    ("配置 SHA-256", meta.get("configuration_sha256")),
                    ("复现清单 SHA-256", meta.get("reproducibility_manifest_sha256")),
                    ("仿真 CLI SHA-256", manifest.get("engine", {}).get("sha256")),
                    ("原始 CSV SHA-256", manifest.get("artifacts", {}).get("thermal_liquid_network.csv", {}).get("sha256")),
                ]
                config_rows = "".join(
                    "<tr><th>" + html.escape(str(key)) + "</th><td>" +
                    html.escape("—" if value is None else str(value)) + "</td></tr>"
                    for key, value in config
                )
                summary_rows = "".join(
                    "<tr><th>" + html.escape(str(key)) + "</th><td>" +
                    html.escape(str(value)) + "</td></tr>"
                    for key, value in summary.items()
                )
                document = """<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<title>EHSS 仿真实验报告</title><style>
body{font-family:system-ui,"Microsoft YaHei",sans-serif;max-width:1000px;margin:36px auto;padding:0 20px;color:#202a36}
h1{font-size:24px}h2{font-size:17px;margin-top:30px}p{color:#526173}
table{width:100%;border-collapse:collapse;margin:12px 0 24px;font-size:13px}
th,td{text-align:left;padding:9px 11px;border-bottom:1px solid #dce2e9}
th{background:#f4f6f8;font-weight:600}.note{background:#f5f7fa;padding:12px;border-radius:8px}
@media print{body{margin:0;max-width:none}h2{break-after:avoid}table{break-inside:avoid}}
</style><body><h1>EHSS 电液伺服系统仿真实验报告</h1>
<p>报告由 EHSS 工作台根据已保存的原生 C++ 仿真结果生成。曲线统计基于工作台读取的降采样展示数据。</p>
<h2>实验配置</h2><table>""" + config_rows + """</table>
<h2>求解器与仿真摘要</h2><table>""" + summary_rows + """</table>
<h2>主要物理量统计</h2><table><thead><tr><th>通道</th><th>单位</th><th>最小值</th><th>最大值</th><th>末值</th></tr></thead><tbody>""" + "".join(rows) + """</tbody></table>
<p class="note">注意：本报告反映指定 EHSS 模型、参数档案、激励和故障配置下的仿真结果，不代表真实设备标定、硬件在环或飞行/现场验证。测量与真值数据的用途边界以诊断数据集协议为准。</p>
</body></html>"""
                body = document.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Content-Disposition", f'attachment; filename="EHSS_report_{parts[2]}.html"')
                self.end_headers()
                self.wfile.write(body)
            except FileNotFoundError:
                self.send_json({"error": "运行记录或结果文件不存在"}, 404)
            except (OSError, ValueError, json.JSONDecodeError) as exc:
                self.send_json({"error": str(exc)}, 500)
            return
        if path.startswith("/api/runs/") and path.endswith("/csv") or path.startswith("/api/runs/") and path.endswith("/summary"):
            parts = path.strip("/").split("/")
            if len(parts) != 4 or not parts[2].isalnum():
                self.send_json({"error": "无效的运行 ID"}, 400)
                return
            run_dir = RUNS / parts[2]
            file_path = run_dir / ("thermal_liquid_network.csv" if parts[3] == "csv" else "thermal_liquid_network_summary.json")
            if parts[3] not in ("csv", "summary") or not file_path.is_file():
                self.send_json({"error": "运行导出文件不存在"}, 404)
                return
            body = file_path.read_bytes()
            content_type = "text/csv; charset=utf-8" if parts[3] == "csv" else "application/json; charset=utf-8"
            filename = f"EHSS_run_{parts[2]}.{ 'csv' if parts[3] == 'csv' else 'json' }"
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
            self.end_headers()
            self.wfile.write(body)
            return
        if path.startswith("/api/runs/"):
            run_id = path.rsplit("/", 1)[-1]
            if not run_id.isalnum():
                self.send_json({"error": "无效的运行 ID"}, 400)
                return
            run_dir = RUNS / run_id
            try:
                meta = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
                result = load_run(run_dir)
                self.send_json({"run": meta, **result})
            except FileNotFoundError:
                self.send_json({"error": "运行记录不存在或结果文件缺失"}, 404)
            except (OSError, ValueError, json.JSONDecodeError) as exc:
                self.send_json({"error": str(exc)}, 500)
            return
        if path in ("/", "/index.html"):
            target = STATIC / "index.html"
        else:
            target = STATIC / path.lstrip("/")
        try:
            resolved = target.resolve()
            if STATIC.resolve() not in resolved.parents and resolved != STATIC.resolve():
                raise FileNotFoundError
            body = resolved.read_bytes()
        except OSError:
            self.send_error(404)
            return
        content_type = "text/html; charset=utf-8" if resolved.suffix == ".html" else "application/octet-stream"
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_DELETE(self) -> None:
        path = urlparse(self.path).path
        if path.startswith("/api/parameter-profiles/"):
            profile_id = path.rsplit("/", 1)[-1]
            if not profile_id.isalnum():
                self.send_json({"error": "无效的参数配置档案 ID"}, 400)
                return
            target = PARAMETER_PROFILES / (profile_id + ".json")
            try:
                target.unlink()
                self.send_json({"deleted": profile_id})
            except FileNotFoundError:
                self.send_json({"error": "参数配置档案不存在"}, 404)
            except OSError as exc:
                self.send_json({"error": str(exc)}, 500)
            return
        self.send_json({"error": "接口不存在"}, 404)

    def do_POST(self) -> None:
        global RUNNING, LIVE_STATE
        request_path = urlparse(self.path).path
        if request_path == "/api/experiments":
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if length <= 0 or length > 16_384:
                    raise ValueError("请求体大小无效")
                payload = json.loads(self.rfile.read(length))
                name = str(payload.get("name", "")).strip()
                objective = str(payload.get("objective", "")).strip()
                if not name or len(name) > 80:
                    raise ValueError("实验名称必须为 1–80 个字符")
                if len(objective) > 1000:
                    raise ValueError("实验目标不能超过 1000 个字符")
                experiment_id = uuid.uuid4().hex[:16]
                now = time.strftime("%Y-%m-%d %H:%M:%S")
                item = {
                    "schema_version": "ehss-research-experiment/1.0",
                    "experiment_id": experiment_id, "name": name, "objective": objective,
                    "created_at": now, "updated_at": now,
                    "groups": [
                        {"id": "baseline", "label": "基准组", "description": "正常参数、无故障基准运行", "run_ids": []},
                        {"id": "fault", "label": "故障组", "description": "故障类型或严重度变化", "run_ids": []},
                        {"id": "parameter", "label": "参数变化组", "description": "物理参数覆盖变化", "run_ids": []},
                        {"id": "ablation", "label": "消融组", "description": "模型机制或效应消融对照", "run_ids": []},
                    ],
                }
                write_json_atomic(EXPERIMENTS / experiment_id / "experiment.json", item)
                self.send_json(item, 201)
            except (ValueError, TypeError, json.JSONDecodeError, OSError) as exc:
                self.send_json({"error": str(exc)}, 400)
            return
        if request_path.startswith("/api/experiments/") and request_path.endswith("/runs"):
            parts = request_path.strip("/").split("/")
            try:
                if len(parts) != 4 or not parts[2].isalnum():
                    raise ValueError("实验 ID 无效")
                length = int(self.headers.get("Content-Length", "0"))
                if length <= 0 or length > 4096:
                    raise ValueError("请求体大小无效")
                payload = json.loads(self.rfile.read(length))
                group_id = payload.get("group_id")
                run_id = payload.get("run_id")
                if not isinstance(run_id, str) or not run_id.isalnum():
                    raise ValueError("运行 ID 无效")
                if group_id not in ("baseline", "fault", "parameter", "ablation"):
                    raise ValueError("实验分组无效")
                experiment_path = EXPERIMENTS / parts[2] / "experiment.json"
                item = json.loads(experiment_path.read_text(encoding="utf-8"))
                run_path = RUNS / run_id / "run.json"
                run_meta = json.loads(run_path.read_text(encoding="utf-8"))
                group = next(group for group in item["groups"] if group["id"] == group_id)
                if run_id not in group["run_ids"]:
                    group["run_ids"].append(run_id)
                item["updated_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
                write_json_atomic(experiment_path, item)
                self.send_json({"experiment": item, "group": group, "run": {
                    "run_id": run_meta.get("run_id"), "profile_name": run_meta.get("profile_name"),
                    "fault_name": run_meta.get("fault_name"), "parameter_profile_name": run_meta.get("parameter_profile_name"),
                    "physical_parameters": run_meta.get("physical_parameters", {}),
                }})
            except FileNotFoundError:
                self.send_json({"error": "实验或运行记录不存在"}, 404)
            except (ValueError, TypeError, KeyError, StopIteration, json.JSONDecodeError, OSError) as exc:
                self.send_json({"error": str(exc)}, 400)
            return
        if request_path == "/api/parameter-profiles":
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if length <= 0 or length > 16_384:
                    raise ValueError("请求体大小无效")
                payload = json.loads(self.rfile.read(length))
                name = str(payload.get("name", "")).strip()
                if not name or len(name) > 64 or any(ord(char) < 32 for char in name):
                    raise ValueError("配置档案名称必须为 1–64 个可见字符")
                model_profile = payload.get("model_profile", "simscape")
                if model_profile not in ("simscape", "diagnosis"):
                    raise ValueError("不支持的模型档案")
                overrides = payload.get("physical_parameters", {})
                if not isinstance(overrides, dict) or len(overrides) > 55:
                    raise ValueError("物理参数覆盖必须是最多 55 项的对象")
                parameter_meta = {row[0]: row for row in PARAMETERS}
                normalized = {}
                for raw_id, raw_value in overrides.items():
                    try:
                        parameter_id = int(raw_id)
                    except (TypeError, ValueError):
                        raise ValueError("物理参数 ID 无效") from None
                    if parameter_id not in parameter_meta:
                        raise ValueError("物理参数 ID 必须在 0 到 54 之间")
                    _, parameter_name, _, minimum, maximum, _ = parameter_meta[parameter_id]
                    value = finite_number(raw_value, parameter_name, minimum if minimum is not None else -1e12,
                                           maximum if maximum is not None else 1e12)
                    normalized[str(parameter_id)] = value
                PARAMETER_PROFILES.mkdir(parents=True, exist_ok=True)
                profile_id = uuid.uuid4().hex[:16]
                now = time.strftime("%Y-%m-%d %H:%M:%S")
                item = {
                    "schema_version": "ehss-parameter-profile/1.0",
                    "profile_id": profile_id, "name": name, "model_profile": model_profile,
                    "physical_parameters": normalized, "parameter_count": len(normalized),
                    "created_at": now, "updated_at": now,
                    "source": "EHSS Workbench R2 parameter editor",
                }
                write_json_atomic(PARAMETER_PROFILES / (profile_id + ".json"), item)
                self.send_json(item, 201)
            except (ValueError, TypeError, json.JSONDecodeError, OSError) as exc:
                self.send_json({"error": str(exc)}, 400)
            return
        if request_path == "/api/live/start":
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if length <= 0 or length > 16_384:
                    raise ValueError("请求体大小无效")
                payload = json.loads(self.rfile.read(length))
                profile = payload.get("profile", "simscape")
                if profile not in ("simscape", "diagnosis"):
                    raise ValueError("不支持的模型档案")
                stop = finite_number(payload.get("stop_time", 5.0), "连续仿真时长", 0.2, 60.0)
                speed = finite_number(payload.get("speed", 1.0), "仿真速度", 0.1, 4.0)
                command_profile = payload.get("command_profile", "step")
                if command_profile not in LIVE_COMMANDS:
                    raise ValueError("不支持的激励类型")
                command_start = finite_number(payload.get("command_start", 0.1), "激励开始时间", 0.0, stop)
                command_before = finite_number(payload.get("command_before", 0.0), "指令初值", -0.04, 0.04)
                command_after = finite_number(payload.get("command_after", 0.015), "指令终值", -0.04, 0.04)
                command_amplitude = finite_number(payload.get("command_amplitude", 0.005), "激励幅值", 0.0, 0.04)
                command_frequency = finite_number(payload.get("command_frequency", 1.5), "激励频率", 0.01, 20.0)
                command_rate = finite_number(payload.get("command_rate", 0.04), "斜坡速率", 0.0001, 1.0)
                command_phase = finite_number(payload.get("command_phase", 0.0), "激励相位", -6.283185307, 6.283185307)
                command_seed = payload.get("command_seed", 12345)
                if isinstance(command_seed, bool) or not isinstance(command_seed, int) or not 0 <= command_seed <= 2**32 - 1:
                    raise ValueError("随机种子无效")
                fault_type = payload.get("fault_type", "none")
                if fault_type not in ("none", *LIVE_FAULTS.keys()):
                    raise ValueError("不支持的连续仿真故障类型")
                fault_profile = payload.get("fault_profile", "step")
                if fault_profile not in LIVE_FAULT_PROFILES:
                    raise ValueError("不支持的故障演化轮廓")
                fault_start = finite_number(payload.get("fault_start", min(0.4, stop)), "故障开始时间", 0.0, stop)
                raw_end = payload.get("fault_end", -1.0)
                fault_end = -1.0 if raw_end in (None, "", -1, "-1") else finite_number(raw_end, "故障结束时间", 0.0, stop)
                fault_severity = finite_number(payload.get("fault_severity", 0.5), "故障严重度", 0.0, 1.0)
                if fault_type != "none" and fault_end >= 0 and fault_end <= fault_start:
                    raise ValueError("故障结束时间必须晚于开始时间")
                if fault_type in PUMP_FAULTS and profile != "diagnosis":
                    raise ValueError("泵站故障需要选择诊断扩展档")
                library = live_library_path(self.build_dir)
                config = locals()
                live_payload = {key: config[key] for key in (
                    "command_profile", "command_start", "command_before", "command_after",
                    "command_amplitude", "command_frequency", "command_rate", "command_phase",
                    "command_seed", "fault_type", "fault_profile", "fault_start", "fault_end", "fault_severity")}
                session = NativeLiveSession(library, profile, live_payload)
            except (ValueError, TypeError, json.JSONDecodeError, FileNotFoundError, RuntimeError, OSError) as exc:
                self.send_json({"error": str(exc)}, 400)
                return
            with LIVE_LOCK:
                if LIVE_STATE.get("status") in ("running", "paused", "stopping"):
                    session.close()
                    self.send_json({"error": "已有连续仿真正在运行"}, 409)
                    return
                initial = session.snapshot()
                LIVE_STATE = {
                    "status": "running", "profile": profile, "stop_time": stop, "speed": speed,
                    "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
                    "snapshot": initial, "simulation_time": 0.0, "history": [initial],
                    "error": None, "steps_last_tick": 0,
                }
                worker = threading.Thread(target=live_worker, args=(session, stop, speed), daemon=True)
                LIVE_STATE["thread"] = worker
                worker.start()
            self.send_json({"status": "running", "stop_time": stop, "speed": speed}, 202)
            return
        if request_path == "/api/live/control":
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if length <= 0 or length > 1024:
                    raise ValueError("请求体大小无效")
                action = json.loads(self.rfile.read(length)).get("action")
                if action not in ("pause", "resume", "stop"):
                    raise ValueError("不支持的连续仿真控制操作")
                with LIVE_LOCK:
                    status = LIVE_STATE.get("status")
                    if action == "pause" and status == "running":
                        LIVE_STATE["status"] = "paused"
                    elif action == "resume" and status == "paused":
                        LIVE_STATE["status"] = "running"
                    elif action == "stop" and status in ("running", "paused"):
                        LIVE_STATE["status"] = "stopping"
                    else:
                        raise ValueError("当前连续仿真状态不允许该操作")
                self.send_json({"status": LIVE_STATE["status"]})
            except (ValueError, TypeError, json.JSONDecodeError) as exc:
                self.send_json({"error": str(exc)}, 400)
            return
        if request_path == "/api/compare":
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if length <= 0 or length > 16_384:
                    raise ValueError("请求体大小无效")
                payload = json.loads(self.rfile.read(length))
                run_ids = payload.get("run_ids")
                if not isinstance(run_ids, list) or not 2 <= len(run_ids) <= 4:
                    raise ValueError("请选择 2 到 4 次运行进行对比")
                if len(set(run_ids)) != len(run_ids) or any(
                    not isinstance(value, str) or not value.isalnum() for value in run_ids
                ):
                    raise ValueError("运行 ID 无效或重复")
                comparisons = []
                for run_id in run_ids:
                    run_dir = RUNS / run_id
                    meta = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
                    result = load_run(run_dir)
                    comparisons.append({"run": meta, "time": result["time"], "series": result["series"]})
                self.send_json({"runs": comparisons})
            except FileNotFoundError:
                self.send_json({"error": "所选运行记录不存在"}, 404)
            except (ValueError, TypeError, json.JSONDecodeError) as exc:
                self.send_json({"error": str(exc)}, 400)
            except OSError as exc:
                self.send_json({"error": str(exc)}, 500)
            return
        if request_path == "/api/datasets":
            global DATASET_RUNNING
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if length <= 0 or length > 16_384:
                    raise ValueError("请求体大小无效")
                payload = json.loads(self.rfile.read(length))
                prepared = prepare_dataset_job(payload, self.build_dir)
            except (ValueError, TypeError, json.JSONDecodeError, FileNotFoundError, RuntimeError, subprocess.SubprocessError) as exc:
                self.send_json({"error": str(exc)}, 400)
                return
            with DATASET_LOCK:
                if DATASET_RUNNING:
                    self.send_json({"error": "已有数据集生成任务正在运行"}, 409)
                    return
                DATASET_RUNNING = True
            job_id = uuid.uuid4().hex[:12]
            job_dir = DATASETS / job_id
            job_dir.mkdir(parents=True, exist_ok=False)
            write_json_atomic(job_dir / "job.json", {
                "dataset_id": job_id, "name": DATASET_MODES[prepared["mode"]][0],
                "mode": prepared["mode"], "status": "queued",
                "scenario_count_expected": prepared["scenario_count"],
                "stop_time": prepared["stop"], "output_dt": prepared["output_dt"],
                "scenario_filter": prepared["scenario_id"],
                "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            })
            worker = threading.Thread(
                target=dataset_worker,
                args=(job_id, prepared["executable"], prepared["mode"], prepared["stop"],
                      prepared["output_dt"], prepared["scenario_id"], prepared["scenario_count"]),
                daemon=True,
            )
            worker.start()
            self.send_json({"dataset_id": job_id, "status": "queued",
                            "scenario_count_expected": prepared["scenario_count"]}, 202)
            return
        replay_source_id = None
        replay_source_manifest_sha256 = None
        payload = None
        if request_path.startswith("/api/runs/") and request_path.endswith("/replay"):
            parts = request_path.strip("/").split("/")
            if len(parts) != 4 or not parts[2].isalnum():
                self.send_json({"error": "无效的源 Run ID"}, 400)
                return
            replay_source_id = parts[2]
            try:
                source_run_dir = RUNS / replay_source_id
                source_meta = json.loads((source_run_dir / "run.json").read_text(encoding="utf-8"))
                if source_meta.get("status") != "completed":
                    raise ValueError("源 Run 尚未成功完成，不能重跑")
                source_manifest_path = source_run_dir / "reproducibility.json"
                source_manifest = json.loads(source_manifest_path.read_text(encoding="utf-8"))
                if sha256_file(source_manifest_path) != source_meta.get("reproducibility_manifest_sha256"):
                    raise ValueError("源 Run 复现清单哈希不匹配")
                source_config = source_manifest["configuration"]
                if canonical_json_sha256(source_config) != source_manifest.get("configuration_sha256"):
                    raise ValueError("源 Run 配置快照哈希不匹配")
                for artifact_name, artifact_record in source_manifest.get("artifacts", {}).items():
                    artifact_path = source_run_dir / artifact_name
                    if not artifact_path.is_file() or sha256_file(artifact_path) != artifact_record.get("sha256"):
                        raise ValueError(f"源 Run 结果文件完整性校验失败：{artifact_name}")
                excitation = source_config["excitation"]
                fault = source_config["fault"]
                payload = {
                    "profile": source_config["model_profile"],
                    "stop_time": source_config["stop_time_s"],
                    "output_dt": source_config["output_dt_s"],
                    "command_profile": excitation["profile"],
                    "command_start": excitation["start_s"],
                    "command_before": excitation["before"],
                    "command_after": excitation["after"],
                    "command_amplitude": excitation["amplitude"],
                    "command_frequency": excitation["frequency_hz"],
                    "command_rate": excitation["rate"],
                    "command_phase": excitation["phase_rad"],
                    "command_seed": excitation["seed"],
                    "fault_type": fault["type"],
                    "physical_parameters": source_config.get("physical_parameters", {}),
                }
                if fault["type"] != "none":
                    payload.update({
                        "fault_profile": fault["profile"],
                        "fault_start": fault["start_s"],
                        "fault_end": fault["end_s"],
                        "fault_severity": fault["severity"],
                    })
                replay_source_manifest_sha256 = sha256_file(source_manifest_path)
                request_path = "/api/runs"
            except FileNotFoundError:
                self.send_json({"error": "源 Run 缺少复现清单，无法按原配置重跑"}, 409)
                return
            except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
                self.send_json({"error": f"源 Run 复现清单无效：{exc}"}, 400)
                return
        if request_path != "/api/runs":
            self.send_json({"error": "接口不存在"}, 404)
            return
        try:
            if payload is None:
                length = int(self.headers.get("Content-Length", "0"))
                if length <= 0 or length > 16_384:
                    raise ValueError("请求体大小无效")
                payload = json.loads(self.rfile.read(length))
            profile = payload.get("profile", "simscape")
            if profile not in ("simscape", "diagnosis"):
                raise ValueError("不支持的模型档案")
            stop = finite_number(payload.get("stop_time", 1.0), "仿真时长", 0.05, 10.0)
            output_dt = finite_number(payload.get("output_dt", 0.001), "输出采样间隔", 0.0001, 0.05)
            if stop / output_dt > 100_000:
                raise ValueError("采样点数不能超过 100000")
            command_profile = payload.get("command_profile", "step")
            if command_profile not in ("step", "ramp", "sine", "doublet", "multistep", "random"):
                raise ValueError("不支持的激励类型")
            command_start = finite_number(payload.get("command_start", 0.1), "激励开始时间", 0.0, stop)
            command_before = finite_number(payload.get("command_before", 0.0), "指令初值", -0.04, 0.04)
            command_after = finite_number(payload.get("command_after", 0.015), "阶跃终值", -0.04, 0.04)
            command_amplitude = finite_number(payload.get("command_amplitude", 0.005), "激励幅值", 0.0, 0.04)
            command_frequency = finite_number(payload.get("command_frequency", 1.5), "激励频率", 0.01, 20.0)
            command_rate = finite_number(payload.get("command_rate", 0.04), "斜坡速率", 0.0001, 1.0)
            command_phase = finite_number(payload.get("command_phase", 0.0), "激励相位", -6.283185307, 6.283185307)
            command_seed = payload.get("command_seed", 12345)
            if isinstance(command_seed, bool) or not isinstance(command_seed, int) or not 0 <= command_seed <= 2**32 - 1:
                raise ValueError("随机种子必须是 0 到 4294967295 的整数")
            fault_type = payload.get("fault_type", "none")
            if fault_type not in FAULT_TYPES:
                raise ValueError("不支持的故障类型")
            fault_profile = payload.get("fault_profile", "step")
            if fault_profile not in ("step", "ramp", "exponential", "pulse", "intermittent"):
                raise ValueError("不支持的故障演化轮廓")
            fault_start = finite_number(payload.get("fault_start", min(0.4, stop)), "故障开始时间", 0.0, stop)
            raw_fault_end = payload.get("fault_end", -1.0)
            fault_end = -1.0 if raw_fault_end in (None, "", -1, "-1") else finite_number(raw_fault_end, "故障结束时间", 0.0, stop)
            fault_severity = finite_number(payload.get("fault_severity", 0.5), "故障严重度", 0.0, 1.0)
            parameter_profile_id = payload.get("parameter_profile_id")
            parameter_profile_name = None
            if parameter_profile_id is not None:
                if not isinstance(parameter_profile_id, str) or not parameter_profile_id.isalnum():
                    raise ValueError("参数配置档案 ID 无效")
                try:
                    saved_profile = json.loads((PARAMETER_PROFILES / (parameter_profile_id + ".json")).read_text(encoding="utf-8"))
                except FileNotFoundError:
                    raise ValueError("指定的参数配置档案不存在") from None
                if saved_profile.get("model_profile") != profile:
                    raise ValueError("参数配置档案的模型档案与当前仿真不一致")
                parameter_profile_name = saved_profile.get("name")
            physical_parameters = payload.get("physical_parameters", {})
            if not isinstance(physical_parameters, dict):
                raise ValueError("物理参数必须是一个对象")
            parameter_overrides: list[tuple[int, float]] = []
            for raw_id, raw_value in physical_parameters.items():
                try:
                    parameter_id = int(raw_id)
                except (TypeError, ValueError):
                    raise ValueError(f"物理参数 ID 无效：{raw_id}") from None
                if not 0 <= parameter_id <= 54:
                    raise ValueError(f"物理参数 ID 必须在 0 到 54 之间：{parameter_id}")
                value = finite_number(raw_value, f"物理参数 {parameter_id}", -1e12, 1e12)
                parameter_overrides.append((parameter_id, value))
            if fault_type != "none":
                if fault_type in PUMP_FAULTS and profile != "diagnosis":
                    raise ValueError("泵站故障需要选择诊断扩展档")
                if fault_end >= 0.0 and fault_end <= fault_start:
                    raise ValueError("故障结束时间必须晚于开始时间")
            executable = cli_path(self.build_dir)
        except (ValueError, TypeError, json.JSONDecodeError, FileNotFoundError) as exc:
            self.send_json({"error": str(exc)}, 400)
            return

        with RUN_LOCK:
            if RUNNING:
                self.send_json({"error": "已有仿真任务正在运行，请稍后重试"}, 409)
                return
            RUNNING = True
        run_id = uuid.uuid4().hex[:12]
        run_dir = RUNS / run_id
        run_dir.mkdir(parents=True, exist_ok=False)
        started = time.time()
        command = [
            str(executable), "--profile", profile, "--stop", str(stop),
            "--output-dt", str(output_dt), "--output", str(run_dir),
            "--command-profile", command_profile,
            "--command-start", str(command_start),
            "--command-before", str(command_before),
            "--command-after", str(command_after),
            "--command-amplitude", str(command_amplitude),
            "--command-frequency", str(command_frequency),
            "--command-rate", str(command_rate),
            "--command-phase", str(command_phase),
            "--command-seed", str(command_seed),
        ]
        if fault_type != "none":
            command.extend([
                "--fault-type", fault_type, "--fault-profile", fault_profile,
                "--fault-start", str(fault_start), "--fault-end", str(fault_end),
                "--fault-severity", str(fault_severity),
            ])
        for parameter_id, value in parameter_overrides:
            command.extend(["--param", str(parameter_id), repr(value)])
        try:
            with NATIVE_LOCK:
                completed = subprocess.run(
                    command, cwd=ROOT, capture_output=True, text=True,
                    timeout=max(60.0, stop * 30.0), check=False,
                )
            if completed.returncode != 0:
                raise RuntimeError((completed.stderr or completed.stdout or "EHSS 仿真失败")[-4000:])
            result = load_run(run_dir)
            meta = {
                "run_id": run_id,
                "profile": profile,
                "profile_name": "Simscape 对齐档" if profile == "simscape" else "诊断扩展档",
                "stop_time": stop,
                "output_dt": output_dt,
                "command_profile": command_profile,
                "command_start": command_start,
                "command_before": command_before,
                "command_after": command_after,
                "command_amplitude": command_amplitude,
                "command_frequency": command_frequency,
                "command_rate": command_rate,
                "command_phase": command_phase,
                "command_seed": command_seed,
                "fault_type": fault_type,
                "fault_name": FAULT_TYPES[fault_type],
                "fault_profile": fault_profile if fault_type != "none" else None,
                "fault_start": fault_start if fault_type != "none" else None,
                "fault_end": fault_end if fault_type != "none" else None,
                "fault_severity": fault_severity if fault_type != "none" else None,
                "physical_parameters": {str(pid): value for pid, value in parameter_overrides},
                "parameter_profile_id": parameter_profile_id,
                "parameter_profile_name": parameter_profile_name,
                "created_at": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(started)),
                "elapsed_seconds": round(time.time() - started, 3),
                "status": "completed",
                "sample_count": result["sample_count"],
                "accepted_steps": result["summary"].get("accepted_steps"),
                "rejected_steps": result["summary"].get("rejected_steps"),
                "finite": result["summary"].get("finite"),
                "replayed_from_run_id": replay_source_id,
                "replay_source_manifest_sha256": replay_source_manifest_sha256,
            }
            csv_path = run_dir / "thermal_liquid_network.csv"
            summary_path = run_dir / "thermal_liquid_network_summary.json"
            profile_snapshot = None
            if parameter_profile_id is not None:
                profile_path = PARAMETER_PROFILES / (parameter_profile_id + ".json")
                profile_snapshot = {
                    "profile_id": parameter_profile_id,
                    "profile_name": parameter_profile_name,
                    "sha256": sha256_file(profile_path),
                }
            reproducibility_config = {
                "model_profile": profile,
                "stop_time_s": stop,
                "output_dt_s": output_dt,
                "excitation": {
                    "profile": command_profile, "start_s": command_start,
                    "before": command_before, "after": command_after,
                    "amplitude": command_amplitude, "frequency_hz": command_frequency,
                    "rate": command_rate, "phase_rad": command_phase, "seed": command_seed,
                },
                "fault": {
                    "type": fault_type,
                    "profile": fault_profile if fault_type != "none" else None,
                    "start_s": fault_start if fault_type != "none" else None,
                    "end_s": fault_end if fault_type != "none" else None,
                    "severity": fault_severity if fault_type != "none" else None,
                },
                "physical_parameters": {str(pid): value for pid, value in sorted(parameter_overrides)},
                "parameter_profile": profile_snapshot,
            }
            reproducibility_manifest = {
                "schema_version": "ehss-run-reproducibility/1.0",
                "run_id": run_id,
                "created_at": meta["created_at"],
                "replay_source": (
                    {"run_id": replay_source_id, "manifest_sha256": replay_source_manifest_sha256}
                    if replay_source_id else None
                ),
                "configuration": reproducibility_config,
                "configuration_sha256": canonical_json_sha256(reproducibility_config),
                "engine": {
                    "executable": executable.name,
                    "sha256": sha256_file(executable),
                    "build_directory_name": executable.parent.name,
                    "source_revision": os.environ.get("EHSS_SOURCE_REVISION") or os.environ.get("GITHUB_SHA"),
                },
                "runtime": {
                    "python_version": sys.version.split()[0],
                    "platform": platform.platform(),
                    "system": sys.platform,
                },
                "artifacts": {
                    "thermal_liquid_network.csv": {
                        "sha256": sha256_file(csv_path), "size_bytes": csv_path.stat().st_size,
                    },
                    "thermal_liquid_network_summary.json": {
                        "sha256": sha256_file(summary_path), "size_bytes": summary_path.stat().st_size,
                    },
                },
                "integrity_policy": "SHA-256 records identify saved inputs and outputs; they do not by themselves prove numerical determinism across platforms or compiler/runtime versions.",
            }
            manifest_path = run_dir / "reproducibility.json"
            manifest_path.write_text(json.dumps(reproducibility_manifest, ensure_ascii=False, indent=2), encoding="utf-8")
            meta["reproducibility_manifest_sha256"] = sha256_file(manifest_path)
            meta["configuration_sha256"] = reproducibility_manifest["configuration_sha256"]
            (run_dir / "run.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
            self.send_json({"run": meta, "reproducibility": reproducibility_manifest, **result})
        except (OSError, subprocess.SubprocessError, RuntimeError, ValueError, json.JSONDecodeError) as exc:
            shutil.rmtree(run_dir, ignore_errors=True)
            self.send_json({"error": str(exc)}, 500)
        finally:
            with RUN_LOCK:
                RUNNING = False


DLL_DIRECTORY_HANDLES = []


def configure_native_dll_search(build_dir: Path) -> None:
    """Keep Windows DLL search handles alive for the selected native build layout."""
    if os.name != "nt" or not hasattr(os, "add_dll_directory"):
        return
    for candidate in (build_dir, build_dir / "Release", build_dir / "bin"):
        if candidate.is_dir():
            DLL_DIRECTORY_HANDLES.append(os.add_dll_directory(str(candidate.resolve())))


def main() -> int:
    parser = argparse.ArgumentParser(description="EHSS local visual simulation workbench")
    parser.add_argument("--build-dir", type=Path, default=ROOT / "build-release")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    Handler.build_dir = args.build_dir.resolve()
    configure_native_dll_search(Handler.build_dir)
    server = ThreadingHTTPServer((args.host, args.port), Handler)
    print(f"EHSS Workbench: http://{args.host}:{args.port}")
    print(f"Build directory: {Handler.build_dir}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping EHSS Workbench")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
