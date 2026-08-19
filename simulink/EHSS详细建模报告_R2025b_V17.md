# EHSS 电液伺服系统详细建模报告

> 项目基线：`R2025b-contract-v17`  
> 目标环境：MATLAB R2025b、Simulink、Simscape、Simscape Fluids  
> 报告范围：6 个线性模型、6 个集中参数非线性模型、1 个 Simscape Fluids Thermal Liquid 高保真模型  
> 报告日期：2026-07-31  
> 当前证据状态：环境检查通过；V17 D5 部件编译冒烟测试 `10 PASS / 0 FAIL`；完整高保真模型集成编译、完整动态仿真和交叉验证仍需分别运行确认。

---

## 1. 报告目的

本报告说明 EHSS（Electro-Hydraulic Servo System，电液伺服系统）模型包的建模层级、物理原理、数学方程、参数组织、模块信息流、输入输出、适用范围和验证边界。

项目采用三层建模体系：

1. **线性小扰动模型**  
   用连续传递函数描述阀、泵、液压容腔和机械负载，适合控制器初步设计、稳定性分析、带宽估算和快速参数扫描。

2. **集中参数非线性模型**  
   使用 Level-2 MATLAB S-Function 显式积分状态方程，包含阀口平方根流量、供压变化、空化近似、泄漏、Stribeck 摩擦、阀电流死区、阀芯饱和、冲程限位和温度效应。

3. **Simscape Fluids Thermal Liquid 高保真模型**  
   使用物理守恒端口连接压力源、管路、四通三位阀、补油单向阀、溢流阀、变容液压缸、热边界、机械负载和物理传感器，显式保留液压、机械和热能网络。

三类模型不是互相替代，而是用于不同阶段：

```mermaid
flowchart LR
    A["需求与试验数据"] --> B["线性模型<br/>结构与控制设计"]
    B --> C["集中参数非线性模型<br/>非线性机理与工况分析"]
    C --> D["Simscape TL 高保真模型<br/>物理网络与多能域分析"]
    D --> E["交叉验证与参数辨识"]
    E --> B
    E --> C
    E --> D
```

---

## 2. 源码与生成物关系

项目不依赖预先提交的 `.slx` 模型。模型由 MATLAB 脚本程序化生成。

| 模型族 | 生成脚本 | 参数脚本 | 核心方程/协议 |
|---|---|---|---|
| 线性模型 | `build_all_ehss_models.m` | `ehss_default_parameters.m` | Simulink Transfer Fcn / Gain / Integrator |
| 非线性模型 | `build_nonlinear_ehss_models.m` | `ehss_nonlinear_parameters.m` | `ehss_nonlinear_cylinder_core.m`、`ehss_nonlinear_motor_core.m` |
| Simscape TL | `build_simscape_fluids_tl_model.m` | `ehss_simscape_tl_parameters.m` | `ehss_r2025b_component_contract.m`、`ehss_apply_r2025b_exact_config.m` |

默认完整输出目录：

```text
generated_models_complete/
├─ linear_models/
├─ nonlinear_models/
├─ simscape_fluids_models/
├─ r2025b_component_smoke_d5/
└─ cross_validation_results/
```

---

## 3. 统一符号、单位与约定

### 3.1 主要符号

| 符号 | 含义 | SI 单位 |
|---|---|---|
| \(u_c\) | 位置或转角指令 | m、rad 或等效电压 |
| \(e\) | 闭环误差 | V、m、rad |
| \(i_v\) | 伺服阀控制电流 | A |
| \(x_v\) | 阀芯位移 | m |
| \(Q,q_1,q_2,q_A,q_B\) | 液压流量 | m³/s |
| \(p_1,p_2,p_A,p_B\) | 液压腔/端口压力 | Pa |
| \(p_s,p_t\) | 供油压力、油箱压力 | Pa |
| \(x,v\) | 活塞位置、速度 | m、m/s |
| \(\theta,\omega\) | 马达转角、角速度 | rad、rad/s |
| \(F_h,F_L,F_f,F_{stop}\) | 液压力、外载、摩擦力、限位力 | N |
| \(T_h,T_L,T_f\) | 液压转矩、外载转矩、摩擦转矩 | N·m |
| \(\beta_e\) | 有效体积弹性模量 | Pa |
| \(\mu_r\) | 相对黏度 \(\mu/\mu_{ref}\) | 1 |
| \(C_{int},C_{ext}\) | 内泄漏、外泄漏系数 | m³/(s·Pa) |
| \(A,D_m\) | 活塞面积、马达每弧度排量 | m²、m³/rad |

### 3.2 压力约定

- 线性模型中的压力通常是工作点附近的**小扰动压力或负载压力**。
- 非线性模型和 Simscape TL 模型使用**绝对压力**。
- 非线性阀口方程以油箱绝对压力 \(p_t\) 为回油边界。
- Simscape 模型中受控压力源输入的是相对油箱压力的压差：
  \[
  \Delta p_s = p_s-p_t
  \]

### 3.3 参数性质

当前参数是：

- 结构验证参数；
- 数值演示参数；
- 交叉验证起始参数。

它们不是经过实际阀、泵、缸、马达、管路和油液试验辨识的正式工程参数。

---

# 第一部分：线性模型

## 4. 线性模型公共原理

### 4.1 电液伺服阀二阶动态

六个线性模型中的伺服阀使用：

\[
\frac{X_v(s)}{I_v(s)}
=
\frac{K_{sv}\omega_{nv}^{2}}
{s^{2}+2\zeta_v\omega_{nv}s+\omega_{nv}^{2}}
\]

默认参数：

| 参数 | 默认值 |
|---|---:|
| \(K_{sv}\) | \(5.0\times10^{-4}\ \text{m/A}\) |
| \(\omega_{nv}\) | \(2\pi\times80=502.655\ \text{rad/s}\) |
| \(\zeta_v\) | 0.75 |
| 阀放大器 \(k_A\) | 0.10 A/V |
| 位置反馈增益 \(k_{d,x}\) | 100 V/m |
| 转角反馈增益 \(k_{d,\theta}\) | 5 V/rad |

### 4.2 变量泵伺服动态

泵控模型使用：

\[
\frac{\Theta_p(s)}{U_p(s)}
=
\frac{K_{sp}\omega_{np}^{2}}
{s^{2}+2\zeta_p\omega_{np}s+\omega_{np}^{2}}
\]

默认参数：

| 参数 | 默认值 |
|---|---:|
| \(K_{sp}\) | 0.05 |
| \(\omega_{np}\) | \(2\pi\times20=125.664\ \text{rad/s}\) |
| \(\zeta_p\) | 0.80 |
| 泵流量增益 \(K_{flow}\) | \(1.0\times10^{-3}\ \text{m³/s}\) / 单位控制量 |

### 4.3 求解设置

线性模型统一使用：

- Variable-step；
- `ode23t`；
- 相对误差 `1e-5`；
- 最大步长 `1e-3 s`；
- 初始积分状态为 0；
- 参数结构体 `P` 存储在模型工作区。

---

## 5. 线性模型 1：阀控非对称液压缸

### 5.1 模型文件

```text
ehss_valve_cylinder_asymmetric.slx
```

### 5.2 建模目的

该模型描述单杆缸或两腔有效面积不同的阀控液压缸。在固定工作点附近，将两腔容积视为常数，分别建立 A 腔和 B 腔压力动态。

