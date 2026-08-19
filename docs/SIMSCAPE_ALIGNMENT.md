# C++与MATLAB/Simscape对齐

正式对齐仅使用 `simscape_compatible` 参数档。该档关闭V0.5.0新增的非理想泵、详细阀、过滤器、蓄能器、外泄漏和含气扩展，以匹配MATLAB V17现有拓扑。

步骤：

1. 在MATLAB R2025b运行 `matlab/export_ehss_simscape_reference.m`；
2. 用 `ehss_tl_cli --profile simscape` 生成C++轨迹；
3. 运行 `python/align_simscape.py`；
4. 比较位置、速度、A/B压力、A/B温度、阀芯和指令。

当前环境不能运行MATLAB，因此只验证了参数协议和对齐工具自测，未宣称正式轨迹对齐完成。诊断扩展档不应与现有V17轨迹直接计算“实现误差”。
