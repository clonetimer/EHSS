function modelFiles = build_nonlinear_ehss_models(outputDir)
%BUILD_NONLINEAR_EHSS_MODELS Build six Chinese-labeled nonlinear EHSS models.
%
% The models use standard Simulink blocks plus Level-2 MATLAB S-functions.
% They do not require Simscape Fluids. Each model stores parameter struct P
% in its Model Workspace, and runtime S-function files are copied beside the
% generated SLX files.

sourceDir = fileparts(mfilename('fullpath'));
if nargin < 1 || isempty(outputDir)
    outputDir = fullfile(sourceDir, 'generated_nonlinear_models');
end
if ~exist(outputDir, 'dir')
    mkdir(outputDir);
end
addpath(sourceDir);
load_system('simulink');

specs = {
    'ehss_nl_cylinder_all_effects', 'cylinder_all', '阀控液压缸：综合非线性模型';
    'ehss_nl_cylinder_valve_supply_cavitation', 'cylinder_hydraulic', '阀控液压缸：阀口平方根流量、供压变化与空化';
    'ehss_nl_cylinder_friction_deadzone_saturation', 'cylinder_friction', '阀控液压缸：摩擦、死区与饱和';
    'ehss_nl_cylinder_stroke_limit', 'cylinder_stroke', '阀控液压缸：冲程限位';
    'ehss_nl_cylinder_temperature', 'cylinder_temperature', '阀控液压缸：温度效应';
    'ehss_nl_motor_all_effects', 'motor_all', '阀控液压马达：综合非线性模型'};

modelFiles = cell(size(specs,1),1);
for k = 1:size(specs,1)
    mdl = specs{k,1};
    configuration = specs{k,2};
    description = specs{k,3};
    P = ehss_nonlinear_parameters(configuration);
    if strcmp(configuration, 'motor_all')
        modelFiles{k} = build_motor_model(mdl, description, P, outputDir);
    else
        modelFiles{k} = build_cylinder_model(mdl, description, P, outputDir);
    end
end

runtimeFiles = {
    'ehss_nonlinear_parameters.m'
    'ehss_nonlinear_cylinder_core.m'
    'ehss_nonlinear_cylinder_sfun.m'
    'ehss_nonlinear_cylinder_diag_sfun.m'
    'ehss_nonlinear_motor_core.m'
    'ehss_nonlinear_motor_sfun.m'
    'ehss_nonlinear_motor_diag_sfun.m'};
for k = 1:numel(runtimeFiles)
    copyfile(fullfile(sourceDir, runtimeFiles{k}), outputDir, 'f');
end

fprintf('\n已生成 %d 个非线性电液伺服模型：\n  %s\n', ...
    numel(modelFiles), outputDir);
for k = 1:numel(modelFiles)
    fprintf('  %s\n', modelFiles{k});
end
end

function file = build_cylinder_model(mdl, description, P, outputDir)
prepare_model(mdl, description, P);

add_step(mdl, '位置指令', [25 100 60 130], ...
    P.test.command_time, P.test.command_before, P.test.command_after);
add_sum(mdl, '位置误差', [95 99 125 131], '+-');
add_gain(mdl, '位置比例控制器', [160 96 235 134], 'P.control.Kp_position');

if P.enable.deadzone
    deadzone = P.valve.deadzone_current;
else
    deadzone = 0;
end
add_block('simulink/Discontinuities/Dead Zone', [mdl '/伺服阀电流死区'], ...
    'Position', [270 95 345 135], ...
    'LowerValue', num2str(-deadzone,16), 'UpperValue', num2str(deadzone,16));
add_tf(mdl, '伺服阀二阶动态', [380 92 485 138], 'P.valve.num', 'P.valve.den');

if P.enable.saturation
    spoolLimit = P.valve.max_spool;
else
    spoolLimit = 1.0e6;
end
add_block('simulink/Discontinuities/Saturation', [mdl '/阀芯位移饱和'], ...
    'Position', [520 95 595 135], ...
    'UpperLimit', num2str(spoolLimit,16), ...
    'LowerLimit', num2str(-spoolLimit,16));

add_step(mdl, '供压变化', [515 190 575 220], P.test.supply_time, ...
    P.supply.Ps_before, P.supply.Ps_after);
add_step(mdl, '油温变化', [515 245 575 275], P.test.temperature_time, ...
    P.temperature.before, P.temperature.after);
add_step(mdl, '外负载力', [515 300 575 330], P.test.load_time, ...
    P.load.force_before, P.load.force_after);