### 5.3 主要假设

1. 小扰动线性化；
2. 两腔有效面积 \(A_1\neq A_2\)；
3. 两腔容积 \(V_1,V_2\) 在工作点固定；
4. 阀口流量对阀芯位移线性；
5. 压力流量系数分别为 \(K_{qp1},K_{qp2}\)；
6. 不显式表示供压、回油压、阀饱和、空化、温度和冲程限位；
7. 当前结构未单独加入交叉内泄漏 \(C_{12}(p_1-p_2)\)。

### 5.4 数学模型

控制链：

\[
e=u_c-k_{d,x}x
\]

\[
i_v=k_Ae
\]

\[
x_v=G_v(s)i_v
\]

一腔连续性：

\[
K_{qx1}x_v-A_1v
=
\frac{V_1}{\beta_e}\dot p_1+K_{qp1}p_1
\]

二腔使用与模型符号一致的小扰动约定：

\[
-K_{qx2}x_v+A_2v
=
\frac{V_2}{\beta_e}\dot p_2+K_{qp2}p_2
\]

机械平衡：

\[
m\dot v+Bv=A_1p_1-A_2p_2-F_L
\]

\[
\dot x=v
\]

默认关键参数：

| 参数 | 数值 |
|---|---:|
| \(A_1\) | \(3.0\times10^{-3}\ \text{m²}\) |
| \(A_2\) | \(2.2\times10^{-3}\ \text{m²}\) |
| \(V_1\) | \(1.5\times10^{-3}\ \text{m³}\) |
| \(V_2\) | \(1.2\times10^{-3}\ \text{m³}\) |
| \(K_{qx1}\) | 0.80 m²/s |
| \(K_{qx2}\) | 0.65 m²/s |
| \(K_{qp1},K_{qp2}\) | \(1.5\times10^{-11}\ \text{m³/(s·Pa)}\) |
| \(m\) | 500 kg |
| \(B\) | 4000 N·s/m |

### 5.5 信息流图

```mermaid
flowchart LR
    R["位置指令"] --> E["位置误差<br/>r-kd·x"]
    X["活塞位置 x"] --> KD["位置反馈传感器 kd"]
    KD --> E
    E --> KA["伺服阀功率放大器"]
    KA --> GV["电液伺服阀二阶动态"]
    GV --> Q1["一腔阀流量增益 Kqx1"]
    GV --> Q2["二腔阀流量增益 Kqx2"]
    V["活塞速度 v"] --> A1F["A1·v"]
    V --> A2F["A2·v"]
    Q1 --> C1["一腔连续性方程"]
    A1F --> C1
    Q2 --> C2["二腔连续性方程"]
    A2F --> C2
    C1 --> P1["一腔压力/推力"]
    C2 --> P2["二腔压力/推力"]
    P1 --> FB["力平衡"]
    P2 --> FB
    FL["外负载力"] --> FB
    FB --> MB["质量与阻尼"]
    MB --> V
    V --> INT["位置积分器"]
    INT --> X
```

### 5.6 输出

- 工作区变量：`x_t`
- 内容：活塞位置时间序列
- 示波器：位置指令与反馈位置对比

### 5.7 适用场景

- 单杆缸伸出/缩回动态差异；
- 不同两腔容积和面积的控制设计；
- 工作点附近频域和时域分析。

### 5.8 边界

当活塞运动范围较大、容积变化显著、阀口压差变化明显或存在强空化/摩擦时，应改用非线性模型或 Simscape 模型。

---

## 6. 线性模型 2：阀控对称液压缸

### 6.1 模型文件

```text
ehss_valve_cylinder_symmetric.slx
```

### 6.2 建模目的

描述对称双杆缸或等效对称液压缸，采用负载流量—负载压力形式，是经典阀控缸控制设计模型。

### 6.3 数学模型

\[
e=u_c-k_{d,x}x
\]

\[
x_v=G_v(s)k_Ae
\]

线性阀流量：

\[
Q_L=K_{qx}x_v
\]

液压连续性：

\[
Q_L-A v=C_h\dot p_L+K_{ce}p_L
\]

其中：

\[
C_h=\frac{V_t}{4\beta_e},
\qquad
K_{ce}=K_c+C_p
\]

机械平衡：

\[
m\dot v+Bv=A p_L-F_L
\]

\[
\dot x=v
\]

默认参数：

| 参数 | 数值 |
|---|---:|
| \(A\) | \(3.0\times10^{-3}\ \text{m²}\) |
| \(V_t\) | \(3.0\times10^{-3}\ \text{m³}\) |
| \(C_h\) | \(1.0714\times10^{-12}\ \text{m³/Pa}\) |
| \(K_{ce}\) | \(1.6\times10^{-11}\ \text{m³/(s·Pa)}\) |
| \(m\) | 500 kg |
| \(B\) | 4000 N·s/m |

### 6.4 信息流图

```mermaid
flowchart LR
    R["位置指令"] --> E["位置误差"]
    X["位置 x"] --> KD["位置反馈 kd"]
    KD --> E
    E --> KA["阀放大器"]
    KA --> GV["伺服阀动态"]
    GV --> KQ["流量增益 Kqx"]
    KQ --> CONT["流量连续性<br/>Ch·dp/dt+Kce·p"]
    V["速度 v"] --> AV["A·v"]
    AV --> CONT
    CONT --> HF["液压力 A·pL"]
    HF --> BAL["力平衡"]
    FL["外负载力"] --> BAL
    BAL --> MECH["1/(m·s+B)"]
    MECH --> V
    V --> INT["1/s"]
    INT --> X
```

### 6.5 输出和用途

- 输出：`x_t`
- 适合：
  - 经典阀控缸闭环分析；
  - 参数灵敏度研究；
  - 与降阶模型比较；
  - 控制器带宽初选。

### 6.6 边界

该模型不区分两腔绝对压力，不能直接判断低压腔空化风险。

---

## 7. 线性模型 3：阀控液压马达

### 7.1 模型文件

```text
ehss_valve_hydraulic_motor.slx
```

### 7.2 建模目的

将对称阀控缸模型的平动负载替换为旋转负载，描述阀控液压马达转角闭环。

### 7.3 数学模型

\[
e_\theta=u_\theta-k_{d,\theta}\theta
\]

\[
x_v=G_v(s)k_Ae_\theta
\]

\[
Q_L=K_{qx}x_v
\]

\[
Q_L-D_m\omega=C_{hm}\dot p_L+K_{cem}p_L
\]

\[
J\dot\omega+B_m\omega=D_mp_L-T_L
\]

\[
\dot\theta=\omega
\]

其中：

\[
C_{hm}=\frac{V_t}{4\beta_e}
\]

默认参数：

| 参数 | 数值 |
|---|---:|
| \(D_m\) | \(1.6\times10^{-5}\ \text{m³/rad}\) |
| \(V_t\) | \(1.0\times10^{-3}\ \text{m³}\) |
| \(J\) | 0.60 kg·m² |
| \(B_m\) | 3.0 N·m·s/rad |
| \(K_{cem}\) | \(1.6\times10^{-11}\ \text{m³/(s·Pa)}\) |

### 7.4 信息流图

