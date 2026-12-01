# EHSS 简版可视化仿真工作台

这是 EHSS C++ Thermal Liquid DAE 仿真内核的本地 Web 工作台。前端不实现任何仿真方程；每次运行都调用真实的 \`ehss_tl_cli\`，读取其 CSV 与 JSON 输出。

## 启动

先在仓库根目录构建：

\`\`\`bash
cmake -S . -B build-release -DCMAKE_BUILD_TYPE=Release -DEHSS_BUILD_TESTS=ON
cmake --build build-release --parallel
ctest --test-dir build-release --output-on-failure
\`\`\`

启动工作台：

\`\`\`bash
python3 workbench/server.py --build-dir build-release
\`\`\`

Windows PowerShell：

\`\`\`powershell
py workbench/server.py --build-dir build-release
\`\`\`

浏览器打开 http://127.0.0.1:8765 。

## R1 首版能力

- 选择 \`simscape_compatible\` 或 \`diagnosis_extended\` 模型档案（界面显示为 Simscape 对齐档、诊断扩展档）。
- 配置仿真时长和输出采样间隔。
- 调用 EHSS 原生 Thermal Liquid CLI 执行仿真。
- 展示位移、速度、A/B 腔压力、泵出口压力、供油流量、阀芯位移和线圈电流的真实时序曲线。
- 保存运行参数、摘要和原始 CSV；支持历史记录重载。

## 明确边界

- 首版运行入口采用 CLI 内置的预设激励；目前 C ABI/ctypes Thermal Liquid Session 暴露了状态读取、步进、参数设置和故障调度，但没有公开输入信号设置接口。因此首版不伪造实时遥控、任意激励编辑或故障注入交互。
- 故障实验、参数编辑、数据集生成和多次运行对比将在后续阶段接入现有已验证接口/协议。
- 输出采样间隔不是内部积分步长；内部 DAE 求解仍由原生求解器管理。
- 结果只代表当前 EHSS 仿真模型输出，不代表真实设备标定或 HIL 验证。

## 本地存储

运行记录保存在 \`results/workbench/<run_id>/\`，包含原生仿真输出 CSV、摘要 JSON 和工作台运行元数据 JSON。该目录默认不提交到 Git。
