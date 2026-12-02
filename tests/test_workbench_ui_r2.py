#!/usr/bin/env python3
"""Static contract checks for EHSS Workbench UI R2 foundations."""
from __future__ import annotations

import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    html = (ROOT / "workbench" / "static" / "index.html").read_text(encoding="utf-8")
    registry = json.loads((ROOT / "workbench" / "device_registry.json").read_text(encoding="utf-8"))
    parameters = (ROOT / "workbench" / "parameters.py").read_text(encoding="utf-8")

    assert registry["schema_version"] == "ehss-workbench-device-registry/1.0"
    components = registry["components"]
    ids = [item["id"] for item in components]
    assert len(ids) == len(set(ids)) == 8
    for item in components:
        assert (f'data-component="{item["id"]}"' in html or f"data-component='{item['id']}'" in html), f"missing SVG binding for {item['id']}"
        assert item["subsystem"] in {entry["id"] for entry in registry["subsystems"]}
        if item["parameter_group"] is not None:
            assert f'("{item["parameter_group"]}",' in parameters
        assert set(item["actions"]).issubset({"select", "show_details"})

    for token in (
        "--ehss-bg-canvas", "--ehss-bg-panel", "--ehss-text-primary",
        "--ehss-accent", "--ehss-warning", "--ehss-danger", "--ehss-success",
        "--ehss-focus-ring", "prefers-reduced-motion",
    ):
        assert token in html, f"missing design token or accessibility rule: {token}"

    assert "<main id=\"main\">" in html
    assert 'id="componentTelemetry"' in html
    assert 'id="componentParameters"' in html
    assert 'window.openModelParameterGroup=async function(groupId)' in html
    assert 'updateComponentTelemetry(snapshot)' in html
    assert "Run 均值标准差" in html and "标准误" in html and "变异系数" in html
    assert "分组指标与重复运行离散性" in html and "groupRows" in html
    assert "time_axis_compatibility" in html and "采样时间轴" in html
    assert 'id="resampleInterval"' in html and "resample_dt" in html
    assert "重采样误差诊断" in html and "leave_one_out_max_abs_residual" in html
    assert '/api/runs/"+run.run_id+"/reproducibility' in html
    assert 'reproducibilityLink.textContent="复现证据"' in html
    assert 'replayButton.textContent="按原配置重跑"' in html and '/replay' in html
    assert "Run 清单与复现标识" in html and "provenanceRows" in html
    server = (ROOT / "workbench" / "server.py").read_text(encoding="utf-8")
    assert 'PARAMETER_PROFILES = RUNS / "parameter_profiles"' in server
    assert 'if path == "/api/parameter-profiles":' in server
    assert 'if request_path == "/api/parameter-profiles":' in server
    assert 'def do_DELETE(self)' in server
    assert '"parameter_profile_id": parameter_profile_id' in server
    assert 'if path == "/api/device-registry":' in server
    assert 'path.endswith("/reproducibility")' in server
    assert 'request_path.endswith("/replay")' in server and "replayed_from_run_id" in server
    assert "源 Run 结果文件完整性校验失败" in server
    assert 'ehss-run-reproducibility/1.0' in server
    assert '("配置 SHA-256", meta.get("configuration_sha256"))' in server
    assert "Preserve report access for R1 Runs" in server
    assert "configure_native_dll_search(Handler.build_dir)" in server
    assert "os.add_dll_directory" in server
    assert 'sys.path.insert(0, str(Path(__file__).resolve().parent))' in server
    assert '("原始 CSV SHA-256", manifest.get("artifacts", {}).get("thermal_liquid_network.csv", {}).get("sha256"))' in server
    assert ".tab-panel.active{display:block}" in html
    assert "#deviceTab.active{display:flex" in html
    assert "#deviceTab{display:flex" not in html

    print("EHSS Workbench UI R2 foundation checks: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