add_block('simulink/Signal Routing/Mux', [mdl '/动力学输入合并'], ...
    'Position', [630 120 650 310], 'Inputs', '4');
add_block('simulink/User-Defined Functions/Level-2 MATLAB S-Function', ...
    [mdl '/非线性液压缸动力学'], 'Position', [700 145 855 235], ...
    'FunctionName', 'ehss_nonlinear_cylinder_sfun', 'Parameters', 'P');
add_block('simulink/Signal Routing/Demux', [mdl '/状态分解'], ...
    'Position', [900 120 920 270], 'Outputs', '4');

add_block('simulink/Signal Routing/Mux', [mdl '/诊断输入合并'], ...
    'Position', [700 310 725 390], 'Inputs', '2');
add_block('simulink/User-Defined Functions/Level-2 MATLAB S-Function', ...
    [mdl '/阀口流量空化摩擦限位温度诊断'], 'Position', [765 305 940 395], ...
    'FunctionName', 'ehss_nonlinear_cylinder_diag_sfun', 'Parameters', 'P');
add_block('simulink/Signal Routing/Demux', [mdl '/诊断量分解'], ...
    'Position', [980 285 1000 430], 'Outputs', '8');

add_block('simulink/Signal Routing/Mux', [mdl '/位置对比'], ...
    'Position', [1010 65 1030 125], 'Inputs', '2');
add_block('simulink/Sinks/Scope', [mdl '/位置响应'], ...
    'Position', [1070 75 1125 115]);
add_block('simulink/Signal Routing/Mux', [mdl '/腔压对比'], ...
    'Position', [1010 145 1030 205], 'Inputs', '2');
add_block('simulink/Sinks/Scope', [mdl '/腔压响应'], ...
    'Position', [1070 155 1125 195]);
add_block('simulink/Signal Routing/Mux', [mdl '/力学与空化对比'], ...
    'Position', [1040 265 1060 405], 'Inputs', '4');
add_block('simulink/Sinks/Scope', [mdl '/非线性诊断'], ...
    'Position', [1100 315 1155 355]);

add_block('simulink/Sinks/To Workspace', [mdl '/状态输出到工作区'], ...
    'Position', [900 30 1010 60], 'VariableName', 'nl_state', ...
    'SaveFormat', 'Timeseries');
add_block('simulink/Sinks/To Workspace', [mdl '/诊断输出到工作区'], ...
    'Position', [965 445 1075 475], 'VariableName', 'nl_diagnostic', ...
    'SaveFormat', 'Timeseries');
add_block('simulink/Sinks/To Workspace', [mdl '/阀芯位移输出到工作区'], ...
    'Position', [590 35 715 65], 'VariableName', 'valve_spool', ...
    'SaveFormat', 'Timeseries');

wire(mdl, '位置指令/1', '位置误差/1');
wire(mdl, '位置误差/1', '位置比例控制器/1');
wire(mdl, '位置比例控制器/1', '伺服阀电流死区/1');
wire(mdl, '伺服阀电流死区/1', '伺服阀二阶动态/1');
wire(mdl, '伺服阀二阶动态/1', '阀芯位移饱和/1');
wire(mdl, '阀芯位移饱和/1', '动力学输入合并/1');
wire(mdl, '供压变化/1', '动力学输入合并/2');
wire(mdl, '油温变化/1', '动力学输入合并/3');
wire(mdl, '外负载力/1', '动力学输入合并/4');
wire(mdl, '动力学输入合并/1', '非线性液压缸动力学/1');
wire(mdl, '非线性液压缸动力学/1', '状态分解/1');
wire(mdl, '状态分解/1', '位置误差/2');

wire(mdl, '非线性液压缸动力学/1', '诊断输入合并/1');
wire(mdl, '动力学输入合并/1', '诊断输入合并/2');
wire(mdl, '诊断输入合并/1', '阀口流量空化摩擦限位温度诊断/1');
wire(mdl, '阀口流量空化摩擦限位温度诊断/1', '诊断量分解/1');

wire(mdl, '位置指令/1', '位置对比/1');
wire(mdl, '状态分解/1', '位置对比/2');
wire(mdl, '位置对比/1', '位置响应/1');
wire(mdl, '状态分解/3', '腔压对比/1');
wire(mdl, '状态分解/4', '腔压对比/2');
wire(mdl, '腔压对比/1', '腔压响应/1');
wire(mdl, '诊断量分解/3', '力学与空化对比/1');
wire(mdl, '诊断量分解/4', '力学与空化对比/2');
wire(mdl, '诊断量分解/5', '力学与空化对比/3');
wire(mdl, '诊断量分解/8', '力学与空化对比/4');
wire(mdl, '力学与空化对比/1', '非线性诊断/1');
wire(mdl, '非线性液压缸动力学/1', '状态输出到工作区/1');
wire(mdl, '阀口流量空化摩擦限位温度诊断/1', '诊断输出到工作区/1');
wire(mdl, '阀芯位移饱和/1', '阀芯位移输出到工作区/1');

