# MATLAB/Simscape、Python与C++源码映射

- MATLAB基线：R2025b-contract-v17；
- Python方程基线：EHSS Python 0.1.0；
- C++实现：EHSS C++ 0.5.0。

## 映射

| 能力 | MATLAB/Simscape | C++ V0.5.0 |
|---|---|---|
| 油液二维表 | Thermal Liquid Settings | `FluidTable` |
| 受控压力源 | Pressure Source (TL) | 严格档 `PressureSource` |
| 变量泵站 | MATLAB V17未显式建模 | 诊断档 `PumpStation` |
| 四通三位阀 | Directional Valve (TL) | 严格档等效阀；诊断档详细四边阀 |
| 管路 | Pipe (TL) | `Pipe`集中参数 |
| 过滤器/蓄能器 | MATLAB V17未显式建模 | 诊断档组件 |
| 双作用缸 | Double-Acting Actuator | `DoubleActingActuator` |
| 补油/溢流 | Check/Relief Valve | 对应组件 |
| 传感器 | 理想物理传感器 | 真值+可配置测量链 |

严格轨迹对齐必须使用 `simscape_compatible`，诊断扩展档的泵、过滤器、蓄能器和详细阀不属于现有MATLAB V17拓扑。