```mermaid
flowchart LR
    R["转角指令"] --> E["转角误差"]
    TH["转角 θ"] --> KD["转角反馈 kdθ"]
    KD --> E
    E --> KA["阀放大器"]
    KA --> GV["伺服阀动态"]
    GV --> KQ["流量增益"]
    KQ --> CONT["流量连续性"]
    W["角速度 ω"] --> DQ["Dm·ω 流量反馈"]
    DQ --> CONT
    CONT --> HT["液压转矩 Dm·pL"]
    HT --> BAL["转矩平衡"]
    TL["外负载转矩"] --> BAL
    BAL --> ROT["1/(J·s+B)"]
    ROT --> W
    W --> INT["转角积分器"]
    INT --> TH
```

### 7.5 输出

- 工作区变量：`theta_m`
- 信号：液压马达转角

### 7.6 边界

不表示马达壳体泄漏、机械效率、齿槽转矩、速度相关容积效率、空化和端口绝对压力。

---

## 8. 线性模型 4：泵控液压缸

### 8.1 模型文件

```text
ehss_pump_cylinder.slx
```

### 8.2 建模目的

描述变量排量泵直接调节缸流量的闭环系统。执行机构和负载仍采用对称缸线性模型，控制元件由伺服阀替换为变量泵。

### 8.3 数学模型

\[
e=u_c-k_{d,x}x
\]

\[
\theta_p=G_p(s)k_{pA}e
\]

\[
Q_p=K_{flow}\theta_p
\]

\[
Q_p-A v=C_h\dot p_L+K_{ce,p}p_L
\]

\[
m\dot v+Bv=A p_L-F_L
\]

\[
\dot x=v
\]

泵流量增益：

\[
K_{flow}
=
k_{dp}\frac{\omega_pD_p}{2\pi}
\]

默认 \(K_{flow}=1.0\times10^{-3}\)。

泵控缸有效泄漏：

\[
K_{ce,p}=C_{pp}+C_p=6.0\times10^{-12}
\]

### 8.4 信息流图

```mermaid
flowchart LR
    R["位置指令"] --> E["位置误差"]
    X["位置 x"] --> KD["位置反馈"]
    KD --> E
    E --> PA["泵控功率放大器"]
    PA --> GP["变量泵伺服动态"]
    GP --> QP["泵流量增益 Kflow"]
    QP --> CONT["流量连续性"]
    V["速度 v"] --> AV["A·v"]
    AV --> CONT
    CONT --> HF["液压力"]
    HF --> BAL["力平衡"]
    FL["外负载力"] --> BAL
    BAL --> MECH["质量与阻尼"]
    MECH --> V
    V --> INT["位置积分"]
    INT --> X
```

### 8.5 适用场景

- 泵控缸响应与阀控缸响应比较；
- 变量泵带宽对系统动态的影响；
- 泵泄漏与液压刚度分析。

### 8.6 边界

未表示泵吸油侧、补油回路、压力限幅、泵转速动态、扭矩负载和能量效率。

---

## 9. 线性模型 5：泵控液压马达

### 9.1 模型文件

```text
ehss_pump_hydraulic_motor.slx
```

### 9.2 数学模型

\[
e_\theta=u_\theta-k_{d,\theta}\theta
\]

\[
\theta_p=G_p(s)k_{pA}e_\theta
\]

\[
Q_p=K_{flow}\theta_p
\]

\[
Q_p-D_m\omega=C_{hm}\dot p_L+K_{ce,pm}p_L
\]

\[
J\dot\omega+B_m\omega=D_mp_L-T_L
\]

\[
\dot\theta=\omega
\]

其中：

\[
K_{ce,pm}=C_{pp}+C_{pm}=6.0\times10^{-12}
\]

### 9.3 信息流图

```mermaid
flowchart LR
    R["转角指令"] --> E["转角误差"]
    TH["转角 θ"] --> KD["转角反馈"]
    KD --> E
    E --> PA["泵控功率放大器"]
    PA --> GP["变量泵伺服动态"]
    GP --> QP["泵流量增益"]
    QP --> CONT["端口流量连续性"]
    W["角速度 ω"] --> DISP["Dm·ω"]
    DISP --> CONT
    CONT --> HT["液压转矩"]
    HT --> BAL["转矩平衡"]
    TL["外负载转矩"] --> BAL
    BAL --> ROT["惯量与阻尼"]
    ROT --> W
    W --> INT["转角积分"]
    INT --> TH
```

### 9.4 输出和用途

- 输出：`theta_m`
- 用于泵控旋转执行器的快速控制分析。

### 9.5 边界

未显式建立闭式回路补油、冲洗阀、壳体回油、马达机械效率和泵—马达轴系耦合。

---

## 10. 线性模型 6：阀控液压缸降阶模型

### 10.1 模型文件

```text
ehss_valve_cylinder_reduced.slx
```

### 10.2 建模目的

将标准阀控缸液压—机械环节化为归一化二阶系统，降低框图复杂度，适合课堂推导、控制器初步设计和与高阶模型对比。

### 10.3 二阶参数

\[
\omega_n
=
\frac{A}{\sqrt{mC_h}}
\]

\[
\zeta
=
\frac{mK_{ce}+BC_h}
{2A\sqrt{mC_h}}
\]

默认：

\[
\omega_n\approx129.615\ \text{rad/s}
\]

\[
\zeta\approx0.08847
\]

液压二阶环节：

\[
G_h(s)
=
\frac{\omega_n^2}
{s^2+2\zeta\omega_ns+\omega_n^2}
\]

默认分母约为：

\[
s^2+22.9333s+16800
\]

### 10.4 输入和外载扰动

等效阀流量输入：

\[
u_h=\frac{K_{qx}}{A}x_v
\]

模型修正了外载通道：

\[
d_F
=
\frac{K_{ce}+C_hs}{A^2}F_L
\]

二阶环节输入为：

\[
u_h-d_F
\]

二阶环节输出可理解为近似速度，随后积分得到位置。

代码中的归一化近似忽略了小常数项：

\[
\frac{BK_{ce}}{A^2}
\]

因此它不是完整高阶模型的严格代数等价形式。

### 10.5 信息流图

```mermaid
flowchart LR
    R["位置指令"] --> E["位置误差"]
    X["位置 x"] --> KD["位置反馈"]
    KD --> E
    E --> KA["阀放大器"]
    KA --> GV["伺服阀动态"]
    GV --> EQ["等效流量输入<br/>Kqx/A"]
    FL["外负载力"] --> LK["Kce/A²"]
    FL --> DER["d/dt"]
    DER --> CP["Ch/A²"]
    LK --> DS["等效负载扰动"]
    CP --> DS
    EQ --> SUM["等效输入求和"]
    DS --> SUM
    SUM --> GH["液压二阶环节"]
    GH --> INT["位置积分器"]
    INT --> X
```

### 10.6 适用场景

- 低阶控制器原型；
- 闭环极点和阻尼分析；
- 与集中参数非线性模型和 TL 模型的基准比较。

### 10.7 边界

不能输出两腔压力，无法分析空化、压力峰值、管路动态、热效应和阀口非线性。

---

# 第二部分：集中参数非线性模型

## 11. 非线性模型公共架构

六个非线性模型使用标准 Simulink 控制模块和 Level-2 MATLAB S-Function 动力学核心。

### 11.1 公共控制链

液压缸：

\[
e_x=x_{cmd}-x
\]

\[
i_v=K_{p,x}e_x
\]

液压马达：

\[
e_\theta=\theta_{cmd}-\theta
\]