file = finish_model(mdl, outputDir);
end

function file = build_motor_model(mdl, description, P, outputDir)
prepare_model(mdl, description, P);

add_step(mdl, '转角指令', [25 100 60 130], ...
    P.test.command_time, P.test.command_before, P.test.command_after);
add_sum(mdl, '转角误差', [95 99 125 131], '+-');
add_gain(mdl, '转角比例控制器', [160 96 235 134], 'P.control.Kp_angle');

if P.enable.deadzone
    deadzone = P.valve.deadzone_current;
else
    deadzone = 0;
end
add_block('simulink/Discontinuities/Dead Zone', [mdl '/伺服阀电流死区'], ...
    'Position', [270 95 345 135], ...
    'LowerValue', num2str(-deadzone,16), 'UpperValue', num2str(deadzone,16));
add_tf(mdl, '伺服阀二阶动态', [380 92 485 138], 'P.valve.num', 'P.valve.den');

if P.enable.saturation
    spoolLimit = P.valve.max_spool;
else
    spoolLimit = 1.0e6;
end
add_block('simulink/Discontinuities/Saturation', [mdl '/阀芯位移饱和'], ...
    'Position', [520 95 595 135], ...
    'UpperLimit', num2str(spoolLimit,16), ...
    'LowerLimit', num2str(-spoolLimit,16));

add_step(mdl, '供压变化', [515 190 575 220], P.test.supply_time, ...
    P.supply.Ps_before, P.supply.Ps_after);
add_step(mdl, '油温变化', [515 245 575 275], P.test.temperature_time, ...
    P.temperature.before, P.temperature.after);
add_step(mdl, '外负载转矩', [515 300 575 330], P.test.load_time, ...
    P.load.torque_before, P.load.torque_after);

add_block('simulink/Signal Routing/Mux', [mdl '/动力学输入合并'], ...
    'Position', [630 120 650 310], 'Inputs', '4');
add_block('simulink/User-Defined Functions/Level-2 MATLAB S-Function', ...
    [mdl '/非线性液压马达动力学'], 'Position', [700 145 855 235], ...
    'FunctionName', 'ehss_nonlinear_motor_sfun', 'Parameters', 'P');
add_block('simulink/Signal Routing/Demux', [mdl '/状态分解'], ...
    'Position', [900 120 920 270], 'Outputs', '4');

add_block('simulink/Signal Routing/Mux', [mdl '/诊断输入合并'], ...
    'Position', [700 310 725 390], 'Inputs', '2');
add_block('simulink/User-Defined Functions/Level-2 MATLAB S-Function', ...
    [mdl '/阀口流量空化摩擦温度诊断'], 'Position', [765 305 940 395], ...
    'FunctionName', 'ehss_nonlinear_motor_diag_sfun', 'Parameters', 'P');
add_block('simulink/Signal Routing/Demux', [mdl '/诊断量分解'], ...
    'Position', [980 285 1000 420], 'Outputs', '7');

add_block('simulink/Signal Routing/Mux', [mdl '/转角对比'], ...
    'Position', [1010 65 1030 125], 'Inputs', '2');
add_block('simulink/Sinks/Scope', [mdl '/转角响应'], ...
    'Position', [1070 75 1125 115]);
add_block('simulink/Signal Routing/Mux', [mdl '/端口压力对比'], ...
    'Position', [1010 145 1030 205], 'Inputs', '2');
add_block('simulink/Sinks/Scope', [mdl '/端口压力响应'], ...
    'Position', [1070 155 1125 195]);
add_block('simulink/Signal Routing/Mux', [mdl '/转矩与空化对比'], ...
    'Position', [1040 270 1060 385], 'Inputs', '3');
add_block('simulink/Sinks/Scope', [mdl '/非线性诊断'], ...
    'Position', [1100 310 1155 350]);

add_block('simulink/Sinks/To Workspace', [mdl '/状态输出到工作区'], ...
    'Position', [900 30 1010 60], 'VariableName', 'nl_state', ...
    'SaveFormat', 'Timeseries');
add_block('simulink/Sinks/To Workspace', [mdl '/诊断输出到工作区'], ...
    'Position', [965 435 1075 465], 'VariableName', 'nl_diagnostic', ...
    'SaveFormat', 'Timeseries');
