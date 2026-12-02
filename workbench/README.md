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

## UI R2 产品化升级

R2-D 科研实验工作空间支持创建实验项目、填写研究目标，并将历史 Run 手动加入基准组、故障组、参数变化组或消融组；实验只引用原始 Run ID，不复制仿真数据。新增实验一致性检查与多 Run 指标汇总：对照首个基准 Run 检查模型/时长/采样间隔/激励配置，并汇总通道 min/max/mean/RMS。科研统计直接读取原始 `thermal_liquid_network.csv` 全部采样行；图表仍使用降采样序列以控制浏览器负载。分组统计对 Run 等权，不提供置信区间或显著性检验。

R2-B 首批设备联动：`/api/device-registry` 提供部件/分系统映射；设备选中状态联动部件参数组入口与现有 C++ 连续会话遥测。部件没有独立遥测时会明确说明，不填充模拟数值。

R2 在独立分支推进，不改变 R1 正式版。设计计划见 [WORKBENCH_UI_R2_PLAN.md](../docs/WORKBENCH_UI_R2_PLAN.md)，设计规范见 [WORKBENCH_UI_DESIGN_SYSTEM_R2.md](../docs/WORKBENCH_UI_DESIGN_SYSTEM_R2.md)。设备部件与分系统映射以 [device_registry.json](device_registry.json) 为基线；参数组映射复用 `workbench/parameters.py`。

科研实验分析现从原始 `thermal_liquid_network.csv` 全部采样行计算指标，图表仍使用降采样序列。 每个 Run 同时保存 `reproducibility.json`，记录配置快照、随机种子、仿真 CLI 哈希、CSV/摘要文件 SHA-256 和运行时平台信息；可通过 `/api/runs/{run_id}/reproducibility` 核验文件完整性。 实验分析及 HTML 科研报告同时列出 Run ID、分组、模型/故障/采样摘要和配置/清单哈希。 运行历史支持“按原配置重跑”：从复现清单恢复物理参数、激励、故障和随机种子，生成新 Run 并保留源 Run 追溯，不覆盖原始记录。 R2 产品验收任务和发布阻断项见 `docs/WORKBENCH_R2_ACCEPTANCE_MATRIX.md`。SHA-256 完整性校验不等同于跨平台数值确定性证明。 组间统计前会校验所有 Run 的采样间隔均匀性、采样间隔一致性和时间网格相位；默认不兼容时拒绝比较。研究者可显式填写重采样间隔启用分段线性插值，目标间隔不得小于最粗源采样间隔，并在分析结果/HTML 报告中查看留一法局部残差诊断。该残差不是严格误差上界，重采样可能平滑源采样之间的动态。分组指标提供 Run 间样本标准差、标准误和 CV 作为描述性离散程度；单次 Run 或均值接近零时相应指标不计算。该统计不构成置信区间或显著性检验，研究者需确认分组内 Run 确属可比较的重复实验。

## R1 首版能力

- 选择 \`simscape_compatible\` 或 \`diagnosis_extended\` 模型档案（界面显示为 Simscape 对齐档、诊断扩展档）。
- 配置仿真时长和输出采样间隔。
- 选择阶跃、斜坡、正弦、双脉冲、多阶跃或带限随机位置指令；配置激励起始时间、幅值、频率、斜坡速率、指令初末值和随机种子。
- 工作台采用五个主标签页：「设备总览 / 连续仿真 / 仿真配置 / 实验记录 / 诊断数据集」。仿真配置再分「模型 / 激励 / 故障」子页，结果分「摘要 / 曲线」，数据集分「生成任务 / 场景浏览」。桌面端固定浏览器视口，仅配置、表格和图表内容区独立滚动，避免整页上下滚动。
- 在物理量曲线中同时查看内核实际生成的作动器位置指令。
- 从当前 13 类物理故障族中选择一种，配置严重度、开始/结束时间和故障演化轮廓；泵站故障要求诊断扩展档。
- 传感器偏置、延迟、丢包、卡死、量化和漂移等测量链故障，使用原生诊断数据集生成器的既有场景，在数据集浏览器中分别查看 measurement 与 truth；不通过只输出物理真值的单次仿真 CLI 伪装成传感器测量故障。
- 历史运行记录保留故障类型和实验参数；支持选择 2–4 次运行按统一时间轴叠加比较物理量曲线。
- 每次运行可单独下载原始 CSV、仿真摘要 JSON 和可打印的 HTML 实验报告；报告标明结果统计基于工作台展示采样，且不构成实物验证。
- 图形化生成默认诊断集、单激励可辨识性集和多激励可辨识性集；支持指定单个场景进行小规模验证。
- 数据集生成后自动审计协议版本、场景与样本数量、测量通道、truth 有限性和 measurement/truth 分离。
- 审计通过后生成 ZIP，并在 `workbench_audit.json` 中记录 SHA-256 校验值。
- 支持按场景浏览数据集时序；测量视图与 truth 标签视图通过独立 API 请求，避免两类数据混合。测量视图同时显示各通道有效率和更新率。
- 调用 EHSS 原生 Thermal Liquid CLI 执行仿真。
- 展示位移、速度、A/B 腔压力、泵出口压力、供油流量、阀芯位移和线圈电流的真实时序曲线。
- 保存运行参数、摘要和原始 CSV；支持历史记录重载。

## 明确边界

- 激励通过 CLI 参数配置，并由 C++ 内核的 CommandProfile 生成；这不是实时遥控。
- 当前只允许单故障实验；多故障叠加、传感器故障独立控制和参数编辑仍待后续阶段接入。
- 分类训练评估集规模较大，暂不开放工作台批量生成；当前工作台单批最多 1000 个场景、预计 200 万采样点。
- 输出采样间隔不是内部积分步长；内部 DAE 求解仍由原生求解器管理。
- 结果只代表当前 EHSS 仿真模型输出，不代表真实设备标定或 HIL 验证。

## 本地存储

运行记录保存在 \`results/workbench/<run_id>/\`，包含原生仿真输出 CSV、摘要 JSON 和工作台运行元数据 JSON。该目录默认不提交到 Git。