\[
i_v=K_{p,\theta}e_\theta
\]

控制电流依次经过：

1. 电流死区；
2. 伺服阀二阶动态；
3. 阀芯位移饱和；
4. 非线性液压动力学。

```mermaid
flowchart LR
    CMD["位置/转角指令"] --> ERR["闭环误差"]
    STATE["位置/转角状态"] --> ERR
    ERR --> KP["比例控制器"]
    KP --> DZ["伺服阀电流死区"]
    DZ --> VD["伺服阀二阶动态"]
    VD --> SAT["阀芯位移饱和"]
    SAT --> PLANT["非线性液压动力学"]
    PS["供压工况"] --> PLANT
    TEMP["油温工况"] --> PLANT
    LOAD["外负载工况"] --> PLANT
    PLANT --> STATE
    PLANT --> DIAG["流量/摩擦/空化/限位诊断"]
```

### 11.2 液压缸状态和输入

\[
\mathbf{x}
=
[x,\ v,\ p_1,\ p_2]^T
\]

\[
\mathbf{u}
=
[x_v,\ p_s,\ T,\ F_L]^T
\]

输出状态：

\[
\dot{\mathbf{x}}
=
[v,\ \dot v,\ \dot p_1,\ \dot p_2]^T
\]

### 11.3 阀口平方根流量

定义：

\[
K_{or}=C_dw\sqrt{\frac{2}{\rho}}
\]

使用有符号平方根：

\[
\operatorname{ssqrt}(z)=\operatorname{sign}(z)\sqrt{|z|}
\]

当 \(x_v\ge0\)：

\[
q_1=K_{or}x_v\operatorname{ssqrt}(p_s-p_1)
\]

\[
q_2=-K_{or}x_v\operatorname{ssqrt}(p_2-p_t)
\]

当 \(x_v<0\)：

\[
q_1=K_{or}x_v\operatorname{ssqrt}(p_1-p_t)
\]

\[
q_2=-K_{or}x_v\operatorname{ssqrt}(p_s-p_2)
\]

关闭平方根流量后，使用：

\[
q_L=K_{qx}x_v-K_c(p_1-p_2)
\]

\[
q_1=q_L,\qquad q_2=-q_L
\]

### 11.4 泄漏与腔压动态

相对黏度影响泄漏：

\[
C_{int}(T)=\frac{C_{int,ref}}{\mu_r(T)}
\]

\[
C_{ext}(T)=\frac{C_{ext,ref}}{\mu_r(T)}
\]

内泄漏：

\[
q_{12}=C_{int}(p_1-p_2)
\]

两腔压力：

\[
\dot p_1
=
\frac{\beta(T)}{V_1}
\left[
q_1+q_{cav1}-Av-q_{12}-C_{ext}(p_1-p_t)
\right]
\]

\[
\dot p_2
=
\frac{\beta(T)}{V_2}
\left[
q_2+q_{cav2}+Av+q_{12}-C_{ext}(p_2-p_t)
\right]
\]

### 11.5 空化降阶近似

当腔压低于蒸气压 \(p_v\) 时：

\[
q_{cav}
=
K_{recharge}\sqrt{\max(p_v-p,0)}
\]

若 \(p\le p_v\) 且压力导数仍为负，则将该压力导数截为 0。

该方法用于避免绝对压力继续下降并给出空化风险标志，但不建立气泡体积分数或两相热力学状态。

### 11.6 温度效应

\[
\mu_r(T)
=
\exp[-\alpha_\mu(T-T_{ref})]
\]

并限制在：

\[
\mu_{min}\le\mu_r\le\mu_{max}
\]

\[
\beta(T)
=
\beta_{ref}[1-\alpha_\beta(T-T_{ref})]
\]

并限制在：

\[
\beta_{min}\le\beta\le\beta_{max}
\]

温度影响：

- 内外泄漏；
- 黏性摩擦；
- 腔压动态刚度。

### 11.7 Stribeck 摩擦

液压缸：

\[
F_s(v)
=
F_c+(F_{static}-F_c)
\exp\left[-\left(\frac{|v|}{v_s}\right)^2\right]
\]

\[
F_f
=
B_{ref}\mu_r v+
F_s(v)\tanh\left(\frac{v}{v_\epsilon}\right)
\]

液压马达采用对应的转矩形式。

### 11.8 冲程限位

当 \(x>x_{max}\)：

\[
F_{stop}
=
K_{stop}(x-x_{max})
+
C_{stop}\max(v,0)
\]

当 \(x<x_{min}\)：

\[
F_{stop}
=
K_{stop}(x-x_{min})
+
C_{stop}\min(v,0)
\]

### 11.9 机械方程

液压缸：

\[
F_h=A(p_1-p_2)
\]

\[
\dot v
=
\frac{F_h-F_f-F_{stop}-F_L}{m}
\]

液压马达：

\[
T_h=D_m(p_A-p_B)
\]

\[
\dot\omega
=
\frac{T_h-T_f-T_L}{J}
\]

### 11.10 公共求解设置

- 停止时间：3.0 s；
- Variable-step；
- `ode23t`；
- 最大步长：\(2.0\times10^{-4}\) s；
- 相对误差：\(1.0\times10^{-5}\)。

---

## 12. 非线性模型 1：液压缸综合非线性

### 12.1 模型文件

```text
ehss_nl_cylinder_all_effects.slx
```

### 12.2 启用机理

| 机理 | 状态 |
|---|---:|
| 阀口平方根流量 | 开 |
| 供压变化 | 开 |
| 空化近似 | 开 |
| Stribeck 摩擦 | 开 |
| 电流死区 | 开 |
| 阀芯饱和 | 开 |
| 冲程限位 | 开 |
| 温度效应 | 开 |

### 12.3 工况

| 时间 | 事件 |
|---:|---|
| 0.10 s | 位置指令 0 → 0.015 m |
| 1.10 s | 绝对供压 12.1 → 9.1 MPa |
| 1.60 s | 油温 40 → 70 °C |
| 2.10 s | 外载 0 → 4000 N |

### 12.4 信息流图

```mermaid
flowchart LR
    CMD["位置指令<br/>0→0.015 m"] --> CTRL["位置比例控制"]
    X["x"] --> CTRL
    CTRL --> DZ["电流死区"]
    DZ --> VALVE["阀二阶动态"]
    VALVE --> SAT["阀芯饱和"]
    SAT --> ORF["四阀口平方根流量"]
    PS["供压 12.1→9.1 MPa"] --> ORF
    P12["p1,p2"] --> ORF
    ORF --> CONT["双腔连续性<br/>泄漏+空化补液"]
    TEMP["油温 40→70°C"] --> PROP["β(T), μ(T)"]
    PROP --> CONT
    PROP --> FRIC["Stribeck 摩擦"]
    CONT --> P12
    P12 --> FORCE["A(p1-p2)"]
    X --> STOP["冲程限位"]
    LOAD["外载 0→4000 N"] --> MECH["机械平衡"]
    FORCE --> MECH
    FRIC --> MECH
    STOP --> MECH
    MECH --> X
```

### 12.5 输出

`nl_state`：

1. 位置；
2. 速度；
3. A/一腔绝对压力；
4. B/二腔绝对压力。

`nl_diagnostic`：

1. 一腔阀口净流量；
2. 二腔阀口净流量；
3. 摩擦力；
4. 限位力；
5. 液压力；
6. 有效体积弹性模量；
7. 相对黏度；
8. 空化标志。

