# EHSS 电液伺服 Simulink / Simscape Fluids 模型包

> 当前基线：`R2025b-contract-v17`  
> 目标环境：MATLAB R2025b、Simulink、Simscape、Simscape Fluids  
> 文档更新：2026-07-31

## 1. 项目简介

本项目用于程序化生成、编译、仿真和比较电液伺服系统（EHSS）模型，包含三类模型：

1. **线性 Simulink 模型**：面向小扰动分析、控制设计和快速验证；
2. **集中参数非线性 Simulink 模型**：通过 Level-2 MATLAB S-Function 描述阀口平方根流量、供压变化、摩擦、死区、饱和、冲程限位、温度效应和空化等非线性；
3. **Simscape Fluids Thermal Liquid 高保真模型**：包含动态管路、方向阀、压力源、补油与溢流支路、双作用液压缸、摩擦、限位、热端口、压力温度测量和外部热边界。

项目默认通过 MATLAB 脚本生成 `.slx`，源码包不依赖预生成模型文件。

---

## 2. 当前验证状态

| 验证层级 | 当前状态 | 说明 |
|---|---|---|
| MATLAB / 产品环境 | **已通过** | R2025b，Simulink、Simscape、Simscape Fluids 和 `SimHydraulics` 许可可用 |
| R2025b 精确部件协议 | **已通过** | 使用目标版本真实 Mask 参数、完整枚举值和物理端口 |
| Thermal Liquid 物性表门禁 | **已通过** | 温度、压力及二维物性表维度和数值有效性检查通过 |
| D5 部件编译冒烟测试 | **10 PASS / 0 FAIL** | 默认 TL 基座、自定义 TL 基座及 8 类关键部件全部编译通过 |
| 完整高保真模型集成编译 | **待运行确认** | 通过 `quick_start` 或 `build_simscape_fluids_tl_model` 验证 |
| 完整高保真动态仿真 | **待运行确认** | 通过 `validate_simscape_fluids_model` 验证 |
| 非线性模型与 TL 交叉验证 | **待运行确认** | 完整模型验证通过后再运行 |

> `environment_ready = true` 仅代表环境可用；D5 通过代表部件级编译就绪；它们不等同于完整模型动态仿真已经通过。

---

## 3. 系统要求

### 3.1 必需产品

- MATLAB R2025b；
- Simulink；
- Simscape；
- Simscape Fluids。

许可特征检查：

```matlab
license('test','SimHydraulics')
```

预期返回：

```matlab
ans =

  logical

   1
```

### 3.2 版本说明

- R2025a 及以上版本支持项目使用的命名物理端口 API：
  - `simscape.addConnection`
  - `simscape.connectionPortProperties`
- R2025b 不提供 R2026a 引入的夹带空气／空气溶解能力；当前模型使用补油支路和最低绝对压力判据处理低压风险。
- V17 的精确参数协议针对 MATLAB R2025b 建立。切换主要 MATLAB 版本后，应重新采集并验证部件协议，不能直接假设内部 Mask 参数完全一致。

---

## 4. 安装

### 4.1 使用完整源码包

将源码解压到项目目录，例如：

```text
D:\Project\ehss_simulink_package
```

进入项目根目录：

```matlab
cd('D:\Project\ehss_simulink_package');
clear functions
rehash toolboxcache
```

### 4.2 从旧版本安装 V17 补丁

解压 V17 平铺补丁后执行：

```matlab
cd('D:\Project\ehss_v17_patch');

installReport = install_ehss_v17_patch( ...
    'D:\Project\ehss_simulink_package');
```

安装器会：

- 备份被替换的文件；
- 安装 V17 构建器、环境检查器、库解析器和精确协议文件；
- 运行 Thermal Liquid 物性表门禁自测试；
- 检查 MATLAB 实际解析到的文件是否来自目标项目目录。

---

## 5. 推荐运行流程

```text
环境检查
  ↓
D5 部件编译测试
  ↓
quick_start 完整模型生成与集成编译
  ↓
高保真模型动态仿真验证
  ↓
非线性模型与 Thermal Liquid 交叉验证
```

不建议跳过 D5 后直接进行交叉验证。

---

## 6. 环境检查

```matlab
cd('D:\Project\ehss_simulink_package');

clear functions
rehash toolboxcache

report = check_simscape_fluids_environment;

report.detector_revision
report.resolver_revision
report.environment_ready
```

V17 预期结果：

```text
R2025b-contract-v17
R2025b-contract-v17
```

以及：

```matlab
report.environment_ready

ans =

  logical

   1
```

如果版本不是 V17，先检查路径遮蔽：

```matlab
which check_simscape_fluids_environment -all
which ehss_find_simscape_library_block -all
which build_simscape_fluids_tl_model -all
```

所有入口都应优先解析到当前项目根目录。

---

## 7. D5 部件编译冒烟测试

D5 是完整模型构建前的强制建议步骤。它独立验证：

