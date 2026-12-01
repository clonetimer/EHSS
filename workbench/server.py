#!/usr/bin/env python3
"""Local EHSS workbench backed by the real C++ Thermal Liquid CLI.

No simulation equations are reimplemented here. Each run invokes ehss_tl_cli and
serves the CSV/summary produced by the native kernel.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse


ROOT = Path(__file__).resolve().parents[1]
STATIC = Path(__file__).resolve().parent / "static"
RUNS = ROOT / "results" / "workbench"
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
    series = {}
    for key, (column, label, unit) in CHANNELS.items():
        values = []
        for row in sampled:
            try:
                value = float(row[column])
            except (KeyError, ValueError, TypeError):
                value = None
            values.append(value if value is not None and math.isfinite(value) else None)
        series[key] = {"label": label, "unit": unit, "values": values}
    return {
        "summary": summary,
        "time": [float(row["time"]) for row in sampled],
        "series": series,
        "sample_count": len(rows),
    }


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
        path = urlparse(self.path).path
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

    def do_POST(self) -> None:
        global RUNNING
        if urlparse(self.path).path != "/api/runs":
            self.send_json({"error": "接口不存在"}, 404)
            return
        try:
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
        try:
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
                "created_at": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(started)),
                "elapsed_seconds": round(time.time() - started, 3),
                "status": "completed",
                "sample_count": result["sample_count"],
                "accepted_steps": result["summary"].get("accepted_steps"),
                "rejected_steps": result["summary"].get("rejected_steps"),
                "finite": result["summary"].get("finite"),
            }
            (run_dir / "run.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
            self.send_json({"run": meta, **result})
        except (OSError, subprocess.SubprocessError, RuntimeError, ValueError, json.JSONDecodeError) as exc:
            shutil.rmtree(run_dir, ignore_errors=True)
            self.send_json({"error": str(exc)}, 500)
        finally:
            with RUN_LOCK:
                RUNNING = False


def main() -> int:
    parser = argparse.ArgumentParser(description="EHSS local visual simulation workbench")
    parser.add_argument("--build-dir", type=Path, default=ROOT / "build-release")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    Handler.build_dir = args.build_dir.resolve()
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
