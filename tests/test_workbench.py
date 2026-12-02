#!/usr/bin/env python3
"""End-to-end smoke test for the local EHSS web workbench."""
from __future__ import annotations

import json
import os
import re
import shutil
import tempfile
from pathlib import Path
import subprocess
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
PORT = int(os.environ.get("EHSS_WORKBENCH_TEST_PORT", "18765"))
BASE = f"http://127.0.0.1:{PORT}"


def request(path: str, payload: dict | None = None, method: str | None = None) -> dict:
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    req = Request(BASE + path, data=data, headers={"Content-Type": "application/json"}, method=method)
    with urlopen(req, timeout=90) as response:
        return json.loads(response.read().decode("utf-8"))


def main() -> int:
    server = subprocess.Popen(
        [sys.executable, str(ROOT / "workbench" / "server.py"),
         "--build-dir", str(ROOT / "build"), "--port", str(PORT)],
        cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
    )
    try:
        capabilities = None
        for _ in range(60):
            if server.poll() is not None:
                output = server.stdout.read() if server.stdout else ""
                raise RuntimeError(f"workbench server exited early:\n{output}")
            try:
                capabilities = request("/api/capabilities")
                break
            except (URLError, TimeoutError):
                time.sleep(0.25)
        assert capabilities is not None, "workbench server did not become ready"

        saved_profile = request("/api/parameter-profiles", {
            "name": "E2E valve baseline", "model_profile": "simscape",
            "physical_parameters": {"0": 2.5e-8, "45": 12.5},
        }, method="POST")
        assert saved_profile["schema_version"] == "ehss-parameter-profile/1.0"
        assert saved_profile["parameter_count"] == 2
        loaded_profile = request("/api/parameter-profiles/" + saved_profile["profile_id"])
        assert loaded_profile["physical_parameters"] == {"0": 2.5e-8, "45": 12.5}
        listed_profiles = request("/api/parameter-profiles")
        assert any(item["profile_id"] == saved_profile["profile_id"] for item in listed_profiles["profiles"])
        try:
            request("/api/parameter-profiles", {
                "name": "Invalid range", "model_profile": "simscape",
                "physical_parameters": {"0": 1.0},
            }, method="POST")
            raise AssertionError("out-of-range physical parameter profile must be rejected")
        except HTTPError as error:
            assert error.code == 400
        device_registry = request("/api/device-registry")
        assert device_registry["schema_version"] == "ehss-workbench-device-registry/1.0"
        assert len(device_registry["components"]) == 8
        assert len(device_registry["subsystems"]) == 5
        assert all(component["id"] and component["telemetry"] is not None for component in device_registry["components"])
        assert capabilities["ready"], capabilities.get("error")
        assert capabilities["engine"] == "EHSS C++ Thermal Liquid DAE"
        assert capabilities["fault_injection"] is True
        assert len(capabilities["fault_types"]) == 14

        result = request("/api/runs", {
            "profile": "simscape", "stop_time": 0.05, "output_dt": 0.005,
            "command_profile": "step", "command_start": 0.01,
            "parameter_profile_id": saved_profile["profile_id"],
            "physical_parameters": saved_profile["physical_parameters"],
        })
        assert result["run"]["parameter_profile_id"] == saved_profile["profile_id"]
        assert result["run"]["parameter_profile_name"] == saved_profile["name"]
        run = result["run"]
        assert run["configuration_sha256"]
        reproducibility = request("/api/runs/" + run["run_id"] + "/reproducibility")
        assert reproducibility["integrity_ok"] is True
        assert reproducibility["manifest"]["schema_version"] == "ehss-run-reproducibility/1.0"
        assert reproducibility["manifest"]["configuration"]["excitation"]["seed"] == 12345
        assert len(reproducibility["manifest"]["engine"]["sha256"]) == 64
        assert all(item["matches"] for item in reproducibility["artifacts"])
        assert reproducibility["manifest_matches_run_record"] is True
        research = request("/api/experiments", {
            "name": "E2E valve fault comparison",
            "objective": "Verify component-level fault response against baseline.",
        }, method="POST")
        assert research["schema_version"] == "ehss-research-experiment/1.0"
        assert len(research["groups"]) == 4
        assigned = request("/api/experiments/" + research["experiment_id"] + "/runs", {
            "run_id": run["run_id"], "group_id": "baseline",
        }, method="POST")
        assert run["run_id"] in assigned["group"]["run_ids"]
        deleted_profile = request("/api/parameter-profiles/" + saved_profile["profile_id"], method="DELETE")
        assert deleted_profile["deleted"] == saved_profile["profile_id"]
        source_csv = ROOT / "results" / "workbench" / run["run_id"] / "thermal_liquid_network.csv"
        source_csv_bytes = source_csv.read_bytes()
        try:
            source_csv.write_bytes(source_csv_bytes + b"\\n")
            try:
                request("/api/runs/" + run["run_id"] + "/replay", {}, method="POST")
                raise AssertionError("replay must reject a source Run with modified output files")
            except HTTPError as error:
                assert error.code == 400
                assert "完整性校验失败" in error.read().decode("utf-8", "replace")
        finally:
            source_csv.write_bytes(source_csv_bytes)
        replicate_result = request("/api/runs/" + run["run_id"] + "/replay", {}, method="POST")
        replicate_run = replicate_result["run"]
        assert replicate_run["replayed_from_run_id"] == run["run_id"]
        replicate_evidence = request("/api/runs/" + replicate_run["run_id"] + "/reproducibility")
        assert replicate_evidence["integrity_ok"] is True
        assert replicate_evidence["manifest"]["replay_source"]["run_id"] == run["run_id"]
        assert replicate_evidence["manifest"]["configuration"]["physical_parameters"] == reproducibility["manifest"]["configuration"]["physical_parameters"]
        assert replicate_evidence["manifest"]["artifacts"]["thermal_liquid_network.csv"]["sha256"] == reproducibility["manifest"]["artifacts"]["thermal_liquid_network.csv"]["sha256"]
        request("/api/experiments/" + research["experiment_id"] + "/runs", {
            "run_id": replicate_run["run_id"], "group_id": "baseline",
        }, method="POST")
        fault_run_result = request("/api/runs", {
            "profile": "simscape", "stop_time": 0.05, "output_dt": 0.005,
            "command_profile": "step", "command_start": 0.01,
            "fault_type": "valve_internal_leakage", "fault_profile": "step",
            "fault_start": 0.01, "fault_end": 0.04, "fault_severity": 0.35,
        })
        fault_run = fault_run_result["run"]
        request("/api/experiments/" + research["experiment_id"] + "/runs", {
            "run_id": fault_run["run_id"], "group_id": "fault",
        }, method="POST")
        try:
            analysis = request("/api/experiments/" + research["experiment_id"] + "/analysis")
        except HTTPError as error:
            raise AssertionError("experiment analysis failed: " + error.read().decode("utf-8", "replace")) from error
        assert analysis["experiment_id"] == research["experiment_id"]
        assert analysis["time_axis_compatibility"]["compatible"] is True
        assert all(item["compatible"] for item in analysis["time_axis_compatibility"]["runs"])
        assert len(analysis["groups"]) == 4
        assert analysis["consistency"]
        assert all(item["compatible_with_baseline"] for item in analysis["consistency"])
        assert "every original CSV sample" in analysis["comparison_basis"]
        assert "full-rate raw CSV" not in analysis["limitations"][0]
        assert all(run_item["analysis_sample_count_source"] == "thermal_liquid_network.csv"
                   for group in analysis["groups"] for run_item in group["runs"])
        assert all(run_item["configuration_sha256"] and run_item["reproducibility_manifest_sha256"]
                   for group in analysis["groups"] for run_item in group["runs"])
        fault_consistency = next(item for item in analysis["consistency"] if item["run_id"] == fault_run["run_id"])
        assert fault_consistency["compatible_with_baseline"] is True
        windowed_analysis = request("/api/experiments/" + research["experiment_id"] + "/analysis?start_time=0.01&end_time=0.04&steady_start=0.02&steady_end=0.04")
        assert windowed_analysis["analysis_window"] == {"start_time": 0.01, "end_time": 0.04}
        assert windowed_analysis["steady_window"] == {"start_time": 0.02, "end_time": 0.04}
        assert windowed_analysis["steady_group_summaries"]
        steady_baseline = next(item for item in windowed_analysis["steady_group_summaries"] if item["id"] == "baseline")
        assert steady_baseline["channels"]["position"]["run_count"] == 2
        assert steady_baseline["channels"]["position"]["run_mean_dispersion"]["sample_stddev"] is not None
        try:
            request("/api/experiments/" + research["experiment_id"] + "/analysis?start_time=0.01&end_time=0.04&steady_start=0.00&steady_end=0.02")
            raise AssertionError("steady window outside analysis interval must be rejected")
        except HTTPError as error:
            assert error.code == 400
        baseline_summary = next(item for item in analysis["group_summaries"] if item["id"] == "baseline")
        assert "position" in baseline_summary["channels"]
        assert "mean_of_run_means" in baseline_summary["channels"]["position"]
        assert baseline_summary["channels"]["position"]["run_count"] == 2
        assert baseline_summary["channels"]["position"]["run_mean_dispersion"]["standard_error"] is not None
        assert baseline_summary["channels"]["position"]["run_mean_dispersion"]["dispersion_status"] == "descriptive"
        assert "parameter_differences" in analysis and "effects_vs_baseline" in analysis
        fault_delta = next(item for item in analysis["parameter_differences"] if item["run_id"] == fault_run["run_id"])
        assert fault_delta["fault_changed"] is True
        assert fault_delta["fault_type"] == "valve_internal_leakage"
        position_effect = next(item for item in analysis["effects_vs_baseline"] if item["group_id"] == "fault" and item["channel"] == "position")
        assert position_effect["absolute_delta"] == position_effect["candidate_mean"] - position_effect["baseline_mean"]
        assert position_effect["percent_change_status"] in ("available", "baseline_near_zero")
        assert any("Group summaries weight each Run equally" in item for item in analysis["limitations"])
        assert "display charts remain downsampled" in analysis["comparison_basis"].lower()
        assert "No confidence intervals or statistical significance tests are computed." in analysis["limitations"]
        listed_experiments = request("/api/experiments")
        assert any(item["experiment_id"] == research["experiment_id"] for item in listed_experiments["experiments"])
        loaded_experiment = request("/api/experiments/" + research["experiment_id"])
        assert loaded_experiment["groups"][0]["run_ids"] == [run["run_id"], replicate_run["run_id"]]
        try:
            request("/api/experiments/" + research["experiment_id"] + "/runs", {
                "run_id": "doesnotexist123", "group_id": "fault",
            }, method="POST")
            raise AssertionError("unknown run assignment must be rejected")
        except HTTPError as error:
            assert error.code == 404

        mismatched_run = request("/api/runs", {
            "profile": "simscape", "stop_time": 0.05, "output_dt": 0.004,
            "command_profile": "step", "command_start": 0.01,
        })["run"]
        request("/api/experiments/" + research["experiment_id"] + "/runs", {
            "run_id": mismatched_run["run_id"], "group_id": "parameter",
        }, method="POST")
        try:
            request("/api/experiments/" + research["experiment_id"] + "/analysis")
            raise AssertionError("incompatible sampling grids must be rejected")
        except HTTPError as error:
            assert error.code == 400
            assert "采样时间轴" in error.read().decode("utf-8", "replace")
        resampled_analysis = request(
            "/api/experiments/" + research["experiment_id"] + "/analysis?resample_dt=0.005"
        )
        resampling = resampled_analysis["time_axis_compatibility"]["resampling"]
        assert resampled_analysis["time_axis_compatibility"]["compatible"] is True
        assert resampling["applied"] is True
        assert resampling["method"] == "piecewise_linear"
        assert resampling["target_dt_s"] == 0.005
        assert resampling["target_sample_count"] >= 2
        assert resampling["interpolation_error"]
        assert "not a rigorous error bound" in resampling["error_interpretation"]
        assert any("does not create new physical information" in item for item in resampled_analysis["limitations"])
        assert resampled_analysis["analysis_window"]["end_time"] == 0.05
        try:
            request("/api/experiments/" + research["experiment_id"] + "/analysis?resample_dt=0.002")
            raise AssertionError("resampling must reject upsampling")
        except HTTPError as error:
            assert error.code == 400
            assert "不得小于最粗源采样间隔" in error.read().decode("utf-8", "replace")

        run = result["run"]
        assert run["status"] == "completed"
        assert run["finite"] is True
        assert run["sample_count"] >= 2
        assert len(result["time"]) >= 2
        assert len(result["series"]["position"]["values"]) == len(result["time"])
        assert result["series"]["pressure_a"]["unit"] == "Pa"
        assert result["series"]["command"]["label"] == "作动器位置指令"
        assert run["command_profile"] == "step"

        sine = request("/api/runs", {
            "profile": "diagnosis", "stop_time": 0.05, "output_dt": 0.005,
            "command_profile": "sine", "command_start": 0.0,
            "command_amplitude": 0.003, "command_frequency": 2.0, "command_seed": 7,
        })
        assert sine["run"]["status"] == "completed"
        assert sine["run"]["profile"] == "diagnosis"
        assert sine["run"]["command_profile"] == "sine"
        assert len(sine["series"]["command"]["values"]) == len(sine["time"])
        fault_experiment = request("/api/runs", {
            "profile": "diagnosis", "stop_time": 0.05, "output_dt": 0.005,
            "command_profile": "step", "command_start": 0.01,
            "fault_type": "valve_internal_leakage", "fault_profile": "step",
            "fault_start": 0.01, "fault_end": 0.04, "fault_severity": 0.4,
        })
        assert fault_experiment["run"]["fault_type"] == "valve_internal_leakage"
        valve_experiments = request("/api/components/valve/experiments")
        assert valve_experiments["status"] == "historical_fault_experiment"
        assert valve_experiments["related_runs"][0]["run_id"] == fault_experiment["run"]["run_id"]
        assert valve_experiments["related_runs"][0]["match"] == "fault"
        cylinder_experiments = request("/api/components/cylinder/experiments")
        assert cylinder_experiments["status"] == "no_related_experiment"
        assert "不代表当前设备实时故障状态" in valve_experiments["status_scope"]

        comparison = request("/api/compare", {"run_ids": [run["run_id"], sine["run"]["run_id"]]})
        assert len(comparison["runs"]) == 2
        assert comparison["runs"][0]["series"]["position"]["unit"] == "m"

        fault = request("/api/runs", {
            "profile": "diagnosis", "stop_time": 0.05, "output_dt": 0.005,
            "command_profile": "step", "command_start": 0.01,
            "fault_type": "cylinder_internal_leakage", "fault_profile": "ramp",
            "fault_start": 0.01, "fault_end": 0.04, "fault_severity": 0.5,
        })
        assert fault["run"]["status"] == "completed"
        assert fault["run"]["fault_type"] == "cylinder_internal_leakage"
        assert fault["run"]["fault_severity"] == 0.5

        try:
            request("/api/runs", {
                "profile": "simscape", "stop_time": 0.05, "output_dt": 0.005,
                "command_start": 0.01, "fault_type": "pump_speed_loss",
            })
            raise AssertionError("pump fault must require diagnosis profile")
        except HTTPError as error:
            assert error.code == 400

        history = request("/api/runs")
        assert any(item["run_id"] == run["run_id"] for item in history["runs"])
        restored = request("/api/runs/" + run["run_id"])
        assert restored["run"]["run_id"] == run["run_id"]
        with urlopen(BASE + "/api/runs/" + run["run_id"] + "/csv", timeout=30) as response:
            assert response.headers.get("Content-Type", "").startswith("text/csv")
            assert response.read(64).startswith(b"time,")
        with urlopen(BASE + "/api/runs/" + run["run_id"] + "/summary", timeout=30) as response:
            summary_export = json.loads(response.read().decode("utf-8"))
            assert summary_export["sample_count"] == run["sample_count"]
        with urlopen(BASE + "/api/runs/" + run["run_id"] + "/report", timeout=30) as response:
            report = response.read().decode("utf-8")
            assert "EHSS 电液伺服系统仿真实验报告" in report
            assert "主要物理量统计" in report
            assert "不代表真实设备标定" in report
            assert "配置 SHA-256" in report and "原始 CSV SHA-256" in report

        try:
            request("/api/datasets", {"mode": "classification", "stop_time": 0.05, "output_dt": 0.01})
            raise AssertionError("oversized classification dataset must be rejected by workbench batch cap")
        except HTTPError as error:
            assert error.code == 400

        dataset_response = request("/api/datasets", {
            "mode": "default", "stop_time": 0.05, "output_dt": 0.005,
            "scenario_id": "normal_000_task_step",
        })
        dataset_id = dataset_response["dataset_id"]
        assert dataset_response["status"] == "queued"
        dataset = None
        for _ in range(120):
            dataset = request("/api/datasets/" + dataset_id)
            if dataset["status"] in ("completed", "failed"):
                break
            time.sleep(0.25)
        assert dataset is not None and dataset["status"] == "completed", dataset
        audit = dataset["audit"]
        assert audit["passed"] is True
        assert audit["scenario_count"] == 1
        assert audit["sample_count"] >= 2
        assert audit["measurement_truth_separated"] is True
        assert audit["truth_values_finite"] is True
        assert audit["task_profiles"] == {"step": 1}
        assert "measurement_position_m" in audit["measurement_valid_ratio"]
        linked_dataset_response = request("/api/datasets", {
            "mode": "default", "stop_time": 0.05, "output_dt": 0.005,
            "scenario_id": "valve_leakage_050_task_step",
        })
        linked_dataset_id = linked_dataset_response["dataset_id"]
        linked_dataset = None
        for _ in range(120):
            linked_dataset = request("/api/datasets/" + linked_dataset_id)
            if linked_dataset["status"] in ("completed", "failed"):
                break
            time.sleep(0.25)
        assert linked_dataset is not None and linked_dataset["status"] == "completed", linked_dataset
        linked_scenarios = request("/api/components/valve/datasets")
        assert linked_scenarios["scenario_count"] >= 1
        assert any(item["dataset_id"] == linked_dataset_id and item["scenario_id"] == "valve_leakage_050_task_step"
                   for item in linked_scenarios["related_scenarios"])
        assert request("/api/components/cylinder/datasets")["scenario_count"] == 0

        scenario_list = request("/api/datasets/" + dataset_id + "/scenarios")
        assert len(scenario_list["scenarios"]) == 1
        scenario_path = "/api/datasets/" + dataset_id + "/scenarios/normal_000_task_step"
        measurement_view = request(scenario_path + "?view=measurement")
        truth_view = request(scenario_path + "?view=truth")
        assert measurement_view["view"] == "measurement"
        assert truth_view["view"] == "truth"
        assert "position_m" in measurement_view["channels"]
        assert "position_m" in truth_view["channels"]
        assert len(measurement_view["time"]) == len(measurement_view["channels"]["position_m"]["values"])
        assert measurement_view["channels"]["position_m"]["valid"] is not None
        assert truth_view["channels"]["position_m"]["valid"] is None
        try:
            request(scenario_path + "?view=both")
            raise AssertionError("mixed measurement/truth view must be rejected")
        except HTTPError as error:
            assert error.code == 400
        with urlopen(BASE + "/api/datasets/" + dataset_id + "/download", timeout=30) as response:
            archive = response.read()
            assert response.headers.get("Content-Type") == "application/zip"
            assert archive[:2] == b"PK"

        sensor_dataset_response = request("/api/datasets", {
            "mode": "default", "stop_time": 1.2, "output_dt": 0.01,
            "scenario_id": "position_sensor_bias_task_step",
        })
        sensor_dataset_id = sensor_dataset_response["dataset_id"]
        sensor_dataset = None
        for _ in range(120):
            sensor_dataset = request("/api/datasets/" + sensor_dataset_id)
            if sensor_dataset["status"] in ("completed", "failed"):
                break
            time.sleep(0.25)
        assert sensor_dataset is not None and sensor_dataset["status"] == "completed", sensor_dataset
        sensor_path = "/api/datasets/" + sensor_dataset_id + "/scenarios/position_sensor_bias_task_step"
        sensor_measurement = request(sensor_path + "?view=measurement")
        sensor_truth = request(sensor_path + "?view=truth")
        measured = sensor_measurement["channels"]["position_m"]["values"][-1]
        true_position = sensor_truth["channels"]["position_m"]["values"][-1]
        assert abs(measured - true_position) > 1e-4, (measured, true_position)
        ui = (ROOT / "workbench" / "static" / "index.html").read_text(encoding="utf-8")
        assert 'data-tab="deviceTab"' in ui
        assert 'id="configStageLive"' in ui
        assert 'sim.id="simulationTab"' in ui
        assert 'data-tab="historyTab"' in ui
        assert 'data-tab="datasetTab"' in ui
        assert 'id="liveStart"' in ui and '$("liveStart").onclick' in ui
        assert 'id="livePause"' in ui and '$("livePause").onclick' in ui
        assert 'id="liveResume"' in ui and '$("liveResume").onclick' in ui
        assert 'id="liveStop"' in ui and '$("liveStop").onclick' in ui
        assert 'dataset.configTab' in ui and 'dataset.resultTab' in ui and 'dataset.datasetTab' in ui
        assert 'button.dataset.configTab=group.id' in ui
        assert 'button.dataset.resultTab=id' in ui
        assert 'button.dataset.datasetTab=id' in ui
        assert 'openModal("model","配置仿真参数")' in ui
        assert 'document.querySelector(\'[data-result-tab="charts"]\').click()' in ui
        assert 'document.querySelector(\'[data-dataset-tab="browse"]\').click()' in ui
        assert 'window.openRunResult=function(data)' in ui and 'render(data);showResult();' in ui
        assert 'browse.onclick=()=>{document.querySelector(\'[data-tab="datasetTab"]\').click();document.querySelector(\'[data-dataset-tab="browse"]\').click();openDatasetExplorer(job.dataset_id)}' in ui
        assert 'html,body{height:100%;overflow:hidden}' in ui
        assert 'main{width:100%;max-width:1440px;flex:1 1 auto;min-height:0;height:0' in ui
        assert '.tab-panel{display:none;height:100%;min-height:0;overflow:auto' in ui
        assert '#deviceTab .device-panel{height:auto;flex:1 1 0;min-height:0}' in ui
        assert '.live-embed .live-workspace{height:auto' in ui
        assert '.config-tab-content{flex:1 1 auto;min-height:0;overflow:auto' in ui
        assert 'id="hydraulicSchematic"' in ui
        assert 'id="componentTelemetry"' in ui
        assert 'id="componentParameters"' in ui
        assert 'id="componentHistory"' in ui
        assert 'id="componentDatasets"' in ui
        assert 'id="modelParameterSearch"' in ui
        assert 'data-tab="researchTab"' in ui
        assert 'id="researchName"' in ui
        assert 'id="createResearchExperiment"' in ui
        assert 'id="assignResearchRuns"' in ui
        assert 'id="analyzeResearchExperiment"' in ui
        assert 'id="researchAnalysis"' in ui
        assert '实验自变量差异（相对首个基准 Run）' in ui
        assert '相对基准组的物理量变化' in ui
        assert 'baseline_near_zero' in (ROOT / "workbench" / "server.py").read_text(encoding="utf-8")
        assert '/api/experiments/"+encodeURIComponent(activeResearchExperimentId)+"/analysis' in ui
        assert 'api("/api/experiments"' in ui
        assert 'api("/api/experiments/"+activeResearchExperimentId+"/runs"' in ui
        assert 'id="savedParameterProfiles"' in ui
        assert 'id="saveParameterProfile"' in ui
        assert 'id="loadParameterProfile"' in ui
        assert 'id="deleteParameterProfile"' in ui
        assert 'api("/api/parameter-profiles"' in ui
        assert 'param-meta' in ui and '建议范围' in ui and '默认值' in ui
        assert 'param-reset' in ui and '恢复默认' in ui
        assert 'api("/api/components/"+encodeURIComponent(componentId)+"/datasets")' in ui
        assert 'loadComponentDatasets(id)' in ui
        assert 'api("/api/components/"+encodeURIComponent(componentId)+"/datasets")' in ui
        assert 'loadComponentExperiments(id)' in ui
        assert 'api("/api/components/"+encodeURIComponent(componentId)+"/experiments")' in ui
        assert 'view.onclick=async()=>{try{const result=await api("/api/runs/"+run.run_id);window.openRunResult(result)}' in ui
        assert 'window.openModelParameterGroup=async function(groupId)' in ui
        assert 'updateComponentTelemetry(snapshot)' in ui
        assert 'loadDeviceRegistry();' in ui
        assert 'api("/api/device-registry")' in ui
        assert 'id="pistonGroup"' in ui
        assert 'id="valveSpool"' in ui
        assert 'id="simulationConfig"' in ui
        for control in ("deviceModelConfig", "deviceCreateRun", "deviceOpenReplay", "deviceDetailLink"):
            assert f'id="{control}"' in ui
            assert f'$("{control}").onclick' in ui
        for component in ("pump", "filter", "valve", "cylinder", "accumulator", "relief", "sensors", "reservoir"):
            assert f'data-component="{component}"' in ui
        for subsystem in ("actuation", "power", "control", "sensing", "fluid"):
            assert f'data-subsystem="{subsystem}"' in ui
        for view in ("external", "top", "side"):
            assert f'data-device-view="{view}"' in ui

        script_match = re.search(r"<script>(.*?)</script>", ui, re.S)
        assert script_match, "workbench inline script missing"
        node = shutil.which("node")
        if node:
            with tempfile.NamedTemporaryFile("w", suffix=".js", encoding="utf-8", delete=False) as script_file:
                script_file.write(script_match.group(1))
                script_path = Path(script_file.name)
            try:
                checked = subprocess.run([node, "--check", str(script_path)], capture_output=True, text=True)
                assert checked.returncode == 0, checked.stderr
            finally:
                script_path.unlink(missing_ok=True)

        live = request("/api/live/start", {
            "profile": "simscape", "stop_time": 0.2, "speed": 4.0,
            "command_profile": "step", "command_start": 0.02,
            "command_before": 0.0, "command_after": 0.008,
            "command_amplitude": 0.003, "command_frequency": 1.5,
            "command_rate": 0.04, "command_seed": 12345, "fault_type": "none",
        })
        assert live["status"] == "running"
        live_state = None
        for _ in range(240):
            live_state = request("/api/live/state")
            if live_state["status"] in ("completed", "failed", "stopped"):
                break
            time.sleep(0.1)
        assert live_state is not None and live_state["status"] == "completed", live_state
        assert live_state["simulation_time"] >= 0.2
        assert len(live_state["history"]) >= 2
        assert "position" in live_state["snapshot"]
        assert "pressure_a" in live_state["snapshot"]

        request("/api/live/start", {
            "profile": "simscape", "stop_time": 2.0, "speed": 0.5,
            "command_profile": "step", "command_start": 0.1, "fault_type": "none",
        })
        paused = request("/api/live/control", {"action": "pause"})
        assert paused["status"] == "paused"
        assert request("/api/live/state")["status"] == "paused"
        resumed = request("/api/live/control", {"action": "resume"})
        assert resumed["status"] == "running"
        stopping = request("/api/live/control", {"action": "stop"})
        assert stopping["status"] == "stopping"
        stopped = None
        for _ in range(40):
            stopped = request("/api/live/state")
            if stopped["status"] == "stopped":
                break
            time.sleep(0.05)
        assert stopped is not None and stopped["status"] == "stopped", stopped

        run_csv = ROOT / "results" / "workbench" / run["run_id"] / "thermal_liquid_network.csv"
        original_csv = run_csv.read_bytes()
        try:
            run_csv.write_bytes(original_csv + b"\n")
            tampered = request("/api/runs/" + run["run_id"] + "/reproducibility")
            assert tampered["integrity_ok"] is False
            csv_check = next(item for item in tampered["artifacts"] if item["artifact"] == "thermal_liquid_network.csv")
            assert csv_check["exists"] is True and csv_check["matches"] is False
        finally:
            run_csv.write_bytes(original_csv)
        restored = request("/api/runs/" + run["run_id"] + "/reproducibility")
        assert restored["integrity_ok"] is True
        print("EHSS Workbench end-to-end smoke test: PASS")
        return 0
    finally:
        server.terminate()
        try:
            server.wait(timeout=5)
        except subprocess.TimeoutExpired:
            server.kill()
            server.wait(timeout=5)


if __name__ == "__main__":
    raise SystemExit(main())
