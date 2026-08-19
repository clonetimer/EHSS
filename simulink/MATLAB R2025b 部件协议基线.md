# MATLAB R2025b 部件协议基线

本基线来自用户在 MATLAB R2025b（25.2.0.2998904）中采集的部件快照。

- 快照时间：2026-07-31 14:18:16 +08:00
- MAT SHA-256：`14ab4901f93024ce1c6e0a93d290a20bf5fe47c07573cfb924a888c923f7373e`
- 恢复文本 SHA-256：`d649b4582185278b8d5de9ab6475ce19f36d12f5d2636fe1834738bd7e41f59b`
- 构建协议修订：`R2025b-contract-v17`

## 采集结果

| 请求块 | 状态 | ComponentPath | 初始物理端口 |
|---|---|---|---|
| `Thermal Liquid Settings (TL)` | COPIED | `foundation.thermal_liquid.utilities.thermal_liquid_settings` | `A` |
| `Controlled Reservoir (TL)` | COPIED | `foundation.thermal_liquid.elements.controlled_reservoir` | `A, T_in` |
| `Pressure Source (TL)` | COPIED | `foundation.thermal_liquid.sources.pressure_source` | `A, B, P` |
| `Pipe (TL)` | COPIED | `foundation.thermal_liquid.elements.pipe` | `A, B, H` |
| `4-Way 3-Position Directional Valve (TL)` | COPIED | `fluids.thermal_liquid.valves.directional_control_valves.directional_valve_4_way_3_position` | `A, B, P, S, T` |
| `Check Valve (TL)` | COPIED | `fluids.thermal_liquid.valves.directional_control_valves.check_valve` | `A, B` |
| `Pressure Relief Valve (TL)` | COPIED | `fluids.thermal_liquid.valves.pressure_control_valves.pressure_relief_valve` | `A, B` |
| `Double-Acting Actuator (TL)` | COPIED | `fluids.thermal_liquid.actuators.double_actuator` | `A, B, C, HA, HB, R, p_out` |
| `Pressure & Temperature Sensor (TL)` | COPIED | `foundation.thermal_liquid.sensors.pressure_temperature_sensor` | `A, Pa` |
| `Temperature Source` | COPIED | `foundation.thermal.sources.temperature` | `A` |
| `Convective Heat Transfer` | COPIED | `foundation.thermal.elements.convection` | `A, B` |
| `Solver Configuration` | COPIED | `—` | `port` |
| `Simulink-PS Converter` | COPIED | `—` | `output` |
| `PS-Simulink Converter` | COPIED | `—` | `input` |
| `Mass` | COPIED | `foundation.mechanical.translational.mass` | `M` |
| `Ideal Translational Force Source` | NOT_FOUND | `—` | `—` |
| `Ideal Translational Motion Sensor` | COPIED | `foundation.mechanical.sensors.velocity` | `C, P, R, V` |
| `Mechanical Translational Reference` | COPIED | `foundation.mechanical.translational.reference` | `V` |

唯一 `NOT_FOUND` 项是备用名称 `Ideal Translational Force Source`。整模型构建器优先搜索 `Ideal Force Source`，且该块不依赖本轮参数协议。

## 生产代码使用的精确映射

| 部件 | 关键精确参数 |
|---|---|
| Pipe (TL) | `length`, `area`, `Dh`, `roughness`, `dynamic_compressibility`, `inertia`, `p0`, `T0`, `mdot0` |
| 压力温度传感器 | `reference`, `pressure`, `pressure_spec`, `temperature` |
| Convective Heat Transfer | `thermal_type`, `area`, `heat_tr_coeff` |
| Pressure Relief Valve (TL) | `set_pressure_spec`, `opening_spec`, `pressure_spec`, `p_set_gauge`, `p_range`, `area_max` |
| Check Valve (TL) | `opening_spec`, `pressure_spec`, `p_crack_differential`, `press_max_differential`, `area_max` |
| Directional Valve | `open_orifices_pos`, `open_orifices_neu`, `open_orifices_neg`, `area_spec`, `valve_spec` |
| Double-Acting Actuator | `mech_orientation`, `environment_spec`, `hardstop_model`, `friction_spec`, `displacement_spec`, `p0_A/B`, `T0_A/B` |

V16 正式配置路径禁止使用界面 Prompt 模糊匹配。所有写入均通过精确内部参数名和完整枚举值完成。

## V17 参数化字段修正

R2025b 的掩码会为不同参数化方案保留不同的内部表字段：

- `rho_parameterization_2D = ...rho_table` 对应 `rho_TLU_2`；
- `u_parameterization_2D = ...u` 对应 `u_TLU_2`；
- `rho_TLU` 属于默认 `rho_beta_alpha` 分支；
- `u_TLU` 属于默认 `u_cp` 分支。

V16 虽然正确选择了 `rho_table` 和 `u`，但写入了默认分支字段，导致活动表仍为库默认 11×12，而自定义网格为 8×7。V17 将活动字段固定为 `rho_TLU_2`、`u_TLU_2`，并在写入前执行 M×N 维度门禁。