add_block('simulink/Sinks/To Workspace', [mdl '/阀芯位移输出到工作区'], ...
    'Position', [590 35 715 65], 'VariableName', 'valve_spool', ...
    'SaveFormat', 'Timeseries');

wire(mdl, '转角指令/1', '转角误差/1');
wire(mdl, '转角误差/1', '转角比例控制器/1');
wire(mdl, '转角比例控制器/1', '伺服阀电流死区/1');
wire(mdl, '伺服阀电流死区/1', '伺服阀二阶动态/1');
wire(mdl, '伺服阀二阶动态/1', '阀芯位移饱和/1');
wire(mdl, '阀芯位移饱和/1', '动力学输入合并/1');
wire(mdl, '供压变化/1', '动力学输入合并/2');
wire(mdl, '油温变化/1', '动力学输入合并/3');
wire(mdl, '外负载转矩/1', '动力学输入合并/4');
wire(mdl, '动力学输入合并/1', '非线性液压马达动力学/1');
wire(mdl, '非线性液压马达动力学/1', '状态分解/1');
wire(mdl, '状态分解/1', '转角误差/2');

wire(mdl, '非线性液压马达动力学/1', '诊断输入合并/1');
wire(mdl, '动力学输入合并/1', '诊断输入合并/2');
wire(mdl, '诊断输入合并/1', '阀口流量空化摩擦温度诊断/1');
wire(mdl, '阀口流量空化摩擦温度诊断/1', '诊断量分解/1');

wire(mdl, '转角指令/1', '转角对比/1');
wire(mdl, '状态分解/1', '转角对比/2');
wire(mdl, '转角对比/1', '转角响应/1');
wire(mdl, '状态分解/3', '端口压力对比/1');
wire(mdl, '状态分解/4', '端口压力对比/2');
wire(mdl, '端口压力对比/1', '端口压力响应/1');
wire(mdl, '诊断量分解/3', '转矩与空化对比/1');
wire(mdl, '诊断量分解/4', '转矩与空化对比/2');
wire(mdl, '诊断量分解/7', '转矩与空化对比/3');
wire(mdl, '转矩与空化对比/1', '非线性诊断/1');
wire(mdl, '非线性液压马达动力学/1', '状态输出到工作区/1');
wire(mdl, '阀口流量空化摩擦温度诊断/1', '诊断输出到工作区/1');
wire(mdl, '阀芯位移饱和/1', '阀芯位移输出到工作区/1');

file = finish_model(mdl, outputDir);
end

function prepare_model(mdl, description, P)
if bdIsLoaded(mdl)
    close_system(mdl, 0);
end
new_system(mdl);
set_param(mdl, 'Description', description, ...
    'SolverType', 'Variable-step', 'Solver', 'ode23t', ...
    'StopTime', num2str(P.sim.stop_time,16), ...
    'RelTol', num2str(P.sim.rel_tol,16), ...
    'MaxStep', num2str(P.sim.max_step,16), ...
    'ReturnWorkspaceOutputs', 'on');
set_param(mdl, 'InitFcn', [ ...
    'modelFile=get_param(bdroot,''FileName'');' ...
    'if ~isempty(modelFile),addpath(fileparts(modelFile));end']);
modelWorkspace = get_param(mdl, 'ModelWorkspace');
assignin(modelWorkspace, 'P', P);
end

function file = finish_model(mdl, outputDir)
set_param(mdl, 'SimulationCommand', 'update');
file = fullfile(outputDir, [mdl '.slx']);
save_system(mdl, file);
close_system(mdl, 0);
end

function add_step(mdl, name, pos, time, before, after)
add_block('simulink/Sources/Step', [mdl '/' name], 'Position', pos, ...
    'Time', num2str(time,16), 'Before', num2str(before,16), ...
    'After', num2str(after,16));
end

function add_sum(mdl, name, pos, inputs)
add_block('simulink/Math Operations/Sum', [mdl '/' name], ...
    'Position', pos, 'Inputs', inputs, 'IconShape', 'round');
end

function add_gain(mdl, name, pos, gain)
add_block('simulink/Math Operations/Gain', [mdl '/' name], ...
    'Position', pos, 'Gain', gain);
end

function add_tf(mdl, name, pos, numerator, denominator)
add_block('simulink/Continuous/Transfer Fcn', [mdl '/' name], ...
    'Position', pos, 'Numerator', numerator, 'Denominator', denominator);
end

function wire(mdl, source, destination)
add_line(mdl, source, destination, 'autorouting', 'on');
end