另输出：`valve_spool`。

### 12.6 用途

这是与 Simscape TL 模型进行交叉验证的主要降阶非线性对象。

---

## 13. 非线性模型 2：阀口、供压和空化专项模型

### 13.1 模型文件

```text
ehss_nl_cylinder_valve_supply_cavitation.slx
```

### 13.2 专项设置

| 机理 | 状态 |
|---|---:|
| 阀口平方根流量 | 开 |
| 供压变化 | 开 |
| 空化 | 开 |
| 摩擦非线性 | 关，保留黏性阻尼 |
| 电流死区 | 关 |
| 阀芯饱和 | 开 |
| 冲程限位 | 关 |
| 温度效应 | 关 |

工况：

- 位置指令：0 → 0.018 m；
- 供压：12.1 → 5.0 MPa；
- 外载：0 → 8000 N；
- 温度保持 40 °C。

### 13.3 信息流图

```mermaid
flowchart LR
    CMD["位置指令"] --> CTRL["比例控制+阀动态+饱和"]
    X["位置反馈"] --> CTRL
    CTRL --> ORF["平方根阀口流量"]
    PS["供压大幅下降<br/>12.1→5.0 MPa"] --> ORF
    P["腔压"] --> ORF
    ORF --> CONT["压力动态"]
    CONT --> CAV["蒸气压约束与补液"]
    CAV --> P
    P --> HF["液压力"]
    LOAD["外载升至 8 kN"] --> MECH["质量-阻尼负载"]
    HF --> MECH
    MECH --> X
```

### 13.4 用途

- 供压不足；
- 阀口反向流；
- 负载突变导致低压；
- 空化预警逻辑验证。

---

## 14. 非线性模型 3：摩擦、死区和饱和专项模型

### 14.1 模型文件

```text
ehss_nl_cylinder_friction_deadzone_saturation.slx
```

### 14.2 专项设置

- 指令：0 → 0.004 m；
- 供压不变；
- 温度不变；
- 外载为 0；
- 启用摩擦、死区、饱和；
- 关闭供压变化、冲程限位、温度效应。

### 14.3 原理

小指令被有意设置在更容易观察死区和静摩擦影响的范围。控制器输出必须先跨过电流死区，阀芯才能运动；液压力还必须克服静摩擦峰值，系统可能出现：

- 起动延迟；
- 小幅稳态误差；
- 低速爬行；
- 闭环极限环；
- 饱和恢复过程。

### 14.4 信息流图

```mermaid
flowchart LR
    CMD["小幅位置指令<br/>4 mm"] --> ERR["位置误差"]
    X["位置"] --> ERR
    ERR --> KP["比例控制器"]
    KP --> DZ["电流死区"]
    DZ --> VD["阀二阶动态"]
    VD --> SAT["阀芯饱和"]
    SAT --> HYD["液压压力动态"]
    HYD --> HF["液压力"]
    V["速度"] --> STR["Stribeck+库仑+黏性摩擦"]
    HF --> BAL["机械平衡"]
    STR --> BAL
    BAL --> X
```

### 14.5 用途

- 小信号定位；
- 零速附近非线性；
- 死区补偿和摩擦补偿算法评估。

---

## 15. 非线性模型 4：冲程限位专项模型

### 15.1 模型文件

```text
ehss_nl_cylinder_stroke_limit.slx
```

### 15.2 专项设置

- 位置指令：0 → 0.060 m；
- 允许位置范围：\([-0.035,\ 0.035]\) m；
- 指令超过机械行程；
- 供压和温度保持不变；
- 外载为 0；
- 开启限位、摩擦、死区、饱和和空化。

### 15.3 信息流图

```mermaid
flowchart LR
    CMD["超行程指令<br/>60 mm"] --> CTRL["闭环控制与阀动态"]
    X["位置"] --> CTRL
    CTRL --> HYD["阀口与双腔压力"]
    HYD --> HF["液压力"]
    X --> LIM{"是否越过 ±35 mm"}
    V["速度"] --> LIM
    LIM --> STOP["高刚度弹簧<br/>单向阻尼"]
    HF --> BAL["机械平衡"]
    STOP --> BAL
    BAL --> X
    BAL --> IMP["撞限冲击与回弹"]
```

### 15.4 用途

- 撞限响应；
- 端部缓冲设计前期研究；
- 求解器刚性和步长敏感性测试。

### 15.5 边界

该软限位是集中参数接触模型，不代表具体缓冲套、节流孔或结构弹性。

---

## 16. 非线性模型 5：油温效应专项模型

### 16.1 模型文件

```text
ehss_nl_cylinder_temperature.slx
```

### 16.2 专项设置

- 指令：0 → 0.015 m；
- 供压恒定；
- 温度：30 → 80 °C；
- 外载：0 → 2000 N；
- 关闭冲程限位；
- 开启温度、摩擦、空化、死区和饱和。

### 16.3 信息流图

```mermaid
flowchart LR
    TEMP["油温 30→80°C"] --> MU["相对黏度 μr(T)"]
    TEMP --> BETA["体积弹性模量 β(T)"]
    MU --> LEAK["内外泄漏系数"]
    MU --> DAMP["黏性摩擦/阻尼"]
    BETA --> PRESS["双腔压力导数"]
    CMD["位置指令"] --> CTRL["控制器与阀"]
    CTRL --> PRESS
    LEAK --> PRESS
    PRESS --> HF["液压力"]
    DAMP --> BAL["机械平衡"]
    HF --> BAL
    LOAD["外载 2 kN"] --> BAL
    BAL --> X["位置与速度"]
```

### 16.4 重点观察量

- 温升后泄漏增加；
- 黏性阻尼下降；
- 有效液压刚度变化；
- 稳态误差和响应速度变化；
- 低压风险变化。

### 16.5 边界

温度是外部规定输入，不求解油液、缸体和环境之间的热平衡；完整热过程由 Simscape TL 模型承担。

---

## 17. 非线性模型 6：液压马达综合非线性

### 17.1 模型文件

```text
ehss_nl_motor_all_effects.slx
```

### 17.2 状态与输入

\[
\mathbf{x}
=
[\theta,\ \omega,\ p_A,\ p_B]^T
\]

\[
\mathbf{u}
=
[x_v,\ p_s,\ T,\ T_L]^T
\]

压力动态：

\[
\dot p_A
=
\frac{\beta}{V_A}
(q_A+q_{cavA}-D_m\omega-q_{AB}-C_{ext}(p_A-p_t))
\]

\[
\dot p_B
=
\frac{\beta}{V_B}
(q_B+q_{cavB}+D_m\omega+q_{AB}-C_{ext}(p_B-p_t))
\]

转矩动态：

\[
T_h=D_m(p_A-p_B)
\]

\[
\dot\omega
=
\frac{T_h-T_f-T_L}{J}
\]

\[
\dot\theta=\omega
\]

### 17.3 工况

- 转角指令：0 → 0.80 rad；
- 供压：12.1 → 8.0 MPa；
- 温度：40 → 75 °C；
- 外载转矩：0 → 12 N·m；
- 不适用直线冲程限位。

### 17.4 信息流图

