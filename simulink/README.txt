电液伺服 Simulink / Simscape Fluids 模型包
============================================

模型族：
1. 连续域、小扰动、线性 Simulink 模型；
2. 集中参数非线性 Simulink + Level-2 MATLAB S-Function 模型；
3. Simscape Fluids Thermal Liquid 高保真液压缸对象模型，包含动态管路、变容腔、物理摩擦/限位、热端口及统一外部热边界。

入口：
- quick_start.m：生成所有当前环境可用的模型；
- quick_start_cross_validation.m：生成并运行降阶非线性与 Thermal Liquid 交叉验证；
- check_simscape_fluids_environment.m：检查 Simscape Fluids 和 R2025a+ 物理端口 API；
- validate_simscape_fluids_model.m：编译并仿真验证高保真模型。

Thermal Liquid 自动构建要求 MATLAB R2025a+、Simulink、Simscape 和 Simscape Fluids。
R2026a+ 可启用夹带空气/空气溶解；R2025a/R2025b 使用补油支路和最低压力判据。
当前包不包含预生成 SLX；脚本在具备相应产品的 MATLAB 环境中生成模型。

详细说明：
- 模型审查与使用说明.md
- SimscapeFluids高保真模型说明.md
- 静态检查记录.md

R2025b 环境诊断说明：
- fl_lib 是 Simscape Foundation Library；Simscape Fluids 的公开兼容根库优先检查 sh_lib，并保留 fluids_lib 候选。
- 库块解析器每次调用都从头执行，不保存跨调用文件游标；先显式加载公开物理库根，再使用
  Simulink.allBlockDiagrams('library') 枚举当前已加载库。
- 公开根库未直接暴露产品块时，解析器用 libinfo 的 Library/ReferenceBlock 信息逐层遍历源库；
  最后才在 matlabroot/toolbox/physmod 下扫描经 Simulink.MDLInfo 确认为库的 SLX/MDL/SLXP 文件。
- 块名和 MaskType 比较会压缩换行与多余空白。R2025a 起 FollowLinks/LookUnderMasks 分别重命名为
  SearchInsideLibraryLinks/SearchUnderMasks；同一次 find_system 调用只使用一组名称。
- simscape.addConnection 与 simscape.connectionPortProperties 在 R2025a+ 可能显示为 built-in method，
  因此使用 which 检测，而不是 exist(...,'file') == 2。
- Simscape Fluids 的许可证特征名沿用 SimHydraulics。请运行：
    license('test','SimHydraulics')


V15 R2025b 兼容性说明：构建器在写入参数前会批量检查管路惯性/动态压缩性、阀配置、液压缸动态与摩擦、压力温度传感器及关键物理端口，并将结果写入 ehss_tl_component_preflight.txt。

V17 R2025b exact component protocol and TL table guard
------------------------------------
V17 retains the exact R2025b mask protocol captured from
MATLAB R2025b. Run run_ehss_r2025b_component_smoke_tests before the full model
builder. Environment readiness, component contract readiness, component compile
readiness, full model compile readiness, and simulation readiness are separate
evidence levels.


V17 evidence from D4
---------------------
The R2025b default Thermal Liquid base and the pure thermal convection harness
compiled successfully. All remaining hydraulic harnesses failed at the shared
custom TL Settings block because V16 wrote rho_TLU/u_TLU after selecting the
rho_table/u parameterizations. V17 writes rho_TLU_2/u_TLU_2 and validates the
8-by-7 tables against the 8-point temperature and 7-point pressure grids.