1. MATLAB 默认 Thermal Liquid 基座；
2. V17 自定义 Thermal Liquid 物性基座；
3. Pipe (TL)；
4. Pressure Source (TL)；
5. 4-Way 3-Position Directional Valve (TL)；
6. Check Valve (TL)；
7. Pressure Relief Valve (TL)；
8. Pressure & Temperature Sensor (TL)；
9. Double-Acting Actuator (TL)；
10. Convective Heat Transfer。

运行：

```matlab
cd('D:\Project\ehss_simulink_package');

clear functions
rehash toolboxcache

outDir = fullfile( ...
    pwd, ...
    'generated_models_complete', ...
    'r2025b_component_smoke_d5');

smokeReport = run_ehss_r2025b_component_smoke_tests_d5( ...
    outDir, false);

smokeReport.pass_count
smokeReport.fail_count
smokeReport.passed
```

V17 已验证的目标结果：

```text
10 PASS / 0 FAIL
```

报告文件：

```text
generated_models_complete\
  r2025b_component_smoke_d5\
    ehss_r2025b_component_smoke_v17_report.txt
    ehss_r2025b_component_smoke_v17_report.mat
```

历史 D2、D3、D4 仅用于定位测试框架和物性表问题，不再作为当前验收入口。

---

## 8. 快速启动

### 8.1 运行 `quick_start`

在 D5 通过后运行：

```matlab
cd('D:\Project\ehss_simulink_package');

clear functions
rehash toolboxcache

which quick_start -all
quick_start
```

`quick_start` 将：

1. 生成 6 个线性 Simulink 模型；
2. 生成 6 个集中参数非线性 Simulink 模型；
3. 执行 Simscape Fluids 环境检查；
4. 环境就绪时尝试生成并编译 Thermal Liquid 高保真模型；
5. 高保真模型成功时打开该模型；
6. 高保真模型失败时保留线性和非线性模型，并打开第一个非线性模型。

脚本运行后，基础工作区中会保留变量：

```matlab
outputs
```

### 8.2 检查 `quick_start` 结果

```matlab
outputs.simscape_environment.detector_revision
outputs.simscape_environment.environment_ready
outputs.simscape_fluids
isfield(outputs,'simscape_error')
```

理想结果：

```text
detector_revision = R2025b-contract-v17
environment_ready = 1
outputs.simscape_fluids 非空
isfield(outputs,'simscape_error') = 0
```

如果存在：

```matlab
outputs.simscape_error
```

说明线性和非线性模型已经生成，但 Thermal Liquid 完整模型构建失败。应保存完整控制台输出和异常报告，不要直接进入交叉验证。

---

## 9. 单独构建 Thermal Liquid 高保真模型

```matlab
cd('D:\Project\ehss_simulink_package');

clear functions
rehash toolboxcache

outDir = fullfile( ...
    pwd, ...
    'generated_models_complete', ...
    'simscape_fluids_models');

modelFile = build_simscape_fluids_tl_model(outDir);

disp(modelFile);
open_system(modelFile);
```

预期前置检查包括：

```text
构建器修订：R2025b-contract-v17
R2025b 精确协议预检：通过
油液表维度门禁：通过
精确参数协议复核：通过
配置后端口预检：通过
```

生成模型名称：

```text
ehss_tl_cylinder_high_fidelity.slx
```

---

## 10. 完整高保真模型动态仿真验证

完整模型生成并完成 `update` 后运行：

```matlab
cd('D:\Project\ehss_simulink_package');

modelDir = fullfile( ...
    pwd, ...
    'generated_models_complete', ...
    'simscape_fluids_models');

result = validate_simscape_fluids_model(modelDir);

result.compiled
result.simulated
result.all_outputs_finite
result.position_within_stroke
result.minimum_absolute_pressure_Pa
result.temperature_range_degC
result.pass
```

通过条件包括：

- 模型编译成功；
- 仿真运行成功；
- 状态、温度和最低压力输出均为有限值；
- 活塞位移未越过设定冲程；
- 最低绝对压力大于零。

只有 `result.pass == true`，才能将状态提升为：

```text
simulation_ready = true
```

---

## 11. 交叉验证

在完整高保真模型动态仿真通过后，可执行：

```matlab
quick_start_cross_validation
```

或分步运行：

```matlab
rootOut = fullfile(pwd,'generated_models_complete');
outputs = build_complete_ehss_package(rootOut);
results = run_ehss_cross_validation(rootOut);
```

交叉验证用于比较集中参数非线性模型与 Thermal Liquid 高保真模型，不应替代部件编译测试和完整模型动态仿真验证。

---

## 12. 生成目录

默认输出目录：

```text
generated_models_complete/
├─ linear_models/                 # 6 个线性模型
├─ nonlinear_models/              # 6 个集中参数非线性模型及 S-Function 运行文件
├─ simscape_fluids_models/        # Thermal Liquid 高保真模型及诊断文件
└─ r2025b_component_smoke_d5/     # D5 部件编译模型和报告
```

### 12.1 线性模型

- `ehss_valve_cylinder_asymmetric`
- `ehss_valve_cylinder_symmetric`
- `ehss_valve_hydraulic_motor`
- `ehss_pump_cylinder`
- `ehss_pump_hydraulic_motor`
- `ehss_valve_cylinder_reduced`

