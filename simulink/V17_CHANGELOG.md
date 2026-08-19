# EHSS R2025b V17 变更记录

修订：`R2025b-contract-v17`

## 运行证据

D4 首次进入真实 Simscape 编译阶段：

- `tl_base_default`：PASS；
- `convective_heat_transfer`：PASS；
- `tl_base_exact` 及 7 个液压部件测试：均被同一个 `Size2DEqual` 错误阻断；
- 错误要求 `u(T,p)` 的尺寸必须为温度向量长度 × 压力向量长度。

因此，8 个失败不是 8 个独立部件缺陷，而是共享的自定义 `Thermal Liquid Settings (TL)` 配置错误。

## 根因

V16 选择了：

```text
rho_parameterization_2D = ...rho_table
u_parameterization_2D   = ...u
```

R2025b 快照显示，这两个分支对应的活动表字段是：

```text
rho_TLU_2
u_TLU_2
```

V16 却写入默认分支字段 `rho_TLU`、`u_TLU`。结果是自定义网格为 8×7，但活动 `u(T,p)` 仍保留库默认 11×12，编译被正确拒绝。

## 修复

1. `rho_TLU` → `rho_TLU_2`；
2. `u_TLU` → `u_TLU_2`；
3. 精确协议同步要求 `rho_TLU_2`、`u_TLU_2`；
4. 新增 `ehss_validate_tl_property_tables.m`；
5. 参数生成后和 TL Settings 写入前各执行一次门禁；
6. 新增正例/反例自测试；
7. D5 保留 D4 的非退化网络、稳定模型生命周期、编译前快照及完整异常链。

## 门禁

- 温度：递增 M×1 列向量；
- 压力：递增 1×N 行向量；
- 密度、比内能、运动黏度、导热系数：均为 M×N；
- 全部值有限；密度、黏度、导热系数严格为正。

## 尚未在本环境验证

当前环境无 MATLAB，未声称 D5 或整模型已编译通过。下一证据应来自用户侧 R2025b 的 D5 聚合报告。