```mermaid
flowchart LR
    CMD["转角指令 0.8 rad"] --> CTRL["转角比例控制<br/>死区+阀动态+饱和"]
    TH["转角 θ"] --> CTRL
    CTRL --> ORF["四阀口平方根流量"]
    PS["供压变化"] --> ORF
    PA["pA,pB"] --> ORF
    ORF --> CONT["端口压力动态<br/>泄漏+空化"]
    TEMP["油温变化"] --> PROP["β(T), μ(T)"]
    PROP --> CONT
    PROP --> FRIC["旋转 Stribeck 摩擦"]
    CONT --> PA
    PA --> HT["Dm(pA-pB)"]
    HT --> BAL["转矩平衡"]
    FRIC --> BAL
    LOAD["外负载转矩"] --> BAL
    BAL --> W["角速度"]
    W --> TH
```

### 17.5 输出

`nl_state`：

1. 转角；
2. 角速度；
3. A 口压力；
4. B 口压力。

`nl_diagnostic`：

1. A 口流量；
2. B 口流量；
3. 摩擦转矩；
4. 液压转矩；
5. 有效体积弹性模量；
6. 相对黏度；
7. 空化标志。

---

# 第三部分：Simscape Fluids Thermal Liquid 高保真模型

## 18. 模型定位

### 18.1 模型文件

```text
ehss_tl_cylinder_high_fidelity.slx
```

### 18.2 目标

该模型用于在 R2025b 环境下建立物理端口连接的单相 Thermal Liquid 电液伺服缸模型，保留：

- 液压质量与能量守恒；
- 阀口非线性；
- 供油、回油和两条工作管路；
- 管路流体惯性、压缩性、摩擦和热输运；
- 双腔容积随活塞位置变化；
- 液压缸摩擦和硬限位；
- 补油与溢流保护；
- 压力、温度、位置和速度物理测量；
- 液压—机械—热多能域耦合。

### 18.3 与非线性模型共享的工况

| 时间 | 事件 |
|---:|---|
| 0.10 s | 位置指令 0 → 0.015 m |
| 1.10 s | 供压 12.1 → 9.1 MPa |
| 1.60 s | 入口油温 40 → 70 °C |
| 2.10 s | 外负载 0 → 4000 N |

共享控制链：

```mermaid
flowchart LR
    CMD["位置指令"] --> ERR["位置误差"]
    POS["物理位移测量"] --> MAP["坐标零点映射"]
    MAP --> ERR
    ERR --> KP["位置比例控制器"]
    KP --> DZ["电流死区"]
    DZ --> VD["阀二阶动态"]
    VD --> SAT["阀芯饱和"]
    SAT --> S2P["Simulink-PS 转换"]
    S2P --> VALVE["四通三位方向阀物理端口 S"]
```

---

## 19. Simscape 模型组件构成

| 子系统 | 组件 | 数量 | 作用 |
|---|---|---:|---|
| 油液属性 | Thermal Liquid Settings (TL) | 1 | 二维温压物性表和有效范围 |
| 压力边界 | Controlled Reservoir (TL) | 1 | 固定油箱压力、动态入口温度 |
| 供压 | Pressure Source (TL) | 1 | 受控供油压差 |
| 主阀 | 4-Way 3-Position Directional Valve (TL) | 1 | P/T/A/B 流路切换 |
| 管路 | Pipe (TL) | 4 | 供油、回油、A 腔、B 腔 |
| 执行器 | Double-Acting Actuator (TL) | 1 | 变容双腔液压缸 |
| 低压补油 | Check Valve (TL) | 2 | A/B 腔低压补液 |
| 压力保护 | Pressure Relief Valve (TL) | 1 | 供油支路溢流 |
| 热边界 | Temperature Source | 1 | 313.15 K 外部恒温边界 |
| 腔体换热 | Convective Heat Transfer | 2 | A/B 腔有限对流换热 |
| 机械负载 | Mass | 1 | 等效负载质量 |
| 外载 | Ideal Force Source | 1 | 外部负载力 |
| 机械参考 | Mechanical Translational Reference | 1 | 机械网络基准 |
| 运动测量 | Ideal Translational Motion Sensor | 1 | 速度测量 |
| 液压测量 | Pressure & Temperature Sensor (TL) | 2 | A/B 腔绝对压力和温度 |
| 求解器 | Solver Configuration | 1 | Simscape 网络求解配置 |

---

## 20. 主液压网络信息流

```mermaid
flowchart LR
    RES["油箱与温度边界"] --> PSRC["受控压力源"]
    PSRC --> SP["供油管路"]
    SP --> VALVE["四通三位伺服阀 P口"]
    VALVE --> AP["A腔管路"]
    AP --> CHA["液压缸 A腔"]
    VALVE --> BP["B腔管路"]
    BP --> CHB["液压缸 B腔"]
    VALVE --> RP["回油管路"]
    RP --> RES

    SP --> RELIEF["供油溢流阀"]
    RELIEF --> RES

    RES --> CVA["A腔补油单向阀"]
    CVA --> CHA
    RES --> CVB["B腔补油单向阀"]
    CVB --> CHB

    SETTINGS["液压油属性"] --- RES
    SOLVER["Solver Configuration"] --- RES
```

### 20.1 物理含义

- 压力源位于油箱和供油管路之间，建立可变供油压差。
- 方向阀将供压和油箱分别连接到两工作腔。
- 四条独立管路引入沿程压力损失、流体惯性、动态压缩性和热交换。
- 溢流阀限制供油支路压力。
- 补油阀允许油箱向低压腔补液，降低低压和空化风险。

---

## 21. 机械网络信息流

```mermaid
flowchart LR
    CYL["双作用液压缸<br/>A/B腔压力"] --> ROD["活塞杆机械节点"]
    ROD --> MASS["等效负载质量"]
    ROD --> FORCE["外负载力源"]
    ROD --> SENSOR["位移/速度传感器"]
    CYL --> CASE["缸体 C 端"]
    FORCE --> CASE
    SENSOR --> CASE
    CASE --> REF["机械平动参考"]
```

执行器力平衡由 Simscape 物理网络隐式形成。概念上：

\[
F_h=A_Ap_A-A_Bp_B
\]

\[
m\dot v=F_h-F_f-F_{stop}-F_L
\]

与集中参数模型不同，液压缸腔体容积随物理位置变化。

对称缸概念容积：

\[
V_A(x_A)=V_{dead,A}+Ax_A
\]

\[
V_B(x_A)=V_{dead,B}+A(L-x_A)
\]

输出位置通过偏置变换由“从 A 端测量”映射到以中位为零的坐标。

---

## 22. 热网络信息流

```mermaid
flowchart LR
    WALL["外部恒温热边界<br/>313.15 K"] --> SH["供油管壁 H"]
    WALL --> RH["回油管壁 H"]
    WALL --> AH["A腔管壁 H"]
    WALL --> BH["B腔管壁 H"]

    CHA["液压缸 A腔热端 HA"] --> CTA["A腔对流换热"]
    CTA --> WALL
    CHB["液压缸 B腔热端 HB"] --> CTB["B腔对流换热"]
    CTB --> WALL

    TIN["入口油温 Step<br/>40→70°C"] --> RES["受控储液罐 T_in"]
    RES --> FLOW["液压网络温度/焓输运"]
    FLOW --> CHA
    FLOW --> CHB
```

### 22.1 设计原则

- 四条管路壁温直接连接统一恒温边界；
- 液压缸 HA/HB 不直接钳位到恒温源；
- 腔体通过有限对流换热元件与环境交换热量；
- 默认换热面积：0.04 m²；
- 默认换热系数：50 W/(m²·K)。