### 12.2 集中参数非线性模型

- `ehss_nl_cylinder_all_effects`
- `ehss_nl_cylinder_valve_supply_cavitation`
- `ehss_nl_cylinder_friction_deadzone_saturation`
- `ehss_nl_cylinder_stroke_limit`
- `ehss_nl_cylinder_temperature`
- `ehss_nl_motor_all_effects`

---

## 13. 主要入口文件

| 文件 | 用途 |
|---|---|
| `quick_start.m` | 生成所有当前环境可用的模型并打开首选模型 |
| `build_complete_ehss_package.m` | 统一生成线性、非线性和高保真模型 |
| `check_simscape_fluids_environment.m` | 检查产品、许可、库和命名物理端口 API |
| `run_ehss_r2025b_component_smoke_tests_d5.m` | V17 部件编译验收入口 |
| `build_simscape_fluids_tl_model.m` | 构建完整 Thermal Liquid 高保真模型 |
| `validate_simscape_fluids_model.m` | 编译并动态仿真验证高保真模型 |
| `quick_start_cross_validation.m` | 构建模型并执行非线性／高保真交叉验证 |
| `ehss_r2025b_component_contract.m` | R2025b 精确部件参数和端口协议 |
| `ehss_apply_r2025b_exact_config.m` | 按精确参数名写入组件配置 |
| `ehss_verify_r2025b_model_contracts.m` | 校验参数、枚举和条件端口 |
| `ehss_validate_tl_property_tables.m` | 校验 TL 温压网格与二维物性表 |
| `ehss_simscape_tl_parameters.m` | 高保真模型工程参数和物性表 |

---

## 14. 常见问题

### 14.1 版本仍显示 V15 或 V16

```matlab
which check_simscape_fluids_environment -all
which build_simscape_fluids_tl_model -all
which ehss_r2025b_component_contract -all
```

删除或移出旧版本路径，然后执行：

```matlab
clear functions
rehash toolboxcache
```

### 14.2 `environment_ready` 为 0

依次检查：

```matlab
ver
license('test','SimHydraulics')
which simscape.addConnection -all
which simscape.connectionPortProperties -all
```

再运行完整环境检查并查看失败字段。

### 14.3 `quick_start` 打开了非线性模型

这通常表示：

- 线性模型生成成功；
- 非线性模型生成成功；
- Thermal Liquid 完整模型构建失败或环境未就绪。

检查：

```matlab
isfield(outputs,'simscape_error')
outputs.simscape_error
```

### 14.4 出现物性表维度错误

V17 要求：

- 温度网格为 `M×1` 严格递增列向量；
- 压力网格为 `1×N` 严格递增行向量；
- `rho(T,p)`、`u(T,p)`、`nu(T,p)`、`k(T,p)` 均为 `M×N`；
- 物性值不得含 NaN 或 Inf；
- 密度、黏度和导热系数必须为正。

运行自测试：

```matlab
self_test_ehss_tl_property_tables
```

### 14.5 部件测试通过但完整模型失败

D5 验证的是隔离部件和基础网络。完整模型仍可能在以下层面失败：

- 跨部件连接；
- 多支路网络约束；
- 初始化一致性；
- 整体求解器刚性；
- 工况参数导致的低压、限位或热状态问题。

此时应处理完整模型的首个真实集成错误，不要回退并重新猜测已经通过 D5 的部件参数。

---

## 15. 已知边界

1. 当前已确认的是 **R2025b 环境就绪和 D5 部件编译通过**；完整模型动态仿真需单独验证。
2. 模型中的阀口面积、泄漏面积、压力调节区间、摩擦和热参数属于工程演示参数，正式应用前需要根据目标液压元件、油液和试验数据重新标定。
3. 线性、集中参数非线性和 Thermal Liquid 模型抽象层级不同；结果差异不应仅用单一误差指标判断，应结合时域响应、压力、温度、限位和低压风险分析。
4. R2025b 不启用 R2026a+ 的夹带空气／空气溶解功能。
5. 不建议直接修改 `ehss_r2025b_component_contract.m`。任何协议变更都应有目标 MATLAB 版本的真实 Mask 参数和端口证据，并重新执行 D5。

---

## 16. 相关文档

- `模型审查与使用说明.md`
- `SimscapeFluids高保真模型说明.md`
- `R2025b部件协议基线.md`
- `V17_CHANGELOG.md`
- `静态检查记录.md`
- `SHA256SUMS.txt`

---

## 17. 最小验收清单

```text
[ ] detector_revision == R2025b-contract-v17
[ ] resolver_revision == R2025b-contract-v17
[ ] environment_ready == true
[x] D5 = 10 PASS / 0 FAIL（2026-07-31 已验证）
[ ] quick_start 未生成 outputs.simscape_error
[ ] outputs.simscape_fluids 非空
[ ] validate_simscape_fluids_model().pass == true
[ ] 交叉验证完成并保存结果
```

