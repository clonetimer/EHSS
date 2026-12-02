# EHSS C++ V0.5.0

EHSS C++ 是面向电液伺服系统控制、故障仿真、诊断数据生成和模型对齐的 C++17 仿真内核。V0.5.0 在 V0.4.0 的 Thermal Liquid 指数-1 DAE、故障调度器、真实测量链和数据集协议基础上，新增非理想变量泵站、详细方向阀机理以及系统化故障可辨识性实验框架。

## V0.5.0 重点

- 26 个微分状态、4 个代数阀口流量、63 项诊断量；
- 非理想变量泵站：出口控制容积、轴转速、斜盘动态、容积/机械效率、内泄漏、调压器和转矩限制；
- 详细方向阀：四条独立计量边、重叠/欠叠、线圈电气与热状态、阀芯质量—弹簧—摩擦—液动力—限位；
- 运行时故障调度、C ABI、Python ctypes 和数据集协议 `ehss-diagnosis-dataset/1.3`；
- 默认 27 场景诊断数据集；
- 13 类物理故障 × 3 严重度 × 3 激励的 120 场景可辨识性实验；
- 严格 `simscape_compatible` 与诊断 `diagnosis_extended` 参数档分离。

## 简版可视化工作台（R1）

EHSS 提供本地 Web 仿真工作台，调用原生 Thermal Liquid DAE CLI 展示物理量曲线和历史运行。无需额外安装 Web 框架：

```bash
python3 workbench/server.py --build-dir build
```

浏览器打开 http://127.0.0.1:8765。详细说明及当前能力边界见 [workbench/README.md](workbench/README.md)。

## 构建

```bash
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build -j2
ctest --test-dir build --output-on-failure
```

## 运行 Thermal Liquid 网络

```bash
./build/ehss_tl_cli --profile simscape --stop 3.0 --output-dt 0.001 --output results/simscape
./build/ehss_tl_cli --profile diagnosis --stop 3.0 --output-dt 0.001 --output results/diagnosis
```

## 生成诊断数据集

```bash
./build/ehss_dataset_cli --stop 3.0 --output-dt 0.002 --output results/diagnosis_dataset
```

默认输出 27 个场景，数据协议将 `measurement_*`、有效性/更新标志和 `truth_*` 分离。

## 故障可辨识性实验

```bash
./build/ehss_dataset_cli --identifiability-designed --stop 0.8 --output-dt 0.01 --output results/identifiability
python3 python/analyze_identifiability.py --dataset results/identifiability --output results/identifiability_report --fault-start 0.40
```

当前三激励证据：13 类故障的局部灵敏度矩阵均满秩；精选 `diagnostic_8` 传感器组合的 Fisher 条件数约 88.42、跨严重度方向分类准确率约 82.05%，达到项目定义的“测试条件下强可辨”。这不是全局结构可辨识、实物可辨识或多故障可辨识的形式证明。

## 模型档案

- `simscape_compatible`：关闭非理想泵和详细阀，保留 MATLAB V17 受控压力源与二阶阀等效结构，用于正式轨迹对齐；
- `diagnosis_extended`：启用泵站、详细方向阀、过滤器、蓄能器、外泄漏和含气近似，用于诊断研究。

## 验证边界

V0.5.0 已在 Linux x86_64 完成 Release、单元测试、Sanitizer、完整3秒仿真、默认27场景数据集和多激励可辨识性分析。MATLAB/Simscape 正式轨迹对齐、Windows/MSVC、目标 HIL 最坏执行时间和实物标定仍待用户环境验证。

详细文档见：

- `docs/NONIDEAL_PUMP_STATION.md`
- `docs/DIRECTIONAL_VALVE_REALISM.md`
- `docs/FAULT_IDENTIFIABILITY.md`
- `docs/THERMAL_LIQUID_DAE.md`
- `docs/DATASET_PROTOCOL.md`
- `docs/SIMULATION_DEFECT_AUDIT.md`
