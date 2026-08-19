# 非理想泵站模型

## 1. 目标

V0.5.0 将诊断扩展参数档中的理想供压边界替换为可诊断的变量排量泵站。严格 `simscape_compatible` 档继续使用 V17 的受控压力源，以保持原 Simscape 对齐边界。

泵站包含三个动态状态：

- 泵出口压力 `pump_outlet_pressure`；
- 驱动轴角速度 `pump_speed`；
- 归一化斜盘位置 `pump_swashplate`。

## 2. 几何流量与泄漏

每弧度排量：

\[
D_r=\frac{D_{rev}}{2\pi}
\]

理论流量：

\[
Q_g=D_r\,\omega\,\alpha
\]

实际供油流量：

\[
Q_p=\eta_v Q_g-C_{ip}(p_p-p_t)
\]

其中 `alpha` 是归一化斜盘位置，`eta_v` 是容积效率，`C_ip` 是泵内泄漏系数。

## 3. 出口控制容积

\[
\dot p_p=\frac{\beta}{V_p}(Q_p-Q_s)
\]

`Q_s` 是供油管路流量。该控制容积使泵流量、管路需求和出口压力形成闭环，而不是把压力直接钳位到命令值。

## 4. 轴系动力学

液压负载转矩：

\[
T_h=\frac{D_r\alpha(p_p-p_t)}{\eta_m}
\]

电机速度调节器：

\[
T_m=\operatorname{sat}\left[K_\omega(\omega_{ref}-\omega),\pm T_{max}\right]
\]

轴系：

\[
J\dot\omega=T_m-T_h-B_\omega\omega
\]

该结构可表达驱动电机速度损失、扭矩饱和、机械效率下降和泵负载增大。

## 5. 压力调节与斜盘动态

\[
\alpha_{cmd}=\operatorname{sat}
\left[\alpha_{ff}+b_r+K_p(p_{target}-p_p)\right]
\]

\[
\dot\alpha=\frac{\alpha_{cmd}-\alpha}{\tau_\alpha}
\]

## 6. 故障映射

| 故障 | 作用参数 |
|---|---|
| 泵容积效率下降 | `volumetric_efficiency` |
| 泵机械效率下降 | `mechanical_efficiency` |
| 泵内泄漏增加 | `internal_leakage` |
| 电机转速损失 | `nominal_speed` /速度参考倍率 |
| 电机卡死 | 转速参考置零 |
| 调压增益下降 | `pressure_controller_per_pa` 倍率 |
| 调压零点漂移 | 斜盘命令偏置 |

## 7. 输出与诊断

- 实际供油压力；
- 理论和实际泵流量；
- 内泄漏流量；
- 泵轴转速和斜盘位置；
- 液压负载转矩和电机转矩；
- 液压功率、轴功率和总体效率；
- 泵转动储能。

## 8. 已知边界

- 吸油管、气蚀、壳体回油和入口压力没有独立状态；
- 驱动电机采用转矩限幅速度调节器，不是详细电机电磁模型；
- 泵排量、效率和泄漏仍是集中参数；
- 严格 Simscape 对齐档关闭该泵站，因为现有 MATLAB V17 使用受控压力源。