这种结构允许腔内油温动态变化，避免把腔温不现实地固定在环境温度。

---

## 23. 测量与数据流

```mermaid
flowchart LR
    CYL["液压缸"] --> POSPS["物理位移 p_out"]
    POSPS --> P2S1["PS-Simulink m"]
    P2S1 --> OFFSET["位置零点映射"]
    OFFSET --> STATE["tl_state: x"]

    MOTION["运动传感器 V"] --> P2S2["PS-Simulink m/s"]
    P2S2 --> STATE2["tl_state: v"]

    SA["A腔压力温度传感器"] --> PA["Pa 转换"]
    SA --> TA["T 转换"]
    SB["B腔压力温度传感器"] --> PB["Pa 转换"]
    SB --> TB["T 转换"]

    PA --> STATE3["tl_state: pA"]
    PB --> STATE4["tl_state: pB"]
    TA --> TEMP["tl_temperature: TA"]
    TB --> TEMP2["tl_temperature: TB"]
    PA --> MIN["最低腔压 min"]
    PB --> MIN
    MIN --> PMIN["tl_min_pressure"]
```

### 23.1 工作区输出

| 变量 | 列/内容 |
|---|---|
| `tl_state` | \([x,\ v,\ p_A,\ p_B]\) |
| `tl_temperature` | \([T_A,\ T_B]\)，K |
| `tl_min_pressure` | \(\min(p_A,p_B)\)，Pa |
| `tl_valve_spool` | 阀芯位移，m |
| `tl_command` | 位置指令，m |

---

## 24. Thermal Liquid 油液物性表

### 24.1 网格

温度向量：

\[
T=[20,30,\ldots,90]^T+273.15
\]

共 8 点。

压力向量：

\[
p=[0.01,0.05,0.10,5,10,15,20]\ \text{MPa}
\]

共 7 点。

所有二维表必须是：

\[
8\times7
\]

V17 使用与参数化分支一致的活动字段：

- `rho_TLU_2`
- `u_TLU_2`
- 运动黏度表；
- 导热系数表。

### 24.2 密度

先建立温度密度：

\[
\rho_T
=
\rho_{ref}
\left[
1-\alpha_V(T-T_{ref})
\right]
\]

温度相关体积弹性模量：

\[
\beta_T
=
\operatorname{clip}
\left(
\beta_{ref}[1-\alpha_\beta(T-T_{ref})]
\right)
\]

压力修正：

\[
\rho(T,p)
=
\rho_T
\left[
1+\frac{p-p_{ref}}{\beta_T}
\right]
\]

### 24.3 运动黏度

\[
\nu_T
=
\nu_{ref}
\exp[-\alpha_\mu(T-T_{ref})]
\]

并采用简化压力修正：

\[
\nu(T,p)
=
\nu_T
\left[
1+0.015\frac{\max(p-p_{ref},0)}{10^7}
\right]
\]

### 24.4 比内能

\[
u(T,p)
=
c_p(T-273.15)
+
\frac{p-p_{ref}}{\rho(T,p)}
\]

### 24.5 导热系数

当前使用常数二维表：

\[
k(T,p)=0.13\ \text{W/(m·K)}
\]

### 24.6 V17 维度门禁

构建前检查：

1. 温度是严格递增的 \(M\times1\) 列向量；
2. 压力是严格递增的 \(1\times N\) 行向量；
3. 密度、比内能、运动黏度和导热系数均为 \(M\times N\)；
4. 数据均为有限值；
5. 密度、黏度和导热系数严格为正。

---

## 25. 关键物理参数

### 25.1 方向阀

| 参数 | 默认值 |
|---|---:|
| 最大阀口面积 | `gradient × max_spool` |
| 泄漏面积 | \(1.0\times10^{-10}\ \text{m²}\) |
| 平滑系数 | 0.01 |
| 临界 Reynolds 数 | 150 |

### 25.2 管路

| 参数 | 默认值 |
|---|---:|
| 供油管长度 | 1.5 m |
| 回油管长度 | 1.5 m |
| A/B 腔管长度 | 1.0 m |
| 直径 | 12 mm |
| 粗糙度 | 15 µm |
| 管壁温度 | 313.15 K |
| 动态压缩性 | 启用 |
| 流体惯性 | 启用 |

### 25.3 液压缸

| 参数 | 默认值 |
|---|---:|
| 有效面积 | \(3.0\times10^{-3}\ \text{m²}\) |
| 总行程 | 0.08 m |
| 初始中心位置映射 | 0.04 m from A |
| 初始 A/B 腔压力 | 6.1 MPa |
| 初始温度 | 313.15 K |
| 库仑摩擦力 | 2200 N |
| 静摩擦峰值 | 3500 N |
| 黏性系数 | 2500 N·s/m |
| 硬限位过渡区 | 0.25 mm |
| 缓冲长度 | 5 mm |

### 25.4 保护支路

| 参数 | 默认值 |
|---|---:|
| 溢流阀开启压力 | 13.0 MPa |
| 溢流阀调压范围 | 0.5 MPa |
| 溢流阀最大面积 | \(2.5\times10^{-5}\ \text{m²}\) |
| 补油阀开启压差 | 0.02 MPa |
| 补油阀全开压差 | 0.10 MPa |
| 补油阀最大面积 | \(1.0\times10^{-5}\ \text{m²}\) |

---

## 26. Simscape 高保真边界

### 26.1 已保留的机理

- 物理端口守恒；
- 单相热液质量和能量输运；
- 管路惯性、压缩性、摩擦和热传递；
- 阀口非线性；
- 腔体变容；
- 摩擦和硬限位；
- 补油和溢流；
- 压力、温度和机械测量。

### 26.2 未包含或不可直接声称的机理

1. R2025b Thermal Liquid 不提供 R2026a 的夹带空气/空气溶解设置；
2. 不是完整汽液两相空化模型；
3. 不输出蒸气泡体积分数；
4. 不描述气泡成核、增长、塌陷和空化损伤；
5. 油液表是经验演示表，不是特定油品牌的标定数据库；
6. 阀口、摩擦、管路和缸参数尚未由实物试验辨识。

---

# 第四部分：模型验证与交叉验证

## 27. 当前验证状态

截至本报告日期：

| 验证层级 | 状态 |
|---|---|
| MATLAB R2025b 产品与许可 | 通过 |
| R2025b 精确掩码参数/枚举/端口协议 | 通过 |
| V17 油液表维度门禁 | 通过 |
| D5 默认 TL 基座 | PASS |
| D5 自定义 TL 基座 | PASS |
| Pipe (TL) | PASS |
| Pressure Source (TL) | PASS |
| Directional Valve (TL) | PASS |
| Check Valve (TL) | PASS |
| Pressure Relief Valve (TL) | PASS |
| Pressure & Temperature Sensor (TL) | PASS |
| Double-Acting Actuator (TL) | PASS |
| Convective Heat Transfer | PASS |
| 完整 TL 模型集成编译 | 待 `quick_start` / 单独构建确认 |
| 完整 TL 动态仿真 | 待 `validate_simscape_fluids_model` |
| 非线性—TL 交叉验证 | 待完整模型通过后运行 |

D5 的 `10 PASS / 0 FAIL` 证明关键组件在当前参数协议和隔离网络下能够更新编译，但不自动证明完整系统拓扑和动态仿真已经通过。

---

## 28. 交叉验证对象

交叉验证比较：

```text
ehss_nl_cylinder_all_effects
        对比
ehss_tl_cylinder_high_fidelity
```

两者使用同一结构体 `P`、同一控制器和同一四阶段工况。

### 28.1 信息流

```mermaid
flowchart LR
    P["共享参数 P"] --> NL["综合非线性模型"]
    P --> TL["Simscape TL 模型"]
    SCN["共享指令/供压/温度/负载"] --> NL
    SCN --> TL
    NL --> NLS["nl_state"]
    TL --> TLS["tl_state"]
    NLS --> ALIGN["1 ms 时间对齐与插值"]
    TLS --> ALIGN
    ALIGN --> MET["RMSE / MAE / 最大误差<br/>NRMSE / 相关系数 / 终值"]
    ALIGN --> WIN["四工况窗口指标"]
    ALIGN --> STEP["上升时间 / 调节时间 / 超调"]
    TL --> TEMP["腔温输出"]
    TL --> LOWP["最低绝对压力"]
```

### 28.2 对齐状态

两套状态均按：

\[
[x,\ v,\ p_A,\ p_B]
\]

进行比较。

采样时间：

\[
\Delta t=1.0\times10^{-3}\ \text{s}
\]

### 28.3 总体指标

- RMSE；
- MAE；
- 最大绝对误差；
- 平均偏差 \(TL-\text{降阶}\)；
- 归一化 RMSE；
- 相关系数；
- 两模型终值。

### 28.4 分工况窗口

| 窗口 | 时间 |
|---|---|
| 指令响应 | 0.10–1.10 s |
| 供压变化 | 1.10–1.60 s |
| 温度变化 | 1.60–2.10 s |
| 负载变化 | 2.10–3.00 s |

### 28.5 参考目标

| 指标 | 目标 |
|---|---:|
| 位置 NRMSE | ≤ 0.15 |
| 压力 NRMSE | ≤ 0.30 |
| 低压预警阈值 | 0.125 MPa absolute |

这些目标用于模型一致性检查，不代表实际设备精度验收标准。

---

## 29. 推荐运行与验收流程

```mermaid
flowchart TD
    A["check_simscape_fluids_environment"] --> B{"environment_ready?"}
    B -- 否 --> X["修复产品/许可/库/API"]
    B -- 是 --> C["D5 部件编译测试"]
    C --> D{"10 PASS / 0 FAIL?"}
    D -- 否 --> Y["按共享根因或具体组件修复"]
    D -- 是 --> E["quick_start 或单独构建 TL 完整模型"]
    E --> F{"整模型 update 通过?"}
    F -- 否 --> Z["分析集成拓扑/初值/约束"]
    F -- 是 --> G["validate_simscape_fluids_model"]
    G --> H{"动态仿真与有限输出通过?"}
    H -- 否 --> W["求解器/刚性/参数/工况修复"]
    H -- 是 --> I["run_ehss_cross_validation"]
    I --> J["参数辨识、误差分解与模型定版"]
```

---

## 30. 模型选择建议

| 需求 | 推荐模型 |
|---|---|
| 快速闭环带宽和稳定性分析 | 线性对称缸/马达模型 |
| 非对称面积影响 | 线性非对称缸 |
| 阀控与泵控方案比较 | 对应的线性阀控/泵控模型 |
| 简化控制器初步设计 | 线性降阶缸 |
| 阀口、摩擦、死区、限位和温度趋势 | 非线性模型 |
| 空化风险初步识别 | 非线性空化专项 + TL 最低压力 |
| 管路和热效应 | Simscape TL |
| 多能域守恒和真实端口拓扑 | Simscape TL |
| 控制算法大规模 Monte Carlo | 线性或集中参数非线性 |
| 最终工程判断 | 标定后的非线性与 Simscape 模型共同支撑 |

---

## 31. 正式工程化前必须补充的数据

### 31.1 伺服阀

- 额定流量和额定压降；
- 阀口面积梯度；
- 阀芯最大行程；
- 零位遮盖量；
- 对称/非对称死区；
- 滞环；
- 频率响应；
- 内泄漏。

### 31.2 液压缸

- 两腔有效面积；
- 死容积；
- 实际行程；
- 密封摩擦；
- 压力相关摩擦；
- 端部缓冲结构；
- 内外泄漏；
- 结构柔度。

### 31.3 液压马达

- 每转排量；
- 容积效率；
- 机械效率；
- 壳体泄漏；
- 低速摩擦；
- 负载惯量和弹性轴系。

### 31.4 油液

- 指定油品牌的密度—温度—压力数据；
- 黏度—温度—压力数据；
- 比热和导热系数；
- 蒸气压；
- 含气率；
- 空气溶解和析出；
- 有效体积弹性模量。

### 31.5 管路和附件

- 实际长度、内径和粗糙度；
- 软管膨胀；
- 局部阻力；
- 接头和过滤器；
- 蓄能器；
- 管壁热容和环境换热。

### 31.6 传感器与控制器

- 传感器比例、偏置、噪声和延迟；
- 放大器限流和饱和；
- 采样周期；
- 控制器离散化；
- 执行器和通信延迟。

---

## 32. 主要源码可追溯关系

| 内容 | 源码 |
|---|---|
| 六个线性模型结构 | `build_all_ehss_models.m` |
| 线性参数 | `ehss_default_parameters.m` |
| 六个非线性模型结构 | `build_nonlinear_ehss_models.m` |
| 非线性配置参数 | `ehss_nonlinear_parameters.m` |
| 液压缸状态方程 | `ehss_nonlinear_cylinder_core.m` |
| 液压马达状态方程 | `ehss_nonlinear_motor_core.m` |
| Simscape TL 参数和油液表 | `ehss_simscape_tl_parameters.m` |
| Simscape TL 网络构建 | `build_simscape_fluids_tl_model.m` |
| R2025b 精确组件协议 | `ehss_r2025b_component_contract.m` |
| 精确参数设置 | `ehss_apply_r2025b_exact_config.m` |
| 参数和端口复核 | `ehss_verify_r2025b_model_contracts.m` |
| 油液表维度门禁 | `ehss_validate_tl_property_tables.m` |
| D5 部件编译测试 | `run_ehss_r2025b_component_smoke_tests_d5.m` |
| 交叉验证执行 | `run_ehss_cross_validation.m` |
| 误差指标 | `ehss_cross_validation_metrics.m` |
| 完整 TL 动态验证 | `validate_simscape_fluids_model.m` |

---

## 33. 结论

本项目已经形成由低到高的三层 EHSS 建模体系：

- 6 个线性模型负责小扰动控制分析；
- 6 个集中参数非线性模型负责机理专项和复杂工况；
- 1 个 Simscape Fluids Thermal Liquid 模型负责物理网络、多能域和高保真交叉验证。

V17 已通过关键部件和自定义油液基座的 R2025b 编译测试。下一阶段的有效证据应依次来自：

1. 完整 Simscape TL 模型集成编译；
2. 完整动态仿真；
3. 输出有限性、冲程和绝对压力检查；
4. 非线性模型与 TL 模型交叉验证；
5. 实物数据驱动的参数辨识。

未经试验标定时，“高保真”表示模型保留了更多物理机制，不等于模型已经达到真实设备预测精度。
